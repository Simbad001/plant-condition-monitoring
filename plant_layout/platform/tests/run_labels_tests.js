// Tests for modules/labels.js (QR / RFID identity labels, 28 Dec). Run:  node run_labels_tests.js   (from this folder; no packages)
// 1. alphabet and check character: EVERY single wrong character and EVERY swap of neighbours is caught (exhaustive on samples)
// 2. the parser reads what scanners type (URN, link, separators, lower case, O/I/L, garbled "-")
// 3. hierarchy: every level appears for ../example; every node has kind, tag, parent, name and id; no loops
// 4. IDs are stable over re-runs and edits (add, delete, rename, move); old projects without the table load
// 5. QR: every label's SVG is decoded back by tests/labels_qr_check.py (own Python decoder + segno grid compare)
// 6. RFID: UID spellings, pairing, refusal of a chip used twice, readScan by ID, link, UID and tag
// 7. label sheet and RFID list: sizes, filters, columns
// 8. bundled QR library: file hash equals lib/SHA256SUMS.txt
// All randomness is seeded, so two runs print the same result and write the same labels_results.json.
'use strict';
const fs = require('fs');
const path = require('path');
const crypto = require('crypto');
const cp = require('child_process');
const HERE = __dirname;
const L = require(path.join(HERE, '..', 'modules', 'labels.js'));
const EX = path.join(HERE, '..', '..', 'example', 'example-project.json');
const load = () => JSON.parse(fs.readFileSync(EX, 'utf8'));

let pass = 0, fail = 0;
function ok(cond, name, extra) { if (cond) pass++; else { fail++; console.log('FAIL:', name, extra !== undefined ? JSON.stringify(extra).slice(0, 600) : ''); } }
const same = (a, b) => JSON.stringify(a) === JSON.stringify(b);
// seeded random bytes (xorshift32), so IDs are the same in every run
function seeded(seed) { let s = seed >>> 0 || 1; return n => { const b = new Uint8Array(n); for (let i = 0; i < n; i++) { s ^= s << 13; s >>>= 0; s ^= s >>> 17; s ^= s << 5; s >>>= 0; b[i] = s & 255; } return b; }; }
const DATE = '2026-12-28';
const out = {};

// ---------- 1. alphabet and check character ----------
const A = L.ALPHABET;
ok(A.length === 31 && new Set(A).size === 31, 'alphabet has 31 different characters');
ok(!/[ILOYZ]/.test(A) && /^[0-9A-Z]+$/.test(A), 'alphabet has no I L O Y Z and no symbols');
ok([2, 3, 5].every(d => 31 % d), '31 is prime');
ok(L.LEVELS.map(l => l.prefix).join(' ') === 'PL AR MC CP MP SN IL LN', 'level prefixes PL AR MC CP MP SN IL LN');
const rnd = seeded(12345);
const sample = [];
L.LEVELS.forEach(l => { for (let i = 0; i < 40; i++) sample.push(L.newId(l.kind, {date: DATE, random: rnd})); });
ok(sample.every(id => /^(PL|AR|MC|CP|MP|SN|IL|LN)-26-[0-9A-HJKMNP-X]{6}-[0-9A-HJKMNP-X]$/.test(id)), 'IDs look like MC-26-7Q4K9M-C', sample.slice(0, 3));
ok(sample.every(id => L.parseId(id) && L.parseId(id).id === id), 'every new ID parses back to itself');
// compact form: 2 prefix letters + 9 characters (year, 6 random, check)
const compact = id => id.replace(/-/g, '');
const back = c => c.slice(0, 2) + '-' + c.slice(2, 4) + '-' + c.slice(4, 10) + '-' + c.slice(10);
let subTried = 0, subCaught = 0, swapTried = 0, swapCaught = 0;
const subMissed = [], swapMissed = [];
sample.forEach(id => {
  const c = compact(id);
  // every single wrong character in the 9 checked positions (digits stay digits in the year: the parser needs them)
  for (let i = 2; i < 11; i++) {
    const pool = i < 4 ? '0123456789' : A;
    for (const ch of pool) {
      if (ch === c[i]) continue;
      const w = c.slice(0, i) + ch + c.slice(i + 1); subTried++;
      if (L.parseId(back(w)) === null) subCaught++; else subMissed.push(w);
    }
  }
  // every other level prefix (a label read as the wrong level)
  L.LEVELS.forEach(l => { if (l.prefix === c.slice(0, 2)) return; const w = l.prefix + c.slice(2); subTried++; if (L.parseId(back(w)) === null) subCaught++; else subMissed.push(w); });
  // every swap of neighbours, over the whole 11-character string (separators do not matter: the parser drops them)
  for (let i = 0; i < 10; i++) {
    if (c[i] === c[i + 1]) continue;
    const w = c.slice(0, i) + c[i + 1] + c[i] + c.slice(i + 2); swapTried++;
    if (L.parseId(back(w)) === null && L.parseId(w) === null) swapCaught++; else swapMissed.push(w);
  }
});
ok(subTried > 50000 && subCaught === subTried, 'every single wrong character is caught (' + subCaught + ' of ' + subTried + ')', subMissed.slice(0, 5));
ok(swapTried > 2500 && swapCaught === swapTried, 'every swap of neighbours is caught (' + swapCaught + ' of ' + swapTried + ')', swapMissed.slice(0, 5));
// the same proof for every body (not just samples) at one position pair: all 31 x 31 neighbour pairs at every position
let pairTried = 0, pairCaught = 0;
const base = compact(sample[0]);
for (let i = 4; i < 10; i++) for (const a of A) for (const b of A) {
  if (a === b) continue;
  const body = base.slice(4, 10).split(''); body[i - 4] = a; if (i + 1 < 10) body[i - 3] = b; else continue;
  const good = L.format(base.slice(0, 2), base.slice(2, 4), body.join(''));
  const c = compact(good), w = c.slice(0, i) + c[i + 1] + c[i] + c.slice(i + 2); pairTried++;
  if (L.parseId(back(w)) === null) pairCaught++;
}
ok(pairCaught === pairTried, 'all 31 x 31 neighbour pairs in the random part: swap caught (' + pairCaught + ' of ' + pairTried + ')');
out.check = {ids_sampled: sample.length, substitutions: subTried, swaps: swapTried + pairTried, missed: subMissed.length + swapMissed.length + (pairTried - pairCaught)};

