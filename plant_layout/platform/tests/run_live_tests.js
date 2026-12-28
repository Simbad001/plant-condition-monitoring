// Tests for modules/mqtt-live.js (live health + NFC condition record, 28 Dec). Run:  node run_live_tests.js   (no broker needed)
// 1. MQTT 3.1.1 packets: CONNECT, SUBSCRIBE, PUBLISH QoS 0/1, PUBACK, PINGREQ, DISCONNECT against hand-written bytes
// 2. remaining-length varint at the edges 0/127/128/16383/16384/2097151/2097152/268435455, malformed and incomplete input
// 3. packets split across WebSocket frames at every byte, and several packets joined in one frame
// 4. the client against a fake WebSocket: CONNECT -> SUBSCRIBE -> PUBACK, ping, reconnect with back-off, disconnect
// 5. newest message per point, cleared topics, bad payloads, age and "no data" (> 2 h), status colours, planner match, table
// 6. NFC: Python json.dumps emulation against Python itself, and the NDEF bytes against edge.py (tests/ndef_cond_check.py)
// 7. Web NFC write / read-back / keep-reference / wrong-tag refusal with a fake NDEFReader
// Writes live_results.json; two runs must give the same file.
'use strict';
const fs = require('fs');
const path = require('path');
const cp = require('child_process');
const HERE = __dirname;
const L = require(path.join(HERE, '..', 'modules', 'mqtt-live.js'));
const PY = [process.env.PYTHON, 'python3', 'python'].filter(Boolean).find(p => { try { cp.execFileSync(p, ['-c', 'print(1)'], {stdio: 'pipe'}); return true; } catch (e) { return false; } });

let pass = 0, fail = 0;
const out = {};
function ok(cond, name, extra) { if (cond) pass++; else { fail++; console.log('FAIL:', name, extra !== undefined ? JSON.stringify(extra).slice(0, 600) : ''); } }
const same = (a, b) => JSON.stringify(a) === JSON.stringify(b);
const H = b => L.hex(b);
const ascii = s => Buffer.from(s, 'latin1').toString('hex');
const sleep = ms => new Promise(r => setTimeout(r, ms));
// wait until cond() is true (timers on Windows tick in about 15 ms steps, so fixed sleeps are fragile)
async function until(cond, ms) { const t0 = Date.now(); while (!cond() && Date.now() - t0 < (ms || 3000)) await sleep(5); return cond(); }

