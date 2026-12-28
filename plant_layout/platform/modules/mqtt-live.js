// Live health from the edge boxes (28 Dec). Plain JavaScript, no outside library.
// Browser: window.PCM_LIVE. Node: module.exports (the tests use the pure functions without a socket).
//
// What it does:
//  1. A small MQTT 3.1.1 client over WebSocket (subprotocol "mqtt"): CONNECT (clean session, keepalive with PINGREQ),
//     SUBSCRIBE (QoS 1 to plant/#), PUBLISH in (QoS 0 and 1, PUBACK for QoS 1), automatic reconnect with back-off,
//     DISCONNECT. Encoding and decoding are pure functions (encodeConnect, PacketReader, ...).
//  2. A store that keeps the newest condition message per measurement point (edge_monitoring/edge.py message format)
//     and the rows for the live table: status colour, age against the newest message seen, "no data" after 2 h,
//     and the planner item whose label ID matches the message id or machine.
//  3. The NFC tag condition record, byte for byte the same as EdgeNode._tag_update / NfcTag.image in edge.py:
//     record 1 = "URN:PCM:<ID>", record 2 = "PCM-COND/1 " + JSON (Python json.dumps, sort_keys, compact, ensure_ascii).
//     Web NFC write with read-back, and a reader that turns a scanned tag into {payload, cond}.
(function (root) {
'use strict';

const VERSION = 'mqtt-live 2026-12-28';
const DEFAULT_URL = 'ws://127.0.0.1:9001';
const DEFAULT_TOPIC = 'plant/#';
const STALE_HOURS = 2;               // a point whose newest message is more than 2 h older than the newest message seen
const COND_PREFIX = 'PCM-COND/1 ';   // same as edge.py
const URN = 'URN:PCM:';              // same as labels.js
const BACKOFF_S = [1, 2, 4, 8, 15, 30];   // reconnect waits in seconds; the last value repeats

const enc = s => new TextEncoder().encode(String(s));
const dec = b => new TextDecoder('utf-8').decode(b);
function concat(parts) {
  let n = 0; parts.forEach(p => { n += p.length; });
  const out = new Uint8Array(n); let i = 0;
  parts.forEach(p => { out.set(p, i); i += p.length; });
  return out;
}
const u16 = n => new Uint8Array([(n >> 8) & 255, n & 255]);
function mqttString(s) {
  const b = enc(s);
  if (b.length > 65535) throw new Error('MQTT string longer than 65535 bytes');
  return concat([u16(b.length), b]);
}

// ---------- 1. MQTT 3.1.1 packets (pure) ----------
// Remaining length: 7 bits per byte, low bits first, bit 7 = "more bytes follow"; at most 4 bytes (max 268 435 455).
function encodeVarint(n) {
  if (!(n >= 0 && n <= 268435455) || Math.floor(n) !== n) throw new Error('remaining length out of range: ' + n);
  const out = [];
  do { let d = n % 128; n = Math.floor(n / 128); if (n > 0) d |= 128; out.push(d); } while (n > 0);
  return new Uint8Array(out);
}
// returns {value, bytes} or null when more bytes are needed; throws on a 5th length byte (malformed)
function decodeVarint(buf, off) {
  let mult = 1, value = 0;
  for (let i = 0; i < 4; i++) {
    if (off + i >= buf.length) return null;
    const d = buf[off + i];
    value += (d & 127) * mult;
    if (!(d & 128)) return {value, bytes: i + 1};
    mult *= 128;
  }
  throw new Error('malformed remaining length (more than 4 bytes)');
}
function packet(first, body) { return concat([new Uint8Array([first]), encodeVarint(body.length), body]); }

const TYPE = {CONNECT: 1, CONNACK: 2, PUBLISH: 3, PUBACK: 4, SUBSCRIBE: 8, SUBACK: 9, PINGREQ: 12, PINGRESP: 13, DISCONNECT: 14};
const TYPE_NAME = {}; Object.keys(TYPE).forEach(k => { TYPE_NAME[TYPE[k]] = k; });

function encodeConnect(o) {
  o = o || {};
  const keep = o.keepalive == null ? 30 : o.keepalive;
  let flags = 0;
  if (o.clean !== false) flags |= 0x02;
  if (o.username != null) flags |= 0x80;
  if (o.password != null) flags |= 0x40;
  const parts = [mqttString('MQTT'), new Uint8Array([4, flags]), u16(keep), mqttString(o.clientId || '')];
  if (o.username != null) parts.push(mqttString(o.username));
  if (o.password != null) parts.push(mqttString(o.password));
  return packet(0x10, concat(parts));
}
function encodeSubscribe(packetId, subs) {
  const parts = [u16(packetId)];
  subs.forEach(s => { parts.push(mqttString(s.topic), new Uint8Array([s.qos == null ? 1 : s.qos])); });
  return packet(0x82, concat(parts));     // 0x82: SUBSCRIBE with the reserved flag bits 0010
}
function encodePublish(o) {
  const qos = o.qos || 0;
  const payload = typeof o.payload === 'string' ? enc(o.payload) : (o.payload || new Uint8Array(0));
  const parts = [mqttString(o.topic)];
  if (qos > 0) parts.push(u16(o.packetId || 1));
  parts.push(payload);
  return packet(0x30 | (o.dup ? 8 : 0) | (qos << 1) | (o.retain ? 1 : 0), concat(parts));
}
const encodePuback = id => new Uint8Array([0x40, 2, (id >> 8) & 255, id & 255]);
const encodePingreq = () => new Uint8Array([0xC0, 0]);
const encodeDisconnect = () => new Uint8Array([0xE0, 0]);

const CONNACK_TEXT = {0: 'accepted', 1: 'refused: protocol version', 2: 'refused: client id', 3: 'refused: server unavailable', 4: 'refused: bad user name or password', 5: 'refused: not authorised'};

function decodePacket(type, flags, body) {
  const p = {type, name: TYPE_NAME[type] || ('type ' + type), flags};
  if (type === TYPE.CONNACK) { p.sessionPresent = !!(body[0] & 1); p.returnCode = body[1]; }
  else if (type === TYPE.PUBLISH) {
    p.qos = (flags >> 1) & 3; p.retain = !!(flags & 1); p.dup = !!(flags & 8);
    const tl = (body[0] << 8) | body[1];
    p.topic = dec(body.subarray(2, 2 + tl));
    let i = 2 + tl;
    if (p.qos > 0) { p.packetId = (body[i] << 8) | body[i + 1]; i += 2; }
    p.payload = body.slice(i);
  } else if (type === TYPE.PUBACK) p.packetId = (body[0] << 8) | body[1];
  else if (type === TYPE.SUBACK) { p.packetId = (body[0] << 8) | body[1]; p.granted = Array.from(body.subarray(2)); }
  else if (type === TYPE.CONNECT) {
    const pl = (body[0] << 8) | body[1]; let i = 2 + pl;
    p.protocol = dec(body.subarray(2, i)); p.level = body[i]; p.connectFlags = body[i + 1];
    p.keepalive = (body[i + 2] << 8) | body[i + 3]; i += 4;
    const cl = (body[i] << 8) | body[i + 1]; p.clientId = dec(body.subarray(i + 2, i + 2 + cl));
  } else if (type === TYPE.SUBSCRIBE) {
    p.packetId = (body[0] << 8) | body[1]; p.subs = []; let i = 2;
    while (i < body.length) { const tl = (body[i] << 8) | body[i + 1]; p.subs.push({topic: dec(body.subarray(i + 2, i + 2 + tl)), qos: body[i + 2 + tl]}); i += 3 + tl; }
  }
  return p;
}
// Collects bytes from WebSocket frames. One frame may hold part of a packet or several packets: push() returns every
// complete packet and keeps the rest for the next frame.
class PacketReader {
  constructor() { this.buf = new Uint8Array(0); }
  push(chunk) {
    const c = chunk instanceof Uint8Array ? chunk : new Uint8Array(chunk);
    this.buf = this.buf.length ? concat([this.buf, c]) : c;
    const out = [];
    for (;;) {
      if (this.buf.length < 2) break;
      const v = decodeVarint(this.buf, 1);
      if (!v) break;
      const total = 1 + v.bytes + v.value;
      if (this.buf.length < total) break;
      const first = this.buf[0];
      out.push(decodePacket(first >> 4, first & 15, this.buf.slice(1 + v.bytes, total)));
      this.buf = this.buf.slice(total);
    }
    return out;
  }
}

// ---------- client (needs a WebSocket: the browser's, or node 22+'s global one) ----------
// opt: url, clientId, keepalive (s), subs [{topic, qos}], onPublish(packet), onState(state, info), WebSocket, backoff (s)
// states: connecting, connected (CONNACK accepted), subscribed (SUBACK received), waiting (reconnect planned),
//         refused (broker said no; no retry), closed (by disconnect())
class LiveClient {
  constructor(opt) {
    this.opt = Object.assign({url: DEFAULT_URL, keepalive: 30, subs: [{topic: DEFAULT_TOPIC, qos: 1}], backoff: BACKOFF_S}, opt || {});
    this.clientId = this.opt.clientId || ('pcm-planner-' + Math.random().toString(36).slice(2, 10));
    this.state = 'idle'; this.wanted = false; this.attempt = 0; this.ws = null; this.nextId = 1;
    this.stats = {connects: 0, publishes: 0, pubacks: 0, pings: 0, pongs: 0, lost: 0};
    this.reconnectTimer = null; this.pingTimer = null; this.waitingPong = 0;
  }
  _state(s, info) { this.state = s; if (this.opt.onState) try { this.opt.onState(s, info || {}); } catch (e) { /* UI errors must not stop the client */ } }
  connect(url) { if (url) this.opt.url = url; this.wanted = true; this.attempt = 0; this._open(); return this; }
  _open() {
    clearTimeout(this.reconnectTimer); this.reconnectTimer = null;
    const WS = this.opt.WebSocket || (typeof WebSocket !== 'undefined' ? WebSocket : null);
    if (!WS) { this._state('refused', {note: 'No WebSocket in this browser.'}); return; }
    if (this.ws) { const old = this.ws; this.ws = null; old.onclose = null; old.onmessage = null; try { old.close(); } catch (e) { /* ignore */ } }
    clearInterval(this.pingTimer); this.pingTimer = null; this.waitingPong = 0;
    this._state('connecting', {url: this.opt.url, attempt: this.attempt});
    let ws;
    try { ws = new WS(this.opt.url, ['mqtt']); } catch (e) { this._state('refused', {note: 'Bad broker address: ' + (e.message || e)}); this.wanted = false; return; }
    this.ws = ws; ws.binaryType = 'arraybuffer';
    const reader = new PacketReader();
    ws.onopen = () => { this._send(encodeConnect({clientId: this.clientId, keepalive: this.opt.keepalive, clean: true})); };
    ws.onmessage = ev => {
      if (ws !== this.ws) return;
      let pkts;
      try { pkts = reader.push(new Uint8Array(ev.data)); } catch (e) { this._state(this.state, {note: 'malformed packet: ' + e.message}); try { ws.close(); } catch (e2) { /* ignore */ } return; }
      pkts.forEach(p => this._handle(p));
    };
    ws.onerror = () => { /* onclose follows */ };
    ws.onclose = () => { if (ws === this.ws) this._lost(); };
  }
  _send(bytes) { if (this.ws && this.ws.readyState === 1) { this.ws.send(bytes); return true; } return false; }
  _handle(p) {
    this.waitingPong = 0;
    if (p.type === TYPE.CONNACK) {
      if (p.returnCode !== 0) { this.wanted = false; this._state('refused', {note: CONNACK_TEXT[p.returnCode] || ('refused, code ' + p.returnCode)}); try { this.ws.close(); } catch (e) { /* ignore */ } return; }
      this.attempt = 0; this.stats.connects++;
      this._state('connected', {url: this.opt.url});
      const id = this.nextId++; if (this.nextId > 65535) this.nextId = 1;
      this._send(encodeSubscribe(id, this.opt.subs));
      this._startPing();
    } else if (p.type === TYPE.SUBACK) {
      const bad = p.granted.filter(g => g === 0x80).length;
      this._state(bad ? 'connected' : 'subscribed', {granted: p.granted, note: bad ? 'subscription refused by the broker' : ''});
    } else if (p.type === TYPE.PUBLISH) {
      this.stats.publishes++;
      if (p.qos === 1) { this._send(encodePuback(p.packetId)); this.stats.pubacks++; }
      if (this.opt.onPublish) try { this.opt.onPublish(p); } catch (e) { /* ignore UI errors */ }
    } else if (p.type === TYPE.PINGRESP) this.stats.pongs++;
  }
  // PINGREQ every keepalive/2 s; if no packet came back within keepalive s, the link is dead: close and reconnect
  _startPing() {
    clearInterval(this.pingTimer);
    const ms = this.opt.keepalive * 1000;
    this.pingTimer = setInterval(() => {
      if (this.waitingPong && Date.now() - this.waitingPong > ms) { try { this.ws.close(); } catch (e) { /* ignore */ } this._lost(); return; }
      if (this._send(encodePingreq())) { this.stats.pings++; if (!this.waitingPong) this.waitingPong = Date.now(); }
    }, ms / 2);
  }
  _lost() {
    clearInterval(this.pingTimer); this.pingTimer = null; this.waitingPong = 0;
    if (this.ws) { this.ws.onclose = null; this.ws.onmessage = null; this.ws = null; }
    if (!this.wanted) { if (this.state !== 'refused') this._state('closed'); return; }
    this.stats.lost++;
    const b = this.opt.backoff, s = b[Math.min(this.attempt, b.length - 1)];
    this.attempt++;
    this._state('waiting', {seconds: s, attempt: this.attempt});
    this.reconnectTimer = setTimeout(() => this._open(), s * 1000);
  }
  disconnect() {
    this.wanted = false; clearTimeout(this.reconnectTimer); this.reconnectTimer = null; clearInterval(this.pingTimer); this.pingTimer = null;
    const ws = this.ws; this.ws = null;
    if (ws) { try { if (ws.readyState === 1) ws.send(encodeDisconnect()); ws.close(); } catch (e) { /* ignore */ } ws.onclose = null; }
    this._state('closed');
  }
}
function createClient(opt) { return new LiveClient(opt); }

// ---------- 2. newest message per point, rows for the table (pure) ----------
// Times in the messages are "YYYY-MM-DDTHH:MM" without a zone (edge.py stamp()); they are compared with each other only.
function timeValue(t) {
  const m = /^(\d{4})-(\d\d)-(\d\d)[T ](\d\d):(\d\d)(?::(\d\d))?$/.exec(String(t || '').trim());
  if (m) return Date.UTC(+m[1], +m[2] - 1, +m[3], +m[4], +m[5], +(m[6] || 0));
  const v = Date.parse(t);
  return isFinite(v) ? v : NaN;
}
// true when message a should replace message b of the same point
function isNewer(a, b) {
  const ta = timeValue(a.time), tb = timeValue(b.time);
  if (isFinite(ta) && isFinite(tb) && ta !== tb) return ta > tb;
  if (isFinite(tb) && !isFinite(ta)) return false;
  if (a.box && a.box === b.box && typeof a.seq === 'number' && typeof b.seq === 'number') return a.seq >= b.seq;
  return true;   // same time, other box or source: the later arrival wins
}
function createStore() {
  const map = new Map();
  const st = {bad: 0, cleared: 0, older: 0, total: 0};
  // payload: Uint8Array or string. Returns {action: added | updated | older | cleared | ignored | bad, key}
  function add(topic, payload, meta) {
    st.total++;
    const text = payload == null ? '' : (typeof payload === 'string' ? payload : dec(payload));
    if (!text.length) {          // an empty retained payload clears the topic on the broker: not a message
      st.cleared++;
      for (const [k, e] of map) if (e.topic === topic) { map.delete(k); return {action: 'cleared', key: k}; }
      return {action: 'ignored', key: null};
    }
    let msg;
    try { msg = JSON.parse(text); } catch (e) { st.bad++; return {action: 'bad', key: null, note: 'not JSON'}; }
    if (!msg || typeof msg !== 'object' || Array.isArray(msg) || !(msg.id || topic)) { st.bad++; return {action: 'bad', key: null, note: 'not a condition message'}; }
    if (!msg.status) { st.bad++; return {action: 'bad', key: null, note: 'no status field'}; }
    const key = String(msg.id || topic);
    const old = map.get(key);
    const rec = {key, topic, msg, retain: !!(meta && meta.retain), received: meta && meta.received != null ? meta.received : Date.now(), count: old ? old.count + 1 : 1};
    if (old && !isNewer(msg, old.msg)) { old.count++; st.older++; return {action: 'older', key}; }
    map.set(key, rec);
    return {action: old ? 'updated' : 'added', key};
  }
  return {add, get: k => map.get(k), list: () => Array.from(map.values()), size: () => map.size, clear: () => map.clear(), stats: st};
}
function statusClass(status) {
  if (status === 'ok') return 'ok';
  if (status === 'alert') return 'alert';
  if (status === 'sensor_fault' || status === 'judge_error') return 'warn';
  return 'none';    // no_reference and anything unknown
}
const STATUS_COLOUR = {ok: '#16a34a', alert: '#dc2626', warn: '#d97706', none: '#6b7280'};
function sourceName(src) { return src === 'edge' ? 'box' : src === 'route' ? 'phone' : (src ? String(src) : '?'); }
// planner item for a message: a labels-table row whose ID equals the message id (point) or machine;
// else (marked so) an asset tag or sensor point_id spelled the same
function matchPlanner(project, msg) {
  const norm = s => String(s == null ? '' : s).trim().toUpperCase();
  const labels = (project && Array.isArray(project.labels)) ? project.labels : [];
  for (const [val, via] of [[msg.id, 'label = point'], [msg.machine, 'label = machine']]) {
    if (!val) continue;
    const r = labels.find(x => norm(x.id) === norm(val));
    if (r) return {via, id: r.id, kind: r.kind, tag: r.tag};
  }
  const assets = (project && project.assets) || [], sensors = (project && project.sensors) || [];
  const s = msg.id && sensors.find(x => norm(x.point_id) === norm(msg.id));
  if (s) return {via: 'same point_id, no label', id: '', kind: 'point', tag: s.point_id};
  const a = msg.machine && assets.find(x => norm(x.tag) === norm(msg.machine));
  if (a) return {via: 'same tag, no label', id: '', kind: 'machine', tag: a.tag};
  return null;
}
function rows(store, project, opt) {
  opt = opt || {};
  const stale = opt.staleHours == null ? STALE_HOURS : opt.staleHours;
  const list = store.list();
  let newest = NaN;
  list.forEach(e => { const t = timeValue(e.msg.time); if (isFinite(t) && !(t <= newest)) newest = t; });
  return list.map(e => {
    const m = e.msg, t = timeValue(m.time);
    const age = isFinite(t) && isFinite(newest) ? Math.round((newest - t) / 36000) / 100 : null;   // hours, 2 decimals
    return {key: e.key, msg: m, topic: e.topic, count: e.count, retain: e.retain, received: e.received,
      cls: statusClass(m.status), source: sourceName(m.source), age_h: age, noData: age == null || age > stale, match: matchPlanner(project, m)};
  }).sort((a, b) => String(a.msg.machine || '').localeCompare(String(b.msg.machine || '')) || a.key.localeCompare(b.key));
}
const escH = s => String(s == null ? '' : s).replace(/[&<>"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]));
function tableHtml(rs, opt) {
  opt = opt || {};
  if (!rs.length) return '<p class="muted">No condition messages yet.</p>';
  const head = ['Point', 'Machine', 'Planner item', 'Chapter', 'Status', 'Health', 'Fault', 'Time', 'Age', 'Source', 'Box', 'Seq'].concat(opt.nfc ? ['Tag'] : []);
  const body = rs.map(r => {
    const m = r.msg;
    const item = r.match ? escH(r.match.tag) + ' <span class="muted">(' + escH(r.match.kind) + ', ' + escH(r.match.via) + ')</span>' : '<span class="muted">not in this plan</span>';
    const age = r.age_h == null ? '?' : r.age_h.toFixed(1) + ' h';
    return '<tr class="live-row' + (r.noData ? ' live-stale' : '') + '" data-key="' + escH(r.key) + '">' +
      '<td>' + escH(m.id) + '</td><td>' + escH(m.machine) + '</td><td>' + item + '</td><td>' + escH(m.chapter) + '</td>' +
      '<td><span class="live-st live-' + r.cls + '">' + escH(m.status) + '</span></td>' +
      '<td>' + (typeof m.health === 'number' ? m.health.toFixed(2) : '-') + '</td>' +
      '<td class="live-fault" title="' + escH(m.fault) + '">' + escH(String(m.fault == null ? '' : m.fault).slice(0, 70)) + '</td>' +
      '<td>' + escH(m.time) + '</td><td>' + age + (r.noData ? ' <b class="live-nodata">no data</b>' : '') + '</td>' +
      '<td>' + escH(r.source) + '</td><td>' + escH(m.box || '-') + '</td><td>' + escH(m.seq == null ? '-' : m.seq) + '</td>' +
      (opt.nfc ? '<td><button class="live-tag" data-key="' + escH(r.key) + '">Write condition to tag</button></td>' : '') + '</tr>';
  }).join('');
  return '<table class="live-table"><tr>' + head.map(h => '<th>' + h + '</th>').join('') + '</tr>' + body + '</table>';
}

// ---------- 3. NFC condition record (byte-identical to edge.py) ----------
// Python repr() of a float: shortest digits that read back the same; fixed notation when -4 < decpt <= 16, else
// d.ddde+XX (at least 2 exponent digits); a whole number keeps ".0".
function pyFloat(x) {
  if (Number.isNaN(x)) return 'NaN';
  if (x === Infinity) return 'Infinity';
  if (x === -Infinity) return '-Infinity';
  if (x === 0) return Object.is(x, -0) ? '-0.0' : '0.0';
  const sign = x < 0 ? '-' : '';
  const m = /^(\d+)(?:\.(\d+))?(?:e([+-]\d+))?$/.exec(Math.abs(x).toString());
  let digits = m[1] + (m[2] || ''), decpt = m[1].length + (m[3] ? parseInt(m[3], 10) : 0);
  while (digits[0] === '0') { digits = digits.slice(1); decpt--; }
  digits = digits.replace(/0+$/, '');
  let s;
  if (decpt > -4 && decpt <= 16) {
    if (decpt <= 0) s = '0.' + '0'.repeat(-decpt) + digits;
    else if (decpt >= digits.length) s = digits + '0'.repeat(decpt - digits.length) + '.0';
    else s = digits.slice(0, decpt) + '.' + digits.slice(decpt);
  } else {
    const e = decpt - 1;
    s = digits[0] + (digits.length > 1 ? '.' + digits.slice(1) : '') + 'e' + (e < 0 ? '-' : '+') + String(Math.abs(e)).padStart(2, '0');
  }
  return sign + s;
}
// Python json string with ensure_ascii=True: \" \\ \b \f \n \r \t, every other character outside space..~ as \uXXXX
function pyStr(s) {
  const SHORT = {'"': '\\"', '\\': '\\\\', '\b': '\\b', '\f': '\\f', '\n': '\\n', '\r': '\\r', '\t': '\\t'};
  let out = '"';
  for (let i = 0; i < s.length; i++) {
    const c = s[i], u = s.charCodeAt(i);
    if (SHORT[c]) out += SHORT[c];
    else if (u < 0x20 || u > 0x7e) out += '\\u' + u.toString(16).padStart(4, '0');
    else out += c;
  }
  return out + '"';
}
// json.dumps(v, sort_keys=True, separators=(",", ":")). Every number is written as a Python float, because every
// number in the tag record is a float in edge.py (health, reference features). opt.ints: write whole numbers as ints.
function pyDumps(v, opt) {
  opt = opt || {};
  if (v === null || v === undefined) return 'null';
  if (v === true) return 'true';
  if (v === false) return 'false';
  if (typeof v === 'number') return (opt.ints && Number.isInteger(v) && !Object.is(v, -0)) ? String(v) : pyFloat(v);
  if (typeof v === 'string') return pyStr(v);
  if (Array.isArray(v)) return '[' + v.map(x => pyDumps(x, opt)).join(',') + ']';
  const cp = s => Array.from(s).map(c => c.codePointAt(0));
  const keys = Object.keys(v).sort((a, b) => { const x = cp(a), y = cp(b); for (let i = 0; i < Math.min(x.length, y.length); i++) if (x[i] !== y[i]) return x[i] - y[i]; return x.length - y.length; });
  return '{' + keys.map(k => pyStr(k) + ':' + pyDumps(v[k], opt)).join(',') + '}';
}
// The tag condition from a condition message, like EdgeNode._tag_update. The MQTT message carries the reference date
// but not the reference numbers, so ref is null unless given (for example kept from the tag that is read first).
function condFromMessage(msg, ref) {
  return {t: msg.time, s: msg.status, h: msg.health == null ? null : msg.health,
    f: Array.from(String(msg.fault == null ? '' : msg.fault)).slice(0, 120).join(''),
    b: msg.band == null ? null : msg.band, rd: msg.ref_date == null ? null : msg.ref_date, ref: ref == null ? null : ref, m: msg.chapter == null ? null : msg.chapter};
}
function condText(cond) { return COND_PREFIX + pyDumps(cond); }
function labelPayload(id) { return (root && root.PCM_LABELS && root.PCM_LABELS.payload) ? root.PCM_LABELS.payload(id) : URN + id; }
function tagTexts(id, cond) { return [labelPayload(id)].concat(cond != null ? [condText(cond)] : []); }
// NDEF text record, as edge.py _text_record: status byte 2 (UTF-8, language code of 2 letters) + "en" + text;
// short record (1-byte length) when the payload is below 256 bytes, else 4-byte length
function textRecord(text, first, last) {
  const payload = concat([new Uint8Array([2, 0x65, 0x6E]), enc(text)]);
  const head = (first ? 0x80 : 0) | (last ? 0x40 : 0) | 0x01;
  if (payload.length < 256) return concat([new Uint8Array([head | 0x10, 1, payload.length, 0x54]), payload]);
  const n = payload.length;
  return concat([new Uint8Array([head, 1, (n >>> 24) & 255, (n >>> 16) & 255, (n >>> 8) & 255, n & 255, 0x54]), payload]);
}
function ndefMessage(texts) { return concat(texts.map((t, i) => textRecord(t, i === 0, i === texts.length - 1))); }
// whole tag memory as NfcTag.image(): capability container + NDEF TLV + message + terminator 0xFE (without the zero fill)
function tagImage(id, cond, size) {
  size = size || 2048;
  const msg = ndefMessage(tagTexts(id, cond));
  const tlv = msg.length < 255 ? new Uint8Array([3, msg.length]) : new Uint8Array([3, 0xFF, (msg.length >> 8) & 255, msg.length & 255]);
  const img = concat([new Uint8Array([0xE1, 0x40, Math.min(Math.floor(size / 8), 255), 1]), tlv, msg, new Uint8Array([0xFE])]);
  if (img.length > size) throw new Error('tag record ' + img.length + ' bytes does not fit in ' + size + ' bytes');
  return img;
}
const hex = b => Array.from(b).map(x => x.toString(16).padStart(2, '0')).join('');
const unhex = s => { const t = String(s).replace(/[^0-9a-fA-F]/g, ''); const b = new Uint8Array(t.length >> 1); for (let i = 0; i < b.length; i++) b[i] = parseInt(t.substr(2 * i, 2), 16); return b; };
// NDEF message bytes -> list of texts (text records only, like edge.py _parse_records)
function parseNdef(msg) {
  const out = []; let i = 0;
  while (i < msg.length) {
    const h = msg[i], tl = msg[i + 1]; let pl, j;
    if (h & 0x10) { pl = msg[i + 2]; j = i + 3; } else { pl = ((msg[i + 2] << 24) >>> 0) + (msg[i + 3] << 16) + (msg[i + 4] << 8) + msg[i + 5]; j = i + 6; }
    let idl = 0; if (h & 0x08) { idl = msg[j]; j += 1; }
    const typ = dec(msg.subarray(j, j + tl)), p = msg.subarray(j + tl + idl, j + tl + idl + pl);
    if (typ === 'T') { const n = p[0] & 0x3F; out.push((p[0] & 0x80) ? new TextDecoder('utf-16').decode(p.subarray(1 + n)) : dec(p.subarray(1 + n))); }
    i = j + tl + idl + pl;
    if (h & 0x40) break;
  }
  return out;
}
// tag memory (CC + TLV) or a bare NDEF message -> list of texts
function textsFromBytes(b) {
  if (b[0] === 0xE1 && b[4] === 0x03) {
    const s = b[5] === 0xFF ? 8 : 6, n = b[5] === 0xFF ? (b[6] << 8) | b[7] : b[5];
    return parseNdef(b.subarray(s, s + n));
  }
  return parseNdef(b);
}
// What a phone tap gives: Web NFC records ({recordType, data: DataView, encoding}), a list of strings, or raw bytes
// -> {payload, id, cond, texts, note}
function readTag(input) {
  let texts = [];
  if (input instanceof Uint8Array) texts = textsFromBytes(input);
  else if (Array.isArray(input)) {
    texts = input.map(r => {
      if (typeof r === 'string') return r;
      if (!r || r.recordType !== 'text' || !r.data) return null;
      const d = r.data instanceof DataView ? new Uint8Array(r.data.buffer, r.data.byteOffset, r.data.byteLength) : new Uint8Array(r.data);
      return new TextDecoder(r.encoding || 'utf-8').decode(d);
    }).filter(x => x != null);
  }
  const res = {payload: texts[0] || '', id: '', cond: null, texts, note: ''};
  if (!texts.length) { res.note = 'No text records on the tag.'; return res; }
  res.id = res.payload.toUpperCase().startsWith(URN) ? res.payload.slice(URN.length) : res.payload;
  for (const t of texts.slice(1)) if (t.startsWith(COND_PREFIX)) { try { res.cond = JSON.parse(t.slice(COND_PREFIX.length)); } catch (e) { res.note = 'The condition record is damaged.'; } }
  if (!res.cond && !res.note) res.note = 'The tag carries the ID only, no condition record.';
  return res;
}
// Web NFC: the records handed to NDEFReader.write()
function nfcRecords(id, cond) { return tagTexts(id, cond).map(t => ({recordType: 'text', data: t, lang: 'en', encoding: 'utf-8'})); }
function webNfcAvailable() { return !!(root && root.NDEFReader); }
const NO_NFC = 'Writing NFC tags needs Chrome on Android, with the planner opened over https as a normal page (not inside a frame).';
function scanOnce(reader, signal) {
  return new Promise((res, rej) => {
    reader.onreading = e => res({uid: e.serialNumber || '', records: Array.from(e.message.records)});
    reader.onreadingerror = () => rej(new Error('tag could not be read'));
    reader.scan({signal}).catch(rej);
  });
}
async function readConditionTag(opt) {
  opt = opt || {};
  if (!webNfcAvailable()) return {ok: false, note: NO_NFC};
  const ctl = new AbortController(), timer = setTimeout(() => ctl.abort(), opt.timeoutMs || 20000);
  try { const r = await scanOnce(new root.NDEFReader(), ctl.signal); return Object.assign({ok: true, uid: r.uid}, readTag(r.records)); }
  catch (e) { return {ok: false, note: 'Not read (' + (e && e.message || 'cancelled') + ').'}; }
  finally { clearTimeout(timer); ctl.abort(); }
}
// Write both records and read them back. opt.keepRef (default true): when cond.ref is empty, the tag is read first;
// if it belongs to the same point and has a reference of the same date, that reference is kept. A tag of another
// point is refused (nothing written).
async function writeConditionTag(id, cond, opt) {
  opt = opt || {};
  if (!webNfcAvailable()) return {written: false, verified: false, note: NO_NFC};
  const ctl = new AbortController(), timer = setTimeout(() => ctl.abort(), opt.timeoutMs || 30000);
  cond = Object.assign({}, cond);
  let kept = false;
  try {
    const r = new root.NDEFReader();
    if (opt.keepRef !== false && cond.ref == null) {
      const before = readTag((await scanOnce(r, ctl.signal)).records);
      if (before.texts.length && before.id && before.id.toUpperCase() !== String(id).toUpperCase())
        return {written: false, verified: false, note: 'This tag belongs to ' + before.id + ', not ' + id + '. Nothing written.'};
      if (before.cond && before.cond.ref && before.cond.rd === cond.rd) { cond.ref = before.cond.ref; kept = true; }
    }
    const want = tagTexts(id, cond);
    await r.write({records: nfcRecords(id, cond)}, {signal: ctl.signal});
    const back = readTag((await scanOnce(r, ctl.signal)).records);
    const ok = back.texts.length === want.length && back.texts.every((t, i) => t === want[i]);
    return {written: true, verified: ok, refKept: kept, cond,
      note: (ok ? 'Written and read back.' : 'Written, but the read-back differs: write again.') + (kept ? ' The reference numbers already on the tag were kept.' : (cond.ref == null ? ' The tag now has no reference numbers (the message does not carry them).' : ''))};
  } catch (e) {
    return {written: false, verified: false, note: 'Not written (' + (e && e.message || 'cancelled') + ').'};
  } finally { clearTimeout(timer); ctl.abort(); }
}

const api = {VERSION, DEFAULT_URL, DEFAULT_TOPIC, STALE_HOURS, COND_PREFIX, BACKOFF_S, TYPE, CONNACK_TEXT,
  encodeVarint, decodeVarint, encodeConnect, encodeSubscribe, encodePublish, encodePuback, encodePingreq, encodeDisconnect,
  decodePacket, PacketReader, LiveClient, createClient,
  timeValue, isNewer, createStore, statusClass, STATUS_COLOUR, sourceName, matchPlanner, rows, tableHtml,
  pyFloat, pyStr, pyDumps, condFromMessage, condText, tagTexts, textRecord, ndefMessage, tagImage, hex, unhex,
  parseNdef, textsFromBytes, readTag, nfcRecords, webNfcAvailable, NO_NFC, readConditionTag, writeConditionTag};
if (typeof module !== 'undefined' && module.exports) module.exports = api;
if (root) root.PCM_LIVE = api;
})(typeof window !== 'undefined' ? window : (typeof globalThis !== 'undefined' ? globalThis : null));