// ---------- 2. parser ----------
const id0 = sample[90]; // a CP id
const variants = [id0.toLowerCase(), 'URN:PCM:' + id0, 'urn:pcm:' + id0.toLowerCase(), compact(id0), id0.replace(/-/g, 'ß'), ' ' + id0.replace(/-/g, ' ') + '\n',
  'https://plant.example.com/cm/id/' + id0, 'httpsÖ--plant.example.com-id-' + id0.replace(/-/g, 'ß'), id0.replace(/0/g, 'O').replace(/1/g, 'l')];
ok(variants.every(v => { const r = L.parseId(v); return r && r.id === id0; }), 'parser reads lower case, URN, link, no separators, garbled "-", spaces, O for 0, l for 1', variants.filter(v => !L.parseId(v)));
ok(['', 'P-101A', 'MC-26-ABC', 'QQ-26-7Q4K9M-C', 'MC-2X-7Q4K9M-C', null, undefined].every(v => L.parseId(v) === null), 'parser refuses tags, short codes, unknown prefixes, letters in the year');
ok((() => { try { ['-', 'urn:pcm:', 'https://', 'ß'.repeat(40), '0000'].forEach(L.parseId); return true; } catch (e) { return false; } })(), 'parser does not throw on odd input');
ok(L.linkBase('http://plant.example.com').base === null && L.linkBase('https://localhost:5173').base === null && L.linkBase('https://192.168.1.5').base === null &&
   L.linkBase('https://id-preview--abc.lovable.app').base === null && L.linkBase('https://x.lovableproject.com').base === null && L.linkBase('').base === null,
   'link base refuses http, localhost, private IPs and preview hosts');
ok(L.linkBase('https://u:pw@plant.example.com').base === null && L.linkBase('https://plant.example.com/a b').base === null, 'link base refuses user/password and spaces');
ok(L.payload(id0, 'link', 'https://plant.example.com/cm/#') === 'https://plant.example.com/cm/#/id/' + id0 && L.parseId('https://plant.example.com/cm/#/id/' + id0).id === id0,
   'hash route for a static host: https://host/cm/#/id/<ID>, and it parses back');
