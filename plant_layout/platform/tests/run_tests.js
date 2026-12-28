// Test harness for the pure functions of index.html (the CORE block).
// Run:  node run_tests.js        (from this folder; needs no packages)
// Writes js_plan.json (example plan numbers) for plan_check.py to compare.
'use strict';
const fs = require('fs');
const path = require('path');
const zlib = require('zlib');

const HERE = __dirname;
const html = fs.readFileSync(path.join(HERE, '..', 'index.html'), 'utf8');
const core = html.split('// ==CORE START==')[1].split('// ==CORE END==')[0];
const CORE = new Function(core + '\nreturn CORE;')();
const json = id => JSON.parse(html.match(new RegExp('<script id="' + id + '" type="application/json">([\\s\\S]*?)</script>'))[1]);
const CAT = json('catalogue-data');
const EX = CORE.normalizeProject(json('example-data'));
const IDX = CORE.indexCatalogue(CAT);
const EXDIR = path.join(HERE, '..', '..', 'example');

let pass = 0, fail = 0;
function ok(cond, name, extra) { if (cond) { pass++; } else { fail++; console.log('FAIL:', name, extra !== undefined ? JSON.stringify(extra).slice(0, 400) : ''); } }
const same = (a, b) => JSON.stringify(a) === JSON.stringify(b);
function tablesEqual(p, q, name) {
  for (const t of Object.keys(CORE.COLS)) {
    ok(p[t].length === q[t].length, name + ': ' + t + ' row count', [p[t].length, q[t].length]);
    const n = Math.min(p[t].length, q[t].length);
    for (let i = 0; i < n; i++) for (const c of CORE.COLS[t]) {
      const a = p[t][i][c], b = q[t][i][c];
      const eq = (typeof a === 'number' || typeof b === 'number') ? Math.abs(Number(a) - Number(b)) < 1e-9 || (a === '' && b === '') : String(a) === String(b);
      if (!eq) { ok(false, name + ': ' + t + '[' + i + '].' + c, [a, b]); return; }
    }
  }
  ok(true, name);
}

// 1. catalogue embed
// 27 Dec: the catalogue grew from 808 to 861 rows (chapter rows were added), so the count is read from the CSV instead of fixed
const CSV_ROWS = CORE.parseCSV(fs.readFileSync(path.join(HERE, '..', '..', '..', 'machine_guide', 'machine-catalogue.csv'), 'utf8')).length - 1;
ok((CAT.rows || []).length === CSV_ROWS && CSV_ROWS >= 808, 'catalogue has as many rows as machine-catalogue.csv (' + CSV_ROWS + ')', (CAT.rows || []).length);
ok(IDX.chapters.length === 64, '64 chapters', IDX.chapters.length);
ok(IDX.chapters.every(c => IDX.byChapter.get(c.ch) && IDX.byChapter.get(c.ch).length > 0), 'every chapter has rows');
const srcRows = CORE.parseCSV(fs.readFileSync(path.join(HERE, '..', '..', '..', 'machine_guide', 'machine-catalogue.csv'), 'utf8'));
ok(same(srcRows.slice(1), CAT.rows), 'embedded rows identical to machine-catalogue.csv (parsed with the page CSV reader)');

// 2. CSV parser edge cases
const tricky = [['a', 'b,c', 'd "q"', 'line1\nline2', ' lead', 'semi;colon', '°C äöü', '']];
ok(same(CORE.parseCSV(CORE.toCSV(tricky)), tricky), 'CSV writer/reader round trip with commas, quotes, newlines, spaces, ; and unicode');
ok(same(CORE.parseCSV('﻿x;y\r\n1;2\r\n'), [['x', 'y'], ['1', '2']]), 'semicolon CSV with BOM (Excel German style)');
ok(CORE.num('3,5', 0) === 3.5 && CORE.num('', 7) === 7 && CORE.num('abc', 1) === 1, 'decimal comma and defaults');

