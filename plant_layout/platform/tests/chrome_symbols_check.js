// node tests/chrome_symbols_check.js - loads index.html in headless Chrome (file://), swaps the page's drawSymbol for
// PCM_SYMBOLS.drawSymbol (same call shape), renders the P&ID view and reports element counts and any page errors.
// Also loads modules/scan-prep.js and runs PCM_SCAN.parseTags on the existing OCR fixture inside the page. Short run (< 15 s).
const {spawn} = require('child_process'); const path = require('path'); const fs = require('fs');
const ROOT = path.join(__dirname, '..'); const sleep = ms => new Promise(r => setTimeout(r, ms));
const prof = path.join(require('os').tmpdir(), 'pcm-symbols-check-' + process.pid);
const fx = fs.readFileSync(path.join(__dirname, 'fixtures', 'ocr-sample.json'), 'utf8');
(async () => {
  let ch = null, tgt = null;
  for (let a = 1; a <= 3 && !tgt; a++) {
    if (ch) { ch.kill(); await sleep(2000); }
    ch = spawn('C:/Program Files/Google/Chrome/Application/chrome.exe', ['--headless=new', '--remote-debugging-port=9336', '--user-data-dir=' + prof + a, '--no-first-run', '--disable-gpu', '--window-size=1400,900', 'about:blank'], {stdio: 'ignore'});
    for (let i = 0; i < 120 && !tgt; i++) { await sleep(250); try { tgt = (await (await fetch('http://127.0.0.1:9336/json')).json()).find(t => t.type === 'page'); } catch (e) { /* starting */ } }
  }
  if (!tgt) { console.log('Chrome did not start'); process.exit(1); }
  const ws = new WebSocket(tgt.webSocketDebuggerUrl); await new Promise(r => ws.onopen = r);
  let id = 0; const wait = {}; const errors = [];
  ws.onmessage = e => { const m = JSON.parse(e.data); if (m.id && wait[m.id]) { wait[m.id](m); delete wait[m.id]; } if (m.method === 'Runtime.exceptionThrown') errors.push(m.params.exceptionDetails.exception?.description || m.params.exceptionDetails.text); };
  const send = (method, params = {}) => new Promise(r => { const i = ++id; wait[i] = r; ws.send(JSON.stringify({id: i, method, params})); });
  const ev = async x => { const r = await send('Runtime.evaluate', {expression: x, awaitPromise: true, returnByValue: true}); return r.result.exceptionDetails ? 'EXC: ' + (r.result.exceptionDetails.exception?.description || r.result.exceptionDetails.text) : r.result.result.value; };
  await send('Runtime.enable'); await send('Page.enable');
  await send('Page.navigate', {url: 'file:///' + path.join(ROOT, 'index.html').replace(/\\/g, '/')}); await sleep(2500);
  const out = {};
  out.before = await ev(`(async()=>{ setView('pid'); await new Promise(r=>setTimeout(r,300)); return {nodes: document.querySelectorAll('#pNodes > *').length, inline: document.querySelectorAll('#pInline > *').length, shapes: document.querySelectorAll('#pNodes *, #pInline *').length}; })()`);
  out.after = await ev(`(async()=>{ await loadScript('modules/pid-symbols.js'); await loadScript('modules/scan-prep.js'); const old = drawSymbol; drawSymbol = PCM_SYMBOLS.drawSymbol; pidRender(); await new Promise(r=>setTimeout(r,300));
     const res = {nodes: document.querySelectorAll('#pNodes > *').length, inline: document.querySelectorAll('#pInline > *').length, shapes: document.querySelectorAll('#pNodes *, #pInline *').length, swapped: drawSymbol !== old};
     setMode('run'); await new Promise(r=>setTimeout(r,1500)); res.runModeShapes = document.querySelectorAll('#pNodes *').length; setMode('edit');
     const g = document.createElementNS('http://www.w3.org/2000/svg','g'); document.getElementById('pOver').appendChild(g); let n = 0; PCM_SYMBOLS.list().forEach(s => { PCM_SYMBOLS.drawSymbol(g, s.key, {tag: 'FIC-101'}); n++; }); res.allSymbolsDrawn = n; res.allElements = g.childNodes.length; g.remove();
     const fx = ${fx}; res.parseFixture = PCM_SCAN.parseTags(fx.pass0, {W: fx.W, H: fx.H}).map(c => c.tag + (c.check ? ' (check)' : ''));
     return res; })()`);
  out.errors = errors;
  console.log(JSON.stringify(out, null, 1));
  ws.close(); ch.kill(); setTimeout(() => { [1, 2, 3].forEach(n => { try { fs.rmSync(prof + n, {recursive: true, force: true}); } catch (e) { /* in use */ } }); process.exit(errors.length ? 1 : 0); }, 1500);
})().catch(e => { console.error(e); process.exit(1); });