ok(L.linkBase('https://plant.example.com/cm/').base === 'https://plant.example.com/cm','link base accepts a published https address (trailing / dropped)');
ok(L.payload(id0) === 'URN:PCM:' + id0 && L.payload(id0, 'link', 'https://localhost') === 'URN:PCM:' + id0 && L.payload(id0, 'link', 'https://plant.example.com') === 'https://plant.example.com/id/' + id0,
   'payload: URN by default, link only with a valid base, else falls back to the URN');

// ---------- 3. hierarchy on the example ----------
const P1 = load();
ok(P1.labels === undefined, 'the example project has no labels table (old project)');
const r1 = L.sync(P1, {date: DATE, random: seeded(1)});
const kinds = {}; r1.nodes.forEach(n => { kinds[n.kind] = (kinds[n.kind] || 0) + 1; });
ok(L.LEVELS.every(l => kinds[l.kind] > 0), 'every hierarchy level appears for the example', kinds);
ok(r1.nodes.every(n => n.kind && n.tag && typeof n.parent === 'string' && typeof n.name === 'string' && n.id), 'every node has kind, tag, parent, name and id');
ok(r1.nodes.every(n => n.kind === 'plant' ? n.parent === '' : r1.byKey.has(n.parent)), 'every parent exists (only the plant has none)');
ok(r1.nodes.every(n => L.parseId(n.id).kind === n.kind), 'the ID prefix matches the level of every node');
ok(new Set(r1.nodes.map(n => n.id)).size === r1.nodes.length, 'IDs are unique');
const depth = n => { let d = 0; for (let k = n.parent; k; d++) { k = r1.byKey.get(k).parent; if (d > 20) return 99; } return d; };
ok(r1.nodes.every(n => depth(n) < 20), 'no loops in the tree');
const kindOf = k => r1.byKey.get(k).kind;
ok(r1.nodes.filter(n => n.kind === 'area').every(n => n.parent === 'plant:PLANT'), 'areas hang under the plant');
ok(r1.nodes.filter(n => n.kind === 'component').every(n => kindOf(n.parent) === 'machine'), 'components hang under machines');
ok(r1.nodes.filter(n => n.kind === 'point').every(n => ['component', 'machine'].indexOf(kindOf(n.parent)) >= 0), 'points hang under a component or a machine');
ok(r1.nodes.filter(n => n.kind === 'sensor').every(n => kindOf(n.parent) === 'point'), 'sensors hang under points');
ok(r1.nodes.filter(n => n.kind === 'line').every(n => ['area', 'plant'].indexOf(kindOf(n.parent)) >= 0), 'lines hang under an area (or the plant)');
ok(r1.nodes.filter(n => n.kind === 'inline').every(n => ['machine', 'area', 'plant'].indexOf(kindOf(n.parent)) >= 0), 'inline items hang under a machine or area');
ok(r1.byKey.get('machine:M-101A').parent === 'machine:P-101A', 'a machine with parent_tag (motor M-101A) hangs under its parent P-101A');
ok(r1.byKey.get('point:P-101A-VIB').parent === 'component:P-101A/DEB' && r1.byKey.get('sensor:P-101A-VIB/SN').parent === 'point:P-101A-VIB',
   'P-101A vibration point sits on the DE bearing, its sensor under the point');
ok(!r1.byKey.has('sensor:P-101A-VIS/SN') && r1.byKey.has('point:P-101A-VIS'), 'a walk-route point (visual inspection) has a point label but no fitted sensor');
ok(r1.byKey.get('inline:PT-105').parent === 'machine:P-101A' && r1.byKey.get('inline:HV-101A').parent === 'machine:CT-401', 'inline: watched machine first, else the upstream machine of its line');
ok(P1.sensors.length === kinds.point && P1.assets.length === kinds.machine && P1.inline.length === kinds.inline && P1.lines.filter(l => l.line_no).length === kinds.line,
   'one node per asset, sensors row, inline item and numbered line');
const noComp = P1.assets.filter(a => !L.COMPONENTS[a.chapter]).map(a => a.tag + ' ' + a.chapter);
ok(noComp.every(t => / 10\.1$/.test(t)), 'only instruments (chapter 10.1) have no component list', noComp);
const chapters = ['1.1', '1.2', '1.3', '1.4', '1.5', '1.6', '1.7', '1.8', '1.9', '1.10', '2.1', '2.2', '2.3', '2.4', '2.5', '2.6', '2.7', '2.8', '3.1', '3.2', '3.3', '3.4', '3.5', '3.6', '3.7', '3.8', '3.9',
  '4.1', '4.2', '4.3', '4.4', '4.5', '4.6', '5.1', '5.2', '5.3', '5.4', '6.1', '6.2', '6.3', '6.4', '6.5', '6.6', '7.1', '7.2', '7.3', '7.4', '7.5a', '7.5b', '7.6', '8.1', '8.2', '8.3', '8.4', '8.5', '8.6',
  '9.1', '9.2', '9.3', '9.4', '9.5', '10.1', '10.2', '10.3'];
