// Tests for modules/pid-trace.js (line tracing, 27 Dec 2026). Run from the platform folder or anywhere:
//   node tests/run_trace_tests.js
// Needs: tests/fixtures/trace/* (made by tools/make_trace_fixtures.py), lib/pdf.min.js (for the PDFs), index.html (tag finder and tag classes).
// Writes: tests/js_trace.json (results), tests/trace_inputs.json (exact inputs of every vector graph step, for tests/trace_check.py).
'use strict';
const fs = require('fs');
const path = require('path');

const HERE = __dirname, ROOT = path.join(HERE, '..');
const TR = require(path.join(ROOT, 'modules', 'pid-trace.js'));
const html = fs.readFileSync(path.join(ROOT, 'index.html'), 'utf8');
const CORE = new Function(html.split('// ==CORE START==')[1].split('// ==CORE END==')[0] + '\nreturn CORE;')();
const FX = path.join(HERE, 'fixtures', 'trace'), SAMP = path.join(HERE, 'samples');
const fx = JSON.parse(fs.readFileSync(path.join(FX, 'synthetic.json'), 'utf8'));

// the planner's own tag finder and tag classes, exactly as the integration will pass them
const findTags = CORE.IMP.findTagsInText;
const classify = t => { const c = CORE.PID.classifyTag(t); if (!c || c.kind === 'equipment') return 'equipment'; return c.kind === 'instrument' ? 'instrument' : 'valve'; };
const withCls = tags => tags.map(t => Object.assign({}, t, {cls: t.type === 'line' ? 'line' : classify(t.tag)}));

let pass = 0, fail = 0;
function ok(cond, name, extra) { if (cond) pass++; else { fail++; console.log('FAIL:', name, extra !== undefined ? JSON.stringify(extra).slice(0, 600) : ''); } }

// ---------- scoring against the truth ----------
const key = (a, b) => [a, b].sort().join(' | ');
function score(res, truth, opts) {
  opts = opts || {};
  const proc = res.lines.filter(l => l.layer === 'process' && l.from_tag && l.to_tag);
  const pred = new Map(); proc.forEach(l => pred.set(key(l.from_tag, l.to_tag), l));
  const want = new Map(); truth.process.forEach(t => want.set(key(t.from, t.to), t));
  let tp = 0, dirOk = 0, viaOk = 0; const fp = [], fn = [];
  pred.forEach((l, k) => { if (want.has(k)) { tp++; const t = want.get(k); if (l.flow === 'forward' && l.from_tag === t.from && l.to_tag === t.to) dirOk++; if (JSON.stringify(l.via) === JSON.stringify(t.via)) viaOk++; } else fp.push(l.from_tag + '->' + l.to_tag); });
  want.forEach((t, k) => { if (!pred.has(k)) fn.push(t.from + '->' + t.to); });
  const sig = res.lines.filter(l => l.layer === 'signal' && l.from_tag && l.to_tag).map(l => key(l.from_tag, l.to_tag));
  const sigWant = truth.signal.map(t => key(t.from, t.to));
  const sigTp = sig.filter(k => sigWant.includes(k)).length;
  const battery = res.lines.some(l => l.layer === 'process' && ((l.from_tag === 'TK-102' && !l.to_tag) || (l.to_tag === 'TK-102' && !l.from_tag)));
  const endTol = opts.endTol || 3;
  const ends = (opts.ends || truth.open_ends_mm).filter(e => res.unconnected.some(u => Math.hypot(u.x - e[0], u.y - e[1]) <= endTol)).length;
  const bad = truth.must_not_connect.filter(([a, b]) => pred.has(key(a, b)));
  return {tp, fp: fp.length, fn: fn.length, precision: pred.size ? tp / pred.size : 0, recall: tp / want.size, direction_ok: tp ? dirOk / tp : 0, via_ok: tp ? viaOk / tp : 0,
    signal_precision: sig.length ? sigTp / sig.length : 0, signal_recall: sigTp / sigWant.length, battery_line: battery, open_ends_found: ends + ' of ' + (opts.ends || truth.open_ends_mm).length,
    extra_open_ends: res.unconnected.length - ends, wrong_links: bad.map(x => x.join('-')), false_pos: fp, missed: fn};
}
const r3 = v => Math.round(v * 1000) / 1000;
const brief = res => ({lines: res.lines.map(l => ({from: l.from_tag, to: l.to_tag, via: l.via, branches: l.branches, flow: l.flow, layer: l.layer, line_no: l.line_no, confidence: l.confidence})),
  unconnected: res.unconnected.map(u => [r3(u.x), r3(u.y), u.layer]), stats: {symbols: res.stats.symbols, arrows: res.stats.arrows, arrows_used: res.stats.arrows_used, dots: res.stats.dots,
    t_junctions: res.stats.t_junctions, crossings_joined: res.stats.crossings_joined, crossings_ignored: res.stats.crossings_ignored, title_block: res.stats.title_block, tags_in_title_block: res.stats.tags_in_title_block}});