(async () => {
// ---------- 1. packets ----------
ok(H(L.encodeConnect({clientId: 'probe1', keepalive: 30})) === '1012' + '00044d515454' + '04' + '02' + '001e' + '0006' + ascii('probe1'), 'CONNECT bytes');
ok(H(L.encodeConnect({clientId: 'c', keepalive: 60, username: 'u', password: 'p'})) === '1013' + '00044d515454' + '04' + 'c2' + '003c' + '0001' + ascii('c') + '0001' + ascii('u') + '0001' + ascii('p'), 'CONNECT with user and password');
const cdec = new L.PacketReader().push(L.encodeConnect({clientId: 'abc', keepalive: 45}))[0];
ok(cdec.name === 'CONNECT' && cdec.protocol === 'MQTT' && cdec.level === 4 && cdec.connectFlags === 2 && cdec.keepalive === 45 && cdec.clientId === 'abc', 'CONNECT decodes back', cdec);
ok(H(L.encodeSubscribe(1, [{topic: 'plant/#', qos: 1}])) === '820c' + '0001' + '0007' + ascii('plant/#') + '01', 'SUBSCRIBE bytes');
const sdec = new L.PacketReader().push(L.encodeSubscribe(513, [{topic: 'a/+', qos: 0}, {topic: 'plant/#', qos: 1}]))[0];
ok(sdec.name === 'SUBSCRIBE' && sdec.packetId === 513 && same(sdec.subs, [{topic: 'a/+', qos: 0}, {topic: 'plant/#', qos: 1}]), 'SUBSCRIBE decodes back', sdec);
ok(H(L.encodePublish({topic: 'a/b', payload: 'hi'})) === '3007' + '0003' + ascii('a/b') + ascii('hi'), 'PUBLISH QoS 0 bytes');
ok(H(L.encodePublish({topic: 'a/b', payload: 'hi', qos: 1, retain: true, packetId: 10})) === '3309' + '0003' + ascii('a/b') + '000a' + ascii('hi'), 'PUBLISH QoS 1 retain bytes');
ok(H(L.encodePublish({topic: 'a/b', payload: '', qos: 1, dup: true, packetId: 2})) === '3a07' + '0003' + ascii('a/b') + '0002', 'PUBLISH dup flag, empty payload');
ok(H(L.encodePuback(10)) === '4002000a' && H(L.encodePuback(0xABCD)) === '4002abcd', 'PUBACK bytes');
ok(H(L.encodePingreq()) === 'c000' && H(L.encodeDisconnect()) === 'e000', 'PINGREQ and DISCONNECT bytes');
const R0 = new L.PacketReader();
const dk = R0.push(new Uint8Array([0x20, 2, 1, 0, 0x90, 3, 0, 7, 1, 0xD0, 0, 0x40, 2, 0, 9, 0x20, 2, 0, 5]));
ok(dk.length === 5 && dk[0].name === 'CONNACK' && dk[0].sessionPresent && dk[0].returnCode === 0 && dk[1].name === 'SUBACK' && dk[1].packetId === 7 && same(dk[1].granted, [1]) &&
   dk[2].name === 'PINGRESP' && dk[3].name === 'PUBACK' && dk[3].packetId === 9 && dk[4].returnCode === 5, 'CONNACK, SUBACK, PINGRESP, PUBACK decode (joined in one frame)', dk);
const p0 = new L.PacketReader().push(L.encodePublish({topic: 'plant/x', payload: 'ä{}', qos: 0}))[0];
ok(p0.qos === 0 && !p0.retain && p0.packetId === undefined && p0.topic === 'plant/x' && Buffer.from(p0.payload).toString('utf8') === 'ä{}', 'PUBLISH QoS 0 decode', p0);
const p1 = new L.PacketReader().push(L.encodePublish({topic: 'plant/ü', payload: 'x', qos: 1, retain: true, packetId: 300}))[0];
ok(p1.qos === 1 && p1.retain && !p1.dup && p1.packetId === 300 && p1.topic === 'plant/ü', 'PUBLISH QoS 1 retain decode (UTF-8 topic)', p1);

// ---------- 2. varint ----------
const VI = {0: '00', 127: '7f', 128: '8001', 16383: 'ff7f', 16384: '808001', 2097151: 'ffff7f', 2097152: '80808001', 268435455: 'ffffff7f'};
Object.keys(VI).forEach(n => {
  ok(H(L.encodeVarint(+n)) === VI[n], 'varint encode ' + n, H(L.encodeVarint(+n)));
  const d = L.decodeVarint(L.unhex('ee' + VI[n]), 1);
  ok(d && d.value === +n && d.bytes === VI[n].length / 2, 'varint decode ' + n, d);
});
let threw = false; try { L.encodeVarint(268435456); } catch (e) { threw = true; } ok(threw, 'varint above 268435455 refused');
threw = false; try { L.decodeVarint(L.unhex('ffffffff01'), 0); } catch (e) { threw = true; } ok(threw, 'varint with a 5th byte refused (malformed)');
ok(L.decodeVarint(L.unhex('ff'), 0) === null && L.decodeVarint(L.unhex('80'), 0) === null && L.decodeVarint(new Uint8Array(0), 0) === null, 'incomplete varint -> wait for more bytes');
// payload sizes around each varint step: header + body survive a round trip
const sizes = [0, 1, 120, 121, 122, 16370, 16380, 16384, 2097152];
let sizeOk = 0;
sizes.forEach(n => { const pk = L.encodePublish({topic: 't', payload: new Uint8Array(n).fill(65), qos: 1, packetId: 1}); const d = new L.PacketReader().push(pk); if (d.length === 1 && d[0].payload.length === n) sizeOk++; });
ok(sizeOk === sizes.length, 'PUBLISH round trip with payloads ' + sizes.join(', ') + ' bytes', sizeOk);

// ---------- 3. split and joined frames ----------
const msgA = L.encodePublish({topic: 'plant/A/GB103/GB103P1/condition', payload: JSON.stringify({id: 'GB103P1', pad: 'y'.repeat(150)}), qos: 1, retain: true, packetId: 77});
let splitOk = 0; const fullA = new L.PacketReader().push(msgA)[0];
for (let cut = 1; cut < msgA.length; cut++) {
  const r = new L.PacketReader(); const a = r.push(msgA.slice(0, cut)); const b = r.push(msgA.slice(cut));
  if (a.length === 0 && b.length === 1 && b[0].packetId === 77 && H(b[0].payload) === H(fullA.payload)) splitOk++;
}
const bodyLen = L.decodeVarint(msgA, 1);
ok(splitOk === msgA.length - 1 && bodyLen.bytes === 2, 'one PUBLISH split at every one of ' + (msgA.length - 1) + ' byte positions (2-byte length field split too)', {splitOk, n: msgA.length});
const three = new Uint8Array([...L.encodePublish({topic: 'a', payload: '1', qos: 0}), ...L.encodePublish({topic: 'b', payload: '2', qos: 1, packetId: 5}), ...msgA]);
let joinOk = 0;
for (let cut = 0; cut <= three.length; cut += 7) {   // three packets in two frames, cut anywhere
  const r = new L.PacketReader(); const got = r.push(three.slice(0, cut)).concat(r.push(three.slice(cut)));
  if (got.length === 3 && got[0].topic === 'a' && got[1].packetId === 5 && got[2].packetId === 77 && r.buf.length === 0) joinOk++;
}
ok(joinOk === Math.floor(three.length / 7) + 1, 'three packets joined in frames, cut every 7 bytes', joinOk);
const big = L.encodePublish({topic: 'b', payload: new Uint8Array(20000).fill(66), qos: 1, packetId: 9});
const rb = new L.PacketReader(); let bigGot = [];
for (let i = 0; i < big.length; i += 1000) bigGot = bigGot.concat(rb.push(big.slice(i, i + 1000)));
ok(bigGot.length === 1 && bigGot[0].payload.length === 20000 && L.decodeVarint(big, 1).bytes === 3, '20 000-byte PUBLISH (3-byte length) in 1000-byte frames');
const byOne = new L.PacketReader(); let n1 = 0; three.forEach(b => { n1 += byOne.push(new Uint8Array([b])).length; });
ok(n1 === 3, 'three packets fed one byte per frame');

// ---------- 4. client with a fake WebSocket ----------
const sockets = [];
class FakeWS {
  constructor(url, protos) { this.url = url; this.protos = protos; this.sent = []; this.readyState = 0; sockets.push(this); setTimeout(() => { this.readyState = 1; this.onopen && this.onopen(); }, 1); }
  send(b) { this.sent.push(L.hex(new Uint8Array(b))); }
  close() { if (this.readyState === 3) return; this.readyState = 3; setTimeout(() => this.onclose && this.onclose({}), 1); }
  feed(bytes) { this.onmessage({data: bytes.buffer.slice(bytes.byteOffset, bytes.byteOffset + bytes.byteLength)}); }
  drop() { this.readyState = 3; this.onclose && this.onclose({}); }
}
const states = [], pubs = [];
const cl = L.createClient({url: 'ws://fake:9001', clientId: 'unit', keepalive: 0.2, WebSocket: FakeWS, backoff: [0.02, 0.05], onState: (s, i) => states.push(s + (i.seconds ? ':' + i.seconds : '')), onPublish: p => pubs.push(p)});
cl.connect(); await until(() => sockets[0] && sockets[0].sent.length === 1);
const s1 = sockets[0];
ok(s1.url === 'ws://fake:9001' && same(s1.protos, ['mqtt']) && s1.binaryType === 'arraybuffer', 'client opens the socket with subprotocol "mqtt", binary frames');
ok(s1.sent[0] === L.hex(L.encodeConnect({clientId: 'unit', keepalive: 0.2, clean: true})), 'client sends CONNECT first (clean session)', s1.sent[0]);
s1.feed(new Uint8Array([0x20, 2, 0, 0]));
ok(s1.sent[1] === L.hex(L.encodeSubscribe(1, [{topic: 'plant/#', qos: 1}])), 'after CONNACK the client subscribes to plant/# with QoS 1', s1.sent[1]);
s1.feed(new Uint8Array([0x90, 3, 0, 1, 1]));
ok(cl.state === 'subscribed', 'SUBACK -> state subscribed', cl.state);
// a QoS 1 message split over two frames, plus a QoS 0 message joined to the second frame
const pq1 = L.encodePublish({topic: 'plant/TEST/x/condition', payload: '{"id":"X1","status":"ok"}', qos: 1, retain: true, packetId: 4242});
const pq0 = L.encodePublish({topic: 'plant/TEST/y/condition', payload: '{"id":"Y1","status":"ok"}', qos: 0});
s1.feed(pq1.slice(0, 5)); s1.feed(new Uint8Array([...pq1.slice(5), ...pq0]));
ok(pubs.length === 2 && pubs[0].retain && pubs[0].packetId === 4242 && pubs[1].qos === 0, 'two messages received from split/joined frames', pubs.map(p => p.topic));
ok(s1.sent.filter(x => x === '40021092').length === 1 && s1.sent.length === 3, 'PUBACK sent for the QoS 1 message only (packet id 4242 = 0x1092)', s1.sent);
await until(() => s1.sent.includes('c000'), 2000);
ok(s1.sent.includes('c000'), 'PINGREQ sent after keepalive/2', s1.sent);
s1.feed(new Uint8Array([0xD0, 0]));
s1.drop(); await until(() => cl.state === 'waiting');
ok(cl.state === 'waiting' && states.includes('waiting:0.02'), 'socket lost -> waiting 0.02 s (first back-off step)', states);
await until(() => sockets[1] && sockets[1].sent.length === 1);
const s2 = sockets[1];
ok(s2 && s2.sent[0] && s2.sent[0].slice(0, 2) === '10', 'reconnects with a new CONNECT', s2 && s2.sent);
s2.drop(); await until(() => states.includes('waiting:0.05'));
ok(states.includes('waiting:0.05'), 'second loss before CONNACK -> longer wait 0.05 s', states);
await until(() => sockets[2] && sockets[2].sent.length === 1);
const s3 = sockets[2];
s3.feed(new Uint8Array([0x20, 2, 0, 0])); s3.feed(new Uint8Array([0x90, 3, 0, 2, 1]));
ok(cl.state === 'subscribed' && s3.sent[1] === L.hex(L.encodeSubscribe(2, [{topic: 'plant/#', qos: 1}])) && cl.attempt === 0, 'after reconnect: subscribed again, back-off reset', {state: cl.state, sent: s3.sent});
// keepalive: no answer to PINGREQ -> close and reconnect
await until(() => sockets.length >= 4, 3000);
ok(sockets.length >= 4, 'no PINGRESP within keepalive -> the client drops the link and reconnects', sockets.length);
cl.disconnect(); await sleep(20);
const last = sockets[sockets.length - 1];
ok(cl.state === 'closed', 'disconnect() -> closed', cl.state);
const nBefore = sockets.length; await sleep(120);
ok(sockets.length === nBefore, 'no reconnect after disconnect()');
// refused connection: no retry
const st2 = [];
const cl2 = L.createClient({url: 'ws://fake', clientId: 'r', WebSocket: FakeWS, backoff: [0.01], onState: (s, i) => st2.push(s + (i.note ? ' ' + i.note : ''))});
cl2.connect(); await until(() => sockets.length === nBefore + 1 && sockets[nBefore].sent.length === 1); sockets[nBefore].feed(new Uint8Array([0x20, 2, 0, 5])); await sleep(100);
ok(cl2.state === 'refused' && st2.some(s => /not authorised/.test(s)) && sockets.length === nBefore + 1, 'CONNACK code 5 -> refused, no retry', st2);
void last;

// ---------- 5. store, rows, colours, match, table ----------
const msg = (o) => Object.assign({id: 'GB103P1', machine: 'GB103', chapter: '3.3 gearbox', area: 'A', box: 'GB103-B1', seq: 5, time: '2027-01-04T05:00', band: 'normal',
  status: 'ok', health: 0.93, fault: 'healthy', ref_date: '2027-01-04T00:00', source: 'edge', topic: 'plant/A/GB103/GB103P1/condition', raw: null}, o);
const T = m => m.topic || ('plant/route/' + m.id + '/condition');
const S = L.createStore();
const add = (m, meta) => S.add(T(m), JSON.stringify(m), meta);
const acts = [];
acts.push(add(msg({})).action);                                           // added
acts.push(add(msg({seq: 4, time: '2027-01-04T04:00'})).action);           // older (late resend)
acts.push(add(msg({seq: 6, time: '2027-01-04T06:00', status: 'alert', health: 0.4})).action);  // updated
acts.push(add(msg({seq: 6, time: '2027-01-04T06:00', status: 'alert', health: 0.4}), {retain: true}).action);  // same again (retained copy): kept, newest stays
acts.push(add(msg({seq: 5, time: '2027-01-04T06:00'})).action);           // same time, same box, lower seq -> older
acts.push(add(msg({box: 'GB103-B2', seq: 1, time: '2027-01-04T06:00', health: 0.5, status: 'alert'})).action);  // replacement box, same time -> later arrival wins
ok(same(acts, ['added', 'older', 'updated', 'updated', 'older', 'updated']), 'newest per point: older and lower-seq messages do not replace newer ones', acts);
ok(S.get('GB103P1').msg.box === 'GB103-B2' && S.get('GB103P1').count === 6, 'replacement box message kept, 6 messages counted', S.get('GB103P1'));
const route = msg({topic: null, source: 'route', seq: 100001, box: undefined, time: '2027-01-04T07:00', status: 'alert', health: 0.15});
ok(add(route).action === 'updated' && S.get('GB103P1').msg.source === 'route', 'a newer phone (route) reading replaces the box message of the same point');
add(msg({id: 'PU101P1', machine: 'PU101', chapter: '1.1 centrifugal pump', box: 'PU101-B1', topic: 'plant/A/PU101/PU101P1/condition', time: '2027-01-04T05:00'}));
add(msg({id: 'MO102P1', machine: 'MO102', chapter: '2.1 induction motor', box: 'MO102-B1', topic: 'plant/A/MO102/MO102P1/condition', time: '2027-01-04T04:59', status: 'sensor_fault', health: null}));
add(msg({id: 'TR105P1', machine: 'TR105', chapter: '9.1 power transformer', box: 'TR105-B1', topic: 'plant/A/TR105/TR105P1/condition', time: 'not a time', status: 'no_reference', health: null}));
ok(S.add('plant/A/CV104/CV104P1/condition', '').action === 'ignored', 'empty payload on an unknown topic is ignored');
ok(S.add('plant/A/TR105/TR105P1/condition', new Uint8Array(0)).action === 'cleared' && !S.get('TR105P1'), 'empty retained payload clears that point');
add(msg({id: 'TR105P1', machine: 'TR105', chapter: '9.1 power transformer', box: 'TR105-B1', topic: 'plant/A/TR105/TR105P1/condition', time: 'not a time', status: 'no_reference', health: null}));
ok(S.add('plant/A/x/y/condition', 'not json').action === 'bad' && S.add('plant/A/x/y/condition', '{"id":"Q"}').action === 'bad' && S.add('t', '[1,2]').action === 'bad', 'non-JSON, no status, and arrays are refused');
const rs = L.rows(S, {labels: [{id: 'GB103P1', kind: 'point', tag: 'GB-401-VIB-DE'}, {id: 'PU101', kind: 'machine', tag: 'P-101A'}], assets: [{tag: 'MO102'}], sensors: []});
const byK = {}; rs.forEach(r => { byK[r.key] = r; });
ok(byK.GB103P1.age_h === 0 && !byK.GB103P1.noData, 'newest point: age 0 h', byK.GB103P1.age_h);
ok(byK.PU101P1.age_h === 2 && !byK.PU101P1.noData, 'exactly 2 h older: not yet "no data" (the rule is more than 2 h)', byK.PU101P1.age_h);
ok(byK.MO102P1.age_h === 2.02 && byK.MO102P1.noData, '2 h 1 min older (2.02 h): "no data"', byK.MO102P1.age_h);
ok(byK.TR105P1.age_h === null && byK.TR105P1.noData, 'unreadable time: age unknown, "no data"');
ok(same(rs.map(r => r.msg.machine), ['GB103', 'MO102', 'PU101', 'TR105']), 'rows sorted by machine');
ok(same(['ok', 'alert', 'sensor_fault', 'judge_error', 'no_reference', 'weird', undefined].map(L.statusClass), ['ok', 'alert', 'warn', 'warn', 'none', 'none', 'none']), 'status colour classes');
ok(L.STATUS_COLOUR.ok === '#16a34a' && L.STATUS_COLOUR.alert === '#dc2626' && L.STATUS_COLOUR.warn === '#d97706' && L.STATUS_COLOUR.none === '#6b7280', 'colours: ok green, alert red, sensor/judge amber, no reference grey');
ok(byK.GB103P1.match && byK.GB103P1.match.via === 'label = point' && byK.GB103P1.match.tag === 'GB-401-VIB-DE', 'match by label ID = message id', byK.GB103P1.match);
ok(byK.PU101P1.match && byK.PU101P1.match.via === 'label = machine' && byK.PU101P1.match.tag === 'P-101A', 'match by label ID = message machine', byK.PU101P1.match);
ok(byK.MO102P1.match && byK.MO102P1.match.via === 'same tag, no label', 'fallback: asset tag spelled like the machine (marked "no label")', byK.MO102P1.match);
ok(byK.TR105P1.match === null, 'unmatched point is still listed, with no planner item');
ok(byK.GB103P1.source === 'phone' && byK.PU101P1.source === 'box', 'source: edge -> box, route -> phone');
const th = L.tableHtml(rs, {nfc: false}), thN = L.tableHtml(rs, {nfc: true});
ok((th.match(/<tr class="live-row/g) || []).length === 4 && /live-st live-alert/.test(th) && /live-st live-warn/.test(th) && /live-st live-none/.test(th) && (th.match(/live-nodata/g) || []).length === 2, 'table: 4 rows, colour classes, 2 "no data" marks');
ok(!/Write condition to tag/.test(th) && (thN.match(/Write condition to tag/g) || []).length === 4, 'tag button only when Web NFC is there');
const S2 = L.createStore(); S2.add('plant/TEST/a/b/condition', JSON.stringify(msg({id: '<img src=x onerror=alert(1)>', fault: '<script>x</script>'})));
const tx = L.tableHtml(L.rows(S2, {}), {});
ok(!/<script>|<img/.test(tx) && /&lt;script&gt;/.test(tx), 'table escapes HTML from messages');
ok(L.tableHtml([], {}).indexOf('No condition messages') >= 0, 'empty table says so');
out.rows = rs.map(r => [r.key, r.cls, r.source, r.age_h, r.noData, r.match && r.match.via]);

// ---------- 6. NFC record vs Python ----------
if (!PY) { ok(false, 'Python not found for the NDEF and json.dumps checks'); }
else {
  // 6a. json.dumps emulation: 3000 seeded floats over many magnitudes plus strings with every awkward character
  let s = 12345; const rnd = () => { s ^= s << 13; s >>>= 0; s ^= s >>> 17; s ^= s << 5; s >>>= 0; return s / 4294967296; };
  const floats = [0, 1, -1, 0.1, 0.2 + 0.1, 1e-4, 1e-5, 9.999e-5, 1e15, 1e16, 9.999999999999998e15, 1e21, 1e22, 123456789012345680, 5e-324, 1.7976931348623157e308, 2.5, 100, 1234.5, 0.00012, 3.0e-7];
  for (let i = 0; i < 3000; i++) floats.push((rnd() - 0.5) * Math.pow(10, Math.floor(rnd() * 44) - 22) * (i % 3 === 0 ? 1 : 1.0000001));
  for (let i = 0; i < 200; i++) floats.push(Math.round(rnd() * 1e6) / Math.pow(10, Math.floor(rnd() * 6)));
  let str = ''; for (let c = 0; c < 0x250; c++) str += String.fromCharCode(c);
  const obj = {floats, str, '\u00e4key': 'ä', 'Zkey': [null, true, false, 'x"y\\z'], 'akey': {nested: 1.5, 'b': [0.5, 0]}, emoji: '\u{1F525}\u2713', surrogate: '\uD83D\uDD25'};
  const pyOut = cp.execFileSync(PY, ['-I', '-c', 'import json,sys; o=json.loads(sys.stdin.buffer.read().decode(\"utf-8\"), parse_int=float); sys.stdout.write(json.dumps(o, sort_keys=True, separators=(",",":")))'], {input: JSON.stringify(obj), encoding: 'utf8'});
  const jsOut = L.pyDumps(obj);
  let firstDiff = -1; for (let i = 0; i < Math.max(pyOut.length, jsOut.length); i++) if (pyOut[i] !== jsOut[i]) { firstDiff = i; break; }
  ok(pyOut === jsOut, 'pyDumps equals Python json.dumps on ' + floats.length + ' floats and ' + str.length + ' characters', firstDiff >= 0 ? {at: firstDiff, py: pyOut.slice(firstDiff - 20, firstDiff + 40), js: jsOut.slice(firstDiff - 20, firstDiff + 40)} : '');
  out.pyDumpsLength = jsOut.length;
  // 6b. NDEF bytes vs edge.py
  const ref = JSON.parse(cp.execFileSync(PY, ['-I', path.join(HERE, 'ndef_cond_check.py')], {encoding: 'utf8'}));
  out.ndef = [];
  ref.forEach(c => {
    const cond = L.condFromMessage(c.msg, c.ref);
    const text = L.condText(cond), ndef = L.ndefMessage(L.tagTexts(c.point, cond)), img = L.tagImage(c.point, cond);
    ok(text === c.cond_text, c.name + ': condition text equals edge.py', {js: text.slice(0, 200), py: c.cond_text.slice(0, 200)});
    ok(H(ndef) === c.ndef_hex, c.name + ': NDEF message bytes equal edge.py (' + ndef.length + ' bytes)');
    ok(H(img) === c.image_hex, c.name + ': whole tag image equals NfcTag.image (' + img.length + ' bytes)');
    ok(H(L.tagImage(c.point, null)) === c.id_only_hex, c.name + ': ID-only tag image equals edge.py');
    const back = L.readTag(L.unhex(c.image_hex));
    ok(back.payload === 'URN:PCM:' + c.point && back.id === c.point && same(back.cond, c.cond) && c.read_back[1] === true, c.name + ': JS reader reads the edge.py image back', back);
    const recs = L.nfcRecords(c.point, cond);
    ok(recs.length === 2 && recs.every(r => r.recordType === 'text' && r.lang === 'en') && recs[0].data === 'URN:PCM:' + c.point && recs[1].data === c.cond_text, c.name + ': Web NFC records carry the same two texts');
    out.ndef.push([c.name, ndef.length, img.length, ndef[0] & 0x10 ? 'short' : 'long', c.ndef_hex === H(ndef)]);
  });
  ok(ref.some(c => c.image_hex.slice(10, 12) === 'ff') && ref.some(c => c.image_hex.slice(10, 12) !== 'ff'), 'cases cover both TLV length forms (1 byte and 0xFF + 2 bytes)');
  const condHead = c => parseInt(c.ndef_hex.slice(2 * (4 + 3 + 'URN:PCM:'.length + c.point.length), 2 * (5 + 3 + 'URN:PCM:'.length + c.point.length)), 16);
  ok(ref.some(c => (condHead(c) & 0x10) === 0) && ref.some(c => (condHead(c) & 0x10) !== 0), 'cases cover short and long condition records (payload below and above 256 bytes)', ref.map(condHead));
}

// ---------- 7. Web NFC with a fake NDEFReader ----------
const tagMem = {texts: ['URN:PCM:GB103P1', 'PCM-COND/1 {"b":"normal","f":"healthy","h":0.93,"m":"3.3 gearbox","rd":"2027-01-04T00:00","ref":{"rms":0.1234},"s":"ok","t":"2027-01-04T04:00"}'], writes: 0};
class FakeNDEF {
  scan() { setTimeout(() => this.onreading && this.onreading({serialNumber: '04:aa:bb:cc', message: {records: tagMem.texts.map(t => ({recordType: 'text', encoding: 'utf-8', lang: 'en', data: new DataView(new TextEncoder().encode(t).buffer)}))}}), 2); return Promise.resolve(); }
  write(m) { tagMem.texts = m.records.map(r => r.data); tagMem.writes++; return Promise.resolve(); }
}
ok(L.webNfcAvailable() === false, 'no Web NFC in node');
const nn = await L.writeConditionTag('GB103P1', L.condFromMessage(msg({}), null));
ok(nn.written === false && /Chrome on Android/.test(nn.note), 'without Web NFC: nothing written, one-line reason', nn.note);
globalThis.NDEFReader = FakeNDEF;
const condNew = L.condFromMessage(msg({time: '2027-01-04T06:00', status: 'alert', health: 0.4, fault: 'pitting'}), null);
const w1 = await L.writeConditionTag('GB103P1', condNew);
ok(w1.written && w1.verified && w1.refKept && tagMem.writes === 1, 'write: tag read first, reference of the same date kept, written and read back', w1);
const rd1 = await L.readConditionTag();
ok(rd1.ok && rd1.id === 'GB103P1' && rd1.cond.s === 'alert' && rd1.cond.ref.rms === 0.1234 && rd1.uid === '04:aa:bb:cc', 'reader: tap gives payload, ID and condition', rd1);
ok(tagMem.texts[1] === L.condText(Object.assign({}, condNew, {ref: {rms: 0.1234}})), 'written record = condText with the kept reference');
const w2 = await L.writeConditionTag('PU101P1', L.condFromMessage(msg({id: 'PU101P1'}), null));
ok(!w2.written && /belongs to GB103P1/.test(w2.note) && tagMem.writes === 1, 'tag of another point: refused, nothing written', w2.note);
const w3 = await L.writeConditionTag('GB103P1', L.condFromMessage(msg({ref_date: '2027-02-01T00:00'}), null));
ok(w3.written && w3.verified && !w3.refKept && JSON.parse(tagMem.texts[1].slice(11)).ref === null, 'new reference date: old numbers not kept, ref null', w3.note);
const origWrite = FakeNDEF.prototype.write;
FakeNDEF.prototype.write = function (m) { tagMem.texts = m.records.map(r => r.data).slice(0, 1); return Promise.resolve(); };
const w4 = await L.writeConditionTag('GB103P1', L.condFromMessage(msg({}), {rms: 1.0}));
ok(w4.written && !w4.verified && /differs/.test(w4.note), 'read-back that differs is reported', w4.note);
FakeNDEF.prototype.write = origWrite;
delete globalThis.NDEFReader;
ok(L.readTag(['URN:PCM:X1']).note.indexOf('ID only') >= 0 && L.readTag(['URN:PCM:X1', 'PCM-COND/1 {bad']).note.indexOf('damaged') >= 0 && L.readTag([]).note.indexOf('No text') >= 0, 'reader notes: ID only, damaged record, empty tag');

out.pass = pass; out.fail = fail;
fs.writeFileSync(path.join(HERE, 'live_results.json'), JSON.stringify(out, null, 1) + '\n');
console.log((fail ? 'FAILED ' : 'OK ') + pass + '/' + (pass + fail) + ' passed');
process.exit(fail ? 1 : 0);
})();
