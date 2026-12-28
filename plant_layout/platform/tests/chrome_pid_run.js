// Run: node chrome_pid_run.js   (needs Chrome installed; uses headless Chrome over its debug port 9334; prints each step and any JS errors)
// Scripted headless Chrome run of the planner (file://), via CDP. node chrome_run.js <index.html> <samples dir>
const {spawn} = require('child_process'); const fs = require('fs'); const path = require('path');
const page = process.argv[2] || path.join(__dirname, '..', 'index.html'), samples = process.argv[3] || path.join(__dirname, 'samples');
const prof = path.join(require('os').tmpdir(), 'pcm-chrome-test-profile');
const ch = spawn('C:/Program Files/Google/Chrome/Application/chrome.exe', ['--headless=new', '--remote-debugging-port=9334', '--user-data-dir=' + prof, '--no-first-run', '--disable-gpu', '--window-size=1400,900', 'about:blank'], {stdio: 'ignore'});
const sleep = ms => new Promise(r => setTimeout(r, ms));
(async () => {
  let tgt; for (let i = 0; i < 40 && !tgt; i++) { await sleep(250); try { tgt = (await (await fetch('http://127.0.0.1:9334/json')).json()).find(t => t.type === 'page'); } catch (e) {} }
  const ws = new WebSocket(tgt.webSocketDebuggerUrl); await new Promise(r => ws.onopen = r);
  const out = {}; let id = 0; const wait = {}; const errors = [], logs = [];
  ws.onmessage = ev => { const m = JSON.parse(ev.data); if (m.id && wait[m.id]) { wait[m.id](m); delete wait[m.id]; }
    if (m.method === 'Runtime.exceptionThrown') errors.push(m.params.exceptionDetails.exception?.description || m.params.exceptionDetails.text);
    if (m.method === 'Runtime.consoleAPICalled' && (m.params.type === 'error')) errors.push('console.error: ' + m.params.args.map(a => a.value || a.description).join(' '));
    if (m.method === 'Runtime.consoleAPICalled' && m.params.type === 'warning') logs.push('warn: ' + m.params.args.map(a => a.value || a.description).join(' ').slice(0, 150));
    if (m.method === 'Log.entryAdded' && m.params.entry.level === 'error') errors.push('log: ' + m.params.entry.text + ' ' + (m.params.entry.url || ''));
  };
  const send = (method, params = {}) => new Promise(r => { const i = ++id; wait[i] = r; ws.send(JSON.stringify({id: i, method, params})); });
  const ev = async (expr, label) => { const r = await send('Runtime.evaluate', {expression: expr, awaitPromise: true, returnByValue: true}); if (r.result.exceptionDetails) return 'EXC: ' + (r.result.exceptionDetails.exception?.description || r.result.exceptionDetails.text); const v = r.result.result.value; return v; };
  const step = (k, v) => { out[k] = v; console.log(k + ': ' + JSON.stringify(v).slice(0, 600)); };
  await send('Runtime.enable'); await send('Log.enable'); await send('Page.enable');
  await send('Page.navigate', {url: 'file:///' + page.replace(/\\/g, '/')}); await sleep(2500);
  step('load', await ev(`({assets: P.assets.length, lines: P.lines.length, inline: P.inline.length, loops: P.loops.length, title: document.title})`));
  step('pid', await ev(`(async()=>{ setView('pid'); await new Promise(r=>setTimeout(r,300)); const n=document.querySelectorAll('#pNodes > *').length, i=document.querySelectorAll('#pInline > *').length, l=document.querySelectorAll('#pLines > *').length;
     document.getElementById('pidAuto').click(); await new Promise(r=>setTimeout(r,200)); showTab('pid'); await new Promise(r=>setTimeout(r,200));
     const pane=document.getElementById('pane-pid').textContent; return {nodes:n, inline:i, lines:l, checksShown:/Example rules, verify/i.test(pane), paneLen:pane.length}; })()`));
  step('run', await ev(`(async()=>{ const cnt=()=>[...document.querySelectorAll('#pNodes [fill]')].filter(e=>!/^(#fff|#ffffff|none|transparent)$/i.test(e.getAttribute('fill'))).length; const editCount=cnt(); setMode('run'); await new Promise(r=>setTimeout(r,2500)); const tinted=[...document.querySelectorAll('#pNodes [fill]')].filter(e=>!/^(#fff|#ffffff|none|transparent)$/i.test(e.getAttribute('fill'))).length; const runCount=cnt(); setMode('edit'); return {editCount, runCount, tinted}; })()`));
  // pick a P&ID symbol by a real mouse click
  const r = await ev(`(()=>{const e=document.querySelector('#pNodes [data-pk=node]'); const b=e.getBoundingClientRect(); return {x:b.x+b.width/2,y:b.y+b.height/2, tag: e.getAttribute('data-id')}})()`);
  for (const t of ['mousePressed', 'mouseReleased']) await send('Input.dispatchMouseEvent', {type: t, x: r.x, y: r.y, button: 'left', clickCount: 1});
  await sleep(300); out.pidClick = await ev(`({clicked: ${JSON.stringify(r.tag || '')}, pane: document.getElementById('pane-pid').textContent.slice(0,120)})`);
  // layout view: text note and plain line through real mouse events
  step('markup', await ev(`(async()=>{ setView('layout'); await new Promise(r=>setTimeout(r,300)); setTool('text'); const b=document.getElementById('canvas').getBoundingClientRect(); return {x:b.x+b.width*0.3, y:b.y+b.height*0.2, x2:b.x+b.width*0.6}; })()`));
  const M = out.markup;
  for (const t of ['mousePressed', 'mouseReleased']) await send('Input.dispatchMouseEvent', {type: t, x: M.x, y: M.y, button: 'left', clickCount: 1});
  await sleep(200); await ev(`setTool('mline')`);
  await send('Input.dispatchMouseEvent', {type: 'mousePressed', x: M.x, y: M.y + 60, button: 'left', clickCount: 1});
  await send('Input.dispatchMouseEvent', {type: 'mouseMoved', x: (M.x + M.x2) / 2, y: M.y + 60, button: 'left', buttons: 1});
  await send('Input.dispatchMouseEvent', {type: 'mouseMoved', x: M.x2, y: M.y + 60, button: 'left', buttons: 1});
  await send('Input.dispatchMouseEvent', {type: 'mouseReleased', x: M.x2, y: M.y + 60, button: 'left', clickCount: 1});
  await sleep(300);
  step('markupResult', await ev(`({marks: P.markup.map(m=>m.kind+(m.kind==='line'?' '+Math.hypot(m.x2_m-m.x_m,m.y2_m-m.y_m).toFixed(1)+' m':' '+m.text)), drawn: document.querySelectorAll('#gAreas [data-type=mark]').length, props: document.getElementById('pane-props').textContent.slice(0,40)})`));
  step('undo', await ev(`(()=>{ undo(); return P.markup.length; })()`));
  // libraries from file://
  step('xlsx', await ev(`(async()=>{ const X=await ensureXlsx(); const wb=X.utils.book_new(); X.utils.book_append_sheet(wb, X.utils.aoa_to_sheet([['Tag','Description'],['P-101','Pump']]),'S'); const b=X.write(wb,{type:'array',bookType:'xlsx'}); const r=X.utils.sheet_to_json(X.read(b,{type:'array'}).Sheets.S); return {version:X.version, rows:r}; })()`));
  const pdfB64 = fs.readFileSync(path.join(samples, 'system_diagram.pdf')).toString('base64');
  step('pdf', await ev(`(async()=>{ const L=await ensurePdf(); const bin=atob('${pdfB64}'); const u=new Uint8Array(bin.length); for(let i=0;i<bin.length;i++)u[i]=bin.charCodeAt(i); const d=await L.getDocument({data:u}).promise; const p=await d.getPage(1); const vp=p.getViewport({scale:1}); const its=(await p.getTextContent()).items.filter(i=>i.str.trim()).map(i=>{const q=vp.convertToViewportPoint(i.transform[4],i.transform[5]); return {str:i.str,x:q[0],y:q[1],h:Math.hypot(i.transform[2],i.transform[3])}}); return {version:L.version, pages:d.numPages, tags: CORE.IMP.findTagsInItems(its, vp.width, vp.height, 'PDF').map(c=>c.tag)}; })()`));
  // OCR from file:// with the local wrappers (small canvas, light CPU)
  step('ocr', await ev(`(async()=>{ const c=document.createElement('canvas'); c.width=900; c.height=260; const g=c.getContext('2d'); g.fillStyle='#fff'; g.fillRect(0,0,900,260); g.fillStyle='#000'; g.font='bold 56px Arial'; g.fillText('P-101A',40,90); g.fillText('TT-201',420,90); g.font='bold 48px Arial'; g.fillText('100-CW-110-A1',40,200);
     const t0=Date.now(); let last=''; const w=await Promise.race([makeOcrWorker(m=>{last=m.status+' '+(m.progress||0)}), new Promise((_,j)=>setTimeout(()=>j(new Error('worker start timeout, last status: '+last)),90000))]); const r=await w.recognize(c); await w.terminate();
     const words=(r.data.words||[]).map(x=>x.text+' '+Math.round(x.confidence)); const kept=CORE.IMP.filterOcrWords(r.data.words||[],{W:900,H:260,rotated:0,minConf:60}).map(k=>k.tag);
     return {seconds: (Date.now()-t0)/1000, words, kept}; })()`));
  out.errors = errors; out.warnings = logs.slice(0, 8);
  console.log(JSON.stringify(out, null, 1));
  ws.close(); ch.kill(); setTimeout(() => process.exit(0), 300);
})().catch(e => { console.error(e); ch.kill(); process.exit(1); });