const slimSegs = segs => segs.map(s => {
  const o = {x1: s.x1, y1: s.y1, x2: s.x2, y2: s.y2, shape: s.shape === undefined ? null : s.shape};
  if (s.filled) o.filled = true; if (s.stroked !== undefined) o.stroked = !!s.stroked; if (s.dashed) o.dashed = true; if (s.layer) o.layer = s.layer; if (s.circle) o.circle = s.circle; if (s.openCurve) o.openCurve = true;
  return o;
});

// alt: what the built-in classifier says when the given one says equipment (used by the symbol-size rule)
const slimTag = t => ({tag: t.tag, type: t.type, cls: t.cls, alt: t.cls === 'equipment' ? TR.defaultClassify(String(t.tag).trim().toUpperCase()) : undefined, x: t.x, y: t.y, w: t.w, h: t.h});

// run twice in this process too: results must be identical
function twice(name, f) {
  const a = f(), b = f();
  ok(JSON.stringify(brief(a)) === JSON.stringify(brief(b)), name + ': two runs give identical results');
  return a;
}

const OUT = {}, INPUTS = [];
function vectorCase(name, segs, tags, opts) {
  const res = twice(name, () => TR.traceVector(segs, tags, opts));
  INPUTS.push({name, segments: slimSegs(segs), tags: tags.map(slimTag), opts: {dots: opts.dots || [], arrows: opts.arrows || [], textBoxes: opts.textBoxes || [], snapTol: opts.snapTol, signalTol: opts.signalTol, confScale: opts.confScale}});
  OUT[name] = {result: brief(res)};
  return res;
}