// 3. project -> 4 CSVs -> project
const csvs = CORE.projectToCSVs(EX);
const back = CORE.csvsToProject(Object.keys(csvs).map(k => ({name: k + '.csv', text: csvs[k]})), CORE.normalizeProject({}));
tablesEqual(EX, CORE.normalizeProject(back.project), 'example: export 4 CSVs and import again');
ok(back.notes.length === 4 && back.notes.every(n => / read as /.test(n)), 'all 4 tables recognised from their headers', back.notes);
// unknown extra column survives
const ex2 = JSON.parse(JSON.stringify(EX)); ex2.assets[0].owner_note = 'kept, with "quotes", commas';
const c2 = CORE.projectToCSVs(ex2);
const b2 = CORE.csvsToProject([{name: 'x.csv', text: c2.assets}], EX).project;
ok(b2.assets[0].owner_note === 'kept, with "quotes", commas', 'extra column kept through CSV round trip');
// example CSV files on disk == embedded example project
const disk = CORE.csvsToProject(['areas', 'assets', 'connections', 'sensors'].map(t => ({name: t + '.csv', text: fs.readFileSync(path.join(EXDIR, t + '.csv'), 'utf8')})), CORE.normalizeProject({}));
tablesEqual(EX, CORE.normalizeProject(disk.project), 'example CSV files (Python csv module) read by the page = embedded example');
// JSON round trip
tablesEqual(EX, CORE.normalizeProject(JSON.parse(JSON.stringify(EX))), 'project JSON round trip');

// 4. validation of the example
const iss = CORE.validate(EX, IDX.chapterSet);
ok(iss.length === 0, 'example passes the data check', iss);
const bad = JSON.parse(JSON.stringify(EX)); bad.assets[1].tag = bad.assets[0].tag; bad.connections.push({from_tag: 'NOPE', to_tag: 'P-101A', kind: 'pipe'}); bad.assets[2].chapter = '99.9';
const bi = CORE.validate(CORE.normalizeProject(bad), IDX.chapterSet).map(i => i.text).join(' | ');
ok(/used twice/.test(bi) && /not a machine/.test(bi) && /99\.9/.test(bi), 'data check finds duplicate tag, loose connection, unknown chapter', bi);

// 5. sensor points: JS generator == Python make_example.py
const pts = CORE.generateSensorPoints(EX, IDX, 'PLC-01');
ok(same(pts.map(p => [p.point_id, p.sensor, p.junction_box]), EX.sensors.map(p => [p.point_id, p.sensor, p.junction_box])), 'JS sensor points = Python sensors.csv', [pts.length, EX.sensors.length]);
const rulesWithHits = new Set(); CAT.rows.forEach(r => CORE.classifySensor(r[4], IDX.rules).forEach(c => rulesWithHits.add(c)));
const oth = CAT.rows.filter(r => CORE.classifySensor(r[4], IDX.rules)[0] === 'OTH');
console.log('info: catalogue rows with no sensor type matched (OTH):', oth.length, 'of', CAT.rows.length);

