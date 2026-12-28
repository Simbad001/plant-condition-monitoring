/* pid-trace.js - pipe and signal line tracing for the plant layout planner (27 Dec 2026).
 *
 * Plain JavaScript, no packages. Browser: window.PCM_TRACE. Node: module.exports.
 * Everything returned is a PROPOSAL for the review list. Nothing here changes a project.
 *
 * Main calls (details in docs/trace.md):
 *   segmentsFromDxf(dxfText)                -> {segments, texts, counts, notes, bounds, units}
 *   segmentsFromPdfOps(operatorList, opts)  -> {segments, counts, notes}   (pdf.js 3.11 getOperatorList output)
 *   tagsFromTexts(texts, opts)              -> [{tag, type, x, y, w, h}]   (x, y = centre of the text box)
 *   traceVector(segments, tags, opts)       -> {lines, unconnected, symbols, stats, tolerances, notes}
 *   traceRaster(imageData, tags, opts)      -> same as traceVector, plus raster stats
 *   toReviewRows(result, opts)              -> rows for the existing review list (place 'line')
 *
 * Coordinates: segments, tags, dots and arrows must all use the same drawing units and the same axes.
 * Segment: {x1, y1, x2, y2, shape?, filled?, dashed?, layer?, circle?}
 *   shape  = id shared by all pieces of one closed outline or one block insert (a symbol). null/undefined = open line (pipe candidate).
 *   filled = the outline is painted filled (arrowheads, junction dots).
 *   dashed = drawn dashed (signal line).
 *   circle = [cx, cy, r] when the shape is a plain circle (used to find junction dots).
 */