ok(chapters.filter(c => c !== '10.1').every(c => L.COMPONENTS[c] && L.COMPONENTS[c].length) && Object.keys(L.COMPONENTS).every(c => chapters.indexOf(c) >= 0), 'component lists for all 63 non-instrument chapters, no unknown chapter');
ok(Object.values(L.COMPONENTS).every(list => new Set(list.map(c => c[0])).size === list.length && list.every(c => /^[A-Z]{2,5}$/.test(c[0]))), 'component codes unique per chapter, 2-5 capital letters');
out.levels = kinds;

// ---------- 4. stability ----------
const labels1 = JSON.parse(JSON.stringify(P1.labels));
ok(labels1.length === r1.nodes.length && same(labels1.map(r => Object.keys(r)), labels1.map(() => L.LABEL_COLS)), 'labels table has one row per node with columns ' + L.LABEL_COLS.join(', '));
const r1b = L.sync(P1, {date: '2027-03-01', random: seeded(999)});
ok(same(P1.labels, labels1) && r1b.added.length === 0 && r1b.kept.length === labels1.length, 're-run (other date, other random seed): table unchanged, nothing added');
ok(r1.changed === true && r1b.changed === false && r1b.moved === 0, 'sync reports changed on the first run and not on the re-run (the planner drops the undo step then)');
// JSON round trip (export, import) and a fresh run
const P2 = JSON.parse(JSON.stringify(P1));
const r2 = L.sync(P2, {date: '2027-03-01', random: seeded(7)});
ok(same(P2.labels, labels1) && r2.added.length === 0, 'after a project file round trip: same IDs');
// edits: add a machine with a point, delete a machine, rename a tag (planner style), move a machine, rename an area and a line
const idOf = (P, kind, tag) => (P.labels.find(r => r.kind === kind && r.tag === tag) || {}).id;
const before = {pump: idOf(P2, 'machine', 'P-101B'), pumpDe: idOf(P2, 'component', 'P-101B/DEB'), vib: idOf(P2, 'point', 'P-101B-VIB'), vibSn: idOf(P2, 'sensor', 'P-101B-VIB/SN'),
  fs: idOf(P2, 'machine', 'FS-101'), area: idOf(P2, 'area', 'A-PUMP'), line: idOf(P2, 'line', 'CW-101'), gone: idOf(P2, 'machine', 'AIR-601'), tr: idOf(P2, 'machine', 'TR-01')};
P2.assets.push({tag: 'P-102', name: 'New pump', chapter: '1.1', area_id: 'A-PUMP', x_m: 10, y_m: 3, parent_tag: ''});
P2.sensors.push({point_id: 'P-102-VIB', tag: 'P-102', sensor: 'Vibration (accelerometer)'});
P2.assets = P2.assets.filter(a => a.tag !== 'AIR-601'); P2.sensors = P2.sensors.filter(s => s.tag !== 'AIR-601');
// planner rename of P-101B -> P-101C: labels hook first, then the planner's own changes (as index.html renameTag does)
const nRen = L.renameTag(P2, 'P-101B', 'P-101C');
P2.assets.forEach(a => { if (a.tag === 'P-101B') a.tag = 'P-101C'; if (a.parent_tag === 'P-101B') a.parent_tag = 'P-101C'; });
P2.sensors.forEach(s => { if (s.tag === 'P-101B') { s.tag = 'P-101C'; if (s.point_id.indexOf('P-101B-') === 0) s.point_id = 'P-101C' + s.point_id.slice(6); } });
P2.assets.find(a => a.tag === 'FS-101').area_id = 'A-CT';
L.renameArea(P2, 'A-PUMP', 'A-PUMPS'); P2.areas.find(a => a.area_id === 'A-PUMP').area_id = 'A-PUMPS'; P2.assets.forEach(a => { if (a.area_id === 'A-PUMP') a.area_id = 'A-PUMPS'; });
L.renameLine(P2, 'CW-101', 'CW-101X'); P2.lines.find(l => l.line_no === 'CW-101').line_no = 'CW-101X'; P2.inline.forEach(i => { if (i.line_no === 'CW-101') i.line_no = 'CW-101X'; });
const r3 = L.sync(P2, {date: '2027-03-02', random: seeded(8)});
ok(r3.changed && r3.moved >= 1, 'sync after edits reports the moved items (' + r3.moved + ')');
ok(nRen > 10, 'rename hook moved the machine, its components, points and sensors (' + nRen + ' rows)');
ok(idOf(P2, 'machine', 'P-101C') === before.pump && idOf(P2, 'component', 'P-101C/DEB') === before.pumpDe && idOf(P2, 'point', 'P-101C-VIB') === before.vib && idOf(P2, 'sensor', 'P-101C-VIB/SN') === before.vibSn,
   'renamed machine keeps its IDs (machine, component, point, sensor)');
