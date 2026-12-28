const {spawn} = require('child_process'); const fs = require('fs'); const path = require('path');
const page = process.argv[2] || path.join(__dirname, '..', 'index.html'), samples = process.argv[3] || path.join(__dirname, 'samples');
const PORT = 9400 + (process.pid % 500); const prof = path.join(require('os').tmpdir(), 'pcm-chrome-integ-' + process.pid);
const ch = spawn('C:/Program Files/Google/Chrome/Application/chrome.exe', ['--headless=new', '--remote-debugging-port=' + PORT, '--user-data-dir=' + prof, '--no-first-run', '--disable-gpu', '--window-size=1400,900', 'about:blank'], {stdio: 'ignore'});
const sleep = ms => new Promise(r => setTimeout(r, ms));
(async () => {
  let tgt; for (let i = 0; i < 120 && !tgt; i++) { await sleep(250); try { tgt = (await (await fetch('http://127.0.0.1:' + PORT + '/json')).json()).find(t => t.type === 'page'); } catch (e) {} }
  if (!tgt) { console.error('Chrome did not start on port ' + PORT); ch.kill(); process.exit(2); }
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
  await send('Page.navigate', {url: 'file:///' + page.split(String.fromCharCode(92)).join('/')}); await sleep(3000);
  step('modules', await ev(`({rules: !!window.PCM_RULES, dexpi: !!window.PCM_DEXPI, assets: P.assets.length})`));
  step('checks', await ev(`(async()=>{ setView('pid'); await new Promise(r=>setTimeout(r,300)); showTab('pid'); await new Promise(r=>setTimeout(r,300));
     const pane=document.getElementById('pane-pid'); const h=[...pane.querySelectorAll('h2')].map(x=>x.textContent).find(t=>/P&ID checks/.test(t));
     return {heading:h, groups: pane.querySelectorAll('details.sect > details.sect').length, findings: pane.querySelectorAll('details.sect .note.warn a').length}; })()`));
  step('dexpi', await ev(`(()=>{ const xml=PCM_DEXPI.exportDexpi(P,{layout:CORE.PID.autoArrange(P)}); const r=PCM_DEXPI.importDexpi(xml,P); return {xmlLen: xml.length, error: r.error||null, eq: r.tables.lines.length===P.lines.length && r.tables.inline.length===P.inline.length && r.tables.loops.length===P.loops.length}; })()`));
  step('dexpiMenu', await ev(`({imp: !!document.querySelector('[data-imp=dexpi]'), exp: !!document.querySelector('[data-pexp=dexpi]')})`));
  const fileOf = (fn, mime) => { const b = fs.readFileSync(fn).toString('base64'); return `(()=>{const bin=atob('${b}'); const u=new Uint8Array(bin.length); for(let i=0;i<bin.length;i++)u[i]=bin.charCodeAt(i); return new File([u], '${path.basename(fn)}', {type:'${mime}'});})()`; };
  const reviewOf = `(()=>{ const rows=[...document.querySelectorAll('#dlgBody table tr')].slice(1).map(tr=>[tr.querySelector('input')?.value, tr.querySelector('select')?.value, tr.children[3]?.textContent.slice(0,80)]); const t=document.getElementById('dlgTitle').textContent; closeDlg(); return {title:t, lines: rows.filter(r=>r[1]==='line').length, rows: rows.filter(r=>r[1]==='line').map(r=>r[0]+' | '+r[2].slice(0,40))}; })()`;
  step('pdfTrace', await ev(`(async()=>{ await docPdf(${fileOf(path.join(__dirname, 'samples', 'system_diagram.pdf'), 'application/pdf')}); return ${reviewOf}; })()`));
  step('dxfTrace', await ev(`(async()=>{ await docDxf(${fileOf(path.join(__dirname, 'fixtures', 'trace', 'synthetic.dxf'), 'application/dxf')}); return ${reviewOf}; })()`));
  step('dxfApply', await ev(`(async()=>{ const n0=P.lines.length; await docDxf(${fileOf(path.join(__dirname, 'fixtures', 'trace', 'synthetic.dxf'), 'application/dxf')}); const dup=(()=>{const t=[...document.querySelectorAll('#dlgBody table tr')].slice(1).filter(tr=>tr.querySelector('select')?.value==='line').map(tr=>tr.querySelector('input').value); return t.length-new Set(t).size;})(); const b=[...document.querySelectorAll('#dlgBtns button')].find(x=>/Add to project/i.test(x.textContent)); b.click(); await new Promise(r=>setTimeout(r,300)); const added=P.lines.slice(n0); closeDlg(); return {duplicateLineRows: dup, added: added.length, withEnds: added.filter(l=>l.from_tag&&l.to_tag).length, cw: added.filter(l=>l.line_no==='80-CW-101-A1').map(l=>l.from_tag+'>'+l.to_tag)}; })()`));
  step('symbols', await ev(`(async()=>{ setView('pid'); await new Promise(r=>setTimeout(r,300)); return {module: !!window.PCM_SYMBOLS, nodes: document.querySelectorAll('#pNodes > *').length, inline: document.querySelectorAll('#pInline > *').length}; })()`));
  step('scanOcr', await ev(`(async()=>{ await docImage(${fileOf(path.join(__dirname, 'samples', 'scans', 'real', 'commons_Schema_PID.jpg'), 'image/jpeg')}); closeDlg(); const t0=Date.now(); await runOcr(); const rows=[...document.querySelectorAll('#dlgBody table tr')].slice(1).map(tr=>[tr.querySelector('input')?.value, tr.querySelector('select')?.value]); const title=document.getElementById('dlgTitle').textContent; closeDlg(); return {title, tags: rows.filter(r=>r[1]!=='line').map(r=>r[0]).sort().join(' '), lines: rows.filter(r=>r[1]==='line').length}; })()`));
  step('labels', await ev(`(async()=>{ setView('layout'); const menu=document.querySelectorAll('#menuLabels [data-lab]').length; const r=labelsSync(); const n=P.labels.length; const r2=labelsSync();
    const m=P.labels.find(x=>x.kind==='machine'); const sheet=PCM_LABELS.sheetHtml(r2,{levels:['machine'],content:'urn'}); const svgs=(sheet.match(/<svg/g)||[]).length;
    openScanned(m.id); const scanSel=sel&&sel.id; const t=P.labels.find(x=>x.kind==='point'); openScanned(t.id); const ptSel=sel&&sel.id, ptTab=curTab;
    const oldTag=m.tag; renameTag(oldTag, oldTag+'X'); const kept=P.labels.find(x=>x.id===m.id).tag; renameTag(oldTag+'X', oldTag);
    const rt=CORE.normalizeProject(JSON.parse(JSON.stringify(P))).labels.length;
    return {menu, labels:n, addedFirst:r.added.length, addedSecond:r2.added.length, machineSheetCodes:svgs, machines:P.labels.filter(x=>x.kind==='machine').length, scanMachine:scanSel===m.tag, scanPoint:ptSel, scanPointTab:ptTab, renameKeepsId:kept===oldTag+'X', roundTrip:rt}; })()`));
  step('live', await ev(`(async()=>{ const W=ms=>new Promise(r=>setTimeout(r,ms)); const menu=document.querySelectorAll('#menuLive [data-live]').length;
    const mc=P.labels.find(x=>x.kind==='machine'); const base={chapter:'3.3 gearbox',area:'A',band:'normal',ref_date:'2027-01-04T00:00',source:'edge',raw:null};
    const M=(id,machine,status,health,time,seq,extra)=>Object.assign({},base,{id,machine,box:machine+'-B1',seq,time,status,health,fault:status==='ok'?'healthy':'fault <b>x</b>',topic:'plant/A/'+machine+'/'+id+'/condition'},extra||{});
    const msgs=[M('GB103P1',mc.id,'alert',0.4,'2027-01-05T06:00',30),M('PU101P1','PU101','ok',0.93,'2027-01-05T06:00',30),M('MO102P1','MO102','sensor_fault',null,'2027-01-05T05:00',29),
      M('TR105P1','TR105','no_reference',null,'2027-01-05T03:30',27),M('CV104P1','CV104','judge_error',null,'2027-01-05T06:00',30),M('GB103P1',mc.id,'ok',0.9,'2027-01-05T01:00',25)];
    const acts=msgs.map(m=>liveIngest(m.topic, JSON.stringify(m), {retain:true}).action); liveIngest('plant/A/x/y/condition','');
    document.querySelector('[data-live=open]').click(); await W(400);
    const rows=[...document.querySelectorAll('#liveTable tr.live-row')]; const cls=rows.map(r=>r.querySelector('.live-st').className.replace('live-st ',''));
    const gb=rows.find(r=>r.dataset.key==='GB103P1'); const tr=rows.find(r=>r.dataset.key==='TR105P1');
    const out={menu, acts, rows:rows.length, cls, matched: gb && gb.children[2].textContent.indexOf(mc.tag)>=0, unmatched: rows.find(r=>r.dataset.key==='PU101P1').children[2].textContent,
      staleRows: document.querySelectorAll('#liveTable tr.live-stale').length, trAge: tr && tr.children[8].textContent, nfcButtons: document.querySelectorAll('#liveTable button.live-tag').length,
      nfcNote: document.getElementById('liveNfcNote').textContent.slice(0,60), escaped: !document.querySelector('#liveTable td b:not(.live-nodata)'), url: document.getElementById('liveUrl').value, state: document.getElementById('liveState').textContent};
    document.getElementById('liveClose').click();
    document.querySelector('[data-live=read]').click(); await W(100);
    document.getElementById('liveTagHex').value=PCM_LIVE.hex(PCM_LIVE.tagImage(mc.id, PCM_LIVE.condFromMessage(msgs[0], {rms:0.12})));
    document.getElementById('liveTagParse').click(); await W(100);
    const to=document.getElementById('liveTagOut'); out.tagRead={status: to.querySelector('.live-st') && to.querySelector('.live-st').textContent, planner: /planner item/.test(to.textContent), ref: /1 numbers/.test(to.textContent), scanBtn: !!document.getElementById('liveTagScan')};
    document.getElementById('liveTagOpen').click(); await W(200); out.tagOpens = sel && sel.id === mc.tag; document.getElementById('modal').classList.remove('on');
    return out; })()`));
  if (process.env.PCM_LIVE_BROKER === '1') {   // optional: the page's own WebSocket client against the real test broker
    const pub = items => require('child_process').execFileSync(process.env.PYTHON || 'python', ['-I', path.join(__dirname, 'mqtt_pub.py')], {input: JSON.stringify(items), encoding: 'utf8'});
    const topic = 'plant/TEST/CHR/CHRP1/condition';
    await ev(`(async()=>{ document.querySelector('[data-live=open]').click(); document.getElementById('liveUrl').value='ws://127.0.0.1:9001'; document.getElementById('liveConnect').click();
      for(let i=0;i<100&&!(liveClient&&liveClient.state==='subscribed');i++) await new Promise(r=>setTimeout(r,100)); return liveClient.state; })()`);
    pub([[topic, JSON.stringify({id: 'CHRP1', machine: 'CHR', chapter: '1.1 centrifugal pump', area: 'TEST', box: 'CHR-B1', seq: 1, time: '2027-01-06T00:00', band: 'normal', status: 'alert', health: 0.3, fault: 'from paho', ref_date: null, source: 'edge', topic, raw: null}), true]]);
    const got = await ev(`(async()=>{ for(let i=0;i<50&&!liveStore.get('CHRP1');i++) await new Promise(r=>setTimeout(r,100)); await new Promise(r=>setTimeout(r,300));
      return {state: liveClient.state, received: !!liveStore.get('CHRP1'), row: !!document.querySelector('#liveTable tr[data-key=CHRP1]'), pubacks: liveClient.stats.pubacks, dot: document.getElementById('liveDot').className}; })()`);
    pub([[topic, '', true]]);
    got.cleared = await ev(`(async()=>{ for(let i=0;i<50&&liveStore.get('CHRP1');i++) await new Promise(r=>setTimeout(r,100)); const c=!liveStore.get('CHRP1'); document.getElementById('liveConnect').click(); await new Promise(r=>setTimeout(r,200)); document.getElementById('liveClose').click(); return c && liveClient.state==='closed'; })()`);
    step('liveBroker', got);
  }
  step('errors', errors);
  ws.close(); ch.kill(); setTimeout(() => { try { fs.rmSync(prof, {recursive: true, force: true}); } catch (e) {} process.exit(0); }, 1500);
})();
