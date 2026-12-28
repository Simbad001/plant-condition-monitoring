// node tests/test_scan_prep.js  - unit tests of modules/scan-prep.js (no OCR, no browser; runs in about a second)
const S = require('../modules/scan-prep.js');
const fx = require('./fixtures/ocr-sample.json');
let pass = 0, fail = 0;
const ok = (cond, name, extra) => { if (cond) pass++; else { fail++; console.log('FAIL ' + name + (extra !== undefined ? '  got: ' + JSON.stringify(extra) : '')); } };
const tagOf = s => { const p = S.parseToken(s); return p ? p.tag : null; };

// --- single words, position-aware fixes ---
const cases = [
  ['FIC-101A', 'FIC-101A'], ['PT-1O1', 'PT-101'], ['F1C-101', 'FIC-101'], ['P5V-6O1', 'PSV-601'], ['TIC201', 'TIC-201'],
  ['LT-2O1', 'LT-201'], ['FIC-101B', 'FIC-101B'], ['100-CW-110-A1', '100-CW-110-A1'], ['1OO-CW-11O-A1', '100-CW-110-A1'],
  ['150-P-101-B2', '150-P-101-B2'], ['4"-CW-101', '4"-CW-101'], ['DN200-CW-101', 'DN200-CW-101'], ['(FV-201)', 'FV-201'],
  ['PUMP', null], ['DN200', null], ['REV-2', null], ['2026-12-27', null], ['SHEET', null], ['NOTE', null], ['101A', null], ['P-1018', 'P-1018'],
  ['SC-O2', 'SC-02'], ['ZS0', null], ['T-50I', 'T-501'], ['PT-1O1O', 'PT-1010'], ['Z5O-104', 'ZSO-104'], ['PN16', null], ['B-201', 'B-201'], ['8-201', null],
];
cases.forEach(([inp, want]) => ok(tagOf(inp) === want, 'parseToken ' + inp + ' -> ' + want, tagOf(inp)));
const p1 = S.parseToken('PT-1O1'); ok(p1.fixes.length === 1 && p1.fixes[0] === 'O>0', 'fix is recorded', p1.fixes);

// --- words -> tags with merging (boxes in px) ---
const w = (text, confidence, x0, y0, x1, y1) => ({text, confidence, bbox: {x0, y0, x1, y1}});
const words = [
  w('FIC', 90, 100, 100, 160, 130), w('101A', 88, 95, 140, 165, 170),          // bubble: 2 lines
  w('PT', 92, 400, 100, 440, 130), w('2001', 91, 455, 100, 530, 130),          // written with a space
  w('MP', 85, 700, 100, 750, 130), w('02', 80, 760, 100, 800, 130), w('S', 84, 810, 100, 830, 130), // MP 02 S
  w('HV', 90, 100, 400, 150, 430), w('7', 90, 115, 440, 132, 470),            // 1-digit bubble
  w('100-CW-', 85, 300, 400, 420, 430), w('110-A1', 85, 425, 400, 520, 430),   // line number split over 2 words
  w('LUMIERE', 90, 600, 400, 760, 430), w('NOTE', 95, 600, 500, 680, 530), w('1', 95, 690, 500, 700, 530),
  w('TT-2O1', 50, 900, 100, 1000, 130),                                         // low confidence + fix
];
const got = S.parseTags(words, {W: 2000, H: 1000});
const tags = got.map(c => c.tag).sort();
['FIC-101A', 'PT-2001', 'MP-02S', 'HV-7', '100-CW-110-A1', 'TT-201'].forEach(t => ok(tags.indexOf(t) >= 0, 'parseTags finds ' + t, tags));
ok(tags.length === 6, 'parseTags finds nothing else', tags);
const fic = got.find(c => c.tag === 'FIC-101A'); ok(fic && fic.merged === 'bubble' && Math.abs(fic.x_frac - 0.065) < 0.01, 'bubble merge and position', fic);
const tt = got.find(c => c.tag === 'TT-201'); ok(tt && tt.check && tt.flag === 'check', 'low confidence is flagged check', tt);
const pt = got.find(c => c.tag === 'PT-2001'); ok(pt && !pt.check, 'clean merged tag is not flagged', pt);

// --- the existing hand-made OCR fixture (same words the page filter is tested on) ---
const f0 = S.parseTags(fx.pass0, {W: fx.W, H: fx.H, minConf: 40}).map(c => c.tag);
['P-101A', 'PT-101', 'FV-201', 'TIC-201', '4"-CW-101'].forEach(t => ok(f0.indexOf(t) >= 0, 'fixture pass0 has ' + t, f0));
ok(f0.indexOf('REV-2') < 0 && f0.indexOf('DN-200') < 0, 'fixture pass0 skips REV-2 / DN200', f0);