ok(idOf(P2, 'machine', 'FS-101') === before.fs && P2.labels.find(r => r.id === before.fs).parent_id === idOf(P2, 'area', 'A-CT'), 'moved machine keeps its ID; only parent_id changes');
ok(idOf(P2, 'area', 'A-PUMPS') === before.area && idOf(P2, 'line', 'CW-101X') === before.line, 'renamed area and line keep their IDs');
ok(r3.orphans.indexOf(before.gone) >= 0 && P2.labels.some(r => r.id === before.gone), 'deleted machine: its row stays (orphan), the ID is never given again');
ok(r3.added.length === 1 + L.COMPONENTS['1.1'].length + 2 && r3.added.every(id => /-27-/.test(id)), 'added: the new machine, its 4 components, 1 point, 1 sensor (year 27)', r3.added);
const oldIds = new Set(labels1.map(r => r.id));
ok(P2.labels.filter(r => oldIds.has(r.id)).length === labels1.length && idOf(P2, 'machine', 'TR-01') === before.tr, 'no old ID was changed or dropped');
const prev = JSON.stringify(P2.labels);
L.sync(P2, {date: '2027-03-03', random: seeded(9)});
ok(JSON.stringify(P2.labels) === prev, 'second run after the edits: nothing changes');
// renameTag also works after the planner rename
const P3 = JSON.parse(JSON.stringify(P1)); const vibId = idOf(P3, 'point', 'P-101A-VIB');
P3.sensors.forEach(s => { if (s.tag === 'P-101A') { s.tag = 'P-101Z'; s.point_id = 'P-101Z' + s.point_id.slice(6); } }); P3.assets.find(a => a.tag === 'P-101A').tag = 'P-101Z';
L.renameTag(P3, 'P-101A', 'P-101Z');
ok(idOf(P3, 'point', 'P-101Z-VIB') === vibId && idOf(P3, 'machine', 'M-101A') === idOf(P1, 'machine', 'M-101A'), 'rename hook works when called after the planner rename, and does not touch other machines');
// old project without the table, and the planner normaliser path
ok(same(L.normLabels(undefined), []) && same(L.normLabels(null), []) && same(L.normLabels('x'), []), 'missing or broken labels table loads as empty');
const odd = L.normLabels([{id: 'mc-26-7q4k9m-c', kind: 'Machine', tag: 'X', rfid_uid: 'e0:04:01:00:12:34:56:78', created: DATE, note: 'kept'}, {id: '', kind: 'machine', tag: 'Y'}]);
ok(odd.length === 1 && odd[0].id === 'MC-26-7Q4K9M-C' && odd[0].kind === 'machine' && odd[0].rfid_uid === 'E004010012345678' && odd[0].note === 'kept', 'normLabels: upper case, UID normalised, extra columns kept, empty rows dropped');
const oldV1 = path.join(HERE, 'fixtures', 'old-v1');
if (fs.existsSync(oldV1)) {
  const f = fs.readdirSync(oldV1).find(x => /\.json$/.test(x));
  if (f) { const Pv = JSON.parse(fs.readFileSync(path.join(oldV1, f), 'utf8')); const rv = L.sync(Pv, {date: DATE, random: seeded(3)}); ok(rv.nodes.length > 1 && Pv.labels.length === rv.nodes.length, 'old v1 project (before the P&ID layer) gets labels: ' + rv.nodes.length); }
}