// 6. plan on the example
const plan = CORE.computePlan(EX, IDX, EX.settings);
const crit = plan.crit;
const by = Object.fromEntries(crit.map(c => [c.tag, c]));
ok(by['P-101A'].n_dependents === 0, 'pump A has a spare (pump B): nothing stops with it', by['P-101A'].dependents);
ok(by['FS-101'].dependents.indexOf('E-201') >= 0 && by['FS-101'].dependents.indexOf('CP-601') >= 0, 'strainer stop stops the HX and the compressors', by['FS-101'].dependents);
ok(by['CP-601'].n_dependents === 0, 'compressor 1 has a spare', by['CP-601'].dependents);
ok(by['TR-01'].n_dependents === EX.assets.length - 1 - 3, 'transformer: everything stops except the 3 transmitters (fed by nothing)', [by['TR-01'].n_dependents, by['TR-01'].dependents.length]);
ok(by['TT-201'].n_dependents === 0, 'signal connections do not pass a stop on');
ok(crit[0].tag === 'TR-01', 'transformer ranks first', crit.slice(0, 3).map(c => c.tag));
ok(by['P-101B'].duty_factor === 0.5, 'standby duty factor 0.5');
// hand check of one score: M-101A -> C-101A -> P-101A (spare), so 2 machine stops? M-101A stops C-101A (shaft) and P-101A (shaft group lost)
ok(same(by['M-101A'].dependents.sort(), ['C-101A', 'P-101A']) && by['M-101A'].score === 3 + 3 + 4, 'motor A score = 3 + (3 + 4) = 10', by['M-101A']);
// walk route: hand-check first stops from start (26,17)
const w = plan.walk;
ok(w.order.length === EX.assets.length, 'walk visits every machine once', w.order.length);
ok(new Set(w.order.map(o => o.tag)).size === EX.assets.length, 'walk has no repeats');
ok(Math.abs(w.order.reduce((s, o) => s + o.leg_m, 0) - w.total_m) < 1e-9, 'walk legs add up to the total');
// brute-force check of the nearest-neighbour property at every step
let cur = {x: 26, y: 17}; const left = EX.assets.map(a => ({tag: a.tag, x: a.x_m, y: a.y_m})); let nnOk = true;
for (const o of w.order) {
  const dmin = Math.min(...left.map(s => Math.abs(s.x - cur.x) + Math.abs(s.y - cur.y)));
  if (Math.abs(o.leg_m - dmin) > 1e-9) nnOk = false;
  left.splice(left.findIndex(s => s.tag === o.tag), 1); cur = o;
}
ok(nnOk, 'every walk leg is the nearest remaining machine');
// cables
ok(plan.cables && plan.cables.cabinet === 'PLC-01', 'cable cabinet PLC-01');
const tt = plan.cables.rows.find(r => r.tag === 'TT-201');
ok(Math.abs(tt.distance_m - (Math.abs(18.5 - 40.5) + Math.abs(3 - 29))) < 1e-9, 'TT-201 distance to PLC-01 = 22 + 26 = 48 m', tt);
ok(Math.abs(tt.cable_m - 48 * 1.3 * tt.online_sensors) < 1e-9, 'TT-201 cable = 48 m x 1.3 x online sensors', tt);
// plan CSV export parses
const pc = CORE.planToCSVs(plan);
ok(Object.keys(pc).length === 5 && Object.values(pc).every(t => CORE.parseCSV(t).length > 1), 'plan exports 5 CSV tables that parse');
ok(CORE.parseCSV(pc['plan-criticality.csv']).length === EX.assets.length + 1, 'criticality CSV has one row per machine');

