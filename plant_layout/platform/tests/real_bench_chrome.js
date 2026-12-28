// Real-drawing benchmark for line tracing (modules/pid-trace.js) and scan reading (modules/scan-prep.js), in headless Chrome.
// Drawings, sources and truth: tests/samples/dexpi-renders/ (truth.json, SOURCES.md).
// Run:  node tests/real_bench_chrome.js <label> [filter]
//   env PHASES=vector,raster,ocr   (default all three)   DPIS=150,300 (default)
//   env MODULE_DIR=<folder>       use pid-trace.js and scan-prep.js from that folder instead of modules/ (for the 'before' run)
//   env REUSE_OCR=<label>          take the OCR words of an earlier run instead of running OCR again (trace work only)
// Writes tests/real-bench/run-<label>.json. Compare two runs: node tests/real_bench_table.js <label1> [label2]
//
// What is measured, per drawing:
//   vector/page    = exactly what docPdf() in index.html does: pdf.js text + operator list -> tagsFromTexts(findTagsInText) -> traceVector
//   vector/oracle  = the same line work, but the tag boxes are the true tag texts from the PDF text layer (tracing alone)
//   raster<dpi>/oracle = the page rendered by pdf.js at <dpi>, traceRaster with the true tag boxes and all text-layer word boxes
//   raster<dpi>/page   = exactly what runOcr() does: PCM_SCAN.ocrSheet (rotate90, keepWords) -> words -> tagsFromTexts -> traceRaster
//   ocr<dpi>           = tags read by PCM_SCAN.ocrSheet against the true tags
// Rules: one Chrome on its own port with a fresh profile (deleted afterwards), one OCR worker, one picture at a time,
// and the CPU lock file is held for the whole run. Downloads are only parsed and rendered (pdf.js), nothing in them is run.
'use strict';
const {spawn} = require('child_process'); const fs = require('fs'); const path = require('path'); const os = require('os');
const ROOT = path.join(__dirname, '..'), DIR = path.join(__dirname, 'samples', 'dexpi-renders'), OUT = path.join(__dirname, 'real-bench');
const label = process.argv[2] || 'test', filter = process.argv[3] || '';
const PHASES = (process.env.PHASES || 'vector,raster,ocr').split(','), DPIS = (process.env.DPIS || '150,300').split(',').map(Number);
const LOCK = (process.env.CPU_LOCK || require('path').join(require('os').tmpdir(), 'pcm-cpu.lock'));
const TOKEN = 'real_bench_chrome.js ' + label + ' pid ' + process.pid;
const sleep = ms => new Promise(r => setTimeout(r, ms));
let haveLock = false;
async function takeLock() {
  for (;;) {
    let st = null; try { st = fs.statSync(LOCK); } catch (e) { /* none */ }
    if (!st || Date.now() - st.mtimeMs > 10 * 60 * 1000) { fs.writeFileSync(LOCK, TOKEN + ' ' + new Date().toISOString()); haveLock = true; return; }
    console.log('cpu.lock is held (' + Math.round((Date.now() - st.mtimeMs) / 1000) + ' s old), waiting ...'); await sleep(20000);
  }
}
const freshLock = () => { if (haveLock) try { fs.writeFileSync(LOCK, TOKEN + ' ' + new Date().toISOString()); } catch (e) { /* ignore */ } };
const dropLock = () => { if (!haveLock) return; try { if (fs.readFileSync(LOCK, 'utf8').startsWith(TOKEN)) fs.unlinkSync(LOCK); } catch (e) { /* gone */ } haveLock = false; };

const truth = JSON.parse(fs.readFileSync(path.join(DIR, 'truth.json'), 'utf8')).drawings;
const names = Object.keys(truth).filter(n => !filter || n.indexOf(filter) >= 0);
// tag keys: upper case, no spaces or hyphens, no decimal part (the planner's tag finder gives PI-4712 for "PI 4712.01")
const nk = t => String(t || '').toUpperCase().replace(/\.\d+$/, '').replace(/[^A-Z0-9]/g, '');
const pk = (a, b) => [nk(a), nk(b)].sort().join('|');

