// OCR tag recall / precision, before (the page's current method) and after (modules/scan-prep.js), in headless Chrome.
// Run:  node tests/scan_bench_chrome.js <label> [filter]
//   label  = name of the result file tests/scan-bench/run-<label>.json
//   filter = optional text; only images whose name contains it are run (e.g. "clean200")
// OCR runs inside the browser engine (Tesseract.js from lib/, as the page does), one image at a time, one worker.
// The CPU lock file (pcm-cpu.lock in the temp folder, or CPU_LOCK) is taken for the whole run so no other heavy job runs alongside.
// "before" = page preprocess() (scale up, grey, Otsu) + worker defaults + CORE.IMP.filterOcrWords(minConf 60), first pass only
//            (the page's 2nd pass on the picture turned 90 deg only adds vertical text; the test sheets have none).
// "after"  = PCM_SCAN.ocrSheet(): prepare + Tesseract page mode 11 (sparse text) + PCM_SCAN.parseTags.
// A found tag counts as right when its text equals a known tag (hyphens and spaces ignored) and its centre is within
// 0.06 of the picture width and height of that tag. Each known tag can be matched once.
const {spawn} = require('child_process'); const fs = require('fs'); const path = require('path');
const ROOT = path.join(__dirname, '..');
const label = process.argv[2] || 'test', filter = process.argv[3] || '';
const LOCK = (process.env.CPU_LOCK || require('path').join(require('os').tmpdir(), 'pcm-cpu.lock'));
const sleep = ms => new Promise(r => setTimeout(r, ms));
const sets = [
  {dir: path.join(ROOT, 'tests', 'samples', 'scans', 'synthetic')},
  {dir: path.join(ROOT, 'tests', 'samples', 'scans', 'real')},
];
const images = [];
sets.forEach(s => { const t = JSON.parse(fs.readFileSync(path.join(s.dir, 'truth.json'), 'utf8')).images; Object.keys(t).forEach(n => { if (!filter || n.indexOf(filter) >= 0) images.push(Object.assign({name: n, file: path.join(s.dir, n)}, t[n])); }); });

async function takeLock() {
  for (;;) {
    let st = null; try { st = fs.statSync(LOCK); } catch (e) { /* none */ }
    if (!st || Date.now() - st.mtimeMs > 10 * 60 * 1000) { fs.writeFileSync(LOCK, TOKEN + ' ' + new Date().toISOString()); haveLock = true; return; }
    console.log('cpu.lock is held (' + Math.round((Date.now() - st.mtimeMs) / 1000) + ' s old), waiting ...'); await sleep(20000);
  }
}
const TOKEN = 'scan_bench_chrome.js ' + label + ' pid ' + process.pid;
let haveLock = false;
// delete the lock only if it is ours (another process may hold it)
const dropLock = () => { if (!haveLock) return; try { if (fs.readFileSync(LOCK, 'utf8').startsWith(TOKEN)) fs.unlinkSync(LOCK); } catch (e) { /* gone */ } haveLock = false; };

const norm = t => String(t).toUpperCase().replace(/[\s\-]/g, '');
function score(truth, found) {
  const used = new Set(); let tp = 0; const fp = [], hits = [];
  found.forEach(f => {
    const i = truth.findIndex((t, j) => !used.has(j) && norm(t.tag) === norm(f.tag) && Math.abs(t.x_frac - f.x_frac) < 0.06 && Math.abs(t.y_frac - f.y_frac) < 0.06);
    if (i >= 0) { used.add(i); tp++; hits.push(f); } else fp.push(f);
  });
  const missed = truth.filter((t, j) => !used.has(j)).map(t => t.tag);
  return {known: truth.length, found: found.length, right: tp, wrong: fp.length, recall: tp / truth.length, precision: found.length ? tp / found.length : 0,
    rightFlagged: hits.filter(h => h.check).length, wrongFlagged: fp.filter(h => h.check).length, missed, wrongTags: fp.map(f => f.tag)};
}