(async () => {
  const t0 = Date.now();
  const truth = fx.truth;

  // ---------- 1. synthetic drawing, reference geometry (JSON) ----------
  const jsonTags = withCls(TR.tagsFromTexts(fx.texts.map(t => ({str: t.str, x: t.x - t.w / 2, y: t.y - 0.3 * t.h, w: t.w, h: t.h})), {findTags}));
  const rJ = vectorCase('synthetic.json', fx.segments, jsonTags, {});
  const sJ = score(rJ, truth); OUT['synthetic.json'].score = sJ;

  // ---------- 2. the same drawing read from DXF ----------
  const dxf = TR.segmentsFromDxf(fs.readFileSync(path.join(FX, 'synthetic.dxf'), 'utf8'));
  ok(!dxf.error && dxf.segments.length > 300, 'DXF reader: segments read', dxf.error || dxf.segments.length);
  ok(dxf.counts.ARC === 3 && dxf.counts.SOLID === 13 && dxf.counts.INSERT === 3 && dxf.counts.POLYLINE === 1 && dxf.counts.CIRCLE === 10, 'DXF reader: ARC (block + top level), SOLID, INSERT, POLYLINE, CIRCLE all read', dxf.counts);
  // geometry check: total line length of the DXF equals the reference geometry
  const totLen = segs => segs.reduce((s, q) => s + Math.hypot(q.x2 - q.x1, q.y2 - q.y1), 0);
  ok(Math.abs(totLen(dxf.segments) - totLen(fx.segments)) < 1e-6 * totLen(fx.segments), 'DXF reader: total drawn length equals the reference (INSERT rotation/scale, bulge, ARC chords)', [totLen(dxf.segments), totLen(fx.segments)]);
  ok(dxf.segments.filter(s => s.dashed).length === fx.segments.filter(s => s.dashed).length, 'DXF reader: dashed signal lines found through the layer linetype');
  const dxfTags = withCls(TR.tagsFromTexts(dxf.texts, {findTags}));
  const rD = vectorCase('synthetic.dxf', dxf.segments, dxfTags, {});
  const sD = score(rD, truth); OUT['synthetic.dxf'].score = sD;

  // ---------- 3. the same drawing read from PDF with pdf.js ----------
  let pdfjs = null;
  try { globalThis.window = globalThis; pdfjs = require(path.join(ROOT, 'lib', 'pdf.min.js')); require(path.join(ROOT, 'lib', 'pdf.worker.min.js')); } catch (e) { console.log('info: pdf.js could not run in node:', e.message); }
  const pdfPage = async (file, pn, scaleBack) => {
    const doc = await pdfjs.getDocument({data: new Uint8Array(fs.readFileSync(file)), isEvalSupported: false, verbosity: 0}).promise;
    const page = await doc.getPage(pn), ol = await page.getOperatorList(), tc = await page.getTextContent();
    const k = scaleBack || 1, M = [1 / k, 0, 0, 1 / k, 0, 0];
    const vec = TR.segmentsFromPdfOps(ol, {OPS: pdfjs.OPS, transform: M});
    const texts = tc.items.filter(it => it.str && it.str.trim()).map(it => ({str: it.str, x: it.transform[4] / k, y: it.transform[5] / k, w: it.width / k, h: Math.hypot(it.transform[2], it.transform[3]) / k}));
    return {vec, texts, pages: doc.numPages, view: page.view};
  };
  let rP = null;
  if (pdfjs) {
    const pg = await pdfPage(path.join(FX, 'synthetic.pdf'), 1, fx.pdf_scale);
    ok(Math.abs(totLen(pg.vec.segments) - totLen(fx.segments)) < 0.01 * totLen(fx.segments), 'PDF reader: total drawn length within 1 % of the reference (circles are Bezier curves in the PDF)', [totLen(pg.vec.segments), totLen(fx.segments)]);
    ok(pg.vec.segments.filter(s => s.dashed).length === fx.segments.filter(s => s.dashed).length, 'PDF reader: dashed lines found through setDash');
    const pdfTags = withCls(TR.tagsFromTexts(pg.texts, {findTags}));
    rP = vectorCase('synthetic.pdf', pg.vec.segments, pdfTags, {});
    OUT['synthetic.pdf'].score = score(rP, truth);
  } else ok(false, 'pdf.js runs in node');

  // ---------- 4. raster copies (noise + 1 and 2 degree skew) ----------
  const readPgm = f => { const b = fs.readFileSync(f); const head = b.slice(0, 40).toString('latin1').split(/\s+/); const w = +head[1], h = +head[2]; const off = b.length - w * h; return {width: w, height: h, data: new Uint8Array(b.buffer, b.byteOffset + off, w * h)}; };
  const rasterRes = {};
  for (const rv of fx.raster) {
    const img = readPgm(path.join(FX, rv.name + '.pgm'));
    const texts = rv.words.map(w => ({str: w.str, x: w.x - w.w / 2, y: w.y + 0.3 * w.h, w: w.w, h: w.h}));
    const tags = withCls(TR.tagsFromTexts(texts, {findTags, yDown: true}));
    const words = rv.words.map(w => ({x: w.x, y: w.y, w: w.w, h: w.h}));
    const run = () => TR.traceRaster(img, tags, {textBoxes: words, classify});
    const a = run(), b = run();
    ok(JSON.stringify(brief(a)) === JSON.stringify(brief(b)), rv.name + ': two runs give identical results');
    // tags were given in picture pixels with y down; the truth is in tag names, so the same scoring applies (ends in pixels)
    const sc = score(a, truth, {ends: rv.open_ends_px, endTol: 3 * rv.px_per_mm});
    OUT[rv.name] = {result: brief(a), score: sc, raster: a.raster};
    INPUTS.push({name: rv.name, segments: slimSegs(a.input.segments), tags: a.input.tags.map(slimTag), opts: {dots: a.input.dots, arrows: a.input.arrows, textBoxes: [], snapTol: a.input.opts.snapTol, signalTol: a.input.opts.signalTol, confScale: a.input.opts.confScale, ignoreLayers: null}});
    rasterRes[rv.name] = a;
  }

  // ---------- 5. assertions on the synthetic drawing ----------
  for (const [name, s] of [['synthetic.json', sJ], ['synthetic.dxf', sD]].concat(rP ? [['synthetic.pdf', OUT['synthetic.pdf'].score]] : [])) {
    ok(s.precision === 1 && s.recall === 1, name + ': all 11 process connections found, none extra', s);
    ok(s.direction_ok === 1, name + ': every flow direction from the arrows is right', s);
    ok(s.via_ok === 1, name + ': inline items (via) right, in order, incl. the untagged valve', s);
    ok(s.signal_precision === 1 && s.signal_recall === 1, name + ': both dashed signal links found', s);
    ok(s.battery_line && s.open_ends_found === '1 of 1' && s.extra_open_ends === 0, name + ': battery-limit line and its open end found, no other loose ends', s);
    ok(!s.wrong_links.length, name + ': crossings without a dot do NOT connect (K-101/C-101 stay apart from E-101/V-101)', s.wrong_links);
  }
  for (const [name, r] of [['synthetic.json', rJ], ['synthetic.dxf', rD]].concat(rP ? [['synthetic.pdf', rP]] : [])) {
    ok(r.stats.crossings_joined === 1 && r.stats.crossings_ignored === 2, name + ': 1 crossing joined (dot), 2 kept apart', r.stats);
    ok(r.stats.tags_in_title_block.join() === 'A-1001' && !r.symbols.some(s => s.tag === 'A-1001'), name + ': title-block number A-1001 ignored', r.stats.tags_in_title_block);
    const l1 = r.lines.find(l => l.from_tag === 'TK-101'), l2 = r.lines.find(l => l.from_tag === 'P-101' && l.to_tag === 'E-101');
    ok(l1 && l1.line_no === '50-PW-201' && l2 && l2.line_no === '80-CW-101-A1', name + ': line numbers beside pipes assigned', [l1 && l1.line_no, l2 && l2.line_no]);
    ok(l2 && l2.branches.join() === 'FT-101', name + ': FT-101 on a tap is a branch, not an inline item', l2 && l2.branches);
    ok(!r.lines.some(l => l.from_tag === 'P-101' && l.to_tag === 'P-101'), name + ': the underline under the P-101 label is ignored');
  }

  // ---------- 6. review rows (integration hook) ----------
  const rows = TR.toReviewRows(rJ, {source: 'synthetic.json', bounds: {minX: 0, minY: 0, maxX: 420, maxY: 297}});
  ok(rows.length === rJ.lines.length && rows.filter(r => r.place === 'line').length === 12 && rows.every(r => r.x_frac >= 0 && r.x_frac <= 1 && r.y_frac >= 0 && r.y_frac <= 1), 'review rows: one row per proposal, process lines as place "line", positions as page fractions', rows.length);
  ok(rows.find(r => r.from_tag === 'TK-101').tag === '50-PW-201' && rows.find(r => r.from_tag === 'E-101').tag.startsWith('NEW-'), 'review rows: line number used as row tag, NEW-n when none');

  // ---------- 7. the sample files ----------
  const samples = {};
  const lay = TR.segmentsFromDxf(fs.readFileSync(path.join(SAMP, 'layout.dxf'), 'utf8'));
  const layTags = withCls(TR.tagsFromTexts(lay.texts, {findTags}));
  const rLay = vectorCase('layout.dxf', lay.segments, layTags, {});
  samples['layout.dxf'] = {segments: lay.segments.length, texts: lay.texts.length, tags: layTags.length, lines: rLay.lines.length, frames_removed: rLay.stats.frames_removed, symbols: rLay.stats.symbols, unconnected: rLay.unconnected.length};
  ok(rLay.lines.length === 0, 'sample layout.dxf (a floor plan, no pipes): no lines proposed; the 4 room outlines are frames, not symbols', samples['layout.dxf']);
  if (pdfjs) {
    for (const [f, pages] of [['layout.pdf', [1, 2]], ['system_diagram.pdf', [1]], ['pump_diagram.pdf', [1, 2]]]) {
      for (const pn of pages) {
        const pg = await pdfPage(path.join(SAMP, f), pn, 1);
        const tags = withCls(TR.tagsFromTexts(pg.texts, {findTags}));
        const name = f + ' p' + pn;
        const r = vectorCase(name, pg.vec.segments, tags, {});
        samples[name] = {segments: pg.vec.segments.length, tags: tags.map(t => t.tag), lines: r.lines.map(l => l.from_tag + ' -> ' + l.to_tag + (l.via.length ? ' via ' + l.via.join(',') : '') + ' [' + l.flow + ', ' + l.confidence + ']'), unconnected: r.unconnected.length, frames_removed: r.stats.frames_removed};
      }
    }
    const sd = samples['system_diagram.pdf p1'].lines.map(s => s.split(' [')[0]).sort();
    ok(JSON.stringify(sd) === JSON.stringify(['C-101 -> E-102', 'C-101 -> P-101', 'E-102 -> V-777']), 'sample system_diagram.pdf: C-101-E-102, C-101-P-101, E-102-V-777 (no arrows: direction unknown)', samples['system_diagram.pdf p1']);
    ok(samples['layout.pdf p1'].lines.length === 0, 'sample layout.pdf: floor plan, no lines proposed', samples['layout.pdf p1']);
  }

  // ---------- report ----------
  const table = ['synthetic.json', 'synthetic.dxf', 'synthetic.pdf'].concat(fx.raster.map(r => r.name)).filter(n => OUT[n]).map(n => {
    const s = OUT[n].score;
    return {case: n, precision: r3(s.precision), recall: r3(s.recall), direction_ok: r3(s.direction_ok), via_ok: r3(s.via_ok), signal_P: r3(s.signal_precision), signal_R: r3(s.signal_recall), battery: s.battery_line, open_ends: s.open_ends_found, extra_open_ends: s.extra_open_ends, wrong_links: s.wrong_links.join(' '), false_pos: s.false_pos.join(' '), missed: s.missed.join(' ')};
  });
  console.table(table.map(t => ({case: t.case, P: t.precision, R: t.recall, dir: t.direction_ok, via: t.via_ok, sigP: t.signal_P, sigR: t.signal_R, battery: t.battery, ends: t.open_ends, extraEnds: t.extra_open_ends})));
  table.forEach(t => { if (t.false_pos || t.missed) console.log(t.case, '| false:', t.false_pos || '-', '| missed:', t.missed || '-'); });
  fx.raster.forEach(r => console.log(r.name, 'raster stats:', JSON.stringify(OUT[r.name].raster)));
  console.log('samples:'); Object.keys(samples).forEach(k => console.log(' ', k, JSON.stringify(samples[k])));
  fs.writeFileSync(path.join(HERE, 'js_trace.json'), JSON.stringify({version: TR.VERSION, table, cases: OUT, samples}, (k, v) => k === 'ms' || k === 'timing' ? undefined : v, 1));
  fs.writeFileSync(path.join(HERE, 'trace_inputs.json'), JSON.stringify({version: TR.VERSION, cases: INPUTS}));
  console.log('\n' + pass + ' passed, ' + fail + ' failed (' + ((Date.now() - t0) / 1000).toFixed(1) + ' s)');
  process.exit(fail ? 1 : 0);
})().catch(e => { console.error(e); process.exit(2); });