// ---------- 5. QR codes ----------
const qrItems = [];
r1.nodes.forEach(n => qrItems.push({payload: L.payload(n.id), svg: L.qrSvg(L.payload(n.id), 20)}));
// links of growing length, up to version 10 at level M
['https://p.example.org', 'https://plant.example.com/cm', 'https://condition-monitoring.example-company.de/plant/site-a', 'https://cm.example.com/' + 'x'.repeat(120)]
  .forEach(b => r1.nodes.slice(0, 5).forEach(n => { const pl = L.payload(n.id, 'link', b); qrItems.push({payload: pl, svg: L.qrSvg(pl, 20)}); }));
const umlaut = 'Prüfstelle Kühlwasser – ' + r1.nodes[3].id;
qrItems.push({payload: umlaut, svg: L.qrSvg(umlaut, 20)});
// damaged copies: the decoder must refuse them (proves it really checks)
const flip = (svg, r, c, size) => { // add or remove one module by re-drawing the path from the matrix with one cell flipped
  const m = L.qrMatrix(svg.payload).matrix; m[r < 0 ? m.length + r : r][c < 0 ? m.length + c : c] ^= 1;
  let d = ''; const Q = 4; m.forEach((row, y) => { let x = 0; while (x < row.length) { if (!row[x]) { x++; continue; } let e = x; while (e < row.length && row[e]) e++; d += 'M' + (x + Q) + ' ' + (y + Q) + 'h' + (e - x) + 'v1h-' + (e - x) + 'z'; x = e; } });
  return svg.svg.replace(/ d="[^"]*"/, ' d="' + d + '"');
};
[[-1, -1], [8, 0], [6, 12], [-3, -2]].forEach(([r, c]) => qrItems.push({payload: qrItems[0].payload, expect: 'fail', svg: flip(qrItems[0], r, c)}));
const qrFile = path.join(HERE, 'labels_qr.json');
fs.writeFileSync(qrFile, JSON.stringify(qrItems) + '\n');
const vers = {}; qrItems.filter(q => !q.expect).forEach(q => { const v = +q.svg.match(/data-qr-version="(\d+)"/)[1]; vers[v] = (vers[v] || 0) + 1; });
ok(vers[2] === r1.nodes.length, 'every URN label is a version 2 code (25 x 25 modules)', vers);
ok(/width="20mm" height="20mm"/.test(qrItems[0].svg) && /viewBox="0 0 33 33"/.test(qrItems[0].svg), 'SVG size in mm, 4-module quiet zone (25 + 8 = 33)');
const PY = [process.env.PYTHON, 'python3', 'python'].filter(Boolean).find(p => { try { cp.execFileSync(p, ['-c', 'print(1)'], {stdio: 'pipe'}); return true; } catch (e) { return false; } });
if (PY) {
  let txt = '', code = 0;
  try { txt = cp.execFileSync(PY, ['-I', path.join(HERE, 'labels_qr_check.py'), qrFile], {encoding: 'utf8', stdio: 'pipe'}); } catch (e) { txt = String(e.stdout || '') + String(e.stderr || ''); code = e.status || 1; }
  const res = JSON.parse(fs.readFileSync(path.join(HERE, 'labels_qr_result.json'), 'utf8'));
  const nGood = qrItems.filter(q => !q.expect).length;
  ok(code === 0 && res.decoded_equal === nGood && res.failed === 0, 'Python decoder: all ' + nGood + ' QR codes decode back to their payload', res.fails);
  ok(res.damaged.rejected === res.damaged.total && res.damaged.total === 4, 'Python decoder refuses the 4 damaged codes (data, format, timing)', res.damaged);
  ok(!res.segno.available || (res.segno.same === nGood && res.segno.differ === 0), 'segno (independent encoder) makes identical module grids', res.segno);
  out.qr = {codes: nGood, versions: res.versions, decoder_equal: res.decoded_equal, damaged_refused: res.damaged.rejected + '/' + res.damaged.total, segno_same: res.segno.same};
  console.log(txt.trim().split(/\r?\n/).map(s => '  ' + s).join('\n'));
} else { ok(false, 'no Python found for the QR decode check'); }

