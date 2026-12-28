// Real-broker test of modules/mqtt-live.js (28 Dec). Needs the Mosquitto test broker in WSL Docker (container pcm-mosquitto,
// MQTT 127.0.0.1:1883, WebSockets ws://127.0.0.1:9001), node 22+ (global WebSocket) and Python with paho-mqtt.
// Run:  node run_live_broker_test.js
//  1. the JS client connects over WebSocket (subprotocol "mqtt") and subscribes to plant/# with QoS 1
//  2. Python (paho, port 1883) publishes condition messages, retained, QoS 1, on plant/TEST/... -> the JS client gets them
//  3. a client that connects later gets the retained messages at once
//  4. the broker is stopped and started (docker stop / start): the client reconnects with back-off and subscribes again
//  5. the test topics are cleared at the end (empty retained payload) and a fresh client confirms nothing is left
// Only topics under plant/TEST/ are used. Writes live_broker_results.json (no times in it, so two runs can be compared).
'use strict';
const fs = require('fs');
const path = require('path');
const cp = require('child_process');
const HERE = __dirname;
const L = require(path.join(HERE, '..', 'modules', 'mqtt-live.js'));
const PY = process.env.PYTHON || 'python';
const URL = 'ws://127.0.0.1:9001';
const sleep = ms => new Promise(r => setTimeout(r, ms));
async function until(cond, ms) { const t0 = Date.now(); while (!cond() && Date.now() - t0 < ms) await sleep(50); return cond(); }
let pass = 0, fail = 0; const out = {steps: []};
function ok(c, name, extra) { out.steps.push([name, !!c]); if (c) pass++; else { fail++; console.log('FAIL:', name, extra !== undefined ? JSON.stringify(extra).slice(0, 500) : ''); } }
function wsl(args) { return cp.spawnSync('wsl', ['-e'].concat(args), {input: '', encoding: 'utf8', env: Object.assign({}, process.env, {MSYS_NO_PATHCONV: '1'}), timeout: 60000}); }
function pub(items) { return JSON.parse(cp.execFileSync(PY, ['-I', path.join(HERE, 'mqtt_pub.py')], {input: JSON.stringify(items), encoding: 'utf8', timeout: 30000})); }
const PTS = ['TESTGB1', 'TESTPU1', 'TESTMO1'];
const topicOf = p => 'plant/TEST/' + p.slice(0, -1) + '/' + p + '/condition';
const msg = (p, seq, o) => Object.assign({id: p, machine: p.slice(0, -1), chapter: '3.3 gearbox', area: 'TEST', box: p.slice(0, -1) + '-B1', seq, time: '2027-01-04T0' + seq + ':00',
  band: 'normal', status: 'ok', health: 0.9, fault: 'healthy', ref_date: '2027-01-04T00:00', source: 'edge', topic: topicOf(p), raw: null}, o || {});
function client(name) {
  const store = L.createStore(), states = [];
  const c = L.createClient({url: URL, clientId: 'pcm-live-test-' + name, keepalive: 10, backoff: [0.5, 1, 2],
    onState: (s, i) => { states.push(s + (i.seconds ? ':' + i.seconds : '')); if (s === 'connected') c.marks.push(c.log.length); },
    onPublish: p => { if (p.topic.startsWith('plant/TEST/')) { const r = store.add(p.topic, p.payload, {retain: p.retain}); c.log.push([p.topic, p.retain, r.action]); } }});
  c.log = []; c.marks = []; c.store = store; c.states = states;
  return c;
}
const testKeys = s => s.list().filter(e => e.topic.startsWith('plant/TEST/')).map(e => e.key + '#' + e.msg.seq).sort();