// 7. draw.io: our export -> import
const dx = CORE.projectToDrawio(EX, 20);
const di = CORE.parseDrawio(dx, {scale: 20, chapterSet: IDX.chapterSet});
ok(!di.error && !di.compressed, 'draw.io export parses', di.error);
const dp = CORE.normalizeProject(di.project);
ok(dp.areas.length === 4 && dp.assets.length === EX.assets.length && dp.connections.length === EX.connections.length, 'draw.io round trip counts', [dp.areas.length, dp.assets.length, dp.connections.length]);
const posOk = EX.assets.every(a => { const b = dp.assets.find(x => x.tag === a.tag); return b && b.chapter === a.chapter && Math.abs(b.x_m - a.x_m) < 0.011 && Math.abs(b.y_m - a.y_m) < 0.011 && b.area_id === a.area_id; });
ok(posOk, 'draw.io round trip keeps tags, chapters, positions (0.01 m) and areas');
ok(EX.connections.every((c, i) => dp.connections[i].from_tag === c.from_tag && dp.connections[i].to_tag === c.to_tag && dp.connections[i].kind === c.kind && dp.connections[i].route_points.split(';').length === (c.route_points ? c.route_points.split(';').length : 1)), 'draw.io round trip keeps connection ends, kinds, bend points');
ok(EX.areas.every(a => { const b = dp.areas.find(x => x.area_id === a.area_id); return b && Math.abs(b.w_m - a.w_m) < 0.011 && Math.abs(b.y_m - a.y_m) < 0.011 && b.name === a.name; }), 'draw.io round trip keeps area ids, names, sizes');
// a hand-made draw.io file as draw.io itself writes it
const hand = `<mxfile host="app.diagrams.net"><diagram id="x" name="Page-1"><mxGraphModel><root><mxCell id="0"/><mxCell id="1" parent="0"/>
<mxCell id="room" value="Pump room" style="swimlane;whiteSpace=wrap;html=1;" vertex="1" parent="1"><mxGeometry x="0" y="0" width="400" height="200" as="geometry"/></mxCell>
<mxCell id="p1" value="P-201&lt;br&gt;Feed pump" style="rounded=1;" vertex="1" parent="room"><mxGeometry x="40" y="60" width="60" height="40" as="geometry"/></mxCell>
<object label="Motor M-201" id="m1"><mxCell style="ellipse;" vertex="1" parent="room"><mxGeometry x="160" y="60" width="60" height="40" as="geometry"/></mxCell></object>
<mxCell id="t1" value="Some note" style="text;html=1;" vertex="1" parent="1"><mxGeometry x="500" y="10" width="80" height="20" as="geometry"/></mxCell>
<mxCell id="b1" value="Big box" style="rounded=0;" vertex="1" parent="1"><mxGeometry x="600" y="300" width="50" height="50" as="geometry"/></mxCell>
<mxCell id="e1" value="shaft" style="endArrow=classic;" edge="1" parent="1" source="m1" target="p1"><mxGeometry relative="1" as="geometry"/></mxCell>
<mxCell id="e2" value="" style="dashed=1;" edge="1" parent="1" source="p1" target="b1"><mxGeometry relative="1" as="geometry"><Array as="points"><mxPoint x="300" y="320"/></Array></mxGeometry></mxCell>
<mxCell id="e3" value="" style="" edge="1" parent="1" source="p1"><mxGeometry relative="1" as="geometry"><mxPoint x="700" y="10" as="targetPoint"/></mxGeometry></mxCell>
<mxCell id="e4" value="" style="" edge="1" parent="1" source="p1" target="room"><mxGeometry relative="1" as="geometry"/></mxCell>
</root></mxGraphModel></diagram><diagram id="y" name="Page-2"><mxGraphModel><root><mxCell id="0"/></root></mxGraphModel></diagram></mxfile>`;
const hr = CORE.parseDrawio(hand, {scale: 20, chapterSet: IDX.chapterSet});
const hp = hr.project; const notes = hr.notes.join(' ');
ok(hp.areas.length === 1 && hp.assets.length === 3 && hp.connections.length === 2, 'hand draw.io: 1 area, 3 machines, 2 lines', [hp.areas.length, hp.assets.length, hp.connections.length]);
const p201 = hp.assets.find(a => a.tag === 'P-201'), m201 = hp.assets.find(a => a.tag === 'M-201');
ok(p201 && p201.chapter === '1.1' && p201.area_id === hp.areas[0].area_id, 'pump tag and chapter guessed, child position inside swimlane', p201);
ok(m201 && m201.chapter === '2.1', 'object-wrapped label read, motor chapter guessed', m201);
ok(p201 && Math.abs(p201.x_m - 3.5) < 1e-9, 'child shape uses parent offset (x = (0+40+30)/20 = 3.5 m)', p201 && p201.x_m);
ok(hp.connections.some(c => c.kind === 'shaft' && c.from_tag === 'M-201') && hp.connections.some(c => c.kind === 'signal'), 'line kind from label, dashed line -> signal');
ok(/2 pages/.test(notes) && /loose|not attached/.test(notes) && /end on an area/.test(notes) && /text labels/.test(notes) && /GUESSED/.test(notes) && /automatic tags/.test(notes), 'import notes explain what was skipped or guessed', hr.notes);
// compressed draw.io (as draw.io writes it: deflate-raw + URI-encoding + base64)
const inner = '<mxGraphModel><root><mxCell id="0"/><mxCell id="1" parent="0"/><mxCell id="a" value="P-1 pump" vertex="1" parent="1"><mxGeometry x="0" y="0" width="40" height="40" as="geometry"/></mxCell></root></mxGraphModel>';
const comp = zlib.deflateRawSync(Buffer.from(encodeURIComponent(inner))).toString('base64');
const cr = CORE.parseDrawio('<mxfile><diagram id="c" name="P">' + comp + '</diagram></mxfile>', {scale: 20});
ok(cr.compressed === true && cr.data === comp, 'compressed draw.io detected (the page unpacks it with the browser DecompressionStream)');
const unpacked = decodeURIComponent(zlib.inflateRawSync(Buffer.from(cr.data, 'base64')).toString());
const cr2 = CORE.parseDrawio(unpacked, {scale: 20, chapterSet: IDX.chapterSet});
ok(cr2.project && cr2.project.assets.length === 1, 'unpacked compressed diagram parses');
ok(CORE.parseDrawio('<html></html>', {}).error, 'non-draw.io file gives a clear error');