// ---------- 6. RFID and scans ----------
ok(L.canonicalUid('78:56:34:12:00:01:04:E0') === 'E004010012345678', 'ISO 15693 UID read LSB first (Android) is turned MSB first');
ok(L.canonicalUid('e0 04 01 00 12 34 56 78') === 'E004010012345678' && L.canonicalUid('04-a2-3b-c1-5d-80-00') === '04A23BC15D8000', 'separators and lower case removed; 7-byte NFC UID unchanged');
const P4 = JSON.parse(JSON.stringify(P1)), t4 = L.sync(P4, {date: DATE, random: seeded(1)});
const mc = t4.byKey.get('machine:P-101A').id, sn = t4.byKey.get('sensor:P-101A-VIB/SN').id;
const pr1 = L.pairRfid(P4, mc, '78:56:34:12:00:01:04:E0');
ok(pr1.ok && P4.labels.find(r => r.id === mc).rfid_uid === 'E004010012345678', 'pairRfid stores the UID upper case, MSB first', pr1);
ok(!L.pairRfid(P4, sn, 'E004010012345678').ok && !L.pairRfid(P4, sn, '7856341200010' + '4E0').ok, 'the same chip (any byte order) is refused for a second ID');
ok(!L.pairRfid(P4, 'MC-26-000000-0', 'E004010012345679').ok && !L.pairRfid(P4, sn, 'not-hex!').ok && !L.pairRfid(P4, sn, 'ABC').ok, 'unknown ID, non-hex and too short UIDs are refused');
ok(L.pairRfid(P4, sn.toLowerCase().replace(/-/g, ''), '04A23BC15D8000').ok, 'pairRfid accepts the ID as scanned (lower case, no separators)');
const dec = BigInt('0xE004010012345678').toString(10);
const scans = {
  urn: L.readScan(P4, 'URN:PCM:' + mc, t4), typed: L.readScan(P4, mc.toLowerCase().replace(/-/g, 'ß'), t4), link: L.readScan(P4, 'https://plant.example.com/id/' + mc, t4),
  uidMsb: L.readScan(P4, 'E0 04 01 00 12 34 56 78', t4), uidLsb: L.readScan(P4, '78:56:34:12:00:01:04:E0', t4), uidDec: L.readScan(P4, dec, t4),
  nfc7: L.readScan(P4, '04:A2:3B:C1:5D:80:00', t4), tag: L.readScan(P4, 'p-101a', t4), none: L.readScan(P4, 'hello', t4), foreign: L.readScan(P4, L.newId('machine', {date: DATE, random: seeded(77)}), t4)};
ok(['urn', 'typed', 'link', 'uidMsb', 'uidLsb', 'uidDec', 'tag'].every(k => scans[k].id === mc && scans[k].node && scans[k].node.tag === 'P-101A'),
   'readScan finds P-101A from URN, typed ID, link, UID (MSB, LSB, decimal) and plain tag', Object.keys(scans).map(k => k + ':' + scans[k].via + ':' + scans[k].id));
ok(scans.urn.via === 'id' && scans.uidLsb.via === 'uid' && scans.tag.via === 'tag', 'readScan says how it matched (id, uid, tag)');
ok(scans.nfc7.id === sn && scans.nfc7.node.kind === 'sensor', 'readScan finds the sensor by its 7-byte NFC UID');
ok(scans.none.via === 'none' && scans.foreign.via === 'none' && /not in this project/.test(scans.foreign.note), 'unknown text and a valid ID of another project are reported, not guessed');
P4.assets = P4.assets.filter(a => a.tag !== 'TR-01');
const goneScan = L.readScan(P4, t4.byKey.get('machine:TR-01').id);
ok(goneScan.via === 'id' && goneScan.node === null && /no longer exists/.test(goneScan.note), 'scan of a deleted item: found in the table, marked as no longer existing');
ok(L.webNfcAvailable() === false, 'Web NFC reported as not available in node');

// ---------- 7. sheet and RFID list ----------
const html = L.sheetHtml(t4, {});
const ids = t4.nodes.filter(n => n.kind !== 'plant').map(n => n.id);
ok(ids.every(id => html.indexOf(id) >= 0) && html.indexOf(t4.byKey.get('plant:PLANT').id) < 0, 'sheet holds every label except the plant by default');
ok((html.match(/class="lb L"/g) || []).length === t4.nodes.filter(n => L.SIZE_OF[n.kind] === 'large' && n.kind !== 'plant').length &&
   (html.match(/class="lb S"/g) || []).length === t4.nodes.filter(n => L.SIZE_OF[n.kind] === 'small').length, 'machines/areas/lines/components on 50 x 25 mm, points/sensors/inline on 25 x 25 mm');