(async () => {
  await takeLock();
  process.on('exit', dropLock);
  const prof = path.join(require('os').tmpdir(), 'pcm-scan-bench-profile-' + process.pid);
  // start headless Chrome; on a busy computer it sometimes does not come up, so try up to 3 times
  let ch = null, tgt = null;
  for (let attempt = 1; attempt <= 3 && !tgt; attempt++) {
    if (ch) { ch.kill(); await sleep(3000); }
    ch = spawn('C:/Program Files/Google/Chrome/Application/chrome.exe', ['--headless=new', '--remote-debugging-port=9335', '--user-data-dir=' + prof + '-' + attempt, '--no-first-run', '--disable-gpu', '--window-size=1200,800', 'about:blank'], {stdio: 'ignore'});
    for (let i = 0; i < 120 && !tgt; i++) { await sleep(250); try { tgt = (await (await fetch('http://127.0.0.1:9335/json')).json()).find(t => t.type === 'page'); } catch (e) { /* starting */ } }
    if (!tgt) console.log('Chrome did not start (attempt ' + attempt + ' of 3)');
  }
  try {
    if (!tgt) throw new Error('headless Chrome did not start on port 9335 (3 attempts)');
    const ws = new WebSocket(tgt.webSocketDebuggerUrl); await new Promise(r => ws.onopen = r);
    let id = 0; const wait = {}; const errors = [];
    ws.onmessage = ev => { const m = JSON.parse(ev.data); if (m.id && wait[m.id]) { wait[m.id](m); delete wait[m.id]; } if (m.method === 'Runtime.exceptionThrown') errors.push(m.params.exceptionDetails.exception?.description || m.params.exceptionDetails.text); };
    const send = (method, params = {}) => new Promise(r => { const i = ++id; wait[i] = r; ws.send(JSON.stringify({id: i, method, params})); });
    const ev = async expr => { const r = await send('Runtime.evaluate', {expression: expr, awaitPromise: true, returnByValue: true}); if (r.result.exceptionDetails) throw new Error(r.result.exceptionDetails.exception?.description || r.result.exceptionDetails.text); return r.result.result.value; };
    await send('Runtime.enable'); await send('Page.enable');
    await send('Page.navigate', {url: 'file:///' + path.join(ROOT, 'index.html').replace(/\\/g, '/')}); await sleep(2500);
    await ev(`loadScript('modules/scan-prep.js').then(()=>!!window.PCM_SCAN)`);
    await ev(`(async()=>{ window.__W = await makeOcrWorker(()=>{}); return true; })()`);
    const res = {label, date: new Date().toISOString(), chrome: await ev('navigator.userAgent'), images: []};
    for (const method of (process.env.PCM_METHODS || 'before,after').split(',')) {
      if (method === 'after') await ev(`(async()=>{ await __W.setParameters({tessedit_pageseg_mode: '11'}); return 1; })()`);
      for (const im of images) {
        const b64 = fs.readFileSync(im.file).toString('base64'), mime = /\.jpg$/.test(im.name) ? 'image/jpeg' : 'image/png';
        const t0 = Date.now();
        const out = await ev(`(async()=>{
          const img = new Image(); img.src = 'data:${mime};base64,${b64}'; await img.decode();
          const isKnown = (L, tag) => !!CORE.PID.classifyTag(tag) || PCM_SCAN.defaultKnown(L);
          if ('${method}' === 'before') {
            const pp = preprocess(img); const r = await __W.recognize(pp.cv);
            const c = CORE.IMP.filterOcrWords(r.data.words || [], {W: pp.W, H: pp.H, rotated: 0, minConf: 60});
            return {words: (r.data.words || []).length, cands: CORE.IMP.dedupe(c).map(x => ({tag: x.tag, x_frac: x.x_frac, y_frac: x.y_frac, confidence: x.confidence, check: true}))};
          }
          const cv = document.createElement('canvas'); cv.width = img.naturalWidth; cv.height = img.naturalHeight; const g = cv.getContext('2d'); g.drawImage(img, 0, 0);
          const r = await PCM_SCAN.ocrSheet(__W, g.getImageData(0, 0, cv.width, cv.height), {isKnown, mode: '${process.env.PCM_MODE || 'lines'}', psm: ${process.env.PCM_PSM ? "'" + process.env.PCM_PSM + "'" : 'undefined'}, keepWords: ${process.env.PCM_WORDS ? 'true' : 'false'}});
          return {words: r.words, wordList: r.wordList, prep: r.prep, cands: r.cands.map(x => ({tag: x.tag, x_frac: x.x_frac, y_frac: x.y_frac, confidence: x.confidence, check: x.check, why: x.why, raw: x.raw}))};
        })()`);
        const sc = score(im.tags, out.cands);
        const row = {image: im.name, sheet: im.sheet, level: im.level, method, seconds: (Date.now() - t0) / 1000, words: out.words, prep: out.prep, score: sc, cands: out.cands, wordList: out.wordList};
        res.images.push(row);
        console.log(method.padEnd(6) + ' ' + im.name.padEnd(28) + ' recall ' + sc.right + '/' + sc.known + '  precision ' + sc.right + '/' + sc.found + '  ' + row.seconds.toFixed(1) + ' s' + (sc.wrong ? '  wrong: ' + sc.wrongTags.join(' ') : ''));
        if (haveLock) fs.writeFileSync(LOCK, TOKEN + ' ' + new Date().toISOString()); // keep the lock fresh
        await sleep(300);
      }
    }
    await ev(`__W.terminate().then(()=>1)`);
    // summary per level (both sheets together)
    const sum = {};
    res.images.forEach(r => { const k = r.level + '|' + r.method; const s = sum[k] || (sum[k] = {level: r.level, method: r.method, known: 0, found: 0, right: 0, wrongFlagged: 0, rightFlagged: 0, seconds: 0}); ['known', 'found', 'right', 'wrongFlagged', 'rightFlagged'].forEach(f => { s[f] += r.score[f]; }); s.seconds += r.seconds; });
    res.summary = Object.values(sum).map(s => Object.assign(s, {recall: +(s.right / s.known).toFixed(3), precision: s.found ? +(s.right / s.found).toFixed(3) : 0}));
    res.errors = errors;
    const dir = path.join(ROOT, 'tests', 'scan-bench'); fs.mkdirSync(dir, {recursive: true});
    fs.writeFileSync(path.join(dir, 'run-' + label + '.json'), JSON.stringify(res, null, 1));
    console.log('\nlevel            | before recall | before precision | after recall | after precision');
    [...new Set(res.summary.map(s => s.level))].forEach(l => { const b = res.summary.find(s => s.level === l && s.method === 'before'), a = res.summary.find(s => s.level === l && s.method === 'after');
      const f = s => s ? (s.right + '/' + s.known + ' = ' + (100 * s.recall).toFixed(0) + ' %').padEnd(14) + ' | ' + (s.right + '/' + s.found + ' = ' + (100 * s.precision).toFixed(0) + ' %').padEnd(16) : '-'.padEnd(33);
      console.log(l.padEnd(16) + ' | ' + f(b) + ' | ' + f(a)); });
    if (errors.length) console.log('page errors:', errors);
    ws.close();
  } finally { ch.kill(); dropLock(); setTimeout(() => { [1, 2, 3].forEach(n => { try { fs.rmSync(prof + '-' + n, {recursive: true, force: true}); } catch (e) { /* in use */ } }); process.exit(0); }, 1500); }
})().catch(e => { console.error(e); dropLock(); process.exit(1); });
