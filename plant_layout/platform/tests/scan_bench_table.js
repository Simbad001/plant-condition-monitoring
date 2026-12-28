// node tests/scan_bench_table.js <runA label> [runB label]
// Prints the before/after table (markdown) of tests/scan-bench/run-<label>.json.
// With two labels it also checks that both runs found exactly the same tags (text, position, confidence, flag) on every image.
const path = require('path');
const load = l => require(path.join(__dirname, 'scan-bench', 'run-' + l + '.json'));
const A = load(process.argv[2]); const B = process.argv[3] ? load(process.argv[3]) : null;
const LEVELS = ['clean300', 'clean200', 'clean150', 'blur200', 'noise200', 'skew1_200', 'skew3_200', 'faded200', 'jpeg200', 'copy150', 'real_scan', 'real_cad_small'];
const WHAT = {clean300: 'clean, 300 dpi', clean200: 'clean, 200 dpi', clean150: 'clean, 150 dpi', blur200: 'blur (200 dpi)', noise200: 'noise (200 dpi)', skew1_200: 'turned 1° (200 dpi)', skew3_200: 'turned 3° (200 dpi)',
  faded200: 'faded photocopy (200 dpi)', jpeg200: 'JPEG quality 20 (200 dpi)', copy150: 'all at once, 150 dpi', real_scan: 'real scan (Commons, 21 tags)', real_cad_small: 'real CAD JPEG, tiny text (7 tags)'};
const pct = (a, b) => b ? Math.round(100 * a / b) + ' %' : '-';
function table(R) {
  const rows = ['| Picture | Known tags | Before: found right | Before: recall | Before: precision | After: found right | After: recall | After: precision | After: right but flagged "check" | After: wrong, flagged "check" |', '|---|---|---|---|---|---|---|---|---|---|'];
  const tot = {before: {k: 0, r: 0, f: 0}, after: {k: 0, r: 0, f: 0, rf: 0, w: 0, wf: 0}};
  LEVELS.forEach(l => {
    const b = R.summary.find(s => s.level === l && s.method === 'before'), a = R.summary.find(s => s.level === l && s.method === 'after'); if (!a && !b) return;
    if (!/^real/.test(l)) { tot.before.k += b.known; tot.before.r += b.right; tot.before.f += b.found; tot.after.k += a.known; tot.after.r += a.right; tot.after.f += a.found; tot.after.rf += a.rightFlagged; tot.after.w += a.found - a.right; tot.after.wf += a.wrongFlagged; }
    rows.push('| ' + WHAT[l] + ' | ' + a.known + ' | ' + b.right + ' of ' + b.found + ' | ' + pct(b.right, b.known) + ' | ' + pct(b.right, b.found) + ' | ' + a.right + ' of ' + a.found + ' | ' + pct(a.right, a.known) + ' | ' + pct(a.right, a.found) + ' | ' + a.rightFlagged + ' of ' + a.right + ' | ' + a.wrongFlagged + ' of ' + (a.found - a.right) + ' |');
  });
  rows.push('| **all 20 synthetic pictures** | ' + tot.after.k + ' | ' + tot.before.r + ' of ' + tot.before.f + ' | ' + pct(tot.before.r, tot.before.k) + ' | ' + pct(tot.before.r, tot.before.f) + ' | ' + tot.after.r + ' of ' + tot.after.f + ' | ' + pct(tot.after.r, tot.after.k) + ' | ' + pct(tot.after.r, tot.after.f) + ' | ' + tot.after.rf + ' of ' + tot.after.r + ' | ' + tot.after.wf + ' of ' + tot.after.w + ' |');
  return rows.join('\n');
}
console.log(table(A));
const secs = m => A.images.filter(i => i.method === m).reduce((s, i) => s + i.seconds, 0);
console.log('\nOCR time, all ' + A.images.length / 2 + ' pictures: before ' + secs('before').toFixed(0) + ' s, after ' + secs('after').toFixed(0) + ' s');
['A', 'B'].forEach(sh => { const f = m => A.images.filter(i => i.sheet === sh && i.method === m).reduce((s, i) => [s[0] + i.score.right, s[1] + i.score.known], [0, 0]); const b = f('before'), a = f('after'); console.log('sheet ' + sh + ': before ' + b[0] + '/' + b[1] + ', after ' + a[0] + '/' + a[1]); });
if (B) {
  const key = r => r.image + '|' + r.method;
  const sig = r => JSON.stringify(r.cands.map(c => [c.tag, c.x_frac, c.y_frac, c.confidence, !!c.check]));
  const mb = new Map(B.images.map(r => [key(r), sig(r)]));
  const diff = A.images.filter(r => mb.get(key(r)) !== sig(r)).map(key);
  console.log('\nRun ' + A.label + ' vs ' + B.label + ': ' + (diff.length ? diff.length + ' pictures DIFFER: ' + diff.join(', ') : 'identical on all ' + A.images.length + ' picture/method pairs (same tags, positions, confidences and flags)'));
}