ok(/repeat\(4,50mm\)/.test(html) && /repeat\(8,25mm\)/.test(html) && /grid-auto-rows:25mm/.test(html) && /size:A4/.test(html), 'stock sizes in mm on A4 (4 x 11 and 8 x 11)');
ok(/width="21mm"/.test(html) && /width="16mm"/.test(html), 'QR printed 21 mm on large, 16 mm on small labels');
const pumpOnly = L.sheetHtml(t4, {area: 'A-PUMP', levels: ['machine']});
const pumpIds = t4.nodes.filter(n => n.kind === 'machine' && n.area === 'A-PUMP').map(n => n.id);
ok((pumpOnly.match(/class="lb /g) || []).length === pumpIds.length && pumpIds.every(id => pumpOnly.indexOf(id) >= 0), 'filter by level and area: only the ' + pumpIds.length + ' machines of A-PUMP');
const pk = L.pick(t4, {area: 'A-PUMP'});
ok(pk.every((n, i) => i === 0 || pk[i - 1].order < n.order) && pk[0].kind === 'area', 'sheet order follows the tree (area first, then each machine with its parts)');
ok(/&lt;b&gt;/.test(L.sheetHtml({nodes: [{kind: 'machine', tag: '<b>', name: 'x', id: mc, order: 0, area: ''}]}, {})), 'tags are escaped in the sheet');
const csv = L.rfidCsv(t4, {levels: ['machine', 'sensor']}).trim().split('\r\n');
ok(csv[0] === 'id,kind,tag,parent,payload,rfid_uid', 'RFID list columns: id, kind, tag, parent, payload, rfid_uid');
ok(csv.length - 1 === t4.nodes.filter(n => n.kind === 'machine' || n.kind === 'sensor').length, 'RFID list: one row per selected item');
const rowP = csv.find(l => l.indexOf(mc + ',') === 0).split(',');
ok(rowP[1] === 'machine' && rowP[2] === 'P-101A' && rowP[3] === 'A-PUMP' && rowP[4] === 'URN:PCM:' + mc, 'RFID row: kind, tag, parent tag, payload = URN text', rowP);
ok(csv.slice(1).every(l => /,$/.test(l)), 'unpaired rows end with an empty rfid_uid');
const csv2 = L.rfidCsv(L.sync(P4, {date: DATE}), {levels: ['machine']});
ok(csv2.indexOf(mc + ',machine,P-101A,A-PUMP,URN:PCM:' + mc + ',E004010012345678') >= 0, 'after pairing, the RFID list shows the UID');
ok(L.rfidCsv(t4, {levels: ['machine'], content: 'link', linkBase: 'https://plant.example.com'}).indexOf('https://plant.example.com/id/' + mc) >= 0, 'RFID payload can be the link');
ok(L.labelsCsv(P4).split('\r\n')[0] === L.LABEL_COLS.join(','), 'labels table CSV has the table columns');

// ---------- 8. bundled library ----------
const sums = fs.readFileSync(path.join(HERE, '..', 'lib', 'SHA256SUMS.txt'), 'utf8');
['qrcode-generator.js', 'LICENSE-qrcode-generator.txt'].forEach(f => {
  const b = fs.readFileSync(path.join(HERE, '..', 'lib', f));
  const line = crypto.createHash('sha256').update(b).digest('hex') + '  ' + f + '  (' + b.length + ' bytes)';
  ok(sums.split('\n').indexOf(line) >= 0, 'lib/SHA256SUMS.txt lists ' + f + ' with its hash and size');
});
ok(/MIT License/.test(fs.readFileSync(path.join(HERE, '..', 'lib', 'LICENSE-qrcode-generator.txt'), 'utf8')), 'licence file is the MIT licence');

// ---------- output ----------
out.example_ids_sha256 = crypto.createHash('sha256').update(JSON.stringify(labels1)).digest('hex');
out.passed = pass; out.failed = fail;
fs.writeFileSync(path.join(HERE, 'labels_results.json'), JSON.stringify(out, null, 1) + '\n');
console.log('Levels on the example: ' + JSON.stringify(kinds));
console.log('Check character: ' + out.check.substitutions + ' single wrong characters and ' + out.check.swaps + ' neighbour swaps tried, ' + out.check.missed + ' missed.');
console.log('\n' + pass + ' passed, ' + fail + ' failed');
process.exitCode = fail ? 1 : 0;