// --- image steps on small synthetic pictures ---
function blank(w, h) { const d = new Uint8ClampedArray(w * h * 4).fill(255); return {width: w, height: h, data: d}; }
function bar(img, x0, y0, x1, y1, v) { for (let y = y0; y < y1; y++) for (let x = x0; x < x1; x++) { const o = (y * img.width + x) * 4; img.data[o] = img.data[o + 1] = img.data[o + 2] = v; } }
// faded picture: grey 200 paper, grey 150 ink -> after stretch + threshold the ink is found
const im = blank(300, 200); bar(im, 0, 0, 300, 200, 205); for (let i = 0; i < 12; i++) bar(im, 20 + i * 22, 50, 30 + i * 22, 80, 150);
const g = S.contrastStretch(S.toGray(im)); const b = S.adaptiveThreshold(g, {block: 24});
let ink = 0; for (let i = 0; i < b.data.length; i++) ink += b.data[i]; ok(Math.abs(ink - 12 * 10 * 30) < 400, 'faded ink found by adaptive threshold', ink);
const cc = S.components(b); ok(cc.count === 12, '12 components', cc.count);
const capH = S.capHeight(b); ok(capH.cap === 30, 'cap height 30 px', capH);
// skew: horizontal lines drawn tilted by +2 degrees (down to the right) -> estimate about 2
const sk = blank(800, 500); const t = Math.tan(2 * Math.PI / 180);
for (let row = 60; row < 460; row += 40) for (let x = 20; x < 780; x++) { const y = Math.round(row + (x - 400) * t); for (let dy = 0; dy < 3; dy++) bar(sk, x, y + dy, x + 1, y + dy + 1, 0); }
const ang = S.estimateSkew(S.adaptiveThreshold(S.toGray(sk), {block: 32})); ok(Math.abs(ang - 2) <= 0.1, 'skew estimate 2 deg', ang);
// mapper: a point turned and scaled forth and back
const mp = S.makeMapper(800, 500, 2, 2); const q = mp.pt(800, 500); ok(Math.abs(q[0] - 400) < 1e-6 && Math.abs(q[1] - 250) < 1e-6, 'centre maps to centre', q);
// resample + map back: an ink dot at source (600, 100) ends up where the mapper says
const dot = blank(800, 500); bar(dot, 598, 98, 603, 103, 0); const rs = S.resample(S.toGray(dot), 2, 3);
let sx = 0, sy = 0, n = 0; for (let y = 0; y < rs.h; y++) for (let x = 0; x < rs.w; x++) if (rs.data[y * rs.w + x] < 128) { sx += x; sy += y; n++; }
const back = S.makeMapper(800, 500, 2, 3).pt(sx / n + 0.5, sy / n + 0.5); ok(Math.hypot(back[0] - 600.5, back[1] - 100.5) < 1.5, 'resample and mapBox agree', back);
// despeckle and big-shape removal
const sp = blank(400, 200); bar(sp, 50, 50, 52, 52, 0); bar(sp, 100, 60, 112, 90, 0); bar(sp, 10, 150, 390, 153, 0);
const cl = S.clean(S.adaptiveThreshold(S.toGray(sp), {block: 32}), 30); ok(cl.specks === 1 && cl.shapes === 1, 'one speck and one long line removed', [cl.specks, cl.shapes]);
// tiles cover the picture with overlap
const tl = S.makeTiles(5000, 3000, 2400, 400); ok(tl.length === 6 && tl.every(r => r.x + r.w <= 5000 && r.y + r.h <= 3000), 'tiles', tl);
// tileWords drops a word cut at an inner edge, keeps full ones
const tw = S.tileWords([w('P-101', 90, 2390, 10, 2399, 40), w('P-102', 90, 100, 10, 200, 40)], {x: 0, y: 0, w: 2400, h: 2400}, 5000, 3000);
ok(tw.length === 1 && tw[0].text === 'P-102', 'tileWords drops cut word', tw);
// full prepare on a small picture with text-like bars
const pr = S.prepare(im); ok(pr.k > 0.9 && pr.k <= 1.05 && pr.angle === 0, 'prepare: scale about 1 for 30 px text, no skew', [pr.k, pr.angle, pr.cap]);

// real-drawing fixes (28 Dec 2026): a trailing O before 1-2 digits is a zero; one-digit joined tags need 2+ letters and no fixes
{ const tg = t => (S.parseToken(t) || {}).tag; ok(tg('ABO35') === 'AB-035', 'ABO35 reads as AB-035', tg('ABO35')); ok(tg('ZSO104') === 'ZSO-104', 'ZSO104 keeps its O (3 digits follow)', tg('ZSO104'));
  const w = (t, x) => ({text: t, confidence: 90, bbox: {x0: x, y0: 0, x1: x + 8 * t.length, y1: 12}});
  ok(S.parseTags([w('Z', 0), w('3', 12)]).length === 0, 'Z 3 is not a tag');
  ok(S.parseTags([w('E', 0), w('S', 12)]).length === 0, 'E S (S read as 5) is not a tag');
  ok(tg('HO01') === 'H-001', 'HO01 reads as H-001', tg('HO01')); ok(tg('V003') === 'V-003', 'V003 is a tag (3 digits after a unit letter)', tg('V003')); ok(!tg('M20'), 'M20 is not a tag');
  ok(S.parseTags([w('SV', 0), w('104.01', 20)]).map(c => c.tag).join() === 'SV-104.01', 'SV 104.01 keeps its sub-number');
  ok(S.parseTags([w('HV', 0), w('7', 20)]).map(c => c.tag).join() === 'HV-7', 'HV 7 is still HV-7'); }

console.log('scan-prep tests: ' + pass + ' passed, ' + fail + ' failed');
process.exit(fail ? 1 : 0);
