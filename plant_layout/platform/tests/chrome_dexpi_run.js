// Run: node chrome_dexpi_run.js   (needs Chrome installed; headless Chrome over debug port 9336; no packages)
// Checks the BROWSER path of modules/pid-dexpi.js: there the XML is read with DOMParser instead of the module's own parser.
// For every sample the browser result must equal the node result (own parser). Also: export + import in the browser,
// and a malformed file gives a clean error. Result in chrome-dexpi-result.txt. Written 27 Dec 2026.
'use strict';
const {spawn} = require('child_process'); const fs = require('fs'); const path = require('path'); const os = require('os');
const HERE = __dirname;
const D = require(path.join(HERE, '..', 'modules', 'pid-dexpi.js'));
const src = fs.readFileSync(path.join(HERE, '..', 'modules', 'pid-dexpi.js'), 'utf8');
const SAMPLES = path.join(HERE, 'samples', 'dexpi');
const files = fs.readdirSync(SAMPLES).filter(f => /\.xml$/i.test(f)).sort();
const prof = path.join(os.tmpdir(), 'pcm-chrome-dexpi-profile');
const ch = spawn('C:/Program Files/Google/Chrome/Application/chrome.exe', ['--headless=new', '--remote-debugging-port=9336', '--user-data-dir=' + prof, '--no-first-run', '--disable-gpu', '--disable-extensions', 'about:blank'], {stdio: 'ignore'});
const sleep = ms => new Promise(r => setTimeout(r, ms));
const lines = []; const log = s => { lines.push(s); console.log(s); };
(async () => {
  let tgt; for (let i = 0; i < 60 && !tgt; i++) { await sleep(250); try { tgt = (await (await fetch('http://127.0.0.1:9336/json')).json()).find(t => t.type === 'page'); } catch (e) { /* not up yet */ } }
  if (!tgt) throw new Error('Chrome did not start');
  const ws = new WebSocket(tgt.webSocketDebuggerUrl); await new Promise(r => { ws.onopen = r; });
  let id = 0; const wait = {}; const errors = [];
  ws.onmessage = ev => { const m = JSON.parse(ev.data); if (m.id && wait[m.id]) { wait[m.id](m); delete wait[m.id]; } if (m.method === 'Runtime.exceptionThrown') errors.push(m.params.exceptionDetails.text); };
  const send = (method, params = {}) => new Promise(r => { const i = ++id; wait[i] = r; ws.send(JSON.stringify({id: i, method, params})); });
  const ev = async expr => { const r = await send('Runtime.evaluate', {expression: expr, returnByValue: true}); if (r.result.exceptionDetails) throw new Error(r.result.exceptionDetails.exception ? r.result.exceptionDetails.exception.description : r.result.exceptionDetails.text); return r.result.result.value; };
  await send('Runtime.enable');
  await ev(src + '\n;true');
  log('module loaded in the browser: ' + await ev('typeof window.PCM_DEXPI.importDexpi + ", DOMParser " + typeof DOMParser'));
  let pass = 0, fail = 0; const ok = (c, n) => { if (c) pass++; else fail++; log((c ? 'ok   ' : 'FAIL ') + n); };
  for (const f of files) {
    const text = fs.readFileSync(path.join(SAMPLES, f), 'utf8');
    const nodeRes = JSON.stringify(D.importDexpi(text, {assets: []}, {forceLite: true}));
    const brRes = await ev('JSON.stringify(window.PCM_DEXPI.importDexpi(' + JSON.stringify(text) + ', {assets: []}))');
    ok(nodeRes === brRes, f + ': browser (DOMParser) result = node (own parser) result');
  }
  const ex = JSON.parse(fs.readFileSync(path.join(HERE, '..', '..', 'example', 'example-project.json'), 'utf8'));
  const rt = await ev('(()=>{const P=' + JSON.stringify(ex) + '; const x=window.PCM_DEXPI.exportDexpi(P,{date:"2026-12-27T12:00:00Z"}); const r=window.PCM_DEXPI.importDexpi(x,{assets:[]}); return {xml:x, lines:JSON.stringify(r.tables.lines)===JSON.stringify(P.lines), inline:JSON.stringify(r.tables.inline)===JSON.stringify(P.inline), loops:JSON.stringify(r.tables.loops)===JSON.stringify(P.loops), n:r.tables.equipment.length};})()');
  ok(rt.xml === D.exportDexpi(ex, {date: '2026-12-27T12:00:00Z'}), 'browser export text = node export text');
  ok(rt.lines && rt.inline && rt.loops && rt.n === ex.assets.length, 'browser round trip: lines, inline, loops equal, ' + rt.n + ' machines');
  const bad = await ev('JSON.stringify(window.PCM_DEXPI.importDexpi("<PlantModel><Equipment></Equipmen></PlantModel>", null))');
  const b = JSON.parse(bad); ok(!!b.error && b.report[0].level === 'error', 'browser: malformed file gives a clean error: ' + String(b.error).slice(0, 100));
  ok(errors.length === 0, 'no uncaught JavaScript errors in the page' + (errors.length ? ': ' + errors.join(' | ') : ''));
  log(pass + ' passed, ' + fail + ' failed');
  fs.writeFileSync(path.join(HERE, 'chrome-dexpi-result.txt'), lines.join('\n') + '\n');
  ws.close(); ch.kill(); process.exitCode = fail ? 1 : 0;
})().catch(e => { console.error(e); ch.kill(); process.exitCode = 1; });
