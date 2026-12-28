// Tables for the real-drawing benchmark (tests/real_bench_chrome.js).
//   node tests/real_bench_table.js <before-label> <after-label> [after2-label]
// Prints, per drawing and as tune / held-out totals: line tracing precision and recall (vector, raster 150/300 dpi; page
// pipeline and true-tag 'oracle'), and OCR tag recall and precision. With a third label it checks that the two 'after'
// runs gave identical results (timings and dates left out).
'use strict';
const fs = require('fs'), path = require('path');
const load = l => JSON.parse(fs.readFileSync(path.join(__dirname, 'real-bench', 'run-' + l + '.json'), 'utf8'));
const [bl, al, a2l] = process.argv.slice(2);
const B = load(bl), A = load(al);
const pc = (a, b) => b ? Math.round(100 * a / b) + ' %' : '-';
const cell = (s, kind) => !s ? '-' : kind === 'ocr' ? s.right + '/' + s.truth + ' (' + pc(s.right, s.truth) + '), ' + s.right + '/' + s.found + ' (' + pc(s.right, s.found) + ')'
  : s.right + '/' + s.proposed + ' (' + pc(s.right, s.proposed) + '), ' + s.right + '/' + s.truth + ' (' + pc(s.right, s.truth) + ')';
const modes = ['vector/page', 'vector/oracle', 'raster150/page', 'raster150/oracle', 'raster300/page', 'raster300/oracle'];
// OCR scores are recomputed here from the stored candidates and the true tag places (same rule as the bench), so runs
// made before the 'repeat' rule was added are scored the same way as new ones.
const nk = t => String(t || '').toUpperCase().replace(/\.\d+$/, '').replace(/[^A-Z0-9]/g, '');
function scoreTags(cands, occ) {
  const used = new Set(); let right = 0, repeats = 0;
  const near = (o, c) => o.pos.some(p => Math.abs(p[0] - c.x_frac) < 0.06 && Math.abs(p[1] - c.y_frac) < 0.06);
  cands.forEach(c => { const k = occ.findIndex((o, j) => !used.has(j) && o.key === nk(c.tag) && near(o, c));
    if (k >= 0) { used.add(k); right++; } else if (occ.some(o => o.key === nk(c.tag) && near(o, c))) repeats++; });
  return {truth: occ.length, found: cands.length - repeats, right, repeats};
}
const placesOf = n => (A.drawings[n] && A.drawings[n].tag_places) || (B.drawings[n] && B.drawings[n].tag_places);
const get = (R, n, m) => { const d = R.drawings[n]; if (!d) return null;
  if (m.startsWith('ocr')) { const o = d.ocr && d.ocr[m.slice(3)]; if (!o) return null; const pl = placesOf(n); return pl ? scoreTags(o.cands, pl) : o.score; }
  return d.results[m] && d.results[m].score; };
const names = Object.keys(A.drawings);
for (const set of ['tune', 'heldout']) {
  console.log('\n### ' + (set === 'tune' ? 'Tune drawings' : 'Held-out drawings') + '\n');
  console.log('| Drawing | Mode | Before: precision, recall | After: precision, recall |\n|---|---|---|---|');
  const tot = {};
  names.filter(n => A.drawings[n].set === set).forEach(n => {
    modes.concat(['ocr150', 'ocr300']).forEach(m => {
      const b = get(B, n, m), a = get(A, n, m), kind = m.startsWith('ocr') ? 'ocr' : 'line';
      if (!a && !b) return;
      console.log('| ' + n + ' | ' + m + (kind === 'ocr' ? ' (recall, precision)' : '') + ' | ' + cell(b, kind) + ' | ' + cell(a, kind) + ' |');
      [['b', b], ['a', a]].forEach(([w, s]) => { if (!s) return; const t = tot[m + w] || (tot[m + w] = {right: 0, proposed: 0, truth: 0, found: 0}); t.right += s.right; t.truth += s.truth; t.proposed += s.proposed || 0; t.found += s.found || 0; });
    });
  });
  modes.concat(['ocr150', 'ocr300']).forEach(m => { const kind = m.startsWith('ocr') ? 'ocr' : 'line'; if (tot[m + 'a'] || tot[m + 'b']) console.log('| **all ' + set + '** | ' + m + (kind === 'ocr' ? ' (recall, precision)' : '') + ' | ' + cell(tot[m + 'b'], kind) + ' | ' + cell(tot[m + 'a'], kind) + ' |'); });
}
if (a2l) {
  const A2 = load(a2l);
  const strip = R => JSON.stringify(R.drawings, (k, v) => (k === 'seconds' ? undefined : v));
  console.log('\nRun ' + al + ' and run ' + a2l + ' identical (all results, words, tags, lines): ' + (strip(A) === strip(A2) ? 'YES' : 'NO'));
  if (strip(A) !== strip(A2)) names.forEach(n => { const x = JSON.stringify(A.drawings[n], (k, v) => (k === 'seconds' ? undefined : v)), y = JSON.stringify(A2.drawings[n], (k, v) => (k === 'seconds' ? undefined : v)); if (x !== y) console.log('  differs: ' + n); });
}