function scoreLines(lines, tr) {
  const want = new Set(tr.pairs.map(p => pk(p[0], p[1])));
  const proc = lines.filter(l => l.layer === 'process' && l.from && l.to && nk(l.from) !== nk(l.to));
  const pred = new Set(proc.map(l => pk(l.from, l.to)));
  const tp = [...pred].filter(k => want.has(k)), fp = [...pred].filter(k => !want.has(k)), fn = [...want].filter(k => !pred.has(k));
  return {truth: want.size, proposed: pred.size, right: tp.length, precision: pred.size ? tp.length / pred.size : 0, recall: tp.length / want.size,
    open_end_lines: lines.filter(l => l.layer === 'process' && (!l.from || !l.to)).length, signal_lines: lines.filter(l => l.layer === 'signal').length, wrong: fp, missed: fn};
}
function scoreTags(cands, occ) {
  // right: the text equals a true tag and it sits near one of the places that tag is printed (each true tag counts once).
  // repeat: the same true tag read again at another place where it is really printed (a tag drawn twice on the sheet);
  // counted neither right nor wrong. wrong: everything else.
  const used = new Set(); const right = [], wrong = [], repeat = [];
  const near = (o, c) => o.pos.some(p => Math.abs(p[0] - c.x_frac) < 0.06 && Math.abs(p[1] - c.y_frac) < 0.06);
  cands.forEach(c => {
    const k = occ.findIndex((o, j) => !used.has(j) && o.key === nk(c.tag) && near(o, c));
    if (k >= 0) { used.add(k); right.push(c.tag); } else if (occ.some(o => o.key === nk(c.tag) && near(o, c))) repeat.push(c.tag); else wrong.push(c.tag);
  });
  const found = cands.length - repeat.length;
  return {truth: occ.length, found, right: right.length, repeats: repeat.length, recall: occ.length ? right.length / occ.length : 0, precision: found ? right.length / found : 0,
    wrong, missed: occ.filter((o, j) => !used.has(j)).map(o => o.key)};
}