// 8. simulation + function blocks
const rnd = CORE.mulberry32(42);
let st = {h: 0.9, fault: null}; let minH = 1;
for (let i = 0; i < 20000; i++) { CORE.stepHealth(st, rnd); minH = Math.min(minH, st.h); }
ok(minH > 0.7, 'no fault: health stays green over 20 000 steps', minH);
st.fault = {rate: 0.012}; let n = 0; while (st.h >= 0.4 && n < 1000) { CORE.stepHealth(st, rnd); n++; }
ok(n > 20 && n < 120, 'slowest injected fault reaches red (< 0.4) in 20-120 steps', n);
const vals = {A: {health: 0.3, vib: 8}, B: {health: 0.65}};
const g = (t, k) => vals[t] ? vals[t][k] : null;
ok(CORE.evalRule({enabled: true, join: 'AND', conds: [{src_tag: 'A', input: 'health', op: '<', value: 0.4}, {src_tag: 'B', input: 'health', op: '<', value: 0.7}]}, 'A', g) === true, 'AND rule true');
ok(CORE.evalRule({enabled: true, join: 'AND', conds: [{src_tag: 'A', input: 'health', op: '<', value: 0.4}, {src_tag: 'B', input: 'health', op: '<', value: 0.6}]}, 'A', g) === false, 'AND rule false');
ok(CORE.evalRule({enabled: true, join: 'OR', conds: [{input: 'vib', op: '>', value: 7.1}, {input: 'temp', op: '>', value: 85}]}, 'A', g) === true, 'OR rule with own tag and a missing input');
ok(CORE.evalRule({enabled: false, join: 'OR', conds: [{input: 'vib', op: '>', value: 1}]}, 'A', g) === false, 'disabled rule never fires');

// 9. write plan numbers for the Python cross-check
const out = {
  needs: Object.fromEntries(plan.per.map(m => [m.tag, m.needs.map(x => x.code)])),
  counts: Object.fromEntries(plan.counts.map(c => [c.code, c.points])),
  cables: Object.fromEntries(plan.cables.rows.map(r => [r.tag, r.cable_m])),
  cable_total_m: plan.cables.total_m,
  walk_order: plan.walk.order.map(o => o.tag), walk_total_m: plan.walk.total_m, walk_back_m: plan.walk.back_m, walk_minutes: plan.walk.minutes,
  crit: crit.map(c => [c.tag, c.score, c.dependents.slice().sort()])
};
fs.writeFileSync(path.join(HERE, 'js_plan.json'), JSON.stringify(out, null, 1));
console.log('example plan: points', plan.totals.points, '| online points', plan.cables.online_points, '| cable', plan.cables.total_m.toFixed(1), 'm | walk', plan.walk.total_m, 'm + back', plan.walk.back_m, 'm,', plan.walk.minutes.toFixed(1), 'min');
console.log('top 6 criticality:', crit.slice(0, 6).map(c => c.tag + ' ' + c.score + ' (' + c.n_dependents + ')').join(', '));
console.log('\n' + pass + ' passed, ' + fail + ' failed');
process.exit(fail ? 1 : 0);
