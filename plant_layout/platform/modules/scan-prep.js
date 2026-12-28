/* scan-prep.js - image preparation before OCR, and a tolerant tag parser for scanned P&IDs.
 * Plain JavaScript. In a browser it sets window.PCM_SCAN; in node it is module.exports.
 * No network, no other files. Method and test results: docs/scan-and-symbols.md.
 *
 * Image steps (all on grey pixels, one image at a time):
 *   toGray -> contrastStretch -> adaptiveThreshold (local Sauvola threshold from block statistics)
 *   -> estimateSkew (projection profile, +-5 deg) -> estimate text cap height (connected components)
 *   -> resample (turn back by the skew and scale so capitals are about 30 px high, in one step)
 *   -> adaptiveThreshold again -> clean (remove specks; optionally remove big shapes: pipes, bubbles, symbols)
 *   -> tiles with overlap for big sheets. mapBox() takes a box on the processed picture back to the sheet.
 * Parser: words from Tesseract -> tags such as FIC-101A, PT-2001, 100-CW-110-A1, with
 *   position-aware fixing of O/0, I/1, S/5, B/8, Z/2 (and Q/D/G), merging of a tag split over two text
 *   lines in a bubble or over two words, and a confidence per tag. Low confidence -> flag 'check'.
 */
(function (root, factory) {
  const api = factory();
  if (typeof module === 'object' && module.exports) module.exports = api;
  if (typeof window !== 'undefined') window.PCM_SCAN = api;
})(this, function () {
  'use strict';

  // ---------------- grey pictures: {w, h, data: Uint8ClampedArray}; black/white: {w, h, data: Uint8Array, 1 = ink} ----------------
  function toGray(img) {
    const w = img.width, h = img.height, d = img.data, g = new Uint8ClampedArray(w * h);
    for (let i = 0, j = 0; j < g.length; i += 4, j++) {
      const a = d[i + 3] === undefined ? 255 : d[i + 3];
      const v = 0.299 * d[i] + 0.587 * d[i + 1] + 0.114 * d[i + 2];
      g[j] = Math.round(v * a / 255 + 255 * (1 - a / 255)); // transparent = white paper
    }
    return {w, h, data: g};
  }
  function histogram(g) { const hs = new Float64Array(256); const d = g.data; for (let i = 0; i < d.length; i++) hs[d[i]]++; return hs; }
  function percentile(hs, p) { let tot = 0; for (let i = 0; i < 256; i++) tot += hs[i]; const lim = tot * p; let s = 0; for (let i = 0; i < 256; i++) { s += hs[i]; if (s >= lim) return i; } return 255; }
  // stretch so the darkest 0.5 % become black and the paper (90th percentile) becomes white
  function contrastStretch(g, opts) {
    opts = opts || {}; const hs = histogram(g);
    const lo = percentile(hs, opts.low === undefined ? 0.005 : opts.low), hi = percentile(hs, opts.high === undefined ? 0.90 : opts.high);
    const out = new Uint8ClampedArray(g.data.length);
    if (hi - lo < 16) { out.set(g.data); return {w: g.w, h: g.h, data: out, lo, hi, stretched: false}; }
    const lut = new Uint8ClampedArray(256); for (let v = 0; v < 256; v++) lut[v] = Math.round((v - lo) * 255 / (hi - lo));
    for (let i = 0; i < out.length; i++) out[i] = lut[g.data[i]];
    return {w: g.w, h: g.h, data: out, lo, hi, stretched: true};
  }
  // Sauvola threshold T = m (1 + k (s / R - 1)) with m, s = mean and standard deviation in a window of
  // 3 x 3 blocks around each block; T is interpolated between block centres. Ink = darker than T.
  function adaptiveThreshold(g, opts) {
    opts = opts || {}; const B = Math.max(8, Math.round(opts.block || 32)), k = opts.k === undefined ? 0.25 : opts.k, R = opts.R || 128;
    const w = g.w, h = g.h, d = g.data, nx = Math.ceil(w / B), ny = Math.ceil(h / B);
    const S = new Float64Array(nx * ny), Q = new Float64Array(nx * ny), N = new Float64Array(nx * ny);
    for (let y = 0; y < h; y++) { const by = (y / B) | 0, row = y * w; for (let x = 0; x < w; x++) { const v = d[row + x], b = by * nx + ((x / B) | 0); S[b] += v; Q[b] += v * v; N[b]++; } }
    const T = new Float32Array(nx * ny);
    for (let j = 0; j < ny; j++) for (let i = 0; i < nx; i++) {
      let s = 0, q = 0, n = 0;
      for (let jj = Math.max(0, j - 1); jj <= Math.min(ny - 1, j + 1); jj++) for (let ii = Math.max(0, i - 1); ii <= Math.min(nx - 1, i + 1); ii++) { const b = jj * nx + ii; s += S[b]; q += Q[b]; n += N[b]; }
      const m = s / n, sd = Math.sqrt(Math.max(0, q / n - m * m));
      T[j * nx + i] = Math.min(m * (1 + k * (sd / R - 1)), m - (opts.minContrast === undefined ? 10 : opts.minContrast));
    }
    const out = new Uint8Array(w * h);
    for (let y = 0; y < h; y++) {
      let fy = (y + 0.5) / B - 0.5; if (fy < 0) fy = 0; if (fy > ny - 1) fy = ny - 1; const j0 = Math.floor(fy), j1 = Math.min(ny - 1, j0 + 1), ty = fy - j0;
      for (let x = 0; x < w; x++) {
        let fx = (x + 0.5) / B - 0.5; if (fx < 0) fx = 0; if (fx > nx - 1) fx = nx - 1; const i0 = Math.floor(fx), i1 = Math.min(nx - 1, i0 + 1), tx = fx - i0;
        const t = (T[j0 * nx + i0] * (1 - tx) + T[j0 * nx + i1] * tx) * (1 - ty) + (T[j1 * nx + i0] * (1 - tx) + T[j1 * nx + i1] * tx) * ty;
        out[y * w + x] = d[y * w + x] < t ? 1 : 0;
      }
    }
    return {w, h, data: out};
  }
  // skew = tilt of the text/pipe lines in degrees (positive = lines run down to the right).
  // Projection profile: for each trial angle the ink points are summed per (tilted) row; the angle with the
  // sharpest profile (largest sum of squared row counts) wins. Coarse 0.25 deg steps, then 0.05 deg.
  function estimateSkew(bin, opts) {
    opts = opts || {}; const maxDeg = opts.maxDeg === undefined ? 5 : opts.maxDeg;
    const w = bin.w, h = bin.h, d = bin.data, s = Math.max(1, Math.ceil(Math.max(w, h) / 1400));
    let xs = [], ys = [];
    for (let y = 0; y < h; y += s) for (let x = 0; x < w; x += s) if (d[y * w + x]) { xs.push(x / s); ys.push(y / s); }
    if (xs.length < 200) return 0;
    if (xs.length > 300000) { const st = Math.ceil(xs.length / 300000); xs = xs.filter((_, i) => i % st === 0); ys = ys.filter((_, i) => i % st === 0); }
    const W = w / s, H = h / s, pad = Math.ceil(W * Math.tan(maxDeg * Math.PI / 180)) + 2, hist = new Float64Array(Math.ceil(H) + 2 * pad + 2);
    const score = deg => { const t = Math.tan(deg * Math.PI / 180); hist.fill(0); for (let i = 0; i < xs.length; i++) hist[Math.round(ys[i] - xs[i] * t) + pad]++; let sc = 0; for (let i = 0; i < hist.length; i++) sc += hist[i] * hist[i]; return sc; };
    let best = 0, bs = score(0);
    for (let a = -maxDeg; a <= maxDeg + 1e-9; a += 0.25) { const sc = score(a); if (sc > bs * 1.000001) { bs = sc; best = a; } }
    const c = best; for (let a = c - 0.25; a <= c + 0.25 + 1e-9; a += 0.05) { const sc = score(a); if (sc > bs * 1.000001) { bs = sc; best = a; } }
    return Math.round(best * 100) / 100;
  }
  // processed (X, Y) -> source (x, y): undo scale k, then turn by +angle about the picture centre
  function makeMapper(srcW, srcH, k, angleDeg) {
    const a = angleDeg * Math.PI / 180, c = Math.cos(a), sn = Math.sin(a), cx = srcW / 2, cy = srcH / 2;
    const pt = (X, Y) => { const xd = X / k - cx, yd = Y / k - cy; return [cx + xd * c - yd * sn, cy + xd * sn + yd * c]; };
    const box = b => { const p = [pt(b.x0, b.y0), pt(b.x1, b.y0), pt(b.x0, b.y1), pt(b.x1, b.y1)]; const X = p.map(q => q[0]), Y = p.map(q => q[1]); return {x0: Math.min(...X), y0: Math.min(...Y), x1: Math.max(...X), y1: Math.max(...Y)}; };
    return {pt, box};
  }
  // scale by k and turn back by the skew in one bilinear resampling (paper white outside)
  function resample(g, k, angleDeg) {
    const W = Math.max(1, Math.round(g.w * k)), H = Math.max(1, Math.round(g.h * k)), out = new Uint8ClampedArray(W * H);
    const a = angleDeg * Math.PI / 180, c = Math.cos(a), sn = Math.sin(a), cx = g.w / 2, cy = g.h / 2, w = g.w, h = g.h, d = g.data;
    for (let Y = 0; Y < H; Y++) {
      const yd = (Y + 0.5) / k - cy;
      const bx = cx - yd * sn - 0.5, by = cy + yd * c - 0.5, row = Y * W;
      for (let X = 0; X < W; X++) {
        const xd = (X + 0.5) / k - cx; const x = bx + xd * c, y = by + xd * sn;
        const x0 = Math.floor(x), y0 = Math.floor(y), tx = x - x0, ty = y - y0;
        let p00 = 255, p10 = 255, p01 = 255, p11 = 255;
        if (x0 >= 0 && y0 >= 0 && x0 + 1 < w && y0 + 1 < h) { const o = y0 * w + x0; p00 = d[o]; p10 = d[o + 1]; p01 = d[o + w]; p11 = d[o + w + 1]; }
        else { const inn = (xx, yy) => xx >= 0 && yy >= 0 && xx < w && yy < h; if (inn(x0, y0)) p00 = d[y0 * w + x0]; if (inn(x0 + 1, y0)) p10 = d[y0 * w + x0 + 1]; if (inn(x0, y0 + 1)) p01 = d[(y0 + 1) * w + x0]; if (inn(x0 + 1, y0 + 1)) p11 = d[(y0 + 1) * w + x0 + 1]; }
        out[row + X] = (p00 * (1 - tx) + p10 * tx) * (1 - ty) + (p01 * (1 - tx) + p11 * tx) * ty;
      }
    }
    return {w: W, h: H, data: out};
  }

  // ---------------- connected components on runs (8-neighbour), small memory ----------------
  function components(bin) {
    const w = bin.w, h = bin.h, d = bin.data;
    let cap = 1 << 15, X0 = new Int32Array(cap), X1 = new Int32Array(cap), RY = new Int32Array(cap), P = new Int32Array(cap), n = 0;
    const grow = () => { cap *= 2; const g = a => { const b = new Int32Array(cap); b.set(a); return b; }; X0 = g(X0); X1 = g(X1); RY = g(RY); P = g(P); };
    const find = a => { while (P[a] !== a) { P[a] = P[P[a]]; a = P[a]; } return a; };
    let prevA = 0, prevB = 0;
    for (let y = 0; y < h; y++) {
      const rowStart = n, row = y * w; let x = 0, p = prevA;
      while (x < w) {
        if (!d[row + x]) { x++; continue; }
        const xa = x; while (x < w && d[row + x]) x++;
        if (n >= cap) grow(); X0[n] = xa; X1[n] = x - 1; RY[n] = y; P[n] = n;
        while (p < prevB && X1[p] < xa - 1) p++;
        for (let q = p; q < prevB && X0[q] <= x; q++) { const ra = find(q), rb = find(n); if (ra !== rb) { if (ra < rb) P[rb] = ra; else P[ra] = rb; } }
        n++;
      }
      prevA = rowStart; prevB = n;
    }
    const lab = new Int32Array(n), map = new Map(); let m = 0;
    for (let i = 0; i < n; i++) { const r = find(i); let l = map.get(r); if (l === undefined) { l = m++; map.set(r, l); } lab[i] = l; }
    const minx = new Int32Array(m).fill(1e9), maxx = new Int32Array(m).fill(-1), miny = new Int32Array(m).fill(1e9), maxy = new Int32Array(m).fill(-1), area = new Int32Array(m);
    for (let i = 0; i < n; i++) { const l = lab[i]; if (X0[i] < minx[l]) minx[l] = X0[i]; if (X1[i] > maxx[l]) maxx[l] = X1[i]; if (RY[i] < miny[l]) miny[l] = RY[i]; if (RY[i] > maxy[l]) maxy[l] = RY[i]; area[l] += X1[i] - X0[i] + 1; }
    return {count: m, runs: n, X0, X1, RY, lab, minx, maxx, miny, maxy, area};
  }
  // typical height of capitals/digits in px: median height of character-like components
  function capHeight(bin, cc) {
    cc = cc || components(bin); const hs = [];
    for (let l = 0; l < cc.count; l++) {
      const bw = cc.maxx[l] - cc.minx[l] + 1, bh = cc.maxy[l] - cc.miny[l] + 1, fill = cc.area[l] / (bw * bh);
      if (bh >= 6 && bh <= 150 && bw <= 1.5 * bh && bw >= 0.08 * bh && fill >= 0.12) hs.push(bh);
    }
    if (hs.length < 8) return {cap: 0, count: hs.length};
    hs.sort((a, b) => a - b);
    return {cap: hs[Math.floor(hs.length / 2)], count: hs.length};
  }
  // remove specks smaller than minArea px; with removeGraphics also remove shapes much bigger than text
  function clean(bin, cap, opts) {
    opts = opts || {}; const cc = components(bin), out = new Uint8Array(bin.data);
    const minArea = opts.minArea || Math.max(4, Math.round(0.015 * cap * cap));
    const kill = new Uint8Array(cc.count); let specks = 0, shapes = 0;
    for (let l = 0; l < cc.count; l++) {
      const bw = cc.maxx[l] - cc.minx[l] + 1, bh = cc.maxy[l] - cc.miny[l] + 1;
      if (cc.area[l] < minArea) { kill[l] = 1; specks++; continue; }
      if (opts.removeGraphics !== false && (bh > 2.2 * cap || bw > 7 * cap)) { kill[l] = 1; shapes++; }
    }
    for (let i = 0; i < cc.runs; i++) if (kill[cc.lab[i]]) { const row = cc.RY[i] * bin.w; for (let x = cc.X0[i]; x <= cc.X1[i]; x++) out[row + x] = 0; }
    return {w: bin.w, h: bin.h, data: out, specks, shapes};
  }
  // tiles of about `size` px with `overlap` px shared, covering a W x H picture
  function makeTiles(W, H, size, overlap) {
    const starts = (L) => { if (L <= size) return [0]; const n = Math.ceil((L - overlap) / (size - overlap)), step = (L - size) / (n - 1); const s = []; for (let i = 0; i < n; i++) s.push(Math.round(i * step)); return s; };
    const out = []; starts(H).forEach(y => starts(W).forEach(x => out.push({x, y, w: Math.min(size, W - x), h: Math.min(size, H - y)})));
    return out;
  }
  function rotateBin90(bin) { // turned 90 deg clockwise: (x, y) -> (H - 1 - y, x)
    const w = bin.w, h = bin.h, out = new Uint8Array(w * h);
    for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) out[x * h + (h - 1 - y)] = bin.data[y * w + x];
    return {w: h, h: w, data: out};
  }
  // black/white -> RGBA bytes (black ink on white) for a rectangle of the picture
  function binToRGBA(bin, r) {
    r = r || {x: 0, y: 0, w: bin.w, h: bin.h}; const out = new Uint8ClampedArray(r.w * r.h * 4);
    for (let y = 0; y < r.h; y++) { const src = (r.y + y) * bin.w + r.x, dst = y * r.w * 4; for (let x = 0; x < r.w; x++) { const v = bin.data[src + x] ? 0 : 255, o = dst + x * 4; out[o] = out[o + 1] = out[o + 2] = v; out[o + 3] = 255; } }
    return out;
  }

  // The whole preparation. img: ImageData-like {width, height, data RGBA}.
  // opts: targetCap (30 px), deskew (true), maxSkew (5), removeGraphics (true), tile ('auto'|true|false), tileSize (2400), maxPixels (40e6)
  function prepare(img, opts) {
    opts = opts || {}; const t0 = Date.now();
    const g0 = toGray(img), g1 = contrastStretch(g0);
    const b1 = adaptiveThreshold(g1, {block: opts.block0 || 32});
    const angle = opts.deskew === false ? 0 : estimateSkew(b1, {maxDeg: opts.maxSkew === undefined ? 5 : opts.maxSkew});
    const ang = Math.abs(angle) < 0.1 ? 0 : angle;
    const ch = capHeight(b1); const cap0 = ch.cap || opts.defaultCap || 20;
    const target = opts.targetCap || 30;
    let k = Math.min(opts.maxScale || 4, Math.max(opts.minScale || 0.5, target / cap0));
    const maxPx = opts.maxPixels || 40e6; if (g1.w * g1.h * k * k > maxPx) k = Math.sqrt(maxPx / (g1.w * g1.h));
    k = Math.round(k * 100) / 100;
    const g2 = (k === 1 && !ang) ? g1 : resample(g1, k, ang);
    const capK = cap0 * k;
    const b2 = adaptiveThreshold(g2, {block: Math.max(16, Math.round(capK * 1.5))});
    const b3 = clean(b2, capK, {removeGraphics: opts.removeGraphics !== false});
    const size = opts.tileSize || 2400, overlap = Math.max(400, Math.round(12 * capK));
    const useTiles = opts.tile === true || (opts.tile !== false && (b3.w > size * 1.25 || b3.h > size * 1.25));
    const tiles = useTiles ? makeTiles(b3.w, b3.h, size, overlap) : [{x: 0, y: 0, w: b3.w, h: b3.h}];
    const mp = makeMapper(g0.w, g0.h, k, ang);
    return {bin: b3, W: b3.w, H: b3.h, srcW: g0.w, srcH: g0.h, k, angle: ang, cap: cap0, capFound: ch.count >= 8, capProcessed: capK,
      stretch: [g1.lo, g1.hi], specks: b3.specks, shapesRemoved: b3.shapes, tiles, overlap: useTiles ? overlap : 0, mapBox: mp.box, mapPoint: mp.pt, ms: Date.now() - t0};
  }

  // ---------------- tolerant tag parser ----------------
  const TO_DIGIT = {O: '0', Q: '0', D: '0', I: '1', L: '1', '|': '1', '!': '1', S: '5', B: '8', Z: '2', G: '6'};
  const TO_LETTER = {'0': 'O', '1': 'I', '5': 'S', '8': 'B', '2': 'Z', '6': 'G', '|': 'I', '!': 'I'};
  const NOT_TAGS_ALWAYS = new Set(['DN', 'PN', 'NPS', 'SCH', 'REV', 'DWG', 'ISO', 'EN', 'API', 'ASME', 'IEC', 'DIN', 'ANSI', 'SHT', 'SHEET', 'ISA', 'DATE', 'FIG', 'NOTE', 'ITEM', 'QTY', 'PAGE', 'ATEX', 'SIL', 'IP', 'CL', 'NO', 'OF', 'NTS', 'SCALE', 'SIZE', 'DIA', 'EL', 'TOS', 'BOP', 'TYP', 'MAX', 'MIN']);
  const NOT_TAGS_PLAIN = new Set(['KW', 'KV', 'HZ', 'RPM', 'BAR', 'MM', 'CM', 'M', 'KG', 'V', 'AC', 'DC', 'A', 'MW', 'KPA', 'MPA', 'PSI', 'C', 'F', 'K']);
  // equipment letter codes (common practice, not from a standard) and ISA 5.1 style instrument codes
  const EQUIP = new Set(['P', 'K', 'C', 'E', 'V', 'T', 'TK', 'D', 'R', 'F', 'M', 'B', 'G', 'H', 'X', 'Y', 'Z', 'AG', 'CT', 'EX', 'FL', 'HX', 'MX', 'PU', 'S', 'SC', 'SP', 'MK', 'MP', 'BL', 'CP', 'FN', 'J', 'L', 'U', 'W', 'Q']);
  const ISA_FIRST = 'ABCDEFGHIJKLMNOPQRSTUVWXYZ', ISA_REST = 'ABCDEFGHIJKLMNOPQRSTUVWXYZ';
  function isaLike(L) {
    if (L.length < 2 || L.length > 5) return false;
    if (ISA_FIRST.indexOf(L[0]) < 0) return false;
    // second and later letters: readout/function/modifier letters seen in ISA 5.1 tags
    for (let i = 1; i < L.length; i++) if (ISA_REST.indexOf(L[i]) < 0) return false;
    return /[ACEGHIKLORSTVWXYZ]$/.test(L) || L.length === 2;
  }
  const defaultKnown = L => EQUIP.has(L) || isaLike(L);

  function normText(s) {
    return String(s || '').toUpperCase().replace(/[‐-―−_~]/g, '-').replace(/[“”]/g, '"')
      .replace(/^[^A-Z0-9|!-]+/, '').replace(/[^A-Z0-9"|!-]+$/, '').replace(/\s+/g, ' ');
  }
  // one letter position: returns [char, fixed?] or null
  const asLetter = c => /[A-Z]/.test(c) ? [c, 0] : (TO_LETTER[c] ? [TO_LETTER[c], 1] : null);
  const asDigit = c => /[0-9]/.test(c) ? [c, 0] : (TO_DIGIT[c] ? [TO_DIGIT[c], 1] : null);
  function convert(s, fn) { let out = '', fixes = []; for (let i = 0; i < s.length; i++) { const r = fn(s[i]); if (!r) return null; out += r[0]; if (r[1]) fixes.push(s[i] + '>' + r[0]); } return {out, fixes}; }

  // line number SIZE-MEDIUM-SERIAL(-CLASS...) e.g. 100-CW-110-A1, 4"-CW-101, DN200-CW-101
  function parseLineNo(s) {
    const t = s.replace(/\s+/g, '');
    const p = t.split('-'); if (p.length < 3 || p.some(x => !x)) return null;
    let size, fixes = [];
    const mIn = p[0].match(/^(.+?)("|''|IN)$/), mDN = p[0].match(/^DN(.+)$/);
    const core = mDN ? mDN[1] : (mIn ? mIn[1] : p[0]);
    const cd = convert(core.replace(/,/g, '.'), c => c === '.' ? ['.', 0] : asDigit(c)); if (!cd || !/\d/.test(core) || !/^\d{1,4}(\.\d{1,2})?$/.test(cd.out)) return null;
    if (!mIn && !mDN && !/^\d{2,4}$/.test(cd.out)) return null;
    size = (mDN ? 'DN' : '') + cd.out + (mIn ? mIn[2] : ''); fixes = fixes.concat(cd.fixes);
    const md = convert(p[1], asLetter); if (!md || md.out.length > 4 || !/[A-Z]/.test(p[1])) return null; fixes = fixes.concat(md.fixes);
    const sd = convert(p[2], asDigit); if (!sd || sd.out.length < 2 || sd.out.length > 5 || !/\d/.test(p[2])) return null; fixes = fixes.concat(sd.fixes);
    const rest = p.slice(3); if (rest.some(x => !/^[A-Z0-9]{1,8}$/.test(x))) return null;
    return {tag: [size, md.out, sd.out].concat(rest).join('-'), type: 'line', letters: md.out, fixes};
  }
  // instrument / equipment tag LETTERS-DIGITS[SUFFIX]; minDigits 2 for a single word, 1 when two pieces were joined
  function parseTag(s, opts) {
    opts = opts || {}; const minD = opts.minDigits || 2, known = opts.isKnown || defaultKnown;
    let t = s.replace(/\s+/g, '').replace(/^-+|-+$/g, '');
    // a sub-number after a dot (4712.01, common on German and DEXPI drawings) is kept as written and not parsed
    const dm = t.match(/^(.*\d)(\.\d{1,3})$/), dot = dm ? dm[2] : ''; if (dm) t = dm[1];
    if (t.length < 2 || t.length > 14) return null;
    const hy = t.indexOf('-');
    const splits = [];
    if (hy > 0) splits.push([t.slice(0, hy), t.slice(hy + 1).replace(/-(?=[A-Z0-9]{1,2}$)/, ''), true]);
    else for (let i = 1; i <= Math.min(5, t.length - 1); i++) splits.push([t.slice(0, i), t.slice(i), false]);
    let best = null;
    splits.forEach(([L, R, hasHy]) => {
      if (L.length > 5 || /-/.test(R)) return;
      const lc = convert(L, asLetter); if (!lc || !/[A-Z]/.test(L) || lc.fixes.length > (L.length >= 3 || ((hasHy || opts.joined) && L.length === 2) ? 1 : 0) || !asLetter(L[0]) || TO_LETTER[L[0]]) return;
      if (!hasHy && !opts.joined && TO_LETTER[L[L.length - 1]]) return; // a changed last letter right before the digits is a guess too far
      for (let n = Math.min(5, R.length); n >= minD; n--) {
        const D = R.slice(0, n), X = R.slice(n); if (X.length > 2) continue;
        const dc = convert(D, asDigit); if (!dc || !/\d/.test(D)) continue;
        if (!hasHy && !opts.joined && dc.fixes.length && D.replace(/[^0-9]/g, '').length < 2) continue; // e.g. ZS0 is not Z-50
        const xc = convert(X, c => /[A-Z]/.test(c) ? [c, 0] : null); if (!xc) continue;
        if (/[IO]/.test(X)) continue; // I and O are not used as suffix letters (they look like 1 and 0): read them as digits
        const Lw = lc.out;
        // unit letters (V, M, A, KW) glued to a number are a value, not a tag; but 3+ digits (V003, M001) are a tag number
        if ((hasHy || opts.joined) ? NOT_TAGS_ALWAYS.has(Lw) : (NOT_TAGS_ALWAYS.has(Lw) || (NOT_TAGS_PLAIN.has(Lw) && dc.out.length < 3))) continue;
        const isKnown = !!known(Lw, Lw + '-' + dc.out + xc.out);
        if (!isKnown && !((hasHy || opts.joined) && Lw.length <= 3)) continue;
        const fixes = lc.fixes.concat(dc.fixes);
        // cost: fixes first; then an unknown code; then prefer the split where real digits start (no glued letters)
        // a letter O right before a 1-2 digit number is more likely a zero of a 3+ digit number (AB035 read as ABO35, H001 as HO01): the split
        // that reads it as 0 wins even with its one letter fix (ZSO104 keeps its O: 3 digits follow)
        const oZero = !hasHy && Lw.length >= 2 && L[L.length - 1] === 'O' && dc.out.length <= 2 ? 15 : 0;
        const cost = fixes.length * 10 + (isKnown ? 0 : 5) + (hasHy ? 0 : Math.abs(n - D.replace(/[^0-9]/g, '').length)) + oZero;
        if (!best || cost < best.cost) best = {tag: Lw + '-' + dc.out + xc.out + dot, type: 'tag', letters: Lw, digits: dc.out, suffix: xc.out, fixes, known: isKnown, cost};
      }
    });
    return best;
  }
  function parseToken(s, opts) { const t = normText(s); if (!t) return null; return parseLineNo(t) || parseTag(t, opts); }

  // pieces that may be the first or second half of a split tag
  const LETTERS_PIECE = /^[A-Z0-9|!]{1,5}-?$/, NUMBER_PIECE = /^-?[0-9OQDILSBZG|!]{1,5}([A-Z]{0,2}|\.\d{1,3})$/;
  const lettersOnly = t => LETTERS_PIECE.test(t) && /[A-Z]/.test(t) && !!convert(t.replace(/-$/, ''), asLetter);
  const numberOnly = t => NUMBER_PIECE.test(t) && /\d/.test(t);

  // words: [{text, confidence, bbox:{x0,y0,x1,y1}}]; bbox in a frame where text lines are horizontal.
  // opts: toSheet(box) -> box on the sheet (default: same), W, H (sheet size for fractions), isKnown(letters, tag),
  //       checkBelow (75), minConf (30), source
  function parseTags(words, opts) {
    opts = opts || {}; const checkBelow = opts.checkBelow === undefined ? 75 : opts.checkBelow, minConf = opts.minConf === undefined ? 30 : opts.minConf;
    const toSheet = opts.toSheet || (b => b);
    const W = (words || []).map(w => {
      const b = w.bbox || {x0: 0, y0: 0, x1: 0, y1: 0};
      return {t: normText(w.text), c: Number(w.confidence) > 0 ? Number(w.confidence) : 50, /* Tesseract gives 0 to some well-read words: treat as unknown */ b, cx: (b.x0 + b.x1) / 2, cy: (b.y0 + b.y1) / 2, h: Math.max(1, b.y1 - b.y0), w: Math.max(1, b.x1 - b.x0), used: false};
    }).filter(w => w.t);
    const found = [];
    const add = (p, ws, merged) => {
      // a one-digit tag joined from pieces is mostly noise (a letter and a digit from hatching, symbol marks or the title block):
      // keep it only with 2+ letters and nothing changed by the OCR fixes (HV-7 stays, Z-3 and E-S>5 go)
      if (p.type === 'tag' && p.digits.length === 1 && (p.letters.length < 2 || p.fixes.length)) return;
      const conf0 = Math.min(...ws.map(w => w.c));
      let conf = conf0 - 8 * p.fixes.length - (merged ? 4 : 0) - (p.type === 'tag' && !p.known ? 15 : 0) - (p.type === 'tag' && p.digits.length === 1 ? 8 : 0);
      conf = Math.max(0, Math.min(100, Math.round(conf)));
      if (conf < minConf) return;
      const b = {x0: Math.min(...ws.map(w => w.b.x0)), y0: Math.min(...ws.map(w => w.b.y0)), x1: Math.max(...ws.map(w => w.b.x1)), y1: Math.max(...ws.map(w => w.b.y1))};
      const sb = toSheet(b);
      const check = conf < checkBelow || p.fixes.length > 0 || (p.type === 'tag' && (!p.known || p.digits.length === 1));
      const why = [];
      if (p.fixes.length) why.push('OCR letters changed: ' + p.fixes.join(', '));
      if (merged) why.push(merged === 'bubble' ? 'joined from 2 text lines' : 'joined from ' + ws.length + ' words');
      if (p.type === 'tag' && !p.known) why.push('letter code not known');
      if (p.type === 'tag' && p.digits.length === 1) why.push('only 1 digit');
      if (conf < checkBelow) why.push('low OCR confidence');
      ws.forEach(w => { w.used = true; });
      found.push({tag: p.tag, type: p.type, confidence: conf, ocrConfidence: Math.round(conf0), check, flag: check ? 'check' : '', why: why.join('; '),
        fixes: p.fixes, merged: merged || '', raw: ws.map(w => w.t).join(merged === 'bubble' ? ' / ' : ' '), box: b, bbox: sb,
        x_frac: opts.W ? Math.round((sb.x0 + sb.x1) / 2 / opts.W * 1000) / 1000 : undefined, y_frac: opts.H ? Math.round((sb.y0 + sb.y1) / 2 / opts.H * 1000) / 1000 : undefined,
        source: opts.source || 'OCR', ocr: true});
    };
    // text lines: words that share most of their height, left to right
    const order = W.slice().sort((a, b) => (a.cy - b.cy) || (a.cx - b.cx));
    const lines = [];
    order.forEach(w => { const ln = lines.find(l => Math.abs(l.cy - w.cy) < 0.5 * Math.min(l.h, w.h) && w.h < 1.8 * l.h && l.h < 1.8 * w.h); if (ln) ln.ws.push(w); else lines.push({cy: w.cy, h: w.h, ws: [w]}); });
    lines.forEach(l => l.ws.sort((a, b) => a.b.x0 - b.b.x0));
    // 1) whole words
    W.forEach(w => { const p = parseToken(w.t, opts); if (p) add(p, [w], ''); });
    // 2) pieces on one line: "PT" "2001", "MP" "02" "S", "100-CW-" "110-A1"
    lines.forEach(l => {
      for (let i = 0; i + 1 < l.ws.length; i++) {
        const a = l.ws[i], b = l.ws[i + 1]; if (a.used || b.used) continue;
        const hh = Math.max(a.h, b.h), gap = b.b.x0 - a.b.x1; if (gap > 1.0 * hh || gap < -0.3 * hh) continue;
        let p = null, ws = [a, b];
        if (/-$/.test(a.t) || /^-/.test(b.t)) p = parseLineNo((a.t + b.t).replace(/--/g, '-'));
        if (!p && lettersOnly(a.t) && numberOnly(b.t)) {
          const c = l.ws[i + 2];
          if (c && !c.used && /^[A-Z]$/.test(c.t) && c.b.x0 - b.b.x1 < 0.8 * hh && !/[A-Z]$/.test(b.t)) { p = parseTag(a.t.replace(/-$/, '') + '-' + b.t.replace(/^-/, '') + c.t, Object.assign({}, opts, {minDigits: 1, joined: true})); if (p) ws = [a, b, c]; }
          if (!p) p = parseTag(a.t.replace(/-$/, '') + '-' + b.t.replace(/^-/, ''), Object.assign({}, opts, {minDigits: 1, joined: true}));
        }
        if (p) add(p, ws, 'words');
      }
    });
    // 3) bubbles: letters on one line, the number centred just below
    const tops = W.filter(w => !w.used && lettersOnly(w.t));
    const pairs = [];
    tops.forEach(a => W.forEach(b => {
      if (b === a || b.used || !numberOnly(b.t)) return;
      const hh = Math.max(a.h, b.h), dy = b.b.y0 - a.b.y1, dx = Math.abs(a.cx - b.cx);
      if (dy < -0.4 * hh || dy > 1.8 * hh || dx > 0.6 * Math.max(a.w, b.w) + 0.3 * hh || a.h > 2 * b.h || b.h > 2 * a.h) return;
      pairs.push({a, b, d: dx + Math.max(0, dy)});
    }));
    pairs.sort((p, q) => p.d - q.d).forEach(({a, b}) => {
      if (a.used || b.used) return;
      const p = parseTag(a.t.replace(/-$/, '') + '-' + b.t.replace(/^-/, ''), Object.assign({}, opts, {minDigits: 1, joined: true}));
      if (p) add(p, [a, b], 'bubble');
    });
    return dedupe(found);
  }
  // one result per tag and place (the higher confidence wins)
  function dedupe(c) {
    const out = [];
    c.slice().sort((a, b) => b.confidence - a.confidence).forEach(x => {
      const hx = Math.max(1, x.bbox.y1 - x.bbox.y0);
      if (out.some(o => o.tag.replace(/-/g, '') === x.tag.replace(/-/g, '') && Math.abs((o.bbox.x0 + o.bbox.x1) / 2 - (x.bbox.x0 + x.bbox.x1) / 2) < 3 * hx && Math.abs((o.bbox.y0 + o.bbox.y1) / 2 - (x.bbox.y0 + x.bbox.y1) / 2) < 3 * hx)) return;
      out.push(x);
    });
    return out;
  }
  // words from one tile -> words on the processed picture; words cut by an inner tile edge are dropped
  // (the overlap guarantees the whole word lies in the next tile)
  function tileWords(words, tile, W, H, margin) {
    const m = margin === undefined ? 3 : margin, out = [];
    (words || []).forEach(w => {
      const b = w.bbox; if (!b) return;
      if ((tile.x > 0 && b.x0 <= m) || (tile.y > 0 && b.y0 <= m) || (tile.x + tile.w < W && b.x1 >= tile.w - m) || (tile.y + tile.h < H && b.y1 >= tile.h - m)) return;
      out.push({text: w.text, confidence: w.confidence, bbox: {x0: b.x0 + tile.x, y0: b.y0 + tile.y, x1: b.x1 + tile.x, y1: b.y1 + tile.y}});
    });
    return out;
  }
  // same text read twice in overlapping tiles -> keep the more confident one
  function dedupeWords(ws) {
    const out = [];
    ws.slice().sort((a, b) => b.confidence - a.confidence).forEach(w => {
      const b = w.bbox, A = (b.x1 - b.x0) * (b.y1 - b.y0);
      if (out.some(o => { const q = o.bbox; const ix = Math.max(0, Math.min(b.x1, q.x1) - Math.max(b.x0, q.x0)), iy = Math.max(0, Math.min(b.y1, q.y1) - Math.max(b.y0, q.y0)); return ix * iy > 0.6 * Math.min(A, (q.x1 - q.x0) * (q.y1 - q.y0)); })) return;
      out.push(w);
    });
    return out;
  }

  // ---------------- text lines and mosaics ----------------
  // Characters (connected components of about text size) that sit side by side with a small gap form a text line.
  // Returns boxes [{x0, y0, x1, y1, n}] on the black/white picture. Gaps up to `gap` x cap height join (default 0.9,
  // so "PT 2001" stays one line but two labels 2 characters apart do not).
  function textLines(bin, cap, opts) {
    opts = opts || {}; const gapMax = (opts.gap || 0.9) * cap, cc = components(bin), seeds = [], small = [];
    for (let l = 0; l < cc.count; l++) {
      const h = cc.maxy[l] - cc.miny[l] + 1, w = cc.maxx[l] - cc.minx[l] + 1;
      if (h > 2.3 * cap || w > 7 * cap) continue;
      const o = {l, x0: cc.minx[l], x1: cc.maxx[l], y0: cc.miny[l], y1: cc.maxy[l], h, w};
      if (h >= 0.55 * cap) seeds.push(o); else if (w >= 0.15 * cap || h >= 0.15 * cap) small.push(o);
    }
    seeds.sort((a, b) => a.x0 - b.x0 || a.y0 - b.y0);
    const P = seeds.map((_, i) => i); const find = a => { while (P[a] !== a) { P[a] = P[P[a]]; a = P[a]; } return a; };
    for (let i = 0; i < seeds.length; i++) {
      const a = seeds[i];
      for (let j = i + 1; j < seeds.length && seeds[j].x0 <= a.x1 + gapMax; j++) {
        const b = seeds[j]; const ov = Math.min(a.y1, b.y1) - Math.max(a.y0, b.y0) + 1;
        if (ov < 0.5 * Math.min(a.h, b.h) || a.h > 1.8 * b.h || b.h > 1.8 * a.h) continue;
        if (b.x0 - a.x1 > gapMax || b.x0 - a.x1 < -0.3 * cap && b.x0 > a.x0 + 0.7 * a.w) { /* too far or overlapping oddly */ if (b.x0 - a.x1 > gapMax) continue; }
        const ra = find(i), rb = find(j); if (ra !== rb) P[rb] = ra;
      }
    }
    const G = new Map();
    seeds.forEach((o, i) => { const r = find(i); const g = G.get(r); if (!g) G.set(r, {x0: o.x0, y0: o.y0, x1: o.x1, y1: o.y1, n: 1}); else { g.x0 = Math.min(g.x0, o.x0); g.y0 = Math.min(g.y0, o.y0); g.x1 = Math.max(g.x1, o.x1); g.y1 = Math.max(g.y1, o.y1); g.n++; } });
    const lines = Array.from(G.values());
    // hyphens and dots join the line they sit in (or next to)
    small.forEach(o => { const cy = (o.y0 + o.y1) / 2; const g = lines.find(L => cy >= L.y0 && cy <= L.y1 && o.x0 <= L.x1 + gapMax && o.x1 >= L.x0 - gapMax); if (g) { g.x0 = Math.min(g.x0, o.x0); g.x1 = Math.max(g.x1, o.x1); } });
    return lines.sort((a, b) => a.y0 - b.y0 || a.x0 - b.x0);
  }
  // Text lines copied one under the other into tidy pictures ("mosaics"), each at most maxH px high.
  // OCR then reads clean rows of text (Tesseract page mode 6) and every word is mapped back to its line on the sheet.
  function buildMosaics(bin, lines, cap, opts) {
    opts = opts || {}; const pad = Math.round(0.3 * cap), gap = Math.max(16, Math.round(1.0 * cap)), margin = Math.round(cap), maxH = opts.maxH || 3000;
    const out = []; let cur = null;
    lines.forEach(L => {
      const x0 = Math.max(0, L.x0 - pad), y0 = Math.max(0, L.y0 - pad), x1 = Math.min(bin.w - 1, L.x1 + pad), y1 = Math.min(bin.h - 1, L.y1 + pad), w = x1 - x0 + 1, h = y1 - y0 + 1;
      if (!cur || cur.y + h + margin > maxH) { cur = {rows: [], y: margin, w: 0}; out.push(cur); }
      cur.rows.push({x0, y0, w, h, mx: margin, my: cur.y}); cur.y += h + gap; cur.w = Math.max(cur.w, w + 2 * margin);
    });
    out.forEach(m => {
      m.h = m.y - gap + margin; m.data = new Uint8Array(m.w * m.h);
      m.rows.forEach(r => { for (let y = 0; y < r.h; y++) { const src = (r.y0 + y) * bin.w + r.x0, dst = (r.my + y) * m.w + r.mx; for (let x = 0; x < r.w; x++) m.data[dst + x] = bin.data[src + x]; } });
    });
    return out;
  }
  // words read on a mosaic -> words on the black/white sheet picture (a word is put on the row its centre falls in)
  function mosaicWords(words, m) {
    const out = [];
    (words || []).forEach(w => {
      const b = w.bbox; if (!b) return; const cy = (b.y0 + b.y1) / 2;
      const r = m.rows.find(q => cy >= q.my - 2 && cy <= q.my + q.h + 2); if (!r) return;
      const dx = r.x0 - r.mx, dy = r.y0 - r.my;
      out.push({text: w.text, confidence: w.confidence, bbox: {x0: Math.max(r.x0, b.x0 + dx), y0: Math.max(r.y0, b.y0 + dy), x1: Math.min(r.x0 + r.w, b.x1 + dx), y1: Math.min(r.y0 + r.h, b.y1 + dy)}});
    });
    return out;
  }

  // ---------------- browser driver: prepare, OCR with an existing Tesseract.js worker, parse ----------------
  // worker: from the page's makeOcrWorker(). img: ImageData of the sheet (e.g. from the underlay canvas).
  // opts: prepare() options plus
  //   mode ('lines' = text lines in mosaics, page mode 6 [default]; 'tiles' = the whole cleaned sheet in tiles, page mode 11),
  //   psm (overrides the page mode), whitelist (characters OCR may return), rotate90 (false: also read the picture turned 90 deg for vertical text),
  //   isKnown(letters, tag), checkBelow (75), minConf (30),
  //   onProgress(done, total, text), isCancelled() -> true to stop, keepWords (return the raw OCR words too).
  async function ocrSheet(worker, img, opts) {
    opts = opts || {}; if (typeof document === 'undefined') throw new Error('ocrSheet needs a browser (canvas).');
    const mode = opts.mode || 'lines';
    const prep = prepare(img, Object.assign({tile: mode === 'tiles' ? 'auto' : false}, opts));
    // page mode 6 = one block of text lines; '|' is allowed because a thin hand-written 1 is often read as a bar (the parser maps it to 1 or I by position)
    if (worker.setParameters) await worker.setParameters({tessedit_pageseg_mode: String(opts.psm || (mode === 'tiles' ? '11' : '6')), tessedit_char_whitelist: opts.whitelist || 'ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-"/.|'});
    const passes = [{bin: prep.bin, rot: 0}]; if (opts.rotate90) passes.push({bin: rotateBin90(prep.bin), rot: 90});
    const jobs = passes.map(p => {
      if (mode === 'tiles') return makeTilesFor(p.bin, prep).map(t => ({rect: t, rgba: () => binToRGBA(p.bin, t), map: ws => tileWords(ws, t, p.bin.w, p.bin.h)}));
      return buildMosaics(p.bin, textLines(p.bin, prep.capProcessed, opts), prep.capProcessed, opts).map(m => ({rect: {w: m.w, h: m.h}, rgba: () => binToRGBA({w: m.w, h: m.h, data: m.data}), map: ws => mosaicWords(ws, m), lines: m.rows.length}));
    });
    const total = jobs.reduce((s, j) => s + j.length, 0); let done = 0, nWords = 0, nLines = 0;
    let cands = []; const kept = [];
    for (let pi = 0; pi < passes.length; pi++) {
      const pass = passes[pi]; let words = [];
      for (const j of jobs[pi]) {
        if (opts.isCancelled && opts.isCancelled()) return {cancelled: true, cands: [], prep: info(prep)};
        const cv = document.createElement('canvas'); cv.width = j.rect.w; cv.height = j.rect.h;
        cv.getContext('2d').putImageData(new ImageData(j.rgba(), j.rect.w, j.rect.h), 0, 0);
        const r = await worker.recognize(cv);
        words = words.concat(j.map((r.data && r.data.words) || [])); nLines += j.lines || 0;
        done++; if (opts.onProgress) opts.onProgress(done, total, (pass.rot ? 'turned 90°, ' : '') + 'part ' + done + ' of ' + total);
      }
      if (mode === 'tiles') words = dedupeWords(words);
      const H2 = prep.H;
      const toProc = pass.rot ? (b => ({x0: b.y0, y0: H2 - b.x1, x1: b.y1, y1: H2 - b.x0})) : (b => b);
      nWords += words.length; if (opts.keepWords) words.forEach(w => kept.push({text: w.text, confidence: Math.round(w.confidence), bbox: w.bbox, rot: pass.rot, sheet: w.bbox ? prep.mapBox(toProc(w.bbox)) : null}));
      cands = cands.concat(parseTags(words, {toSheet: b => prep.mapBox(toProc(b)), W: prep.srcW, H: prep.srcH, isKnown: opts.isKnown, checkBelow: opts.checkBelow, minConf: opts.minConf,
        source: 'OCR' + (pass.rot ? ' (turned 90°)' : '') + ' after scan preparation'}));
    }
    const inf = info(prep); inf.mode = mode; inf.ocrCalls = total; if (mode === 'lines') inf.textLines = nLines;
    return {cands: dedupe(cands), words: nWords, wordList: opts.keepWords ? kept : undefined, prep: inf};
  }
  function makeTilesFor(bin, prep) { return (bin === prep.bin) ? prep.tiles : (prep.tiles.length > 1 ? makeTiles(bin.w, bin.h, 2400, prep.overlap || 400) : [{x: 0, y: 0, w: bin.w, h: bin.h}]); }
  function info(p) { return {srcW: p.srcW, srcH: p.srcH, W: p.W, H: p.H, scale: p.k, skewDeg: p.angle, capHeightPx: p.cap, capFound: p.capFound, tiles: p.tiles.length, specksRemoved: p.specks, shapesRemoved: p.shapesRemoved, prepMs: p.ms}; }
  // results -> rows for the page's review list. candidateFromTag = CORE.IMP.candidateFromTag
  function toReviewItems(cands, candidateFromTag) {
    return cands.map(c => Object.assign(candidateFromTag(c.tag, c.type), {x_frac: c.x_frac, y_frac: c.y_frac, confidence: c.confidence, source: c.source, ocr: true,
      check: c.check, flag: c.flag, extra_note: (c.check ? 'CHECK: ' : '') + (c.why || '') + (c.raw && c.raw !== c.tag ? ' (read: ' + c.raw + ')' : '')}));
  }

  return {toGray, contrastStretch, adaptiveThreshold, estimateSkew, resample, makeMapper, components, capHeight, clean, makeTiles, rotateBin90, binToRGBA, prepare,
    normText, parseLineNo, parseTag, parseToken, parseTags, dedupe, tileWords, dedupeWords, textLines, buildMosaics, mosaicWords, ocrSheet, toReviewItems, defaultKnown, isaLike, version: '1.0 (27 Dec 2026)'};
});