(function (root, factory) {
  var api = factory();
  if (typeof module === 'object' && module.exports) module.exports = api;
  if (typeof window !== 'undefined') window.PCM_TRACE = api;
})(this, function () {
'use strict';

const VERSION = '1.0 (27 Dec 2026)';
// All tolerances are fractions of the drawing diagonal D (bounding box of all line work), so they scale
// with any unit (mm, m, PDF points, pixels). Reasons are given in docs/trace.md.
const DEF = {
  snapFrac: 0.003,    // ends closer than this are one point (0.003 D = 1.5 mm on an A3 sheet)
  arrowFrac: 0.025,   // an arrowhead is at most this long
  dotFrac: 0.008,     // a junction dot is at most this wide
  labelFrac: 0.04,    // a tag label belongs to a symbol at most this far away
  partFrac: 0.03,     // an untagged symbol hanging on a stub shorter than this is part of its neighbour (actuator, motor)
  borderFrac: 0.9,    // a closed outline this wide and high (relative to the extent) is the sheet border
  titleMaxFrac: 0.4,  // a title block covers at most this share of the border area
  frameMinShapes: 2,  // a closed outline holding this many other outlines is an area frame (room, package), not a symbol
  frameMinTags: 3,    // ... or holding this many tag labels
  instMaxFrac: 0.055  // an instrument bubble or a valve with its actuator is at most this big; a bigger symbol with such a tag is equipment
};
const IGNORE_LAYERS = /(title|border|frame|defpoints|^dim)/i;
const hyp = Math.hypot;
const r4 = v => Math.round(v * 1e4) / 1e4;

// ---------------------------------------------------------------- tag classes
// Simple copy of the planner's tag letters (PID.classifyTag). The planner should pass opts.classify so both agree.
const EQUIP = new Set(['P', 'PU', 'K', 'CP', 'COMP', 'B', 'BL', 'FAN', 'AG', 'MX', 'E', 'HX', 'HE', 'AC', 'CT', 'H', 'V', 'D', 'R', 'T', 'TK', 'F', 'FL', 'M', 'MOT', 'GB', 'TR', 'VFD', 'SWG', 'PLC', 'AF', 'FS', 'AIR', 'C']);
const VALVE_RE = /^(NRV|CHV|CKV|NR|PSV|PRV|TSV|SRV|RV|PSE|TRV|XV|SDV|ESDV|BDV|UV|HV|BV|GV|STR|STN|FLT|YS|TCV)$/;
const CV_RE = /^[ADFLPTSWH]D?C?V$/;
const ISA_FN = new Set('ABCEGHIKLMNOPRSTUVWXYZ'.split(''));
const ISA_MOD = new Set('DFQSKJ'.split(''));
// -> 'equipment' | 'valve' | 'instrument'   (valves and instruments may sit inline on a pipe)
function defaultClassify(tag) {
  const m = String(tag || '').toUpperCase().match(/^([A-Z]{1,6})[-_ ]?\d/);
  if (!m) return 'equipment';
  const L = m[1];
  if (VALVE_RE.test(L) || CV_RE.test(L)) return 'valve';
  if (EQUIP.has(L)) return 'equipment';
  if (L.length >= 2) {
    const i = L.length > 2 && ISA_MOD.has(L[1]) ? 2 : 1;
    const fn = L.slice(i).split('');
    if (fn.length && fn.every(c => ISA_FN.has(c))) return 'instrument';
  }
  return 'equipment';
}
const LINE_NO_TEST = /^(?:\d{1,2}(?:[.,]\d{1,2})?\s?(?:"|in)|DN\s?\d{2,4}|\d{2,4})-[A-Z]{1,4}-\d{2,5}/i;

// ---------------------------------------------------------------- small helpers
function UF(n) { this.p = new Int32Array(n); for (let i = 0; i < n; i++) this.p[i] = i; }
UF.prototype.f = function (a) { const p = this.p; while (p[a] !== a) { p[a] = p[p[a]]; a = p[a]; } return a; };
UF.prototype.u = function (a, b) { a = this.f(a); b = this.f(b); if (a === b) return; if (a < b) this.p[b] = a; else this.p[a] = b; };

function Grid(cell) { this.c = cell; this.m = new Map(); this.big = []; }
Grid.prototype.put = function (ix, iy, id) { const k = ix + ',' + iy; let a = this.m.get(k); if (!a) this.m.set(k, a = []); a.push(id); };
Grid.prototype.addBox = function (id, x0, y0, x1, y1) {
  const c = this.c, a = Math.floor(x0 / c), b = Math.floor(x1 / c), d = Math.floor(y0 / c), e = Math.floor(y1 / c);
  if ((b - a + 1) * (e - d + 1) > 40000) { this.big.push(id); return; }
  for (let ix = a; ix <= b; ix++) for (let iy = d; iy <= e; iy++) this.put(ix, iy, id);
};
Grid.prototype.addSeg = function (id, s, pad) {
  const c = this.c, len = hyp(s.x2 - s.x1, s.y2 - s.y1), n = Math.max(1, Math.ceil(len / (c * 0.5))), pc = Math.max(1, Math.ceil(pad / c)), seen = new Set();
  for (let k = 0; k <= n; k++) {
    const ix = Math.floor((s.x1 + (s.x2 - s.x1) * k / n) / c), iy = Math.floor((s.y1 + (s.y2 - s.y1) * k / n) / c);
    for (let dx = -pc; dx <= pc; dx++) for (let dy = -pc; dy <= pc; dy++) { const key = (ix + dx) + ',' + (iy + dy); if (seen.has(key)) continue; seen.add(key); this.put(ix + dx, iy + dy, id); }
  }
};
Grid.prototype.query = function (x0, y0, x1, y1) {
  const c = this.c, a = Math.floor(x0 / c), b = Math.floor(x1 / c), d = Math.floor(y0 / c), e = Math.floor(y1 / c), out = new Set(this.big);
  if ((b - a + 1) * (e - d + 1) > 40000) { this.m.forEach(arr => arr.forEach(i => out.add(i))); }
  else for (let ix = a; ix <= b; ix++) for (let iy = d; iy <= e; iy++) { const arr = this.m.get(ix + ',' + iy); if (arr) for (const i of arr) out.add(i); }
  return Array.from(out).sort((p, q) => p - q);
};

function segPoint(s, px, py) {
  const dx = s.x2 - s.x1, dy = s.y2 - s.y1, L2 = dx * dx + dy * dy;
  const t = L2 > 0 ? ((px - s.x1) * dx + (py - s.y1) * dy) / L2 : 0;
  const tc = t < 0 ? 0 : t > 1 ? 1 : t;
  return {d: hyp(s.x1 + tc * dx - px, s.y1 + tc * dy - py), t};
}
function segCross(a, b) {
  const rx = a.x2 - a.x1, ry = a.y2 - a.y1, sx = b.x2 - b.x1, sy = b.y2 - b.y1, den = rx * sy - ry * sx;
  if (Math.abs(den) <= 1e-12 * (hyp(rx, ry) * hyp(sx, sy) || 1)) return null;
  const qx = b.x1 - a.x1, qy = b.y1 - a.y1;
  const t = (qx * sy - qy * sx) / den, u = (qx * ry - qy * rx) / den;
  return {t, u, x: a.x1 + t * rx, y: a.y1 + t * ry};
}
function boxGap(a, b) { // gap between two boxes (0 if they overlap)
  const dx = Math.max(a.minX - b.maxX, 0, b.minX - a.maxX), dy = Math.max(a.minY - b.maxY, 0, b.minY - a.maxY);
  return hyp(dx, dy);
}
function inBox(b, x, y, pad) { return x >= b.minX - pad && x <= b.maxX + pad && y >= b.minY - pad && y <= b.maxY + pad; }
function clipT(p, b) { // Liang-Barsky: parameter range of segment p inside box b, or null
  let t0 = 0, t1 = 1;
  const dx = p.x2 - p.x1, dy = p.y2 - p.y1, P = [-dx, dx, -dy, dy], Q = [p.x1 - b.minX, b.maxX - p.x1, p.y1 - b.minY, b.maxY - p.y1];
  for (let k = 0; k < 4; k++) {
    if (P[k] === 0) { if (Q[k] < 0) return null; continue; }
    const r = Q[k] / P[k];
    if (P[k] < 0) { if (r > t1) return null; if (r > t0) t0 = r; } else { if (r < t0) return null; if (r < t1) t1 = r; }
  }
  return [t0, t1];
}
// binary heap ordered by (dist, node) so ties always break the same way
function Heap() { this.a = []; }
Heap.prototype.less = function (x, y) { return x[0] < y[0] || (x[0] === y[0] && x[1] < y[1]); };
Heap.prototype.push = function (v) { const a = this.a; a.push(v); let i = a.length - 1; while (i > 0) { const p = (i - 1) >> 1; if (this.less(a[i], a[p])) { [a[i], a[p]] = [a[p], a[i]]; i = p; } else break; } };
Heap.prototype.pop = function () {
  const a = this.a, top = a[0], last = a.pop();
  if (a.length) { a[0] = last; let i = 0; for (;;) { const l = 2 * i + 1, r = l + 1; let m = i; if (l < a.length && this.less(a[l], a[m])) m = l; if (r < a.length && this.less(a[r], a[m])) m = r; if (m === i) break; [a[i], a[m]] = [a[m], a[i]]; i = m; } }
  return top;
};

// ---------------------------------------------------------------- symbols drawn as loose lines
// Many PDF exports draw every symbol as separate strokes (no closed path, no block). Such a symbol still forms a small
// closed loop of lines: a valve bow tie, a pump circle drawn as short pieces, an instrument bubble, a vessel outline.
// A pipe almost never closes a loop this small. So: every open, solid line that lies on a closed loop whose box is at
// most smallFrac x D is an outline. Bigger loops (up to bigFrac x D) count only if at least curveShare of their length
// is made of curves (drawn as PDF curves, or as many short chords: dished heads, round vessels); pipes are long and straight.
// A big loop that runs for more than sharedMax of its length along outlines found before is a pipe loop around a
// symbol (e.g. a bypass around an exchanger), not an outline.
// Short strokes lying fully inside such an outline (an X in an exchanger, tray marks, a pump triangle) belong to it.
// The loop pieces get a shared shape id 'L<n>', so the rest of the tracer treats them like a closed outline.
const LOOSE = {smallFrac: 0.04, bigFrac: 0.25, curvePiece: 0.006, curveShare: 0.3, sharedMax: 0.2};
function looseLineShapes(S, tol, D) {
  // open lines, and open curves (a PDF curve that is not closed, e.g. one dished head of a vessel drawn as its own stroke)
  const idx = []; S.forEach((s, i) => { if ((s.shape === null || s.openCurve) && !s.dead && !s.dashed && hyp(s.x2 - s.x1, s.y2 - s.y1) > 1e-9 * D) idx.push(i); });
  if (idx.length < 3 || idx.length > 60000) return 0;
  // split at T-junctions (an end on another line's middle), then snap ends into nodes
  const g = new Grid(Math.max(2 * tol, D / 512));
  idx.forEach(i => g.addSeg(i, S[i], tol));
  const cuts = new Map();
  idx.forEach(j => { const s = S[j]; [[s.x1, s.y1], [s.x2, s.y2]].forEach(E => g.query(E[0] - tol, E[1] - tol, E[0] + tol, E[1] + tol).forEach(i => {
    if (i === j) return; const h = S[i], L = hyp(h.x2 - h.x1, h.y2 - h.y1), r = segPoint(h, E[0], E[1]);
    if (r.d <= tol && r.t * L > tol && (1 - r.t) * L > tol) { if (!cuts.has(i)) cuts.set(i, []); cuts.get(i).push(r.t); } })); });
  const pcs = []; // [x1, y1, x2, y2, source index]
  idx.forEach(i => { const s = S[i], ts = [0].concat((cuts.get(i) || []).sort((a, b) => a - b), [1]);
    for (let k = 0; k + 1 < ts.length; k++) if (ts[k + 1] - ts[k] > 1e-9) pcs.push([s.x1 + ts[k] * (s.x2 - s.x1), s.y1 + ts[k] * (s.y2 - s.y1), s.x1 + ts[k + 1] * (s.x2 - s.x1), s.y1 + ts[k + 1] * (s.y2 - s.y1), i]); });
  const q = Math.max(tol, 1e-12), nodeAt = new Map(), nodes = [];
  const gn = new Grid(Math.max(tol, D / 4096));
  const node = (x, y) => { // nearest existing node within tol, else a new one
    let best = -1, bd = Infinity;
    gn.query(x - q, y - q, x + q, y + q).forEach(n => { const d = hyp(nodes[n][0] - x, nodes[n][1] - y); if (d <= q && d < bd) { bd = d; best = n; } });
    if (best >= 0) return best;
    nodes.push([x, y]); gn.addBox(nodes.length - 1, x, y, x, y); return nodes.length - 1;
  };
  const edges = [], adj = [];
  pcs.forEach(p => { const a = node(p[0], p[1]), b = node(p[2], p[3]); if (a === b) return; const e = {a, b, len: hyp(p[2] - p[0], p[3] - p[1]), src: p[4], on: false}; edges.push(e); });
  nodes.forEach((n, k) => { adj[k] = []; });
  edges.forEach((e, k) => { adj[e.a].push(k); adj[e.b].push(k); });
  const small = LOOSE.smallFrac * D, big = LOOSE.bigFrac * D, cp = LOOSE.curvePiece * D;
  // curve pieces: short chords, PDF curves, or chords that meet the next one at a slight bend (3-35 degrees) like a polyline arc
  edges.forEach(e => { e.curve = e.len <= cp || !!S[e.src].openCurve; });
  adj.forEach((ks, nd) => { if (ks.length !== 2) return; const v = ks.map(k => { const e = edges[k], o = e.a === nd ? e.b : e.a; return [(nodes[o][0] - nodes[nd][0]) / e.len, (nodes[o][1] - nodes[nd][1]) / e.len]; });
    const turn = 180 - Math.acos(Math.max(-1, Math.min(1, v[0][0] * v[1][0] + v[0][1] * v[1][1]))) * 180 / Math.PI;
    if (turn >= 3 && turn <= 35 && edges[ks[0]].len <= 4 * cp && edges[ks[1]].len <= 4 * cp) { edges[ks[0]].curve = true; edges[ks[1]].curve = true; } });
  // shortest way back from b to a without edge k, inside a box of side lim around the edge, path length at most 4 lim
  function loopOf(k, lim) {
    const e = edges[k], ax = nodes[e.a][0], ay = nodes[e.a][1];
    const box = {minX: ax - lim, maxX: ax + lim, minY: ay - lim, maxY: ay + lim};
    const dist = new Map([[e.b, 0]]), prev = new Map(), h = new Heap(); h.push([0, e.b]);
    while (h.a.length) {
      const [d, u] = h.pop(); if (d > dist.get(u)) continue; if (u === e.a) break; if (d > 4 * lim) return null;
      for (const ek of adj[u]) { if (ek === k) continue; const f = edges[ek], v = f.a === u ? f.b : f.a; if (!inBox(box, nodes[v][0], nodes[v][1], 0)) continue;
        const nd = d + f.len; if (!dist.has(v) || nd < dist.get(v)) { dist.set(v, nd); prev.set(v, ek); h.push([nd, v]); } }
    }
    if (!dist.has(e.a)) return null;
    const loop = [k]; let v = e.a; while (v !== e.b) { const ek = prev.get(v); loop.push(ek); const f = edges[ek]; v = f.a === v ? f.b : f.a; }
    let x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity, tot = 0, cur = 0, shared = 0;
    loop.forEach(ek => { const f = edges[ek]; [f.a, f.b].forEach(n => { x0 = Math.min(x0, nodes[n][0]); x1 = Math.max(x1, nodes[n][0]); y0 = Math.min(y0, nodes[n][1]); y1 = Math.max(y1, nodes[n][1]); }); tot += f.len; if (f.curve) cur += f.len; if (f.on) shared += f.len; });
    return {loop, side: Math.max(x1 - x0, y1 - y0), curve: tot ? cur / tot : 0, shared: tot ? shared / tot : 0, box: {minX: x0, minY: y0, maxX: x1, maxY: y1}};
  }
  const loops = [];
  edges.forEach((e, k) => { if (e.on || e.len > small) return; const r = loopOf(k, small); if (r && r.side <= small) { r.loop.forEach(ek => { edges[ek].on = true; }); loops.push(r); } });
  edges.forEach((e, k) => { if (e.on || !e.curve) return; const r = loopOf(k, big); if (r && r.side <= big && r.curve >= LOOSE.curveShare && r.shared <= LOOSE.sharedMax) { r.loop.forEach(ek => { edges[ek].on = true; }); loops.push(r); } });
  if (!loops.length) return 0;
  // loops sharing a node are one outline
  const uf = new UF(nodes.length);
  edges.forEach(e => { if (e.on) uf.u(e.a, e.b); });
  // a drawn line becomes outline only if (nearly) all of it lies on loops: a long pipe that merely touches a small loop stays a pipe
  const srcRoot = new Map(), onLen = new Map();
  edges.forEach(e => { if (e.on) onLen.set(e.src, (onLen.get(e.src) || 0) + e.len); });
  edges.forEach(e => { if (!e.on || srcRoot.has(e.src)) return; const s = S[e.src]; if (onLen.get(e.src) >= 0.8 * hyp(s.x2 - s.x1, s.y2 - s.y1)) srcRoot.set(e.src, uf.f(e.a)); });
  const boxOf = new Map();
  srcRoot.forEach((r, i) => { const s = S[i]; let b = boxOf.get(r); if (!b) boxOf.set(r, b = {minX: Infinity, minY: Infinity, maxX: -Infinity, maxY: -Infinity});
    b.minX = Math.min(b.minX, s.x1, s.x2); b.maxX = Math.max(b.maxX, s.x1, s.x2); b.minY = Math.min(b.minY, s.y1, s.y2); b.maxY = Math.max(b.maxY, s.y1, s.y2); });
  let n = 0;
  srcRoot.forEach((r, i) => { S[i].shape = 'L' + r; n++; });
  // short strokes fully inside an outline belong to it (decoration inside the symbol)
  const roots = Array.from(boxOf.keys()).filter(r => { const b = boxOf.get(r); return Math.max(b.maxX - b.minX, b.maxY - b.minY) <= big; }).sort((a, b) => a - b); // not the sheet border or a table
  idx.forEach(i => { const s = S[i]; if (s.shape !== null && !(s.openCurve && !/^L/.test(s.shape))) return;
    let best = -1, ba = Infinity;
    roots.forEach(r => { const b = boxOf.get(r), sh = Math.min(tol, 0.1 * Math.min(b.maxX - b.minX, b.maxY - b.minY)), bb = {minX: b.minX + sh, minY: b.minY + sh, maxX: b.maxX - sh, maxY: b.maxY - sh};
      if (inBox(bb, s.x1, s.y1, 0) && inBox(bb, s.x2, s.y2, 0)) { const a = (b.maxX - b.minX) * (b.maxY - b.minY); if (a < ba) { ba = a; best = r; } } });
    if (best >= 0) { s.shape = 'L' + best; n++; } });
  return n;
}

// ---------------------------------------------------------------- traceVector
function traceVector(input, tags, opts) {
  opts = Object.assign({}, opts || {});
  const notes = [];
  const segIn = Array.isArray(input) ? input : (input && input.segments) || [];
  const dotIn = [].concat(opts.dots || [], (input && !Array.isArray(input) && input.dots) || []);
  const arrowIn = [].concat(opts.arrows || [], (input && !Array.isArray(input) && input.arrows) || []);
  const ignoreLayers = opts.ignoreLayers === undefined ? IGNORE_LAYERS : opts.ignoreLayers;
  const classify = typeof opts.classify === 'function' ? opts.classify : defaultClassify;
  const confScale = Number.isFinite(opts.confScale) ? opts.confScale : 1;
  const stats = {segments_in: segIn.length, dropped_by_layer: 0, shapes: 0, symbols: 0, dots: 0, arrows: 0, arrows_used: 0, frames_removed: 0, border: 'none', title_block: false,
    tags_in_title_block: [], text_segments_removed: 0, pipe_segments: 0, signal_segments: 0, t_junctions: 0, crossings_joined: 0, crossings_ignored: 0, nodes: 0, edges: 0, runs: 0, parts_merged: 0};

  // 0. normalise; drop title/border/dimension layers
  const S = [];
  for (const s of segIn) {
    if (!s) continue;
    const x1 = +s.x1, y1 = +s.y1, x2 = +s.x2, y2 = +s.y2;
    if (![x1, y1, x2, y2].every(Number.isFinite)) continue;
    if (ignoreLayers && s.layer && ignoreLayers.test(String(s.layer))) { stats.dropped_by_layer++; continue; }
    S.push({x1, y1, x2, y2, shape: s.shape === undefined || s.shape === null || s.shape === '' ? null : String(s.shape), filled: !!s.filled, stroked: s.stroked === undefined ? !s.filled : !!s.stroked, dashed: !!s.dashed, layer: s.layer ? String(s.layer) : '', circle: s.circle || null, openCurve: !!s.openCurve, dead: false});
  }
  const dots0 = dotIn.filter(d => d && Number.isFinite(+d.x) && Number.isFinite(+d.y)).map(d => ({x: +d.x, y: +d.y, r: Math.abs(+d.r || 0)}));
  let minX = Infinity, minY = Infinity, maxX = -Infinity, maxY = -Infinity;
  const ext = (x, y) => { if (x < minX) minX = x; if (x > maxX) maxX = x; if (y < minY) minY = y; if (y > maxY) maxY = y; };
  S.forEach(s => { ext(s.x1, s.y1); ext(s.x2, s.y2); }); dots0.forEach(d => ext(d.x, d.y));
  const empty = {version: VERSION, lines: [], unconnected: [], symbols: [], stats, tolerances: {}, notes: ['No line work found.']};
  if (!S.length) return empty;
  const W = maxX - minX, H = maxY - minY, D = hyp(W, H) || 1;
  const tol = Number.isFinite(opts.snapTol) ? opts.snapTol : DEF.snapFrac * D;
  const sigTol = Math.max(tol, Number.isFinite(opts.signalTol) ? opts.signalTol : tol);
  const arrowMax = Number.isFinite(opts.arrowMax) ? opts.arrowMax : DEF.arrowFrac * D;
  const dotMax = Number.isFinite(opts.dotMax) ? opts.dotMax : DEF.dotFrac * D;
  const labelDist = Number.isFinite(opts.labelDist) ? opts.labelDist : DEF.labelFrac * D;
  const partLen = Number.isFinite(opts.partLen) ? opts.partLen : DEF.partFrac * D;
  const tolerances = {diagonal: r4(D), snap: r4(tol), signal_snap: r4(sigTol), arrow_max: r4(arrowMax), dot_max: r4(dotMax), label_dist: r4(labelDist), part_len: r4(partLen)};
  // 0b. symbols drawn as loose lines (many PDF exports and CAD drawings): small closed loops of open lines are outlines
  if (opts.looseSymbols !== false) { const n = looseLineShapes(S, tol, D); stats.loose_symbol_lines = n; }

  // tags
  const T = (tags || []).map((t, i) => {
    const tag = String(t.tag || t.text || '').trim().toUpperCase();
    const type = t.type || (LINE_NO_TEST.test(tag) ? 'line' : 'tag');
    const w = Math.abs(+t.w || 0), h = Math.abs(+t.h || 0);
    const cls = type === 'tag' ? (t.cls || classify(tag)) : 'line';
    return {i, tag, type, x: +t.x, y: +t.y, w, h, cls, alt: cls === 'equipment' ? defaultClassify(tag) : cls, box: {minX: +t.x - w / 2, maxX: +t.x + w / 2, minY: +t.y - h / 2, maxY: +t.y + h / 2}, ignored: false, sym: -1};
  }).filter(t => t.tag && Number.isFinite(t.x) && Number.isFinite(t.y));

  // 1. shapes (closed outlines, block inserts)
  const shapeMap = new Map(), shapes = [];
  S.forEach((s, i) => {
    if (s.shape === null) return;
    let sh = shapeMap.get(s.shape);
    if (!sh) { sh = {id: s.shape, idx: shapes.length, segs: [], minX: Infinity, minY: Infinity, maxX: -Infinity, maxY: -Infinity, filled: false, stroked: false, circleOnly: true, circle: null, kind: 'symbol'}; shapeMap.set(s.shape, sh); shapes.push(sh); }
    sh.segs.push(i);
    sh.minX = Math.min(sh.minX, s.x1, s.x2); sh.maxX = Math.max(sh.maxX, s.x1, s.x2); sh.minY = Math.min(sh.minY, s.y1, s.y2); sh.maxY = Math.max(sh.maxY, s.y1, s.y2);
    if (s.filled) sh.filled = true;
    if (s.stroked) sh.stroked = true;
    if (s.circle) sh.circle = s.circle; else sh.circleOnly = false;
  });
  stats.shapes = shapes.length;
  const q = tol * 0.1;
  shapes.forEach(sh => {
    const keys = new Map();
    sh.segs.forEach(i => { const s = S[i]; [[s.x1, s.y1], [s.x2, s.y2]].forEach(p => { const k = Math.floor(p[0] / q + 0.5) + ',' + Math.floor(p[1] / q + 0.5); if (!keys.has(k)) keys.set(k, p); }); });
    sh.verts = Array.from(keys.values());
    sh.w = sh.maxX - sh.minX; sh.h = sh.maxY - sh.minY;
  });
  // junction dots: small plain circles, or small filled round outlines
  const dots = dots0.slice();
  shapes.forEach(sh => {
    const big = Math.max(sh.w, sh.h), small = Math.min(sh.w, sh.h);
    const isCircleDot = sh.circleOnly && sh.circle && 2 * Math.abs(sh.circle[2]) <= dotMax;
    const isFilledDot = sh.filled && big <= dotMax && sh.verts.length >= 5 && big <= 1.6 * Math.max(small, 1e-12);
    if (isCircleDot || isFilledDot) { sh.kind = 'dot'; dots.push({x: (sh.minX + sh.maxX) / 2, y: (sh.minY + sh.maxY) / 2, r: big / 2}); }
  });
  // arrowheads: small filled triangles; the tip is the corner opposite the shortest side
  const arrows = [];
  const tri = shapes.filter(sh => sh.kind === 'symbol' && sh.verts.length === 3);
  tri.forEach(sh => {
    if (Math.max(sh.w, sh.h) > arrowMax || !(sh.filled || opts.unfilledArrows)) return;
    const v = sh.verts, L = [hyp(v[1][0] - v[2][0], v[1][1] - v[2][1]), hyp(v[0][0] - v[2][0], v[0][1] - v[2][1]), hyp(v[0][0] - v[1][0], v[0][1] - v[1][1])];
    const order = [0, 1, 2].sort((a, b) => L[a] - L[b] || a - b);
    if (L[order[0]] > 0.92 * L[order[1]]) return; // nearly equilateral: no clear tip
    const tip = v[order[0]], b1 = v[(order[0] + 1) % 3], b2 = v[(order[0] + 2) % 3];
    const touching = tri.some(o => o !== sh && o.verts.some(p => hyp(p[0] - tip[0], p[1] - tip[1]) <= tol)); // two triangles tip to tip = a valve
    if (touching) return;
    const bx = (b1[0] + b2[0]) / 2, by = (b1[1] + b2[1]) / 2, len = hyp(tip[0] - bx, tip[1] - by) || 1;
    sh.kind = 'arrow';
    arrows.push({x: (v[0][0] + v[1][0] + v[2][0]) / 3, y: (v[0][1] + v[1][1] + v[2][1]) / 3, dx: (tip[0] - bx) / len, dy: (tip[1] - by) / len, size: Math.max(sh.w, sh.h), src: 'triangle'});
  });
  arrowIn.forEach(a => { if (a && Number.isFinite(+a.x) && Number.isFinite(+a.y)) { const l = hyp(+a.dx, +a.dy) || 1; arrows.push({x: +a.x, y: +a.y, dx: +a.dx / l, dy: +a.dy / l, size: +a.size || arrowMax / 2, src: a.src || 'given'}); } });
  // large filled-only outlines are background panels, not symbols
  shapes.forEach(sh => { if (sh.kind === 'symbol' && sh.filled && !sh.stroked && Math.max(sh.w, sh.h) > 0.1 * D && opts.keepFilled !== true) sh.kind = 'fill'; });

  // 2. sheet border and title block
  let border = null;
  const live = () => shapes.filter(sh => sh.kind === 'symbol');
  let cand = null;
  live().forEach(sh => { if (sh.w >= DEF.borderFrac * W && sh.h >= DEF.borderFrac * H && (!cand || sh.w * sh.h > cand.w * cand.h)) cand = sh; });
  if (cand) { cand.kind = 'border'; border = {minX: cand.minX, minY: cand.minY, maxX: cand.maxX, maxY: cand.maxY}; stats.border = 'closed outline'; }
  if (!cand) { // a frame drawn as several pieces (two nested rectangles, zone ticks, loose lines): outlines lying in a thin strip along the sheet edges
    const band = 0.02 * D, side = {B: 0, T: 0, L: 0, R: 0}, strip = [];
    live().forEach(sh => {
      const inB = sh.maxY <= minY + band, inT = sh.minY >= maxY - band, inL = sh.maxX <= minX + band, inR = sh.minX >= maxX - band;
      if (!(inB || inT || inL || inR)) return;
      strip.push(sh);
      if (inB) side.B = Math.max(side.B, sh.w); if (inT) side.T = Math.max(side.T, sh.w); if (inL) side.L = Math.max(side.L, sh.h); if (inR) side.R = Math.max(side.R, sh.h);
    });
    const covered = (side.B >= 0.8 * W ? 1 : 0) + (side.T >= 0.8 * W ? 1 : 0) + (side.L >= 0.8 * H ? 1 : 0) + (side.R >= 0.8 * H ? 1 : 0);
    if (covered >= 3) { strip.forEach(sh => { sh.kind = 'border'; }); border = {minX, minY, maxX, maxY}; stats.border = 'outlines along the edges'; cand = strip[0]; }
  }
  if (!cand) {
    const side = {B: 0, T: 0, L: 0, R: 0}, onSide = [];
    S.forEach((s, i) => {
      if (s.shape !== null) return;
      const len = hyp(s.x2 - s.x1, s.y2 - s.y1);
      if (Math.abs(s.y2 - s.y1) <= tol) { if (Math.abs(s.y1 - minY) <= tol && Math.abs(s.y2 - minY) <= tol) { side.B += len; onSide.push(i); } else if (Math.abs(s.y1 - maxY) <= tol && Math.abs(s.y2 - maxY) <= tol) { side.T += len; onSide.push(i); } }
      else if (Math.abs(s.x2 - s.x1) <= tol) { if (Math.abs(s.x1 - minX) <= tol && Math.abs(s.x2 - minX) <= tol) { side.L += len; onSide.push(i); } else if (Math.abs(s.x1 - maxX) <= tol && Math.abs(s.x2 - maxX) <= tol) { side.R += len; onSide.push(i); } }
    });
    const covered = (side.B >= 0.5 * W ? 1 : 0) + (side.T >= 0.5 * W ? 1 : 0) + (side.L >= 0.5 * H ? 1 : 0) + (side.R >= 0.5 * H ? 1 : 0);
    if (covered >= 3 && W > 0 && H > 0) { border = {minX, minY, maxX, maxY}; onSide.forEach(i => { S[i].dead = true; }); stats.border = 'lines on the extent'; }
  }
  const titleRegions = [];
  if (border) {
    const m = Math.max(2 * tol, 0.01 * D), bArea = (border.maxX - border.minX) * (border.maxY - border.minY);
    const touchesBorder = sh => Math.abs(sh.minX - border.minX) <= m || Math.abs(sh.maxX - border.maxX) <= m || Math.abs(sh.minY - border.minY) <= m || Math.abs(sh.maxY - border.maxY) <= m;
    const L = live(), used = new Set();
    L.forEach(seed => {
      if (used.has(seed) || !touchesBorder(seed)) return;
      const group = [seed]; used.add(seed);
      for (let k = 0; k < group.length; k++) L.forEach(o => { if (!used.has(o) && boxGap(o, group[k]) <= tol) { used.add(o); group.push(o); } });
      const reg = {minX: Math.min(...group.map(g => g.minX)), minY: Math.min(...group.map(g => g.minY)), maxX: Math.max(...group.map(g => g.maxX)), maxY: Math.max(...group.map(g => g.maxY))};
      if ((reg.maxX - reg.minX) * (reg.maxY - reg.minY) <= DEF.titleMaxFrac * bArea) { titleRegions.push(reg); group.forEach(g => { g.kind = 'title'; }); }
    });
    if (titleRegions.length) {
      stats.title_block = true;
      const inside = (x, y) => titleRegions.some(r => inBox(r, x, y, tol));
      shapes.forEach(sh => { if ((sh.kind === 'symbol' || sh.kind === 'dot' || sh.kind === 'arrow') && inside(sh.minX, sh.minY) && inside(sh.maxX, sh.maxY)) sh.kind = 'title'; });
      S.forEach(s => { if (s.shape === null && inside(s.x1, s.y1) && inside(s.x2, s.y2)) s.dead = true; });
      for (let k = dots.length - 1; k >= 0; k--) if (inside(dots[k].x, dots[k].y)) dots.splice(k, 1);
      for (let k = arrows.length - 1; k >= 0; k--) if (inside(arrows[k].x, arrows[k].y)) arrows.splice(k, 1);
      T.forEach(t => { if (inside(t.x, t.y)) { t.ignored = true; stats.tags_in_title_block.push(t.tag); } });
    }
  }
  // the dots and arrows that came from shapes must agree with the lists after the title block was removed
  const liveDots = dots, liveArrows = arrows;
  stats.dots = liveDots.length; stats.arrows = liveArrows.length;

  // 3. area frames (rooms, package borders): outlines holding several other outlines or several tags
  {
    const L = live();
    L.forEach(a => {
      let nIn = 0;
      L.forEach(b => { if (b !== a && b.w * b.h < a.w * a.h && b.minX >= a.minX - tol && b.maxX <= a.maxX + tol && b.minY >= a.minY - tol && b.maxY <= a.maxY + tol) nIn++; });
      const tIn = T.filter(t => !t.ignored && t.type === 'tag' && t.x > a.minX && t.x < a.maxX && t.y > a.minY && t.y < a.maxY).length;
      if (nIn >= DEF.frameMinShapes || tIn >= DEF.frameMinTags) a.frame = true;
    });
    L.forEach(a => { if (a.frame) { a.kind = 'frame'; stats.frames_removed++; } });
  }

  // 4. symbols: outlines that touch or overlap are one symbol (a valve body and its actuator, a pump and its motor)
  const L = live();
  const uf = new UF(L.length);
  {
    const g = new Grid(Math.max(2 * tol, D / 256));
    L.forEach((sh, k) => g.addBox(k, sh.minX - tol, sh.minY - tol, sh.maxX + tol, sh.maxY + tol));
    L.forEach((sh, k) => g.query(sh.minX - tol, sh.minY - tol, sh.maxX + tol, sh.maxY + tol).forEach(j => { if (j > k && boxGap(sh, L[j]) <= tol) uf.u(k, j); }));
  }
  const symByRoot = new Map(), symbols = [];
  L.forEach((sh, k) => {
    const r = uf.f(k);
    let sy = symByRoot.get(r);
    if (!sy) { sy = {id: symbols.length, minX: Infinity, minY: Infinity, maxX: -Infinity, maxY: -Infinity, shapes: [], tags: [], tag: '', how: '', cls: 'untagged', virtual: false}; symByRoot.set(r, sy); symbols.push(sy); }
    sy.shapes.push(sh.id); sy.minX = Math.min(sy.minX, sh.minX); sy.minY = Math.min(sy.minY, sh.minY); sy.maxX = Math.max(sy.maxX, sh.maxX); sy.maxY = Math.max(sy.maxY, sh.maxY);
  });
  symbols.forEach(sy => { sy.area = (sy.maxX - sy.minX) * (sy.maxY - sy.minY); });

  // 5. tag labels -> symbols: label inside the symbol first, else the nearest symbol within labelDist, else the label box itself stands for the item
  T.forEach(t => {
    if (t.ignored || t.type !== 'tag') return;
    let best = -1, how = '', bd = Infinity;
    symbols.forEach(sy => { if (sy.virtual) return; if (t.x >= sy.minX && t.x <= sy.maxX && t.y >= sy.minY && t.y <= sy.maxY && (best < 0 || how !== 'inside' || sy.area < symbols[best].area)) { best = sy.id; how = 'inside'; bd = 0; } });
    if (best < 0) symbols.forEach(sy => { if (sy.virtual) return; const d = boxGap(t.box, sy); if (d <= labelDist && (d < bd || (d === bd && sy.area < symbols[best].area))) { best = sy.id; bd = d; how = 'near'; } });
    if (best < 0) {
      const pad = 0.5 * (t.h || tol);
      const sy = {id: symbols.length, minX: t.box.minX - pad, minY: t.box.minY - pad, maxX: t.box.maxX + pad, maxY: t.box.maxY + pad, shapes: [], tags: [], tag: '', how: '', cls: 'untagged', virtual: true};
      sy.area = (sy.maxX - sy.minX) * (sy.maxY - sy.minY); symbols.push(sy); best = sy.id; how = 'text only'; bd = 0;
    }
    symbols[best].tags.push({tag: t.tag, how, d: bd, cls: t.cls, alt: t.alt, i: t.i});
    t.sym = best;
  });
  symbols.forEach(sy => {
    if (!sy.tags.length) return;
    const rank = h => h === 'inside' ? 0 : h === 'near' ? 1 : 2;
    const p = sy.tags.slice().sort((a, b) => rank(a.how) - rank(b.how) || a.d - b.d || a.i - b.i)[0];
    sy.tag = p.tag; sy.how = p.how; sy.cls = p.cls; sy.dist = p.d;
    // tag letters can mislead (KA002 reads as an ISA code, a column is not an instrument): instrument bubbles and valves
    // are small, so a big drawn symbol with such a tag is treated as equipment (a line end)
    if (!sy.virtual && sy.cls !== 'equipment' && Math.max(sy.maxX - sy.minX, sy.maxY - sy.minY) > DEF.instMaxFrac * D) { sy.cls = 'equipment'; sy.clsBySize = true; }
    // ... and the other way: an unknown tag that the given classifier calls equipment, but whose letters read as a valve or
    // instrument (PV, SV, TICSA), on a small symbol, is an inline item
    else if (sy.cls === 'equipment' && p.alt && p.alt !== 'equipment' && Math.max(sy.maxX - sy.minX, sy.maxY - sy.minY) <= DEF.instMaxFrac * D) { sy.cls = p.alt; sy.clsBySize = true; }
  });
  stats.symbols = symbols.filter(s => !s.virtual).length;

  // 6. pipe candidates: open lines, minus text underlines/strokes inside text boxes, minus open-V arrowheads
  const textBoxes = T.map(t => ({b: t.box, pad: Math.max(0.25 * t.h, tol)})).concat((opts.textBoxes || []).filter(b => b && Number.isFinite(+b.x)).map(b => ({b: {minX: +b.x - (+b.w || 0) / 2, maxX: +b.x + (+b.w || 0) / 2, minY: +b.y - (+b.h || 0) / 2, maxY: +b.y + (+b.h || 0) / 2}, pad: Math.max(0.25 * (+b.h || 0), tol)})));
  let pipes = [];
  S.forEach((s, i) => {
    if (s.dead || s.shape !== null) return;
    const len = hyp(s.x2 - s.x1, s.y2 - s.y1);
    if (len <= 1e-9 * D) return;
    if (textBoxes.some(tb => inBox(tb.b, s.x1, s.y1, tb.pad) && inBox(tb.b, s.x2, s.y2, tb.pad))) { stats.text_segments_removed++; return; }
    pipes.push({x1: s.x1, y1: s.y1, x2: s.x2, y2: s.y2, len, src: i, layer: s.dashed ? 'signal' : 'process', leg: false});
  });
  // open-V arrowheads: two short strokes meeting at a tip that lies on a longer pipe
  {
    const g = new Grid(Math.max(2 * tol, D / 256));
    pipes.forEach((p, k) => g.addSeg(k, p, tol));
    const legMax = 0.8 * arrowMax;
    const endsNear = (x, y, skip) => g.query(x - tol, y - tol, x + tol, y + tol).filter(k => !skip.includes(k) && segPoint(pipes[k], x, y).d <= tol);
    pipes.forEach((a, ia) => {
      if (a.leg || a.len > legMax) return;
      for (const tipEnd of [0, 1]) {
        if (a.leg) break;
        const P = tipEnd ? [a.x2, a.y2] : [a.x1, a.y1], Fa = tipEnd ? [a.x1, a.y1] : [a.x2, a.y2];
        const near = g.query(P[0] - tol, P[1] - tol, P[0] + tol, P[1] + tol);
        for (const ib of near) {
          const b = pipes[ib];
          if (ib === ia || b.leg || b.len > legMax || b.layer !== a.layer) continue;
          let Fb = null;
          if (hyp(b.x1 - P[0], b.y1 - P[1]) <= tol) Fb = [b.x2, b.y2]; else if (hyp(b.x2 - P[0], b.y2 - P[1]) <= tol) Fb = [b.x1, b.y1]; else continue;
          const ua = [Fa[0] - P[0], Fa[1] - P[1]], ub = [Fb[0] - P[0], Fb[1] - P[1]], la = hyp(ua[0], ua[1]), lb = hyp(ub[0], ub[1]);
          if (la === 0 || lb === 0) continue;
          const ang = Math.acos(Math.max(-1, Math.min(1, (ua[0] * ub[0] + ua[1] * ub[1]) / (la * lb)))) * 180 / Math.PI;
          if (ang < 20 || ang > 120) continue;
          const bx = ua[0] / la + ub[0] / lb, by = ua[1] / la + ub[1] / lb, bl = hyp(bx, by);
          if (bl <= 1e-12) continue;
          const host = near.filter(k => k !== ia && k !== ib && !pipes[k].leg && pipes[k].len > Math.max(la, lb) && pipes[k].layer === a.layer && segPoint(pipes[k], P[0], P[1]).d <= tol)
            .find(k => { const h = pipes[k]; return Math.abs(((h.x2 - h.x1) * bx + (h.y2 - h.y1) * by) / (h.len * bl)) >= 0.9; });
          if (host === undefined) continue;
          if (endsNear(Fa[0], Fa[1], [ia, ib]).length || endsNear(Fb[0], Fb[1], [ia, ib]).length) continue; // far ends must be free
          const h = pipes[host], nx = -(h.y2 - h.y1) / h.len, ny = (h.x2 - h.x1) / h.len;
          const sa = (Fa[0] - P[0]) * nx + (Fa[1] - P[1]) * ny, sb = (Fb[0] - P[0]) * nx + (Fb[1] - P[1]) * ny;
          if (sa * sb >= 0 || Math.abs(Math.abs(sa) - Math.abs(sb)) > 0.35 * Math.max(la, lb)) continue;
          a.leg = true; b.leg = true;
          liveArrows.push({x: P[0], y: P[1], dx: -bx / bl, dy: -by / bl, size: Math.max(la, lb), src: 'open V'});
          break;
        }
      }
    });
    pipes = pipes.filter(p => !p.leg);
    stats.arrows = liveArrows.length;
  }

  // 7. cut pipes where they run into a symbol: the part inside the symbol box is dropped, the cut end will attach to the symbol
  const real = symbols.filter(s => !s.virtual);
  {
    const g = new Grid(Math.max(2 * tol, D / 256));
    real.forEach(sy => g.addBox(sy.id, sy.minX, sy.minY, sy.maxX, sy.maxY));
    const out = [];
    pipes.forEach(p => {
      const iv = [];
      g.query(Math.min(p.x1, p.x2), Math.min(p.y1, p.y2), Math.max(p.x1, p.x2), Math.max(p.y1, p.y2)).forEach(id => {
        const sy = symbols[id], sh = Math.min(tol, 0.25 * Math.min(sy.maxX - sy.minX, sy.maxY - sy.minY));
        const c = clipT(p, {minX: sy.minX + sh, minY: sy.minY + sh, maxX: sy.maxX - sh, maxY: sy.maxY - sh});
        if (c && (c[1] - c[0]) * p.len > tol) iv.push(c);
      });
      if (!iv.length) { out.push(p); return; }
      iv.sort((a, b) => a[0] - b[0] || a[1] - b[1]);
      const keep = []; let t = 0;
      iv.forEach(c => { if (c[0] > t) keep.push([t, c[0]]); if (c[1] > t) t = c[1]; });
      if (t < 1) keep.push([t, 1]);
      keep.forEach(([a, b]) => {
        if ((b - a) * p.len <= 0.5 * tol) return;
        const dx = p.x2 - p.x1, dy = p.y2 - p.y1;
        out.push({x1: p.x1 + a * dx, y1: p.y1 + a * dy, x2: p.x1 + b * dx, y2: p.y1 + b * dy, len: (b - a) * p.len, src: p.src, layer: p.layer});
      });
    });
    pipes = out;
  }
  stats.pipe_segments = pipes.filter(p => p.layer === 'process').length;
  stats.signal_segments = pipes.filter(p => p.layer === 'signal').length;

  // 8. split at T-junctions and at crossings that carry a junction dot; crossings without a dot stay apart
  const splits = pipes.map(() => []);
  {
    const g = new Grid(Math.max(2 * tol, D / 256));
    pipes.forEach((p, k) => g.addSeg(k, p, tol));
    pipes.forEach((p, j) => {
      const lt = tol;
      [[p.x1, p.y1], [p.x2, p.y2]].forEach(E => {
        g.query(E[0] - lt, E[1] - lt, E[0] + lt, E[1] + lt).forEach(i => {
          if (i === j || pipes[i].layer !== p.layer) return;
          const h = pipes[i], r = segPoint(h, E[0], E[1]);
          if (r.d <= lt && r.t * h.len > lt && (1 - r.t) * h.len > lt) { splits[i].push(r.t); stats.t_junctions++; }
        });
      });
    });
    pipes.forEach((a, i) => {
      g.query(Math.min(a.x1, a.x2), Math.min(a.y1, a.y2), Math.max(a.x1, a.x2), Math.max(a.y1, a.y2)).forEach(j => {
        if (j <= i || pipes[j].layer !== a.layer) return;
        const b = pipes[j], c = segCross(a, b);
        if (!c) return;
        const lt = tol;
        if (!(c.t * a.len > lt && (1 - c.t) * a.len > lt && c.u * b.len > lt && (1 - c.u) * b.len > lt)) return;
        const dot = liveDots.some(d => hyp(d.x - c.x, d.y - c.y) <= d.r + tol);
        if (dot) { splits[i].push(c.t); splits[j].push(c.u); stats.crossings_joined++; } else stats.crossings_ignored++;
      });
    });
  }
  const pieces = [];
  pipes.forEach((p, i) => {
    const ts = [0].concat(splits[i].slice().sort((a, b) => a - b), [1]);
    const dx = p.x2 - p.x1, dy = p.y2 - p.y1;
    for (let k = 0; k + 1 < ts.length; k++) {
      if ((ts[k + 1] - ts[k]) * p.len <= 1e-9 * D) continue;
      pieces.push({x1: p.x1 + ts[k] * dx, y1: p.y1 + ts[k] * dy, x2: p.x1 + ts[k + 1] * dx, y2: p.y1 + ts[k + 1] * dy, len: (ts[k + 1] - ts[k]) * p.len, src: p.src, layer: p.layer, pipe: i});
    }
  });

  // 9. snap ends into nodes (per layer)
  const pts = [];
  pieces.forEach(p => { pts.push([p.x1, p.y1, p.layer]); pts.push([p.x2, p.y2, p.layer]); });
  const ufp = new UF(pts.length);
  {
    const g = new Grid(Math.max(tol, D / 4096));
    pts.forEach((p, k) => g.addBox(k, p[0], p[1], p[0], p[1]));
    pts.forEach((p, k) => {
      const lt = tol;
      g.query(p[0] - lt, p[1] - lt, p[0] + lt, p[1] + lt).forEach(j => { if (j > k && pts[j][2] === p[2] && hyp(pts[j][0] - p[0], pts[j][1] - p[1]) <= lt) ufp.u(k, j); });
    });
  }
  const nodeOf = new Int32Array(pts.length), nodes = [], rootNode = new Map();
  pts.forEach((p, k) => {
    const r = ufp.f(k);
    let n = rootNode.get(r);
    if (n === undefined) { n = nodes.length; rootNode.set(r, n); nodes.push({id: n, sx: 0, sy: 0, c: 0, layer: p[2], edges: [], sym: -1}); }
    nodeOf[k] = n; nodes[n].sx += p[0]; nodes[n].sy += p[1]; nodes[n].c++;
  });
  nodes.forEach(n => { n.x = n.sx / n.c; n.y = n.sy / n.c; });
  const edges = [];
  pieces.forEach((p, k) => {
    const a = nodeOf[2 * k], b = nodeOf[2 * k + 1];
    if (a === b) return;
    const e = {id: edges.length, a, b, len: p.len, dx: (p.x2 - p.x1) / p.len, dy: (p.y2 - p.y1) / p.len, layer: p.layer, votes: [], dead: false, x1: p.x1, y1: p.y1, x2: p.x2, y2: p.y2};
    edges.push(e); nodes[a].edges.push(e.id); nodes[b].edges.push(e.id);
  });
  stats.nodes = nodes.length; stats.edges = edges.length;

  // 10. attach nodes to symbols (the smallest symbol box that holds the node, with the snap tolerance as margin)
  {
    const g = new Grid(Math.max(2 * sigTol, D / 256));
    symbols.forEach(sy => g.addBox(sy.id, sy.minX - sigTol, sy.minY - sigTol, sy.maxX + sigTol, sy.maxY + sigTol));
    nodes.forEach(n => {
      const lt = n.layer === 'signal' ? sigTol : tol;
      let best = -1;
      g.query(n.x, n.y, n.x, n.y).forEach(id => { const sy = symbols[id]; if (inBox(sy, n.x, n.y, lt) && (best < 0 || sy.area < symbols[best].area)) best = id; });
      n.sym = best;
    });
  }

  // 11. arrowheads -> the pipe piece they sit on
  {
    const g = new Grid(Math.max(2 * tol, D / 256));
    edges.forEach(e => g.addSeg(e.id, e, tol));
    liveArrows.forEach(ar => {
      const rad = Math.max(tol, 0.6 * ar.size);
      let best = null, bd = Infinity;
      g.query(ar.x - rad, ar.y - rad, ar.x + rad, ar.y + rad).forEach(id => {
        const e = edges[id], d = segPoint(e, ar.x, ar.y).d;
        if (d <= rad && Math.abs(e.dx * ar.dx + e.dy * ar.dy) >= 0.85 && d < bd) { bd = d; best = e; }
      });
      ar.used = !!best;
      if (best) { best.votes.push(best.dx * ar.dx + best.dy * ar.dy > 0 ? 1 : -1); stats.arrows_used++; }
    });
  }

  // 12. stubs that only join an untagged symbol to one neighbour (valve stem to actuator, motor to pump): drop, the symbol is a part
  {
    const ufe = new UF(nodes.length);
    edges.forEach(e => ufe.u(e.a, e.b));
    const comps = new Map();
    nodes.forEach(n => { if (!n.edges.length) return; const r = ufe.f(n.id); let c = comps.get(r); if (!c) comps.set(r, c = {nodes: [], len: 0, layer: n.layer}); c.nodes.push(n.id); });
    edges.forEach(e => { comps.get(ufe.f(e.a)).len += e.len; });
    const attachCount = new Map();
    nodes.forEach(n => { if (n.sym >= 0 && n.edges.length && n.layer === 'process') attachCount.set(n.sym, (attachCount.get(n.sym) || 0) + 1); });
    comps.forEach(c => {
      if (c.layer !== 'process' || c.len > partLen) return;
      const syms = []; c.nodes.forEach(id => { const s = nodes[id].sym; if (s >= 0 && !syms.includes(s)) syms.push(s); });
      if (syms.length !== 2) return;
      const inC = s => c.nodes.filter(id => nodes[id].sym === s).length;
      const u = syms.find(s => symbols[s].cls === 'untagged' && attachCount.get(s) === inC(s));
      if (u === undefined) return;
      c.nodes.forEach(id => nodes[id].edges.forEach(eid => { edges[eid].dead = true; }));
      symbols[u].partOf = syms.find(s => s !== u); stats.parts_merged++;
    });
    nodes.forEach(n => { n.edges = n.edges.filter(eid => !edges[eid].dead); });
    // a part (actuator, motor) answers for its owner, e.g. a signal line ending on an actuator ends on the valve
    nodes.forEach(n => { let k = 0; while (n.sym >= 0 && symbols[n.sym].partOf !== undefined && k++ < 10) n.sym = symbols[n.sym].partOf; });
  }

  // attachment lists per symbol and layer
  const attach = {process: new Map(), signal: new Map()};
  nodes.forEach(n => { if (n.sym >= 0 && n.edges.length) { const m = attach[n.layer]; if (!m.has(n.sym)) m.set(n.sym, []); m.get(n.sym).push(n.id); } });
  const role = (layer, s) => {
    if (layer === 'signal') return 'T';
    const sy = symbols[s], n = (attach.process.get(s) || []).length;
    if (sy.cls === 'equipment') return 'T';
    if (sy.cls === 'untagged') return n >= 2 ? 'P' : 'T';
    return n >= 2 ? 'P' : 'B';
  };
  const nameOf = s => symbols[s].tag || '(untagged symbol)';

  // 13. runs: everything reachable through pipes and inline items, stopping at equipment
  const runOfNode = new Int32Array(nodes.length).fill(-1);
  const runs = [];
  nodes.forEach(n0 => {
    if (runOfNode[n0.id] >= 0 || !n0.edges.length) return;
    const run = {id: runs.length, layer: n0.layer, nodes: [], terms: [], termNodes: new Map(), pass: [], branches: [], branchNode: new Map(), open: [], len: 0};
    const queue = [n0.id]; runOfNode[n0.id] = run.id;
    for (let qi = 0; qi < queue.length; qi++) {
      const nid = queue[qi], n = nodes[nid];
      run.nodes.push(nid);
      if (n.sym >= 0) {
        const r = role(run.layer, n.sym);
        if (r === 'T') { if (!run.termNodes.has(n.sym)) { run.termNodes.set(n.sym, []); run.terms.push(n.sym); } run.termNodes.get(n.sym).push(nid); }
        else if (r === 'B') { if (!run.branches.includes(n.sym)) { run.branches.push(n.sym); run.branchNode.set(n.sym, nid); } }
        else { if (!run.pass.includes(n.sym)) run.pass.push(n.sym); (attach[run.layer].get(n.sym) || []).forEach(m => { if (runOfNode[m] < 0) { runOfNode[m] = run.id; queue.push(m); } }); }
      } else if (n.edges.length === 1) run.open.push(nid);
      n.edges.forEach(eid => { const e = edges[eid], m = e.a === nid ? e.b : e.a; if (runOfNode[m] < 0) { runOfNode[m] = run.id; queue.push(m); } });
    }
    run.nodes.forEach(nid => nodes[nid].edges.forEach(eid => { const e = edges[eid]; if (e.a === nid) run.len += e.len; }));
    runs.push(run);
  });
  stats.runs = runs.length;

  // shortest path inside a run; may jump across inline (pass-through) symbols, never across terminals
  function dijkstra(run, sources) {
    const dist = new Map(), prev = new Map(), h = new Heap();
    sources.forEach(s => { dist.set(s, 0); prev.set(s, null); h.push([0, s]); });
    while (h.a.length) {
      const [d, u] = h.pop();
      if (d > dist.get(u)) continue;
      const n = nodes[u];
      const relax = (v, nd, step) => { if (runOfNode[v] !== run.id) return; if (!dist.has(v) || nd < dist.get(v)) { dist.set(v, nd); prev.set(v, step); h.push([nd, v]); } };
      n.edges.forEach(eid => { const e = edges[eid], v = e.a === u ? e.b : e.a; relax(v, d + e.len, {from: u, edge: eid, via: -1}); });
      if (n.sym >= 0 && role(run.layer, n.sym) === 'P') (attach[run.layer].get(n.sym) || []).forEach(v => { if (v !== u) relax(v, d, {from: u, edge: -1, via: n.sym}); });
    }
    return {dist, prev};
  }
  function pathTo(dj, target) {
    const steps = []; let v = target;
    while (dj.prev.get(v)) { const st = dj.prev.get(v); steps.push(Object.assign({to: v}, st)); v = st.from; }
    steps.reverse();
    return {start: v, steps};
  }
  function describePath(run, path) {
    const via = [], nodesOn = [path.start], edgesOn = new Set();
    let fwd = 0, back = 0;
    path.steps.forEach(st => {
      nodesOn.push(st.to);
      if (st.via >= 0) { if (!via.includes(st.via)) via.push(st.via); return; }
      const e = edges[st.edge], sgn = e.a === st.from ? 1 : -1; edgesOn.add(e.id);
      e.votes.forEach(v => { if (v * sgn > 0) fwd++; else back++; });
    });
    return {via, fwd, back, nodesOn, edgesOn, poly: nodesOn.map(id => [r4(nodes[id].x), r4(nodes[id].y)])};
  }

  const lines = [], unconnected = [];
  const howText = s => { const sy = symbols[s]; if (!sy.tag) return 'an untagged symbol'; return sy.tag + (sy.how === 'inside' ? ' (label inside the symbol)' : sy.how === 'near' ? ' (label ' + (Math.round(sy.dist * 10) / 10) + ' away)' : ' (label only, no symbol found)'); };
  const endPenalty = s => { const sy = symbols[s]; if (!sy.tag) return 0.2; return sy.how === 'inside' ? 0 : sy.how === 'near' ? 0.1 : 0.15; };
  const frameLines = run => border && run.terms.length === 0 && run.nodes.some(id => { const n = nodes[id], m = Math.max(2 * tol, 0.01 * D); return Math.abs(n.x - border.minX) <= m || Math.abs(n.x - border.maxX) <= m || Math.abs(n.y - border.minY) <= m || Math.abs(n.y - border.maxY) <= m; });

  runs.forEach(run => {
    const props = [];
    const terms = run.terms.slice().sort((a, b) => { const ta = symbols[a].tag, tb = symbols[b].tag; if (ta && !tb) return -1; if (!ta && tb) return 1; return ta < tb ? -1 : ta > tb ? 1 : a - b; });
    const runArrows = run.nodes.reduce((acc, id) => acc + nodes[id].edges.reduce((a2, eid) => a2 + (edges[eid].a === id ? edges[eid].votes.length : 0), 0), 0);
    const word = run.layer === 'signal' ? 'signal line (dashed)' : 'line';
    if (terms.length >= 2) {
      for (let i = 0; i < terms.length; i++) for (let j = i + 1; j < terms.length; j++) {
        const A = terms[i], B = terms[j];
        if (!symbols[A].tag && !symbols[B].tag) { props.push({skip: 'both ends untagged'}); continue; }
        const dj = dijkstra(run, run.termNodes.get(A));
        const targets = run.termNodes.get(B).filter(v => dj.dist.has(v)).sort((a, b) => dj.dist.get(a) - dj.dist.get(b) || a - b);
        if (!targets.length) continue;
        const desc = describePath(run, pathTo(dj, targets[0]));
        let from = A, to = B, flow = 'unknown', via = desc.via, poly = desc.poly, notesP = [];
        let conf = 0.9 - endPenalty(A) - endPenalty(B);
        if (desc.fwd && desc.back) {
          if (terms.length >= 3) continue; // arrows show both ends are upstream (or both downstream): not a flow path
          notesP.push('arrows disagree'); conf -= 0.1;
        } else if (desc.back) { from = B; to = A; flow = 'forward'; via = via.slice().reverse(); poly = poly.slice().reverse(); }
        else if (desc.fwd) flow = 'forward';
        if (terms.length >= 3 && !desc.fwd && !desc.back) { conf -= 0.15; notesP.push(runArrows ? 'branched run, no arrow on this path' : 'branched run without arrows: every pair is proposed'); }
        if (flow === 'unknown' && symbols[from].tag && symbols[to].tag && symbols[to].tag < symbols[from].tag) { [from, to] = [to, from]; via = via.slice().reverse(); poly = poly.slice().reverse(); }
        props.push({from, to, via, flow, conf, desc, poly, notesP, n: desc.fwd + desc.back});
      }
    } else if (terms.length === 1 && run.open.length) {
      const A = terms[0], dj = dijkstra(run, run.termNodes.get(A));
      const ends = run.open.filter(v => dj.dist.has(v)).sort((a, b) => dj.dist.get(b) - dj.dist.get(a) || a - b);
      if (ends.length) {
        const desc = describePath(run, pathTo(dj, ends[0]));
        let from = A, to = -1, flow = 'unknown', via = desc.via, poly = desc.poly;
        if (desc.back && !desc.fwd) { from = -1; to = A; flow = 'forward'; via = via.slice().reverse(); poly = poly.slice().reverse(); }
        else if (desc.fwd && !desc.back) flow = 'forward';
        props.push({from, to, via, flow, conf: 0.6 - endPenalty(A), desc, poly, notesP: ['one end is open (battery limit, off-sheet, or a gap in the drawing)'], n: desc.fwd + desc.back});
      }
    }
    const real2 = props.filter(p => !p.skip);
    // branch items (an instrument on a tap, a drain valve): give them to the nearest proposed path
    const brOf = real2.map(() => []);
    run.branches.forEach(b => {
      if (!real2.length) return;
      const dj = dijkstra(run, [run.branchNode.get(b)]);
      const dd = real2.map(p => Math.min(...p.desc.nodesOn.map(v => dj.dist.has(v) ? dj.dist.get(v) : Infinity)));
      const m = Math.min(...dd);
      dd.forEach((d, k) => { if (d <= m + tol) brOf[k].push(b); });
    });
    real2.forEach((p, k) => {
      const viaNames = p.via.map(nameOf), brNames = brOf[k].map(nameOf);
      const parts = [];
      const fromT = p.from >= 0 ? howText(p.from) : 'an open end', toT = p.to >= 0 ? howText(p.to) : 'an open end';
      parts.push((run.layer === 'signal' ? 'Dashed ' : 'Solid ') + word.replace(' (dashed)', '') + ' from ' + fromT + ' to ' + toT);
      if (viaNames.length) parts.push('passes ' + viaNames.join(', '));
      if (brNames.length) parts.push('branch to ' + brNames.join(', '));
      parts.push(p.n ? p.n + ' arrow' + (p.n > 1 ? 's' : '') + (p.flow === 'forward' ? ', all point ' + (p.from >= 0 ? symbols[p.from].tag || 'start' : 'open end') + ' -> ' + (p.to >= 0 ? symbols[p.to].tag || 'end' : 'open end') : '') : 'no arrow: flow direction unknown');
      p.notesP.forEach(x => parts.push(x));
      lines.push({from_tag: p.from >= 0 ? symbols[p.from].tag : '', to_tag: p.to >= 0 ? symbols[p.to].tag : '', via: viaNames, branches: brNames, line_no: '', layer: run.layer,
        flow: p.flow, confidence: Math.round(Math.max(0.05, Math.min(0.99, p.conf * confScale)) * 100) / 100, reason: parts.join('; ') + '.', path: p.poly,
        _run: run.id, _edges: p.desc.edgesOn, _from: p.from, _to: p.to});
    });
    // open ends
    if (!frameLines(run)) run.open.forEach(nid => {
      const n = nodes[nid];
      let ns = -1, nd = Infinity;
      symbols.forEach(sy => { if (run.terms.includes(sy.id)) return; const d = boxGap({minX: n.x, maxX: n.x, minY: n.y, maxY: n.y}, sy); if (d < nd && d <= labelDist) { nd = d; ns = sy.id; } });
      unconnected.push({x: r4(n.x), y: r4(n.y), layer: run.layer, run_tags: terms.map(nameOf), nearest: ns >= 0 ? {tag: nameOf(ns), dist: r4(nd)} : null,
        reason: terms.length ? 'line end touches no symbol' + (ns >= 0 ? ' (' + nameOf(ns) + ' is ' + (Math.round(nd * 10) / 10) + ' away: gap in the drawing?)' : ' (battery limit, off-sheet, or a gap)') : 'loose line: no tag at either end'});
    });
  });

  // 14. line numbers written beside pipes
  T.forEach(t => {
    if (t.type !== 'line' || t.ignored) return;
    let best = null, bd = Infinity;
    edges.forEach(e => { if (e.dead || e.layer !== 'process') return; const d = segPoint(e, t.x, t.y).d; if (d < bd) { bd = d; best = e; } });
    if (!best || bd > labelDist + t.h) { notes.push('Line number ' + t.tag + ' is not near a traced line.'); return; }
    const run = runOfNode[best.a];
    let target = lines.filter(l => l._run === run && l._edges.has(best.id));
    if (!target.length) { const inRun = lines.filter(l => l._run === run); if (inRun.length === 1) target = inRun; }
    if (!target.length) { notes.push('Line number ' + t.tag + ' sits on a line with no proposal (or several): not assigned.'); return; }
    target.forEach(l => { l.line_no = l.line_no ? l.line_no + ' / ' + t.tag : t.tag; });
  });

  lines.forEach(l => { delete l._run; delete l._edges; delete l._from; delete l._to; });
  lines.sort((a, b) => (a.layer < b.layer ? -1 : a.layer > b.layer ? 1 : 0) || (a.from_tag < b.from_tag ? -1 : a.from_tag > b.from_tag ? 1 : 0) || (a.to_tag < b.to_tag ? -1 : a.to_tag > b.to_tag ? 1 : 0) || (a.via.join() < b.via.join() ? -1 : 1));
  unconnected.sort((a, b) => (a.layer < b.layer ? -1 : a.layer > b.layer ? 1 : 0) || a.x - b.x || a.y - b.y);
  if (stats.tags_in_title_block.length) notes.push('Ignored ' + stats.tags_in_title_block.length + ' tag-like text(s) inside the title block: ' + stats.tags_in_title_block.join(', ') + '.');
  if (stats.crossings_ignored) notes.push(stats.crossings_ignored + ' line crossing(s) without a junction dot were kept apart.');
  if (!stats.arrows) notes.push('No arrowheads found: every flow direction is unknown.');
  return {version: VERSION, lines, unconnected,
    arrows: liveArrows.map(a => ({x: r4(a.x), y: r4(a.y), dx: r4(a.dx), dy: r4(a.dy), src: a.src, used: !!a.used})),
    symbols: symbols.map(sy => ({id: sy.id, tag: sy.tag, tags: sy.tags.map(t => t.tag), cls: sy.cls, how: sy.how, virtual: sy.virtual, part_of: sy.partOf !== undefined ? nameOf(sy.partOf) : '', bbox: [r4(sy.minX), r4(sy.minY), r4(sy.maxX), r4(sy.maxY)]})),
    stats, tolerances, notes};
}

// ---------------------------------------------------------------- DXF (ASCII) -> segments
const DXF_STEP = Math.PI / 12; // arcs and circles become chords of at most 15 degrees
function segmentsFromDxf(text, opts) {
  opts = opts || {};
  const t = String(text || '');
  if (/^AC10\d\d/.test(t)) return {error: 'DWG file: save it as DXF (ASCII) first.'};
  if (/^AutoCAD Binary DXF/.test(t)) return {error: 'Binary DXF: save it as ASCII DXF first.'};
  const Ls = t.split(/\r?\n/), P = [];
  for (let i = 0; i + 1 < Ls.length; i += 2) { const c = parseInt(Ls[i].trim(), 10); if (Number.isNaN(c)) return {error: 'DXF group code expected on line ' + (i + 1) + '.'}; P.push([c, Ls[i + 1]]); }
  const layers = new Map(), blocks = new Map(), top = [];
  let units = 0, i = 0, section = '';
  const readEnt = () => { const e = {type: String(P[i][1]).trim(), g: []}; i++; while (i < P.length && P[i][0] !== 0) { e.g.push([P[i][0], String(P[i][1]).trim()]); i++; } return e; };
  const readEntity = () => { // includes POLYLINE vertices and INSERT attributes
    const e = readEnt();
    if (e.type === 'POLYLINE') { e.verts = []; while (i < P.length && !(P[i][0] === 0 && String(P[i][1]).trim() === 'SEQEND')) { if (P[i][0] === 0 && String(P[i][1]).trim() === 'VERTEX') e.verts.push(readEnt()); else if (P[i][0] === 0) break; else i++; } if (i < P.length && String(P[i][1]).trim() === 'SEQEND') readEnt(); }
    else if (e.type === 'INSERT' && gv(e, 66) === '1') { e.attribs = []; while (i < P.length && P[i][0] === 0 && String(P[i][1]).trim() === 'ATTRIB') e.attribs.push(readEnt()); if (i < P.length && String(P[i][1]).trim() === 'SEQEND') readEnt(); }
    return e;
  };
  while (i < P.length) {
    const c = P[i][0], v = String(P[i][1]).trim();
    if (c === 0 && v === 'SECTION') { section = P[i + 1] && P[i + 1][0] === 2 ? String(P[i + 1][1]).trim() : ''; i += 2; continue; }
    if (c === 0 && v === 'ENDSEC') { section = ''; i++; continue; }
    if (section === 'HEADER' && c === 9 && v === '$INSUNITS') { if (P[i + 1] && P[i + 1][0] === 70) units = parseInt(P[i + 1][1], 10) || 0; i += 2; continue; }
    if (section === 'TABLES' && c === 0 && v === 'LAYER') { const e = readEnt(); layers.set(gv(e, 2) || '', (gv(e, 6) || '').toUpperCase()); continue; }
    if (section === 'BLOCKS' && c === 0 && v === 'BLOCK') {
      const b = readEnt(); const name = gv(b, 2) || ''; const ents = [];
      while (i < P.length && !(P[i][0] === 0 && String(P[i][1]).trim() === 'ENDBLK')) { if (P[i][0] === 0) ents.push(readEntity()); else i++; }
      if (i < P.length) readEnt();
      blocks.set(name, {base: [gf(b, 10), gf(b, 20)], ents});
      continue;
    }
    if (section === 'ENTITIES' && c === 0) { top.push(readEntity()); continue; }
    i++;
  }
  const segs = [], texts = [], counts = {}, skipped = {};
  let shapeN = 0;
  const mul = (A, B) => [A[0] * B[0] + A[2] * B[1], A[1] * B[0] + A[3] * B[1], A[0] * B[2] + A[2] * B[3], A[1] * B[2] + A[3] * B[3], A[0] * B[4] + A[2] * B[5] + A[4], A[1] * B[4] + A[3] * B[5] + A[5]];
  const ap = (M, x, y) => [M[0] * x + M[2] * y + M[4], M[1] * x + M[3] * y + M[5]];
  const isDash = lt => !!lt && !/^(CONTINUOUS|BYLAYER|BYBLOCK)$/i.test(lt);
  function emitPoly(pts, closed, M, ctx, shape, extra) {
    const W = pts.map(p => ap(M, p[0], p[1]));
    const n = closed ? W.length : W.length - 1;
    for (let k = 0; k < n; k++) { const a = W[k], b = W[(k + 1) % W.length]; segs.push(Object.assign({x1: a[0], y1: a[1], x2: b[0], y2: b[1], shape, filled: !!(extra && extra.filled), dashed: ctx.dashed, layer: ctx.layer}, extra && extra.circle ? {circle: extra.circle} : {})); }
  }
  function arcPts(cx, cy, r, a0, a1) { // radians, counter-clockwise from a0 to a1
    while (a1 <= a0) a1 += 2 * Math.PI;
    const n = Math.max(2, Math.ceil((a1 - a0) / DXF_STEP - 1e-9)), out = [];
    for (let k = 0; k <= n; k++) { const a = a0 + (a1 - a0) * k / n; out.push([cx + r * Math.cos(a), cy + r * Math.sin(a)]); }
    return out;
  }
  function bulgePts(p1, p2, b) { // points of a bulged polyline piece from p1 up to (not including) p2
    if (!b) return [p1];
    const th = 4 * Math.atan(b), c = hyp(p2[0] - p1[0], p2[1] - p1[1]);
    if (c === 0) return [p1];
    const d = c / (2 * Math.tan(th / 2)), ux = -(p2[1] - p1[1]) / c, uy = (p2[0] - p1[0]) / c;
    const cx = (p1[0] + p2[0]) / 2 + ux * d, cy = (p1[1] + p2[1]) / 2 + uy * d, rr = hyp(p1[0] - cx, p1[1] - cy);
    const a0 = Math.atan2(p1[1] - cy, p1[0] - cx), n = Math.max(2, Math.ceil(Math.abs(th) / DXF_STEP - 1e-9)), out = [];
    for (let k = 0; k < n; k++) { const a = a0 + th * k / n; out.push([cx + rr * Math.cos(a), cy + rr * Math.sin(a)]); }
    return out;
  }
  function emit(e, M, ctx, depth) {
    counts[e.type] = (counts[e.type] || 0) + 1;
    let layer = gv(e, 8) || '0';
    if (layer === '0' && ctx.inBlock) layer = ctx.layer;
    let lt = gv(e, 6) || '';
    if (!lt || /^BYLAYER$/i.test(lt)) lt = layers.get(layer) || ''; else if (/^BYBLOCK$/i.test(lt)) lt = ctx.dashed ? 'DASHED' : '';
    const c2 = {layer, dashed: isDash(lt) || (ctx.inBlock && ctx.dashed && !lt), inBlock: ctx.inBlock};
    const mir = parseFloat(gv(e, 230) || '1') < 0;
    const O = mir ? mul(M, [-1, 0, 0, 1, 0, 0]) : M;
    const newShape = () => ctx.shape !== null && ctx.shape !== undefined ? ctx.shape : 'd' + (++shapeN);
    const own = ctx.shape !== null && ctx.shape !== undefined ? ctx.shape : null;
    switch (e.type) {
      case 'LINE': emitPoly([[gf(e, 10), gf(e, 20)], [gf(e, 11), gf(e, 21)]], false, M, c2, own); break;
      case 'LWPOLYLINE': {
        const vs = []; let cur = null;
        e.g.forEach(([cc, vv]) => { if (cc === 10) { cur = [parseFloat(vv), 0, 0]; vs.push(cur); } else if (cc === 20 && cur) cur[1] = parseFloat(vv); else if (cc === 42 && cur) cur[2] = parseFloat(vv); });
        const closed = (parseInt(gv(e, 70) || '0', 10) & 1) === 1, width = parseFloat(gv(e, 43) || '0');
        const pts = [];
        vs.forEach((v, k) => { const nx = vs[(k + 1) % vs.length]; if (k < vs.length - 1 || closed) pts.push(...bulgePts([v[0], v[1]], [nx[0], nx[1]], v[2])); else pts.push([v[0], v[1]]); });
        if (pts.length < 2) break;
        emitPoly(pts, closed, O, c2, closed ? newShape() : own, {filled: closed && width > 0});
        break;
      }
      case 'POLYLINE': {
        const fl = parseInt(gv(e, 70) || '0', 10);
        if (fl & (16 | 64)) { skipped['POLYLINE mesh'] = (skipped['POLYLINE mesh'] || 0) + 1; break; }
        const closed = (fl & 1) === 1, vs = (e.verts || []).map(v => [gf(v, 10), gf(v, 20), parseFloat(gv(v, 42) || '0')]);
        const pts = [];
        vs.forEach((v, k) => { const nx = vs[(k + 1) % vs.length]; if (k < vs.length - 1 || closed) pts.push(...bulgePts([v[0], v[1]], [nx[0], nx[1]], v[2])); else pts.push([v[0], v[1]]); });
        if (pts.length < 2) break;
        emitPoly(pts, closed, O, c2, closed ? newShape() : own);
        break;
      }
      case 'ARC': { const p = arcPts(gf(e, 10), gf(e, 20), gf(e, 40), gf(e, 50) * Math.PI / 180, gf(e, 51) * Math.PI / 180); emitPoly(p, false, O, c2, own); break; }
      case 'CIRCLE': {
        const cx = gf(e, 10), cy = gf(e, 20), r = gf(e, 40), p = arcPts(cx, cy, r, 0, 2 * Math.PI); p.pop();
        const C = ap(O, cx, cy), sc = Math.sqrt(Math.abs(O[0] * O[3] - O[1] * O[2]));
        emitPoly(p, true, O, c2, newShape(), {circle: own === null ? [C[0], C[1], r * sc] : null});
        break;
      }
      case 'ELLIPSE': {
        const cx = gf(e, 10), cy = gf(e, 20), mx = gf(e, 11), my = gf(e, 21), ratio = parseFloat(gv(e, 40) || '1');
        let a0 = parseFloat(gv(e, 41) || '0'), a1 = parseFloat(gv(e, 42) || String(2 * Math.PI));
        while (a1 <= a0) a1 += 2 * Math.PI;
        const full = a1 - a0 >= 2 * Math.PI - 1e-6, n = Math.max(2, Math.ceil((a1 - a0) / DXF_STEP - 1e-9)), pts = [];
        for (let k = 0; k <= n; k++) { const a = a0 + (a1 - a0) * k / n; pts.push([cx + mx * Math.cos(a) - my * ratio * Math.sin(a), cy + my * Math.cos(a) + mx * ratio * Math.sin(a)]); }
        if (full) pts.pop();
        emitPoly(pts, full, O, c2, full ? newShape() : own);
        break;
      }
      case 'SOLID': case 'TRACE': {
        const p1 = [gf(e, 10), gf(e, 20)], p2 = [gf(e, 11), gf(e, 21)], p3 = [gf(e, 12), gf(e, 22)], p4 = [gf(e, 13), gf(e, 23)];
        const pts = hyp(p4[0] - p3[0], p4[1] - p3[1]) < 1e-12 ? [p1, p2, p3] : [p1, p2, p4, p3];
        emitPoly(pts, true, O, c2, newShape(), {filled: true});
        break;
      }
      case 'SPLINE': {
        const fit = [], ctl = []; let cf = null, cc2 = null;
        e.g.forEach(([cc, vv]) => { if (cc === 11) { cf = [parseFloat(vv), 0]; fit.push(cf); } else if (cc === 21 && cf) cf[1] = parseFloat(vv); else if (cc === 10) { cc2 = [parseFloat(vv), 0]; ctl.push(cc2); } else if (cc === 20 && cc2) cc2[1] = parseFloat(vv); });
        const pts = fit.length >= 2 ? fit : ctl, closed = (parseInt(gv(e, 70) || '0', 10) & 1) === 1;
        if (pts.length >= 2) emitPoly(pts, closed, M, c2, closed ? newShape() : own);
        break;
      }
      case 'INSERT': {
        const b = blocks.get(gv(e, 2) || '');
        if (!b || depth > 8) { skipped['INSERT without block'] = (skipped['INSERT without block'] || 0) + 1; break; }
        const sx = parseFloat(gv(e, 41) || '1'), sy = parseFloat(gv(e, 42) || '1'), rot = parseFloat(gv(e, 50) || '0') * Math.PI / 180;
        const nc = Math.max(1, parseInt(gv(e, 70) || '1', 10)), nr = Math.max(1, parseInt(gv(e, 71) || '1', 10)), dc = parseFloat(gv(e, 44) || '0'), dr = parseFloat(gv(e, 45) || '0');
        for (let ci = 0; ci < nc; ci++) for (let ri = 0; ri < nr; ri++) {
          const cs = Math.cos(rot), sn = Math.sin(rot);
          let Mi = mul(O, [1, 0, 0, 1, gf(e, 10), gf(e, 20)]);
          Mi = mul(Mi, [cs, sn, -sn, cs, 0, 0]);
          Mi = mul(Mi, [1, 0, 0, 1, ci * dc, ri * dr]);
          Mi = mul(Mi, [sx, 0, 0, sy, 0, 0]);
          Mi = mul(Mi, [1, 0, 0, 1, -b.base[0], -b.base[1]]);
          const sh = own !== null ? own : 'd' + (++shapeN);
          b.ents.forEach(be => emit(be, Mi, {layer, dashed: c2.dashed, inBlock: true, shape: sh}, depth + 1));
        }
        (e.attribs || []).forEach(a => emitText(a, M, layer));
        break;
      }
      case 'TEXT': case 'MTEXT': case 'ATTRIB': emitText(e, M, layer); break;
      case 'ATTDEF': break;
      default: skipped[e.type] = (skipped[e.type] || 0) + 1;
    }
  }
  function emitText(e, M, layer) {
    let s;
    if (e.type === 'MTEXT') s = e.g.filter(q => q[0] === 3).map(q => q[1]).join('') + (gv(e, 1) || '');
    else s = gv(e, 1) || '';
    if (e.type === 'MTEXT') s = s.replace(/\\P/g, ' ').replace(/\\[ACFHQTWfLlOoKk][^;\\{}]*;?/g, '').replace(/\\S([^;]*);/g, '$1').replace(/[{}]/g, '').replace(/\\~/g, ' ').replace(/\s+/g, ' ');
    s = String(s).trim();
    if (!s) return;
    const h = parseFloat(gv(e, 40) || '1') || 1, w = 0.6 * h * s.length;
    let x0 = gf(e, 10), y0 = gf(e, 20);
    if (e.type === 'MTEXT') {
      const ap7 = parseInt(gv(e, 71) || '1', 10), col = (ap7 - 1) % 3, row = Math.floor((ap7 - 1) / 3);
      x0 -= w * col / 2; y0 -= h - row * h / 2; // top row: insertion at the top, baseline about one height lower
    } else {
      const ha = parseInt(gv(e, 72) || '0', 10), va = parseInt(gv(e, 73) || '0', 10);
      if (ha || va) {
        const ax = gf(e, 11), ay = gf(e, 21);
        x0 = ax - w * (ha === 1 || ha === 4 ? 0.5 : ha === 2 ? 1 : 0);
        y0 = ay - (va === 2 ? 0.5 * h : va === 3 ? h : 0) + (ha === 4 ? -0.5 * h : 0);
      }
    }
    const p = ap(M, x0, y0), sc = Math.sqrt(Math.abs(M[0] * M[3] - M[1] * M[2]));
    texts.push({str: s, x: p[0], y: p[1], w: w * sc, h: h * sc, layer, kind: e.type});
  }
  top.forEach(e => emit(e, [1, 0, 0, 1, 0, 0], {layer: '0', dashed: false, inBlock: false, shape: null}, 0));
  let minX = Infinity, minY = Infinity, maxX = -Infinity, maxY = -Infinity;
  segs.forEach(s => { minX = Math.min(minX, s.x1, s.x2); maxX = Math.max(maxX, s.x1, s.x2); minY = Math.min(minY, s.y1, s.y2); maxY = Math.max(maxY, s.y1, s.y2); });
  const notes = [];
  const sk = Object.keys(skipped); if (sk.length) notes.push('Not read: ' + sk.map(k => skipped[k] + ' ' + k).join(', ') + '.');
  return {segments: segs, texts, counts, notes, units, bounds: segs.length ? {minX, minY, maxX, maxY} : null, yDown: false};
  function gv(e, code) { const p = e.g.find(q => q[0] === code); return p ? p[1] : undefined; }
  function gf(e, code) { const v = parseFloat(gv(e, code)); return Number.isFinite(v) ? v : 0; }
}

// ---------------------------------------------------------------- pdf.js operator list -> segments
// Numbers from pdf.js 3.11.174 (lib/pdf.min.js). Pass opts.OPS = pdfjsLib.OPS to be safe with other versions.
const PDF_OPS = {setDash: 6, save: 10, restore: 11, transform: 12, moveTo: 13, lineTo: 14, curveTo: 15, curveTo2: 16, curveTo3: 17, closePath: 18, rectangle: 19,
  stroke: 20, closeStroke: 21, fill: 22, eoFill: 23, fillStroke: 24, eoFillStroke: 25, closeFillStroke: 26, closeEOFillStroke: 27, endPath: 28,
  setStrokeGray: 56, setFillGray: 57, setStrokeRGBColor: 58, setFillRGBColor: 59, constructPath: 91, paintFormXObjectBegin: 74, paintFormXObjectEnd: 75};
function segmentsFromPdfOps(opList, opts) {
  opts = opts || {};
  const O = Object.assign({}, PDF_OPS, opts.OPS || {});
  const fnA = (opList && opList.fnArray) || [], argA = (opList && opList.argsArray) || [];
  const steps = Math.max(2, opts.curveSteps || 8), post = opts.transform || null;
  const segs = [], counts = {paths: 0, shapes: 0, open: 0, skipped_white: 0, curves: 0};
  let ctm = [1, 0, 0, 1, 0, 0], dashed = false, fillWhite = false, strokeWhite = false, shapeN = 0;
  const stack = [];
  let subs = [], cur = null, cp = null;
  const mul = (A, B) => [A[0] * B[0] + A[2] * B[1], A[1] * B[0] + A[3] * B[1], A[0] * B[2] + A[2] * B[3], A[1] * B[2] + A[3] * B[3], A[0] * B[4] + A[2] * B[5] + A[4], A[1] * B[4] + A[3] * B[5] + A[5]];
  const T = (x, y) => { let X = ctm[0] * x + ctm[2] * y + ctm[4], Y = ctm[1] * x + ctm[3] * y + ctm[5]; if (post) { const X2 = post[0] * X + post[2] * Y + post[4]; Y = post[1] * X + post[3] * Y + post[5]; X = X2; } return [X, Y]; };
  const moveTo = (x, y) => { cur = {pts: [T(x, y)], closed: false, curved: false, start: [x, y]}; subs.push(cur); cp = [x, y]; };
  const lineTo = (x, y) => { if (!cur) moveTo(x, y); else { cur.pts.push(T(x, y)); cp = [x, y]; } };
  const bez = (x1, y1, x2, y2, x3, y3) => {
    if (!cur) moveTo(cp ? cp[0] : x1, cp ? cp[1] : y1);
    const [x0, y0] = cp; counts.curves++;
    for (let k = 1; k <= steps; k++) { const t = k / steps, u = 1 - t; cur.pts.push(T(u * u * u * x0 + 3 * u * u * t * x1 + 3 * u * t * t * x2 + t * t * t * x3, u * u * u * y0 + 3 * u * u * t * y1 + 3 * u * t * t * y2 + t * t * t * y3)); }
    cur.curved = true; cp = [x3, y3];
  };
  const close = () => { if (cur) { cur.closed = true; cp = cur.start; cur = null; } };
  const rect = (x, y, w, h) => { moveTo(x, y); lineTo(x + w, y); lineTo(x + w, y + h); lineTo(x, y + h); subs[subs.length - 1].closed = true; cur = null; };
  const pathOp = (op, a, k) => { // returns number of args used
    if (op === O.moveTo) { moveTo(a[k], a[k + 1]); return 2; }
    if (op === O.lineTo) { lineTo(a[k], a[k + 1]); return 2; }
    if (op === O.curveTo) { bez(a[k], a[k + 1], a[k + 2], a[k + 3], a[k + 4], a[k + 5]); return 6; }
    if (op === O.curveTo2) { const c = cp || [a[k], a[k + 1]]; bez(c[0], c[1], a[k], a[k + 1], a[k + 2], a[k + 3]); return 4; } // first control point = current point
    if (op === O.curveTo3) { bez(a[k], a[k + 1], a[k + 2], a[k + 3], a[k + 2], a[k + 3]); return 4; }
    if (op === O.closePath) { close(); return 0; }
    if (op === O.rectangle) { rect(a[k], a[k + 1], a[k + 2], a[k + 3]); return 4; }
    return 0;
  };
  const white = args => { const v = (args || []).map(Number); if (!v.length) return false; const s = v.some(x => x > 1) ? 255 : 1; return v.every(x => x / s >= 0.95); };
  const paint = (filled, stroked, closeAll) => {
    counts.paths++;
    const visible = (filled && !fillWhite) || (stroked && !strokeWhite);
    if (!visible) { counts.skipped_white++; subs = []; cur = null; return; }
    if (closeAll) subs.forEach(s => { s.closed = true; });
    // a filled path is one shape; a stroked-only path is judged per sub-path, because many writers (browsers, some CAD
    // exports) put all lines of one style into a single path: its closed or curved sub-paths are outlines, the rest are lines
    const fillShape = filled && !fillWhite;
    const isShape = fillShape || subs.some(s => s.closed || s.curved);
    const id0 = fillShape ? 'p' + (++shapeN) : null;
    if (isShape) counts.shapes++; else counts.open++;
    subs.forEach(s => {
      const p = s.pts;
      const id = fillShape ? id0 : (s.closed || s.curved) ? 'p' + (++shapeN) : null;
      const oc = !fillShape && s.curved && !s.closed;
      for (let k = 0; k + 1 < p.length; k++) segs.push(Object.assign({x1: p[k][0], y1: p[k][1], x2: p[k + 1][0], y2: p[k + 1][1], shape: id, filled: filled && !fillWhite, stroked, dashed}, oc ? {openCurve: true} : {}));
      if (s.closed && p.length > 2 && hyp(p[p.length - 1][0] - p[0][0], p[p.length - 1][1] - p[0][1]) > 0) segs.push({x1: p[p.length - 1][0], y1: p[p.length - 1][1], x2: p[0][0], y2: p[0][1], shape: id, filled: filled && !fillWhite, stroked, dashed});
    });
    subs = []; cur = null;
  };
  for (let n = 0; n < fnA.length; n++) {
    const op = fnA[n], args = argA[n];
    if (op === O.save) stack.push([ctm, dashed, fillWhite, strokeWhite]);
    else if (op === O.restore) { const s = stack.pop(); if (s) [ctm, dashed, fillWhite, strokeWhite] = s; }
    else if (op === O.transform) ctm = mul(ctm, args);
    else if (op === O.paintFormXObjectBegin) { stack.push([ctm, dashed, fillWhite, strokeWhite]); if (args && Array.isArray(args[0]) && args[0].length === 6) ctm = mul(ctm, args[0]); }
    else if (op === O.paintFormXObjectEnd) { const s = stack.pop(); if (s) [ctm, dashed, fillWhite, strokeWhite] = s; }
    else if (op === O.setDash) { const d = args && args[0]; dashed = Array.isArray(d) && d.length > 0 && d.some(v => v > 0); }
    else if (op === O.setFillRGBColor || op === O.setFillGray) fillWhite = white(args);
    else if (op === O.setStrokeRGBColor || op === O.setStrokeGray) strokeWhite = white(args);
    else if (op === O.constructPath) {
      const ops = args[0], a = args[1]; let k = 0;
      if (!Array.isArray(ops) && !(ops && typeof ops.length === 'number')) continue;
      for (let m = 0; m < ops.length; m++) k += pathOp(ops[m], a, k);
    }
    else if (op === O.moveTo || op === O.lineTo || op === O.curveTo || op === O.curveTo2 || op === O.curveTo3 || op === O.closePath || op === O.rectangle) pathOp(op, args || [], 0);
    else if (op === O.stroke) paint(false, true, false);
    else if (op === O.closeStroke) paint(false, true, true);
    else if (op === O.fill || op === O.eoFill) paint(true, false, true);
    else if (op === O.fillStroke || op === O.eoFillStroke) paint(true, true, true);
    else if (op === O.closeFillStroke || op === O.closeEOFillStroke) paint(true, true, true);
    else if (op === O.endPath) { subs = []; cur = null; }
  }
  return {segments: segs, counts, notes: counts.skipped_white ? [counts.skipped_white + ' white (invisible) paths skipped.'] : []};
}

// ---------------------------------------------------------------- text pieces -> tags
// texts: [{str, x, y, w, h}] with x = left edge and y = baseline. opts.yDown: true when y grows downward (pdf.js viewport, pictures).
// opts.findTags(text) -> [{text, type:'tag'|'line', index}] (pass the planner's CORE.IMP.findTagsInText).
const SIMPLE_TAG_G = /(^|[^\w-])([A-Z]{1,5})-?(\d{2,5})([A-Z]{0,2})(?![\w-])/g;
const SIMPLE_LINE_G = /(^|[^\w"])((?:\d{1,2}(?:[.,]\d{1,2})?\s?(?:"|in)|DN\s?\d{2,4}|\d{2,4})-[A-Z]{1,4}-\d{2,5}(?:-[A-Z0-9]{1,8})*)(?![\w-])/g;
function simpleFindTags(text) {
  const s = String(text || '').toUpperCase(), out = [], taken = [];
  let m;
  SIMPLE_LINE_G.lastIndex = 0;
  while ((m = SIMPLE_LINE_G.exec(s))) { const st = m.index + m[1].length; out.push({text: m[2].replace(/\s+/g, ''), type: 'line', index: st}); taken.push([st, st + m[2].length]); }
  SIMPLE_TAG_G.lastIndex = 0;
  while ((m = SIMPLE_TAG_G.exec(s))) { const st = m.index + m[1].length, en = st + m[0].length - m[1].length; if (taken.some(([a, b]) => st < b && en > a)) continue; if (!/-/.test(m[0])) continue; out.push({text: m[2] + '-' + m[3] + m[4], type: 'tag', index: st}); }
  return out.sort((a, b) => a.index - b.index);
}
// Before the tag finder runs, text pieces are put together the way a reader sees them (opts.join !== false):
//  1. pieces on one baseline with (almost) no gap are one word: some PDF tools write every glyph as its own piece ("T","4","7","5","0");
//  2. a text that is only "TV 4750.03" (2-5 letters, space, 3+ digits) is also tried as "TV-4750.03" when the finder finds nothing in it;
//  3. instrument bubbles: a short letters-only word (FIC) with a number word centred under it (101 or T0023) is one tag (FIC-101).
//     The number word alone then gives no tag (it is the loop number, not an equipment tag). If the number starts with the
//     first letter of the function letters (T0023 under TI), that letter is dropped (TI-0023).
const BUBBLE_STOP = /^(PUMP|TANK|FROM|TO|NOTE|REV|DN|PN|NW|SIZE|DATE|SHEET|NAME|LINE)$/;
function tagsFromTexts(texts, opts) {
  opts = opts || {};
  const find = typeof opts.findTags === 'function' ? opts.findTags : simpleFindTags;
  const yd = opts.yDown ? 1 : -1; // +1: y grows downward
  let T0 = (texts || []).map(t => { const s = String(t.str || t.text || ''), h = +t.h || 1, n = Math.max(1, s.length); return {s, x: +t.x, y: +t.y, w: +t.w || 0.6 * h * n, h}; })
    .filter(t => t.s.trim() && Number.isFinite(t.x) && Number.isFinite(t.y));
  if (opts.join !== false && T0.length) {
    // 1. join pieces along a baseline
    const order = T0.map((t, i) => i).sort((a, b) => (T0[a].y - T0[b].y) || (T0[a].x - T0[b].x) || a - b);
    const used = new Uint8Array(T0.length), J = [];
    order.forEach(i => {
      if (used[i]) return; used[i] = 1;
      let cur = Object.assign({}, T0[i]);
      for (let guard = 0; guard < 200; guard++) {
        let best = -1, bg = Infinity;
        for (const j of order) {
          if (used[j]) continue; const b = T0[j];
          if (Math.abs(b.y - cur.y) > 0.25 * cur.h || Math.abs(b.h - cur.h) > 0.3 * cur.h) continue;
          const gap = b.x - (cur.x + cur.w);
          if (gap < -0.3 * cur.h || gap > 0.45 * cur.h) continue;
          if (gap < bg) { bg = gap; best = j; }
        }
        if (best < 0) break;
        const b = T0[best]; used[best] = 1;
        const sep = bg > 0.2 * cur.h && !/\s$/.test(cur.s) && !/^\s/.test(b.s) ? ' ' : '';
        cur = {s: cur.s + sep + b.s, x: cur.x, y: cur.y, w: Math.max(cur.w, b.x + b.w - cur.x), h: Math.max(cur.h, b.h)};
      }
      J.push(cur);
    });
    T0 = J;
  }
  const out = [], quiet = new Set();
  const emit = (t, s, fs) => {
    const n = Math.max(1, s.length);
    fs.forEach(f => { const len = Math.min(f.text.length, n), cx = t.x + t.w * (f.index + len / 2) / n; out.push({tag: f.text, type: f.type, x: cx, y: t.y - yd * 0.3 * t.h, w: t.w * len / n, h: t.h}); });
  };
  if (opts.join !== false) {
    // 3. bubbles: letters word over a number word
    const isL = t => /^[A-Z]{2,5}$/.test(t.s.trim()) && !BUBBLE_STOP.test(t.s.trim()); // instrument letters: 2-5 (a lone R or C over a number is a note or revision mark)
    const isN = t => /^[A-Z]{0,2}\d{1,6}(?:\.\d{1,3})?[A-Z]{0,2}$/.test(t.s.trim());
    T0.forEach((a, ia) => {
      if (!isL(a)) return;
      const ca = a.x + a.w / 2;
      let best = -1, bd = Infinity;
      T0.forEach((b, ib) => {
        if (ib === ia || !isN(b) || quiet.has(ib)) return;
        const dy = (b.y - a.y) * yd; // baseline distance, positive when b is lower
        if (dy < 0.6 * a.h || dy > 2.2 * a.h || Math.abs(b.h - a.h) > 0.5 * a.h) return;
        const cb = b.x + b.w / 2; if (Math.abs(cb - ca) > 0.6 * Math.max(a.w, b.w, a.h)) return;
        const d = Math.abs(cb - ca) + dy; if (d < bd) { bd = d; best = ib; }
      });
      if (best < 0) return;
      const b = T0[best], L = a.s.trim(), N0 = b.s.trim(), N = N0[0] === L[0] && /^[A-Z]+\d/.test(N0) ? N0.replace(/^[A-Z]+/, '') : N0;
      quiet.add(best); quiet.add(ia);
      const s = L + '-' + N, fs = find(s);
      if (!fs.length) return;
      const x0 = Math.min(a.x, b.x), x1 = Math.max(a.x + a.w, b.x + b.w), yTop = a.y - yd * a.h, yBot = b.y;
      const box = {x: x0, w: x1 - x0, h: Math.abs(yBot - yTop)};
      fs.forEach(f => out.push({tag: f.text, type: f.type, x: box.x + box.w / 2, y: (yTop + yBot) / 2, w: box.w, h: box.h, bubble: true}));
    });
  }
  T0.forEach((t, i) => {
    if (quiet.has(i)) return;
    let fs = find(t.s);
    // 2. a text that is only "TV 4750.03" (2-5 letters, a space, 3+ digits) is tried as "TV-4750.03" when nothing was found
    if (!fs.length && opts.join !== false && /^[A-Z]{2,5} \d{3,}(?:\.\d{1,3})?[A-Z]{0,2}$/.test(t.s.trim())) fs = find(t.s.trim().replace(' ', '-'));
    emit(t, t.s, fs);
  });
  return out;
}

// ---------------------------------------------------------------- raster (scans): binarise, thin, follow, then the vector step
function otsuThreshold(hist) {
  let total = 0, sum = 0; for (let i = 0; i < 256; i++) { total += hist[i]; sum += i * hist[i]; }
  let sumB = 0, wB = 0, best = -1, thr = 127;
  for (let t = 0; t < 256; t++) { wB += hist[t]; if (!wB) continue; const wF = total - wB; if (!wF) break; sumB += t * hist[t]; const mB = sumB / wB, mF = (sum - sumB) / wF, bt = wB * wF * (mB - mF) * (mB - mF); if (bt > best) { best = bt; thr = t; } }
  return thr;
}
function traceRaster(img, tags, opts) {
  opts = opts || {};
  // big scans are first reduced (box average) so the work stays light: about 3 million pixels is enough for lines 2+ pixels wide
  const maxPx = Number.isFinite(opts.maxPixels) ? opts.maxPixels : 3e6;
  if (img.width * img.height > maxPx) {
    const f = Math.ceil(Math.sqrt(img.width * img.height / maxPx)), W2 = Math.floor(img.width / f), H2 = Math.floor(img.height / f), g2 = new Uint8Array(W2 * H2), d0 = img.data, rgba = d0.length !== img.width * img.height;
    for (let y = 0; y < H2; y++) for (let x = 0; x < W2; x++) {
      let sum = 0;
      for (let yy = 0; yy < f; yy++) for (let xx = 0; xx < f; xx++) { const i = (y * f + yy) * img.width + x * f + xx; sum += rgba ? (d0[4 * i + 3] < 128 ? 255 : (d0[4 * i] * 299 + d0[4 * i + 1] * 587 + d0[4 * i + 2] * 114) / 1000) : d0[i]; }
      g2[y * W2 + x] = sum / (f * f);
    }
    const sc = b0 => Object.assign({}, b0, {x: +b0.x / f, y: +b0.y / f, w: (+b0.w || 0) / f, h: (+b0.h || 0) / f});
    const res = traceRaster({width: W2, height: H2, data: g2}, (tags || []).map(sc), Object.assign({}, opts, {maxPixels: Infinity, textBoxes: (opts.textBoxes || []).map(sc)}));
    res.lines.forEach(l => { l.path = l.path.map(p => [p[0] * f, p[1] * f]); });
    res.unconnected.forEach(u => { u.x *= f; u.y *= f; });
    res.arrows.forEach(a => { a.x *= f; a.y *= f; });
    res.raster.reduced_by = f; res.raster.width = img.width; res.raster.height = img.height;
    res.notes.push('The picture was reduced ' + f + ' times (to ' + W2 + ' x ' + H2 + ' pixels) before tracing, to keep the work light.');
    return res;
  }
  const W = img.width, H = img.height, N = W * H, src = img.data;
  const t0 = Date.now(), timing = {}; let tl = t0;
  const tick = k => { const t = Date.now(); timing[k] = t - tl; tl = t; };
  const gray = new Uint8Array(N);
  if (src.length === N) gray.set(src);
  else for (let i = 0, j = 0; i < N; i++, j += 4) gray[i] = src[j + 3] < 128 ? 255 : (src[j] * 299 + src[j + 1] * 587 + src[j + 2] * 114) / 1000;
  const hist = new Array(256).fill(0); for (let i = 0; i < N; i++) hist[gray[i]]++;
  const thr = Number.isFinite(opts.threshold) ? opts.threshold : otsuThreshold(hist);
  let ink = new Uint8Array(N);
  for (let i = 0; i < N; i++) ink[i] = gray[i] <= thr ? 1 : 0;
  // erase text: tag boxes and any other word boxes (OCR gives a box for every word)
  const boxes = (tags || []).concat(opts.textBoxes || []);
  boxes.forEach(b => {
    if (!b || !Number.isFinite(+b.x) || !(+b.w > 0) || !(+b.h > 0)) return;
    const x0 = Math.max(0, Math.floor(+b.x - b.w / 2 - 2)), x1 = Math.min(W - 1, Math.ceil(+b.x + b.w / 2 + 2)), y0 = Math.max(0, Math.floor(+b.y - b.h / 2 - 2)), y1 = Math.min(H - 1, Math.ceil(+b.y + b.h / 2 + 2));
    for (let y = y0; y <= y1; y++) ink.fill(0, y * W + x0, y * W + x1 + 1);
  });
  for (let x = 0; x < W; x++) { ink[x] = 0; ink[N - W + x] = 0; }
  for (let y = 0; y < H; y++) { ink[y * W] = 0; ink[y * W + W - 1] = 0; }
  // despeckle: lone dots out, pin holes in strokes filled
  {
    const o = new Uint8Array(N);
    for (let y = 1; y < H - 1; y++) for (let x = 1; x < W - 1; x++) {
      const i = y * W + x, c = ink[i - W - 1] + ink[i - W] + ink[i - W + 1] + ink[i - 1] + ink[i + 1] + ink[i + W - 1] + ink[i + W] + ink[i + W + 1];
      o[i] = ink[i] ? (c <= 1 ? 0 : 1) : (c >= 7 ? 1 : 0);
    }
    ink = o;
  }
  // small specks (connected groups under minBlob pixels) out
  const minBlob = opts.minBlob || 8;
  {
    const lab = new Int32Array(N), st = [];
    let nl = 0;
    for (let i = 0; i < N; i++) {
      if (!ink[i] || lab[i]) continue;
      nl++; const mem = [i]; lab[i] = nl; st.push(i);
      while (st.length) { const p = st.pop(), x = p % W; for (let dy = -W; dy <= W; dy += W) for (let dx = -1; dx <= 1; dx++) { const qq = p + dy + dx; if ((dx === -1 && x === 0) || (dx === 1 && x === W - 1)) continue; if (qq >= 0 && qq < N && ink[qq] && !lab[qq]) { lab[qq] = nl; st.push(qq); mem.push(qq); } } }
      if (mem.length < minBlob) mem.forEach(p => { ink[p] = 0; });
    }
  }
  tick('binarise');
  // chessboard distance to the background
  const dt = new Uint16Array(N);
  for (let y = 1; y < H - 1; y++) for (let x = 1; x < W - 1; x++) { const i = y * W + x; if (ink[i]) dt[i] = 1 + Math.min(dt[i - W - 1], dt[i - W], dt[i - W + 1], dt[i - 1]); }
  for (let y = H - 2; y >= 1; y--) for (let x = W - 2; x >= 1; x--) { const i = y * W + x; if (ink[i]) dt[i] = Math.min(dt[i], 1 + Math.min(dt[i + W + 1], dt[i + W], dt[i + W - 1], dt[i + 1])); }
  // skeleton (Zhang-Suen thinning)
  const sk = ink.slice();
  {
    let list = []; for (let i = 0; i < N; i++) if (sk[i]) list.push(i);
    const del = [];
    for (let changed = true; changed;) {
      changed = false;
      for (let pass = 0; pass < 2; pass++) {
        del.length = 0;
        for (const i of list) {
          if (!sk[i]) continue;
          const p2 = sk[i - W], p3 = sk[i - W + 1], p4 = sk[i + 1], p5 = sk[i + W + 1], p6 = sk[i + W], p7 = sk[i + W - 1], p8 = sk[i - 1], p9 = sk[i - W - 1];
          const B = p2 + p3 + p4 + p5 + p6 + p7 + p8 + p9; if (B < 2 || B > 6) continue;
          const A = (!p2 && p3) + (!p3 && p4) + (!p4 && p5) + (!p5 && p6) + (!p6 && p7) + (!p7 && p8) + (!p8 && p9) + (!p9 && p2); if (A !== 1) continue;
          if (pass === 0 ? (p2 * p4 * p6 || p4 * p6 * p8) : (p2 * p4 * p8 || p2 * p6 * p8)) continue;
          del.push(i);
        }
        if (del.length) { changed = true; for (const i of del) sk[i] = 0; }
      }
      list = list.filter(i => sk[i]);
    }
  }
  tick('thin');
  const skel = []; for (let i = 0; i < N; i++) if (sk[i]) skel.push(i);
  const dts = skel.map(i => dt[i]).sort((a, b) => a - b);
  const w2 = Math.max(1, dts.length ? dts[Math.floor(dts.length / 2)] : 1); // half stroke width (pixels)
  const diagPx = hyp(W, H);
  // thick blobs: filled arrowheads and junction dots (ink thicker than a line)
  const blobs = [];
  const N8a = [-W - 1, -W, -W + 1, -1, 1, W - 1, W, W + 1], UPL = [-W - 1, -W, -W + 1, -1], DNR = [W + 1, W, W - 1, 1];
  {
    const core = new Uint8Array(N), lab = new Int32Array(N), thick = w2 + 1;
    for (let i = 0; i < N; i++) if (ink[i] && dt[i] >= thick) core[i] = 1;
    let nl = 0; const st = [];
    for (let i = 0; i < N; i++) {
      if (!core[i] || lab[i]) continue;
      nl++; const mem = [i]; lab[i] = nl; st.push(i);
      while (st.length) { const p = st.pop(); for (let k = 0; k < 8; k++) { const qq = p + N8a[k]; if (core[qq] && !lab[qq]) { lab[qq] = nl; st.push(qq); mem.push(qq); } } }
      if (mem.length < 4) continue;
      let cx = 0, cy = 0, md = 0; mem.forEach(p => { cx += p % W; cy += (p / W) | 0; if (dt[p] > md) md = dt[p]; }); cx /= mem.length; cy /= mem.length;
      let sxx = 0, syy = 0, sxy = 0; mem.forEach(p => { const x = p % W - cx, y = ((p / W) | 0) - cy; sxx += x * x; syy += y * y; sxy += x * y; });
      const tr = (sxx + syy) / mem.length, de = (sxx * syy - sxy * sxy) / (mem.length * mem.length), disc = Math.sqrt(Math.max(0, tr * tr / 4 - de));
      const l1 = tr / 2 + disc, l2 = Math.max(0.25, tr / 2 - disc);
      const R = 3 * md + 2 * w2 + 2;
      // axis = the line running through the blob: the direction with the most ink in a thin strip beyond the blob, both sides
      let bestA = 0, bestC = -1;
      for (let k = 0; k < 36; k++) {
        const a = k * Math.PI / 36, u = Math.cos(a), v = Math.sin(a); let c = 0;
        for (let t = Math.ceil(R); t <= Math.ceil(2.5 * R); t++) for (const sg of [1, -1]) for (let o = -1; o <= 1; o++) {
          const x = Math.round(cx + sg * t * u - o * v), y = Math.round(cy + sg * t * v + o * u);
          if (x >= 0 && y >= 0 && x < W && y < H && ink[y * W + x]) c++;
        }
        if (c > bestC) { bestC = c; bestA = a; }
      }
      const u = Math.cos(bestA), v = Math.sin(bestA);
      // wings = ink near the blob but off the line; a triangle has 3/4 of its wing area on the base side
      const al = []; const x0 = Math.max(0, Math.floor(cx - R)), x1 = Math.min(W - 1, Math.ceil(cx + R)), y0 = Math.max(0, Math.floor(cy - R)), y1 = Math.min(H - 1, Math.ceil(cy + R));
      for (let y = y0; y <= y1; y++) for (let x = x0; x <= x1; x++) { if (!ink[y * W + x]) continue; const dx = x - cx, dy = y - cy; if (dx * dx + dy * dy > R * R) continue; const along = dx * u + dy * v, perp = -dx * v + dy * u; if (Math.abs(perp) > w2 + 1) al.push(along); }
      // filled triangle: split at the middle of the wings, the base half holds about 3/4; open V: almost all wing ink lies behind the tip
      let nB = 0, nF = 0, cB = 0, cF = 0;
      if (al.length) { const mn = Math.min(...al), mx = Math.max(...al), mid = (mn + mx) / 2; al.forEach(a => { if (a < mid) nB++; else if (a > mid) nF++; if (a < 0) cB++; else if (a > 0) cF++; }); }
      const ratio = Math.max(nB, nF) / Math.max(1, Math.min(nB, nF)), ratioC = Math.max(cB, cF) / Math.max(1, Math.min(cB, cF));
      const diam = 2 * (md + w2);
      if (opts.debugBlobs) opts.debugBlobs.push({x: Math.round(cx), y: Math.round(cy), n: mem.length, md, wings: al.length, ratio: Math.round(ratio * 100) / 100, ratioC: Math.round(ratioC * 100) / 100, round: Math.round(l1 / l2 * 100) / 100});
      const dotSize = diam <= Math.max(DEF.dotFrac * diagPx, 4 * w2 + 2);
      if (l1 / l2 < 1.6 && ratioC < 2 && dotSize) blobs.push({kind: 'dot', x: cx, y: cy, r: md + w2, md, ratio}); // round core, ink even around the centre
      else if (al.length >= 6 && (ratio >= 1.8 || ratioC >= 3)) { const sg = (ratio >= 1.8 ? nF < nB : cF < cB) ? 1 : -1; blobs.push({kind: 'arrow', x: cx, y: cy, dx: sg * u, dy: sg * v, ax: u, ay: v, size: 4 * md + 2 * w2, md, ratio}); }
      else if (ratio < 1.5 && ratioC < 1.5 && l1 / l2 < 4 && dotSize) blobs.push({kind: 'dot', x: cx, y: cy, r: md + w2, md, ratio});
    }
  }
  // prune skeleton spurs: hairs everywhere, and the side branches a filled arrowhead or dot leaves behind
  const nbCount = i => sk[i - W - 1] + sk[i - W] + sk[i - W + 1] + sk[i - 1] + sk[i + 1] + sk[i + W - 1] + sk[i + W] + sk[i + W + 1];
  const N8 = [-W, -W + 1, 1, W + 1, W, W - 1, -1, -W - 1];
  const crossNo = i => { let c = 0; for (let k = 0; k < 8; k++) if (!sk[i + N8[k]] && sk[i + N8[(k + 1) % 8]]) c++; return c; };
  function prune(maxLenAt) {
    let removed = 0;
    for (let i = 0; i < N; i++) {
      if (!sk[i] || nbCount(i) !== 1) continue;
      const lim = maxLenAt(i); if (lim <= 0) continue;
      const along = lim.axis, limit = lim.n;
      const path = [i]; let cur = i, prev = -1, ok = false;
      while (path.length <= limit) {
        const nx = N8.map(d => cur + d).filter(qq => sk[qq] && qq !== prev && !path.includes(qq));
        if (!nx.length) break;
        if (nx.length > 1 || nbCount(nx[0]) > 2) { ok = true; break; }
        prev = cur; cur = nx[0]; path.push(cur);
      }
      if (ok && path.length <= limit) {
        if (along) { const e = path[path.length - 1], dx = (i % W) - (e % W), dy = ((i / W) | 0) - ((e / W) | 0), l = hyp(dx, dy) || 1; if (Math.abs((dx * along[0] + dy * along[1]) / l) >= 0.9) continue; }
        path.forEach(p => { sk[p] = 0; }); removed += path.length;
      }
    }
    return removed;
  }
  for (let rep = 0; rep < 2; rep++) {
    prune(i => {
      const x = i % W, y = (i / W) | 0;
      let lim = {n: w2 + 2, axis: null};
      blobs.forEach(b => {
        const R = 3 * b.md + 2 * w2 + 4;
        if (hyp(x - b.x, y - b.y) > R) return;
        if (b.kind === 'arrow') { const n = Math.ceil(4 * b.md + 2 * w2 + 4); if (n > lim.n) lim = {n, axis: [b.ax, b.ay]}; }
        else { const n = Math.ceil(b.md + 2 * w2 + 3); if (n > lim.n) lim = {n, axis: null}; }
      });
      return lim;
    });
  }
  tick('blobs_prune');
  // background regions: small closed ones (or ones holding a tag label) are symbol insides
  const bgLab = new Int32Array(N), regs = [null];
  {
    const st = [];
    for (let i = 0; i < N; i++) {
      if (ink[i] || bgLab[i]) continue;
      const id = regs.length, r = {id, area: 0, minX: W, minY: H, maxX: 0, maxY: 0, border: false, tag: false, sym: false};
      regs.push(r); bgLab[i] = id; st.push(i);
      while (st.length) {
        const p = st.pop(), x = p % W, y = (p / W) | 0; r.area++;
        if (x < r.minX) r.minX = x; if (x > r.maxX) r.maxX = x; if (y < r.minY) r.minY = y; if (y > r.maxY) r.maxY = y;
        if (x === 0 || y === 0 || x === W - 1 || y === H - 1) r.border = true;
        if (x > 0 && !ink[p - 1] && !bgLab[p - 1]) { bgLab[p - 1] = id; st.push(p - 1); }
        if (x < W - 1 && !ink[p + 1] && !bgLab[p + 1]) { bgLab[p + 1] = id; st.push(p + 1); }
        if (y > 0 && !ink[p - W] && !bgLab[p - W]) { bgLab[p - W] = id; st.push(p - W); }
        if (y < H - 1 && !ink[p + W] && !bgLab[p + W]) { bgLab[p + W] = id; st.push(p + W); }
      }
    }
    (tags || []).forEach(t => { if (t.type === 'line') return; const x = Math.round(+t.x), y = Math.round(+t.y); if (x >= 0 && y >= 0 && x < W && y < H) { const l = bgLab[y * W + x]; if (l) regs[l].tag = true; } });
    const smallArea = Math.pow(0.05 * diagPx, 2), minHole = Math.max(10, 4 * w2 * w2);
    regs.forEach(r => { if (r && !r.border && r.area >= minHole && (r.area <= smallArea || (r.tag && r.area <= 0.25 * N))) r.sym = true; });
  }
  // distance (chessboard) from every pixel to the nearest symbol region, carrying that region's label
  const sd = new Uint16Array(N).fill(65535), sl = new Int32Array(N);
  for (let i = 0; i < N; i++) { const l = bgLab[i]; if (l && regs[l].sym) { sd[i] = 0; sl[i] = l; } }
  for (let y = 1; y < H - 1; y++) for (let x = 1; x < W - 1; x++) { const i = y * W + x; for (let k = 0; k < 4; k++) { const j = i + UPL[k]; if (sd[j] + 1 < sd[i]) { sd[i] = sd[j] + 1; sl[i] = sl[j]; } } }
  for (let y = H - 2; y >= 1; y--) for (let x = W - 2; x >= 1; x--) { const i = y * W + x; for (let k = 0; k < 4; k++) { const j = i + DNR[k]; if (sd[j] + 1 < sd[i]) { sd[i] = sd[j] + 1; sl[i] = sl[j]; } } }
  tick('regions');
  // skeleton graph: end pixels and junction pixels are nodes; follow the pixels between them
  const isNode = new Uint8Array(N), nodeId = new Int32Array(N).fill(-1);
  const gNodes = [];
  for (let i = 0; i < N; i++) { if (!sk[i]) continue; const c = crossNo(i), nb = nbCount(i); if (c === 1 || nb === 1) isNode[i] = 1; else if (c >= 3) isNode[i] = 2; }
  for (let i = 0; i < N; i++) {
    if (!isNode[i] || nodeId[i] >= 0) continue;
    const id = gNodes.length, mem = [i]; nodeId[i] = id;
    if (isNode[i] === 2) for (let k = 0; k < mem.length; k++) for (const d of N8) { const qq = mem[k] + d; if (isNode[qq] === 2 && nodeId[qq] < 0) { nodeId[qq] = id; mem.push(qq); } }
    let sx = 0, sy = 0; mem.forEach(p => { sx += p % W; sy += (p / W) | 0; });
    gNodes.push({id, x: sx / mem.length, y: sy / mem.length, junction: isNode[i] === 2, px: mem});
  }
  const visited = new Uint8Array(N), gEdges = [];
  const walk = (startNode, first) => {
    const path = [first]; visited[first] = 1;
    let cur = first, prev = -1;
    for (let guard = 0; guard < N; guard++) {
      let nodeHit = -1, nx = -1, nxFour = false;
      const early = path.length < 3;
      for (let k = 0; k < 8; k++) {
        const qq = cur + N8[k];
        if (!sk[qq] || qq === prev) continue;
        if (isNode[qq] && nodeId[qq] >= 0) { if (nodeId[qq] !== startNode || !early) { nodeHit = qq; break; } continue; }
        if (visited[qq]) continue;
        const four = (k & 1) === 0; // N8 order: up, up-right, right, down-right, down, down-left, left, up-left
        if (nx < 0 || (four && !nxFour)) { nx = qq; nxFour = four; }
      }
      if (nodeHit >= 0) return {pts: path, end: nodeId[nodeHit]};
      if (nx < 0) return {pts: path, end: -1};
      for (let k = 0; k < 8; k++) { const qq = cur + N8[k]; if (qq !== nx && sk[qq] && !visited[qq] && !isNode[qq]) { const dx = Math.abs((qq % W) - (nx % W)), dy = Math.abs(((qq / W) | 0) - ((nx / W) | 0)); if (dx <= 1 && dy <= 1) visited[qq] = 1; } }
      visited[nx] = 1; path.push(nx); prev = cur; cur = nx;
    }
    return {pts: path, end: -1};
  };
  const pairSeen = new Set();
  gNodes.forEach(n => {
    n.px.forEach(p => N8.forEach(d => {
      const qq = p + d;
      if (!sk[qq]) return;
      if (isNode[qq]) { const m = nodeId[qq]; if (m > n.id && !pairSeen.has(n.id + ',' + m)) { pairSeen.add(n.id + ',' + m); gEdges.push({a: n.id, b: m, pts: [p, qq]}); } return; }
      if (visited[qq]) return;
      const r = walk(n.id, qq);
      if (r.end < 0) { // dead end without a node: make one
        const last = r.pts[r.pts.length - 1], id = gNodes.length;
        gNodes.push({id, x: last % W, y: (last / W) | 0, junction: false, px: [last]}); nodeId[last] = id;
        gEdges.push({a: n.id, b: id, pts: [p].concat(r.pts)});
      } else gEdges.push({a: n.id, b: r.end, pts: [p].concat(r.pts)});
    }));
  });
  skel.forEach(i => { // closed loops with no node at all (a lone circle)
    if (!sk[i] || isNode[i] || visited[i]) return;
    const id = gNodes.length; gNodes.push({id, x: i % W, y: (i / W) | 0, junction: false, px: [i]}); nodeId[i] = id; isNode[i] = 1;
    const r = walk(id, N8.map(d => i + d).find(qq => sk[qq] && !visited[qq]) || i);
    if (r.pts.length >= 8) gEdges.push({a: id, b: id, pts: [i].concat(r.pts, [i])});
  });
  tick('graph');
  // junctions closer than a stroke width are one junction (a crossing often thins to two close forks)
  const ufn = new UF(gNodes.length), mergeLen = 2 * w2 + 3;
  gEdges.forEach(e => { if (e.a !== e.b && gNodes[e.a].junction && gNodes[e.b].junction && e.pts.length <= mergeLen) { ufn.u(e.a, e.b); e.dead = true; } });
  const mNodes = new Map();
  gNodes.forEach(n => { const r = ufn.f(n.id); let m = mNodes.get(r); if (!m) mNodes.set(r, m = {id: r, sx: 0, sy: 0, c: 0, ends: []}); m.sx += n.x * n.px.length; m.sy += n.y * n.px.length; m.c += n.px.length; });
  mNodes.forEach(m => { m.x = m.sx / m.c; m.y = m.sy / m.c; });
  const edgesL = gEdges.filter(e => !e.dead).map(e => ({a: ufn.f(e.a), b: ufn.f(e.b), pts: e.pts.map(p => [p % W, (p / W) | 0]), alive: true}));
  edgesL.forEach(e => { if (e.a === e.b && e.pts.length < 8) e.alive = false; });
  // crossings: a 4-way junction with no dot whose branches pair up straight is two lines crossing, not a junction
  const dotsB = blobs.filter(b => b.kind === 'dot');
  const dirAt = (pts, m) => { const want = 3 * w2 + 6; let q = pts[pts.length - 1]; for (const pt of pts) if (hyp(pt[0] - m.x, pt[1] - m.y) >= want) { q = pt; break; } const l = hyp(q[0] - m.x, q[1] - m.y) || 1; return [(q[0] - m.x) / l, (q[1] - m.y) / l]; };
  let crossPairs = 0;
  Array.from(mNodes.values()).sort((p, q2) => p.id - q2.id).forEach(m => {
    const ends = []; // [edge index, points ordered away from m, far node]
    edgesL.forEach((e, k) => { if (!e.alive || e.a === e.b) return; if (e.a === m.id) ends.push([k, e.pts, e.b]); else if (e.b === m.id) ends.push([k, e.pts.slice().reverse(), e.a]); });
    if (ends.length !== 4) return;
    if (dotsB.some(d => hyp(d.x - m.x, d.y - m.y) <= d.r + w2 + 3)) return;
    const dirs = ends.map(en => dirAt(en[1], m));
    let best = null, bs = -Infinity;
    [[[0, 1], [2, 3]], [[0, 2], [1, 3]], [[0, 3], [1, 2]]].forEach(pp => { const s = Math.min(...pp.map(([a, b]) => -(dirs[a][0] * dirs[b][0] + dirs[a][1] * dirs[b][1]))); if (s > bs) { bs = s; best = pp; } });
    if (bs < Math.cos(30 * Math.PI / 180)) return;
    m.crossing = true; crossPairs++;
    best.forEach(([ia, ib]) => {
      const A = ends[ia], B = ends[ib];
      edgesL[A[0]].alive = false; edgesL[B[0]].alive = false;
      edgesL.push({a: A[2], b: B[2], pts: A[1].slice().reverse().concat([[m.x, m.y]], B[1]), alive: true, through: true});
    });
  });
  // simplify each pixel chain (Douglas-Peucker) and decide: symbol outline or line
  const dpEps = Math.max(1, 0.75 * w2);
  const dp = pts => { if (pts.length <= 2) return pts.slice(); const keep = new Uint8Array(pts.length); keep[0] = keep[pts.length - 1] = 1; const st = [[0, pts.length - 1]];
    while (st.length) { const [a, b] = st.pop(); let md = -1, mi = -1; const s = {x1: pts[a][0], y1: pts[a][1], x2: pts[b][0], y2: pts[b][1]}; for (let k = a + 1; k < b; k++) { const d = segPoint(s, pts[k][0], pts[k][1]).d; if (d > md) { md = d; mi = k; } } if (md > dpEps) { keep[mi] = 1; st.push([a, mi], [mi, b]); } }
    return pts.filter((p, k) => keep[k]); };
  let segs = [];
  edgesL.forEach(e => {
    if (!e.alive) return;
    const pts = e.pts.slice();
    const ma = mNodes.get(e.a), mb = mNodes.get(e.b);
    pts[0] = [ma.x, ma.y]; pts[pts.length - 1] = [mb.x, mb.y];
    let symVotes = new Map(), nSym = 0;
    e.pts.forEach(p => { const i = Math.round(p[1]) * W + Math.round(p[0]); if (i >= 0 && i < N && sd[i] <= w2 + 2) { nSym++; symVotes.set(sl[i], (symVotes.get(sl[i]) || 0) + 1); } });
    let shape = null;
    if (nSym >= 0.7 * e.pts.length) { let bl = 0, bc = -1; symVotes.forEach((c, l) => { if (c > bc || (c === bc && l < bl)) { bc = c; bl = l; } }); shape = 'R' + bl; }
    const s2 = dp(pts);
    for (let k = 0; k + 1 < s2.length; k++) if (hyp(s2[k + 1][0] - s2[k][0], s2[k + 1][1] - s2[k][1]) > 0) segs.push({x1: s2[k][0], y1: s2[k][1], x2: s2[k + 1][0], y2: s2[k + 1][1], shape, dashed: false});
  });
  // dashed lines: small loose pieces (no long line attached) in a row with small gaps become one dashed (signal) line
  const dashMax = 0.03 * diagPx, dashGap = Number.isFinite(opts.dashGap) ? opts.dashGap : 0.018 * diagPx;
  let dashedChains = 0;
  {
    const kp = (x, y) => Math.round(x * 4) + ',' + Math.round(y * 4);
    const at = new Map();
    const onShape = new Set();
    segs.forEach((s0, k) => { if (s0.shape !== null) { onShape.add(kp(s0.x1, s0.y1)); onShape.add(kp(s0.x2, s0.y2)); return; } [[s0.x1, s0.y1], [s0.x2, s0.y2]].forEach(p => { const q2 = kp(p[0], p[1]); if (!at.has(q2)) at.set(q2, []); at.get(q2).push(k); }); });
    const ufc = new UF(segs.length);
    at.forEach(ks => { for (let k = 1; k < ks.length; k++) ufc.u(ks[0], ks[k]); });
    const groups = new Map();
    segs.forEach((s0, k) => { if (s0.shape !== null) return; const r = ufc.f(k); if (!groups.has(r)) groups.set(r, {ks: [], len: 0, pts: [], long: false}); const g = groups.get(r); g.ks.push(k); const l = hyp(s0.x2 - s0.x1, s0.y2 - s0.y1); g.len += l; if (l > dashMax) g.long = true; g.pts.push([s0.x1, s0.y1], [s0.x2, s0.y2]); });
    const cand = [];
    groups.forEach(g => {
      if (g.long || g.len > 1.5 * dashMax) return;
      let best = -1, A = null, B = null;
      for (let i = 0; i < g.pts.length; i++) for (let j = i + 1; j < g.pts.length; j++) { const d = hyp(g.pts[i][0] - g.pts[j][0], g.pts[i][1] - g.pts[j][1]); if (d > best) { best = d; A = g.pts[i]; B = g.pts[j]; } }
      if (best <= 0 || best > dashMax) return;
      if (onShape.has(kp(A[0], A[1])) && onShape.has(kp(B[0], B[1]))) return; // joins two symbol outlines: a valve stem, not a dash
      cand.push({ks: g.ks, ends: [[A[0], A[1], B[0], B[1]], [B[0], B[1], A[0], A[1]]]}); // [end x, end y, other end x, other end y]
    });
    const ufd = new UF(cand.length), links = [];
    for (let a = 0; a < cand.length; a++) for (let b = a + 1; b < cand.length; b++) {
      let bestL = null, bd = Infinity;
      for (const ea of cand[a].ends) for (const eb of cand[b].ends) {
        const d = hyp(ea[0] - eb[0], ea[1] - eb[1]);
        if (d > dashGap || d >= bd) continue;
        if (d > 3 * w2 + 3) { // away from corners the gap must continue both pieces
          const g = [(eb[0] - ea[0]) / d, (eb[1] - ea[1]) / d];
          const la = hyp(ea[0] - ea[2], ea[1] - ea[3]) || 1, lb = hyp(eb[0] - eb[2], eb[1] - eb[3]) || 1;
          const ua = [(ea[0] - ea[2]) / la, (ea[1] - ea[3]) / la], ub = [(eb[2] - eb[0]) / lb, (eb[3] - eb[1]) / lb];
          if (ua[0] * g[0] + ua[1] * g[1] < 0.9 || ub[0] * g[0] + ub[1] * g[1] < 0.9) continue;
        }
        bd = d; bestL = [ea, eb, a];
      }
      if (bestL) { ufd.u(a, b); links.push(bestL); }
    }
    const gc = new Map(); links.forEach(l => { const r = ufd.f(l[2]); gc.set(r, (gc.get(r) || 0) + 1); });
    const roots = new Set(); gc.forEach((c, r) => { if (c >= 2) roots.add(r); });
    cand.forEach((pc, a) => { if (roots.has(ufd.f(a))) pc.ks.forEach(k => { segs[k].dashed = true; }); });
    links.forEach(l => { if (roots.has(ufd.f(l[2]))) segs.push({x1: l[0][0], y1: l[0][1], x2: l[1][0], y2: l[1][1], shape: null, dashed: true}); });
    dashedChains = roots.size;
  }
  // skew: rotate everything so long lines run square to the page (scans are often 1-2 degrees off)
  let skew = 0;
  {
    const arr = [];
    segs.forEach(s => { const len = hyp(s.x2 - s.x1, s.y2 - s.y1); if (s.shape === null && len >= 0.04 * diagPx) { let a = Math.atan2(s.y2 - s.y1, s.x2 - s.x1) * 180 / Math.PI; a = ((a % 90) + 90) % 90; if (a > 45) a -= 90; arr.push([a, len]); } });
    arr.sort((p, q2) => p[0] - q2[0]);
    const tot = arr.reduce((s, a) => s + a[1], 0); let acc = 0;
    for (const a of arr) { acc += a[1]; if (acc >= tot / 2) { skew = a[0]; break; } }
    if (Math.abs(skew) < 0.05 || Math.abs(skew) > 10 || opts.deskew === false) skew = 0;
  }
  const cx = W / 2, cy = H / 2, ca = Math.cos(-skew * Math.PI / 180), sa = Math.sin(-skew * Math.PI / 180);
  const rot = (x, y) => [cx + (x - cx) * ca - (y - cy) * sa, cy + (x - cx) * sa + (y - cy) * ca];
  const unrot = (x, y) => [cx + (x - cx) * ca + (y - cy) * sa, cy - (x - cx) * sa + (y - cy) * ca];
  segs = segs.map(s => { const a = rot(s.x1, s.y1), b = rot(s.x2, s.y2); return Object.assign({}, s, {x1: a[0], y1: a[1], x2: b[0], y2: b[1]}); });
  const tagsR = (tags || []).map(t => { const p = rot(+t.x, +t.y); return Object.assign({}, t, {x: p[0], y: p[1]}); });
  const dotsR = dotsB.map(d => { const p = rot(d.x, d.y); return {x: p[0], y: p[1], r: d.r}; });
  const arrowsR = blobs.filter(b => b.kind === 'arrow').map(b => { const p = rot(b.x, b.y); return {x: p[0], y: p[1], dx: b.dx * ca - b.dy * sa, dy: b.dx * sa + b.dy * ca, size: b.size, src: 'raster blob'}; });
  let D = 0; { let a = Infinity, b = Infinity, c = -Infinity, d = -Infinity; segs.forEach(s => { a = Math.min(a, s.x1, s.x2); b = Math.min(b, s.y1, s.y2); c = Math.max(c, s.x1, s.x2); d = Math.max(d, s.y1, s.y2); }); D = hyp(c - a, d - b) || diagPx; }
  const vopts = Object.assign({}, opts.vector || {}, {dots: dotsR, arrows: arrowsR, ignoreLayers: null, textBoxes: [], confScale: Number.isFinite(opts.confScale) ? opts.confScale : 0.8,
    snapTol: Number.isFinite(opts.snapTol) ? opts.snapTol : Math.max(DEF.snapFrac * D, 2 * w2 + 2), signalTol: 0.5 * dashGap, classify: opts.classify});
  tick('vectorise');
  const res = traceVector(segs, tagsR, vopts);
  tick('trace');
  // back to picture pixels
  res.lines.forEach(l => { l.path = l.path.map(p => unrot(p[0], p[1]).map(r4)); });
  res.unconnected.forEach(u => { const p = unrot(u.x, u.y); u.x = r4(p[0]); u.y = r4(p[1]); });
  res.arrows.forEach(a => { const p = unrot(a.x, a.y); a.x = r4(p[0]); a.y = r4(p[1]); const dx = a.dx * ca + a.dy * sa, dy = -a.dx * sa + a.dy * ca; a.dx = r4(dx); a.dy = r4(dy); });
  res.raster = {width: W, height: H, threshold: thr, half_stroke_px: w2, skeleton_px: skel.length, blobs_arrow: arrowsR.length, blobs_dot: dotsR.length, crossings_paired: crossPairs, dashed_chains: dashedChains,
    skew_deg: Math.round(skew * 100) / 100, segments: segs.length, ms: Date.now() - t0, timing};
  res.input = {segments: segs, dots: dotsR, arrows: arrowsR, tags: tagsR, opts: {snapTol: vopts.snapTol, signalTol: vopts.signalTol, confScale: vopts.confScale}};
  res.notes.push('Raster tracing is weaker than vector tracing: check every proposed line.');
  return res;
}

// ---------------------------------------------------------------- review rows (the integration hook)
// result -> rows for showReview(). Process lines become place 'line' rows (from_tag, to_tag, flow_direction filled);
// signal links become place 'ignore' rows (shown for information; they can be turned into a loop by hand).
function toReviewRows(result, opts) {
  opts = opts || {};
  const src = (opts.source || 'drawing') + ' (traced line)';
  const b = opts.bounds || null; // {minX, minY, maxX, maxY} of the page/underlay in drawing units, for x_frac / y_frac
  const yDown = !!opts.yDown;
  let n = 0;
  return (result.lines || []).map(l => {
    const mid = l.path && l.path.length ? l.path[Math.floor(l.path.length / 2)] : [0, 0];
    const fx = b ? (mid[0] - b.minX) / ((b.maxX - b.minX) || 1) : 0, fy = b ? (yDown ? (mid[1] - b.minY) : (b.maxY - mid[1])) / ((b.maxY - b.minY) || 1) : 0;
    const sig = l.layer === 'signal';
    return {tag: l.line_no || (sig ? 'SIG-' : 'NEW-') + (++n), place: sig ? 'ignore' : 'line', kind: sig ? 'signal' : 'line', chapter: sig ? '' : '6.1',
      from_tag: l.from_tag, to_tag: l.to_tag, flow_direction: l.flow === 'forward' ? 'forward' : '', via: l.via.slice(), branches: l.branches.slice(),
      note: (sig ? 'signal link ' : 'traced line ') + (l.from_tag || '(open end)') + ' -> ' + (l.to_tag || '(open end)') + (l.via.length ? ' via ' + l.via.join(', ') : '') + ' (confidence ' + Math.round(l.confidence * 100) + ' %)',
      extra_note: l.reason, source: src, traced: true, confidence: l.confidence, x_frac: Math.round(fx * 1000) / 1000, y_frac: Math.round(fy * 1000) / 1000};
  });
}

return {VERSION, DEF, LOOSE, looseLineShapes, traceVector, traceRaster, segmentsFromDxf, segmentsFromPdfOps, tagsFromTexts, toReviewRows, defaultClassify, simpleFindTags, otsuThreshold, PDF_OPS};
});