(async () => {
  const ps = wsl(['docker', 'ps', '--filter', 'name=pcm-mosquitto', '--format', '{{.Status}}']);
  if (!/^Up/.test((ps.stdout || '').trim())) { console.log('Broker container pcm-mosquitto is not running (' + (ps.stdout || ps.stderr || '').trim() + '). Start it with broker/run-broker.sh.'); process.exit(2); }
  ok(typeof WebSocket === 'function', 'node has a global WebSocket');
  // start clean
  pub(PTS.map(p => [topicOf(p), '', true]));
  // 1. connect
  const A = client('A'); A.connect();
  ok(await until(() => A.state === 'subscribed', 5000), 'JS client connected over ws://127.0.0.1:9001 and subscribed', A.states);
  // 2. Python publishes 3 retained QoS 1 messages
  const r1 = pub(PTS.map(p => [topicOf(p), JSON.stringify(msg(p, 1)), true]));
  ok(r1.confirmed === 3, 'Python paho published 3 messages (QoS 1, retained), broker confirmed all', r1);
  ok(await until(() => testKeys(A.store).length === 3, 5000), 'JS client received all 3', testKeys(A.store));
  ok(A.log.every(x => x[1] === false), 'live delivery to a subscribed client has the retain flag off', A.log);
  ok(A.stats.pubacks >= 3, 'JS client answered QoS 1 messages with PUBACK', A.stats);
  // newer message replaces, an older resend does not
  pub([[topicOf('TESTGB1'), JSON.stringify(msg('TESTGB1', 3, {status: 'alert', health: 0.4, fault: 'pitting'})), true]]);
  pub([[topicOf('TESTGB1'), JSON.stringify(msg('TESTGB1', 2)), false]]);
  ok(await until(() => A.log.length >= 5, 5000) && A.store.get('TESTGB1').msg.seq === 3 && A.store.get('TESTGB1').msg.status === 'alert', 'newer message (seq 3) kept; a late older one (seq 2) did not replace it', A.log.slice(-2));
  // 3. late connect gets the retained messages
  const B = client('B'); B.connect();
  ok(await until(() => testKeys(B.store).length === 3, 5000), 'client connecting later got the 3 retained messages', testKeys(B.store));
  ok(B.log.every(x => x[1] === true), 'those came with the retain flag on', B.log);
  ok(testKeys(B.store).indexOf('TESTGB1#3') >= 0, 'the retained copy is the newest retained message (seq 3)', testKeys(B.store));
  B.disconnect();
  // 4. broker restart
  const stop = wsl(['docker', 'stop', '-t', '1', 'pcm-mosquitto']);
  ok(stop.status === 0, 'broker stopped', stop.stderr);
  ok(await until(() => A.state === 'waiting', 5000), 'client noticed the lost broker and waits to reconnect', A.states.slice(-3));
  await sleep(2500);
  const lostWhileDown = A.states.filter(s => s.startsWith('waiting')).length;
  console.log('waits while the broker was down: ' + lostWhileDown + ' (depends on timing, so not stored)');
  ok(lostWhileDown >= 2, 'it kept trying with back-off while the broker was down (2 or more waits)', A.states);
  const start = wsl(['docker', 'start', 'pcm-mosquitto']);
  ok(start.status === 0, 'broker started again', start.stderr);
  ok(await until(() => A.state === 'subscribed' && A.stats.connects >= 2, 20000), 'client reconnected and subscribed again by itself', A.states.slice(-4));
  const before = A.marks[A.marks.length - 1];   // log length at the moment of the new CONNACK
  await until(() => A.log.length >= before + 3, 4000);
  const retainedAgain = A.log.slice(before).filter(x => x[1]).length;
  out.retainedAfterRestart = retainedAgain;
  ok(retainedAgain === 3, 'the 3 retained messages survived the broker restart (persistence on) and came again after the new SUBSCRIBE', retainedAgain);
  const r2 = pub([[topicOf('TESTPU1'), JSON.stringify(msg('TESTPU1', 4, {status: 'sensor_fault', health: null, fault: 'sensor fault: signal is flat'})), true]]);
  ok(r2.confirmed === 1 && await until(() => A.store.get('TESTPU1') && A.store.get('TESTPU1').msg.seq === 4, 5000), 'a message published after the restart reaches the client (the subscription was renewed)', testKeys(A.store));
  // 5. clear and confirm
  const r3 = pub(PTS.map(p => [topicOf(p), '', true]));
  ok(r3.confirmed === 3 && await until(() => testKeys(A.store).length === 0, 5000), 'clearing the 3 test topics removed them from the live table', testKeys(A.store));
  A.disconnect();
  ok(A.state === 'closed', 'disconnect');
  const C = client('C'); C.connect();
  ok(await until(() => C.state === 'subscribed', 5000), 'fresh client subscribed');
  await sleep(1500);
  ok(testKeys(C.store).length === 0, 'no retained test messages left on the broker', testKeys(C.store));
  C.disconnect();
  out.pass = pass; out.fail = fail;
  fs.writeFileSync(path.join(HERE, 'live_broker_results.json'), JSON.stringify(out, null, 1) + '\n');
  console.log((fail ? 'FAILED ' : 'OK ') + pass + '/' + (pass + fail) + ' passed');
  setTimeout(() => process.exit(fail ? 1 : 0), 200);
})();