// ---------------- page-side code (runs inside index.html) ----------------
const PAGE_LIB = String.raw`
window.__RB = {
  nk: t => String(t || '').toUpperCase().replace(/\.\d+$/, '').replace(/[^A-Z0-9]/g, ''),
  async open(b64) {
    const pdfjs = await ensurePdf(); const bin = atob(b64); const u = new Uint8Array(bin.length); for (let i = 0; i < bin.length; i++) u[i] = bin.charCodeAt(i);
    const doc = await pdfjs.getDocument({data: u, isEvalSupported: false}).promise; this.pdfjs = pdfjs; this.page = await doc.getPage(1);
    const v1 = this.page.getViewport({scale: 1}); this.W = v1.width; this.H = v1.height;
    // text items in points, y down, with direction (for vertical text)
    const tc = await this.page.getTextContent();
    this.items = tc.items.filter(it => it.str && it.str.trim()).map(it => { const t = pdfjs.Util.transform(v1.transform, it.transform); const h = Math.hypot(t[2], t[3]);
      const ux = t[0] / (Math.hypot(t[0], t[1]) || 1), uy = t[1] / (Math.hypot(t[0], t[1]) || 1); return {str: it.str, x: t[4], y: t[5], w: it.width, h, ux, uy}; });
    return {W: this.W, H: this.H, items: this.items.length};
  },
  // true tag positions from the text layer (independent of the module under test): single items, items joined along the
  // writing direction (some tools write glyph by glyph), and instrument bubbles (letters above a number)
  locate(tags, rule) {
    const its = this.items, nk = this.nk, words = [];
    its.forEach(it => words.push({s: it.str, x0: it.x, y0: it.y, it0: it, last: it}));
    // join along the writing direction
    const sorted = its.slice().sort((a, b) => (a.y - b.y) || (a.x - b.x)); const used = new Set();
    sorted.forEach(a => { if (used.has(a)) return; let s = a.str, last = a; used.add(a);
      for (;;) { const nx = sorted.find(b => !used.has(b) && Math.abs(b.h - last.h) < 0.35 * last.h && Math.abs(b.ux - last.ux) < 0.1 && Math.abs(b.uy - last.uy) < 0.1 && (() => {
          const ex = last.x + last.ux * last.w, ey = last.y + last.uy * last.w, dx = b.x - ex, dy = b.y - ey, along = dx * last.ux + dy * last.uy, perp = -dx * last.uy + dy * last.ux;
          return along > -0.3 * last.h && along < 0.7 * last.h && Math.abs(perp) < 0.3 * last.h; })());
        if (!nx) break; used.add(nx); s += nx.str; last = nx; }
      if (last !== a) words.push({s, x0: a.x, y0: a.y, it0: a, last}); });
    const centre = w => { const a = w.it0, b = w.last, ex = b.x + b.ux * b.w, ey = b.y + b.uy * b.w; const cx = (a.x + ex) / 2 - a.uy * 0 , cy = (a.y + ey) / 2;
      return [cx + a.uy * 0.35 * a.h, cy - a.ux * 0.35 * a.h]; };
    const occ = new Map(); const add = (key, p) => { if (!occ.has(key)) occ.set(key, []); const L = occ.get(key); if (!L.some(q => Math.hypot(q[0] - p[0], q[1] - p[1]) < 3)) L.push(p); };
    const want = new Set((tags || []).map(nk)), re = rule ? new RegExp(rule) : null;
    words.forEach(w => { const k = nk(w.s); if (want.has(k) || (re && re.test(k))) add(k, centre(w)); });
    // bubbles: a letters-only word with a number word under it
    const lw = words.filter(w => /^[A-Z]{1,5}$/.test(w.s.trim())), dw = words.filter(w => /^\d{2,5}(\.\d+)?[A-Z]?$/.test(w.s.trim()));
    lw.forEach(a => { const ca = centre(a); dw.forEach(b => { const cb = centre(b); if (Math.abs(ca[0] - cb[0]) < 2 * a.it0.h && cb[1] - ca[1] > 0.4 * a.it0.h && cb[1] - ca[1] < 2.6 * a.it0.h) { const k = nk(a.s.trim() + b.s.trim()); if (want.has(k)) add(k, [(ca[0] + cb[0]) / 2, (ca[1] + cb[1]) / 2]); } }); });
    return [...occ.entries()].sort().map(([key, pos]) => ({key, pos: pos.map(p => [Math.round(p[0] * 10) / 10, Math.round(p[1] * 10) / 10])}));
  },
  slim(tr) { return {lines: tr.lines.map(l => ({from: l.from_tag, to: l.to_tag, via: l.via, layer: l.layer, flow: l.flow, conf: l.confidence})), loose: tr.unconnected.length,
    stats: {symbols: tr.stats.symbols, frames: tr.stats.frames_removed, title: tr.stats.title_block, border: tr.stats.border, arrows: tr.stats.arrows, dots: tr.stats.dots, crossings_ignored: tr.stats.crossings_ignored, t_junctions: tr.stats.t_junctions},
    raster: tr.raster ? {skew: tr.raster.skew_deg, reduced_by: tr.raster.reduced_by || 1, w2: tr.raster.half_stroke_px} : null}; },
  oracleTags(occ, k, H) { // true tags as the tracer gets them: hyphen after the letters, box about one text height high
    const out = []; occ.forEach(o => { const m = o.key.match(/^([A-Z]+)(\d.*)$/); const tag = m ? m[1] + '-' + m[2] : o.key; o.pos.forEach(p => out.push({tag, type: 'tag', x: p[0] * k, y: p[1] * k, w: 0.6 * H * tag.length * k, h: H * k})); }); return out; },
  vector(occ) {
    const pdfjs = this.pdfjs, page = this.page, v1 = page.getViewport({scale: 1}); const scale = Math.min(4, 2400 / Math.max(v1.width, v1.height)); const vp = page.getViewport({scale});
    return page.getOperatorList().then(ol => page.getTextContent().then(tc => {
      const items = tc.items.filter(it => it.str && it.str.trim()).map(it => { const t = pdfjs.Util.transform(vp.transform, it.transform); return {str: it.str, x: t[4], y: t[5], w: it.width * scale, h: Math.hypot(t[2], t[3])}; });
      const TR = window.PCM_TRACE; const vec = TR.segmentsFromPdfOps(ol, {OPS: pdfjs.OPS, transform: vp.transform});
      const tags = TR.tagsFromTexts(items.map(i => ({str: i.str, x: i.x, y: i.y, w: i.w, h: i.h})), {findTags: CORE.IMP.findTagsInText, yDown: true});
      const trP = TR.traceVector(vec.segments, tags, {classify: traceClassify});
      const H = this.textH(), trO = TR.traceVector(vec.segments, this.oracleTags(occ, scale, H), {classify: traceClassify, textBoxes: items.map(i => ({x: i.x + i.w / 2, y: i.y - 0.35 * i.h, w: i.w, h: i.h}))});
      return {page: this.slim(trP), oracle: this.slim(trO), segments: vec.segments.length, page_tags: tags.filter(t => t.type === 'tag').map(t => t.tag)};
    }));
  },
  textH() { const hs = this.items.map(i => i.h).sort((a, b) => a - b); return hs[Math.floor(hs.length / 2)] || 8; },
  async render(dpi) {
    const k = dpi / 72, vp = this.page.getViewport({scale: k}); const cv = document.createElement('canvas'); cv.width = Math.round(vp.width); cv.height = Math.round(vp.height);
    const g = cv.getContext('2d', {willReadFrequently: true}); g.fillStyle = '#fff'; g.fillRect(0, 0, cv.width, cv.height); await this.page.render({canvasContext: g, viewport: vp}).promise;
    this.img = g.getImageData(0, 0, cv.width, cv.height); this.k = k; cv.width = 1; return {w: this.img.width, h: this.img.height};
  },
  rasterOracle(occ) {
    const k = this.k, H = this.textH(), TR = window.PCM_TRACE;
    const boxes = this.items.map(i => { const w = i.w, ex = i.x + i.ux * w, ey = i.y + i.uy * w, cx = (i.x + ex) / 2 + i.uy * 0.35 * i.h, cy = (i.y + ey) / 2 - i.ux * 0.35 * i.h;
      const bw = Math.abs(i.ux) * w + Math.abs(i.uy) * i.h, bh = Math.abs(i.uy) * w + Math.abs(i.ux) * i.h; return {x: cx * k, y: cy * k, w: bw * k, h: bh * k}; });
    return this.slim(TR.traceRaster(this.img, this.oracleTags(occ, k, H), {textBoxes: boxes, classify: traceClassify}));
  },
  async ocr() {
    const r = await PCM_SCAN.ocrSheet(window.__W, this.img, {rotate90: true, keepWords: true, isKnown: (L, tag) => !!CORE.PID.classifyTag(tag) || PCM_SCAN.defaultKnown(L)});
    return {cands: r.cands.map(c => ({tag: c.tag, x_frac: c.x_frac, y_frac: c.y_frac, check: !!c.check, confidence: c.confidence})),
      words: (r.wordList || []).filter(w => w.sheet && w.text && w.text.trim()).map(w => ({str: w.text, x: (w.sheet.x0 + w.sheet.x1) / 2, y: (w.sheet.y0 + w.sheet.y1) / 2, w: w.sheet.x1 - w.sheet.x0, h: w.sheet.y1 - w.sheet.y0})),
      prep: {skew: r.prep.skewDeg, scale: r.prep.scale, lines: r.prep.textLines}};
  },
  rasterPage(words) { // exactly the trace part of runOcr()
    const TR = window.PCM_TRACE;
    const tags = TR.tagsFromTexts(words.map(w => ({str: w.str, x: w.x - w.w / 2, y: w.y + 0.3 * w.h, w: w.w, h: w.h})), {findTags: CORE.IMP.findTagsInText, yDown: true});
    return this.slim(TR.traceRaster(this.img, tags, {textBoxes: words, classify: traceClassify}));
  }
};
true`;

(async () => {
  await takeLock(); process.on('exit', dropLock);
  const PORT = 9500 + (process.pid % 400), prof = path.join(os.tmpdir(), 'pcm-realbench-' + process.pid);
  const ch = spawn('C:/Program Files/Google/Chrome/Application/chrome.exe', ['--headless=new', '--remote-debugging-port=' + PORT, '--user-data-dir=' + prof, '--no-first-run', '--disable-gpu', '--window-size=1200,800', 'about:blank'], {stdio: 'ignore'});
  const reuse = process.env.REUSE_OCR ? JSON.parse(fs.readFileSync(path.join(OUT, 'run-' + process.env.REUSE_OCR + '.json'), 'utf8')) : null;
  try {
    let tgt; for (let i = 0; i < 160 && !tgt; i++) { await sleep(250); try { tgt = (await (await fetch('http://127.0.0.1:' + PORT + '/json')).json()).find(t => t.type === 'page'); } catch (e) { /* starting */ } }
    if (!tgt) throw new Error('Chrome did not start on port ' + PORT);
    const ws = new WebSocket(tgt.webSocketDebuggerUrl); await new Promise(r => ws.onopen = r);
    let id = 0; const wait = {}; const errors = [];
    ws.onmessage = ev => { const m = JSON.parse(ev.data); if (m.id && wait[m.id]) { wait[m.id](m); delete wait[m.id]; } if (m.method === 'Runtime.exceptionThrown') errors.push(m.params.exceptionDetails.exception?.description || m.params.exceptionDetails.text); };
    const send = (method, params = {}) => new Promise(r => { const i = ++id; wait[i] = r; ws.send(JSON.stringify({id: i, method, params})); });
    const ev = async expr => { const r = await send('Runtime.evaluate', {expression: expr, awaitPromise: true, returnByValue: true}); if (r.result.exceptionDetails) throw new Error(r.result.exceptionDetails.exception?.description || r.result.exceptionDetails.text); return r.result.result.value; };
    await send('Runtime.enable'); await send('Page.enable');
    await send('Page.navigate', {url: 'file:///' + path.join(ROOT, 'index.html').replace(/\\/g, '/')}); await sleep(3000);
    await ev(PAGE_LIB);
    await ev(`loadScript('modules/scan-prep.js').then(()=>!!window.PCM_SCAN && !!window.PCM_TRACE)`);
    // env MODULE_DIR: measure other copies of the two modules (e.g. the versions before a change) in the same page
    if (process.env.MODULE_DIR) for (const f of ['pid-trace.js', 'scan-prep.js']) await ev(fs.readFileSync(path.join(process.env.MODULE_DIR, f), 'utf8') + '\n;true');
    // env EQUIP_CODES: the project's extra equipment letter codes (index.html P.settings.equip_codes), e.g. 'PA BA WA KA AB AG'
    if (process.env.EQUIP_CODES) console.log('project equipment codes: ' + await ev(`(()=>{ P.settings.equip_codes = ${JSON.stringify(process.env.EQUIP_CODES)}; return CORE.PID.setExtraEquip(P.settings.equip_codes); })()`));
    if (PHASES.includes('ocr') && !reuse) await ev(`(async()=>{ window.__W = await makeOcrWorker(()=>{}); return true; })()`);
    const res = {label, date: new Date().toISOString(), modules: process.env.MODULE_DIR || 'modules/', trace_version: await ev('PCM_TRACE.VERSION'), drawings: {}};
    for (const n of names) {
      const tr = truth[n]; const b64 = fs.readFileSync(path.join(DIR, tr.file)).toString('base64');
      const info = await ev(`__RB.open('${b64}')`);
      const occ = await ev(`__RB.locate(${JSON.stringify(tr.tags || [])}, ${JSON.stringify(tr.tags_rule || '')})`);
      const occF = occ.map(o => ({key: o.key, pos: o.pos.map(p => [p[0] / info.W, p[1] / info.H])}));
      const notFound = (tr.tags || []).map(nk).filter(k => !occ.some(o => o.key === k));
      const row = {set: tr.set, size_pt: [Math.round(info.W), Math.round(info.H)], tags_true: occ.length, tags_not_located: notFound, tag_places: occF, results: {}};
      console.log('== ' + n + ' (' + tr.set + ')  true tags located ' + occ.length + (notFound.length ? ', NOT located: ' + notFound.join(' ') : ''));
      if (PHASES.includes('vector')) {
        const t0 = Date.now(); const v = await ev(`__RB.vector(${JSON.stringify(occ)})`);
        row.results['vector/page'] = Object.assign({score: scoreLines(v.page.lines, tr), page_tags: v.page_tags}, v.page);
        row.results['vector/oracle'] = Object.assign({score: scoreLines(v.oracle.lines, tr)}, v.oracle);
        ['vector/page', 'vector/oracle'].forEach(k => { const s = row.results[k].score; console.log('  ' + k.padEnd(18) + ' P ' + s.right + '/' + s.proposed + '  R ' + s.right + '/' + s.truth + (s.wrong.length ? '  wrong: ' + s.wrong.join(' ') : '') + (s.missed.length ? '  missed: ' + s.missed.join(' ') : '')); });
        console.log('    page tags: ' + v.page_tags.join(' ') + '  (' + ((Date.now() - t0) / 1000).toFixed(1) + ' s)');
      }
      for (const dpi of DPIS) {
        if (!PHASES.includes('raster') && !PHASES.includes('ocr')) break;
        freshLock();
        const sz = await ev(`__RB.render(${dpi})`);
        if (PHASES.includes('raster')) {
          const t0 = Date.now(); const r = await ev(`__RB.rasterOracle(${JSON.stringify(occ)})`); r.score = scoreLines(r.lines, tr); r.seconds = (Date.now() - t0) / 1000;
          row.results['raster' + dpi + '/oracle'] = r; const s = r.score;
          console.log('  ' + ('raster' + dpi + '/oracle').padEnd(18) + ' P ' + s.right + '/' + s.proposed + '  R ' + s.right + '/' + s.truth + (s.wrong.length ? '  wrong: ' + s.wrong.join(' ') : '') + (s.missed.length ? '  missed: ' + s.missed.join(' ') : '') + '  ' + sz.w + 'x' + sz.h + ' ' + r.seconds.toFixed(1) + ' s');
        }
        if (PHASES.includes('ocr')) {
          freshLock(); const t0 = Date.now();
          let o; if (reuse) o = reuse.drawings[n] && reuse.drawings[n].ocr && reuse.drawings[n].ocr[dpi]; else o = await ev(`__RB.ocr()`);
          if (!o) { console.log('  no OCR words to reuse for ' + n + ' ' + dpi); continue; }
          const secs = reuse ? null : (Date.now() - t0) / 1000;
          const ts = scoreTags(o.cands, occF);
          (row.ocr = row.ocr || {})[dpi] = Object.assign({score: ts, seconds: secs}, o);
          console.log('  ' + ('ocr' + dpi).padEnd(18) + ' tags R ' + ts.right + '/' + ts.truth + '  P ' + ts.right + '/' + ts.found + (secs ? '  ' + secs.toFixed(0) + ' s' : ' (reused)') + (ts.wrong.length ? '  wrong: ' + ts.wrong.join(' ') : '') + (ts.missed.length ? '  missed: ' + ts.missed.join(' ') : ''));
          if (PHASES.includes('raster')) {
            freshLock(); const rp = await ev(`__RB.rasterPage(${JSON.stringify(o.words)})`); rp.score = scoreLines(rp.lines, tr);
            row.results['raster' + dpi + '/page'] = rp; const s = rp.score;
            console.log('  ' + ('raster' + dpi + '/page').padEnd(18) + ' P ' + s.right + '/' + s.proposed + '  R ' + s.right + '/' + s.truth + (s.wrong.length ? '  wrong: ' + s.wrong.join(' ') : '') + (s.missed.length ? '  missed: ' + s.missed.join(' ') : ''));
          }
        }
        await ev(`(()=>{ __RB.img = null; return 1; })()`); await sleep(500);
      }
      res.drawings[n] = row;
    }
    if (PHASES.includes('ocr') && !reuse) await ev(`__W.terminate().then(()=>1)`);
    res.errors = errors;
    fs.mkdirSync(OUT, {recursive: true}); fs.writeFileSync(path.join(OUT, 'run-' + label + '.json'), JSON.stringify(res, null, 1));
    if (errors.length) console.log('page errors:', errors);
    console.log('written tests/real-bench/run-' + label + '.json');
    ws.close();
  } finally { ch.kill(); dropLock(); setTimeout(() => { try { fs.rmSync(prof, {recursive: true, force: true}); } catch (e) { /* in use */ } process.exit(0); }, 1500); }
})().catch(e => { console.error(e); dropLock(); process.exit(1); });
