// Tests for modules/pid-dexpi.js (DEXPI P&ID import and export), 27 Dec 2026. Run:  node run_dexpi_tests.js   (from this folder; no packages)
// It also runs dexpi_check.py (Python ElementTree, a second parser and a second way of counting) on every sample and on our own export.
// Writes dexpi_out/example.dexpi.xml (the example project as DEXPI) and dexpi_out/results.json (what the tests found).
'use strict';
const fs = require('fs');
const path = require('path');
const {spawnSync} = require('child_process');

const HERE = __dirname;
const PY = process.env.PYTHON || 'python';
const D = require(path.join(HERE, '..', 'modules', 'pid-dexpi.js'));
const html = fs.readFileSync(path.join(HERE, '..', 'index.html'), 'utf8');   // read only: the planner's own normalisers
const CORE = new Function(html.split('// ==CORE START==')[1].split('// ==CORE END==')[0] + '\nreturn CORE;')();
const EXJSON = JSON.parse(fs.readFileSync(path.join(HERE, '..', '..', 'example', 'example-project.json'), 'utf8'));
const EX = CORE.normalizeProject(EXJSON);
const SAMPLES = path.join(HERE, 'samples', 'dexpi');
const OUT = path.join(HERE, 'dexpi_out');
if (!fs.existsSync(OUT)) fs.mkdirSync(OUT);

let pass = 0, fail = 0; const results = {};
function ok(cond, name, extra) { if (cond) pass++; else { fail++; console.log('FAIL:', name, extra !== undefined ? JSON.stringify(extra).slice(0, 600) : ''); } }
const same = (a, b) => JSON.stringify(a) === JSON.stringify(b);
function python(files) {
  const r = spawnSync(PY, ['-I', path.join(HERE, 'dexpi_check.py')].concat(files), {encoding: 'utf8', maxBuffer: 64 * 1024 * 1024});
  if (r.status !== 0) throw new Error('dexpi_check.py failed: ' + (r.stderr || r.error));
  return JSON.parse(r.stdout);
}
const countNodes = n => 1 + n.children.reduce((s, c) => s + countNodes(c), 0);

// ---------- 1. import of each sample, counted against Python ----------
const files = fs.readdirSync(SAMPLES).filter(f => /\.xml$/i.test(f)).sort();
ok(files.length >= 10, 'at least 10 DEXPI sample files present', files.length);
const py = python(files.map(f => path.join(SAMPLES, f)));
results.samples = {};
files.forEach((f, k) => {
  const text = fs.readFileSync(path.join(SAMPLES, f), 'utf8');
  const P = py[k];
  ok(!P.error, f + ': Python reads it', P.error);
  const doc = D.parseXmlLite(text);
  ok(countNodes(doc.children[0]) === P.elements_total, f + ': the JS XML parser finds as many elements as ElementTree (' + P.elements_total + ')', countNodes(doc.children[0]));
  const r = D.importDexpi(text, {assets: []}, {forceLite: true});
  ok(!r.error, f + ': imports without error', r.error);
  const T = r.tables;
  ok(T.equipment.length === P.equipment, f + ': machines ' + T.equipment.length + ' = Python ' + P.equipment);
  ok(same(T.equipment.map(e => e.tag), P.equipment_tags), f + ': machine tags = Python', [T.equipment.map(e => e.tag), P.equipment_tags]);
  ok(new Set(T.lines.map(l => l.dexpi_system)).size === P.systems, f + ': lines come from ' + P.systems + ' piping systems (Python)', T.lines.map(l => l.dexpi_system));
  ok(T.lines.length === P.lines, f + ': lines ' + T.lines.length + ' = Python ' + P.lines + ' (one per real line end)');
  const valves = T.inline.filter(i => i.kind !== 'instrument').length, inst = T.inline.filter(i => i.kind === 'instrument').length;
  ok(valves === P.valves, f + ': valves/strainers ' + valves + ' = Python ' + P.valves);
  ok(inst === P.instruments, f + ': instruments ' + inst + ' = Python ' + P.instruments);
  ok(T.loops.filter(l => l.dexpi_id).length === P.loops, f + ': loops from loop elements ' + T.loops.filter(l => l.dexpi_id).length + ' = Python ' + P.loops);
  ok(T.loops.filter(l => !l.dexpi_id).length === P.loops_from_signal_lines, f + ': loops made from signal lines = Python ' + P.loops_from_signal_lines);
  P.simple_lines.forEach(s => {
    const l = T.lines.find(x => x.dexpi_system === s.system);
    ok(l && l.from_tag === s.from && l.to_tag === s.to && (s.size === '' ? l.size_DN === '' : Number(s.size) === l.size_DN), f + ': line of ' + s.system + ' runs ' + (s.from || '(battery limit)') + ' -> ' + (s.to || '(battery limit)') + ' DN ' + s.size, l);
  });
  // every reference inside the imported tables points to something that exists
  const tags = new Set(T.equipment.map(e => e.tag).concat(T.inline.map(i => i.tag)));
  ok(T.lines.every(l => (!l.from_tag || tags.has(l.from_tag)) && (!l.to_tag || tags.has(l.to_tag))), f + ': every line end is a known machine or blank');
  ok(T.inline.every(i => !i.line_no || T.lines.some(l => l.line_no === i.line_no)), f + ': every inline item sits on a known line');
  ok(T.loops.every(l => l.tags.split(' > ').filter(Boolean).every(t => tags.has(t))), f + ': every loop member is a known tag');
  ok(T.lines.every(l => l.line_no) && new Set(T.lines.map(l => l.line_no)).size === T.lines.length, f + ': line numbers are filled and unique');
  ok(tags.size === T.equipment.length + T.inline.length, f + ': tags are unique');
  ok(r.report.every(x => ['info', 'guess', 'warn', 'error'].indexOf(x.level) >= 0 && typeof x.text === 'string'), f + ': report entries are {level, text}');
  // the planner's own normalisers accept the rows unchanged (values already in the planner's form)
  ['lines', 'inline', 'loops', 'pid_layout'].forEach(t => ok(same(T[t].map(CORE.PID_NORM[t]), T[t]), f + ': planner normaliser leaves ' + t + ' unchanged', T[t].map(CORE.PID_NORM[t]).find((x, i) => !same(x, T[t][i]))));
  ok(same(T.equipment.map(CORE.NORM.assets), T.equipment), f + ': planner normaliser leaves machines unchanged');
  results.samples[f] = {equipment: T.equipment.length, lines: T.lines.length, valves, instruments: inst, loops: T.loops.length, pid_layout: T.pid_layout.length,
    guesses: r.report.filter(x => x.level === 'guess').length, warnings: r.report.filter(x => x.level === 'warn').length};
});

// ---------- 2. hand checks on the small samples (values read from the files by eye) ----------
const imp = f => D.importDexpi(fs.readFileSync(path.join(SAMPLES, f), 'utf8'), {assets: []}, {forceLite: true}).tables;
let t = imp('P01V01-VER.EX01.xml');
ok(same(t.lines.map(l => [l.line_no, l.from_tag, l.to_tag, l.medium, l.size_DN, l.line_class]), [['48122', 'P4712', 'H1008', 'M', 80, '75HB']]), 'P01: line 48122 from pump P4712 to exchanger H1008, fluid M, DN 80, class 75HB', t.lines);
ok(t.equipment.map(e => e.chapter).join() === '1.1,4.2', 'P01: CentrifugalPump -> 1.1, PlateHeatExchanger -> 4.2');
t = imp('I02V01-VER.EX01.xml');
ok(t.inline.find(i => i.tag === 'HV-02').kind === 'control_valve' && t.loops[0].tags === 'HC-02 > HV-02' && t.loops[0].loop_id === 'HC-02', 'I02: HV 02 with an actuator = control valve, loop HC-02 > HV-02', [t.inline, t.loops]);
t = imp('C01V04-VER.EX01.xml');
const p4711 = t.equipment.find(e => e.tag === 'P4711');
ok(p4711.design_speed_1_s === 10 && p4711.design_power_W === 60000 && Math.abs(p4711.design_flow_m3_s - 200 / 3600) < 1e-9 && p4711.design_head_m === 10, 'C01: pump P4711 600 1/min = 10 1/s, 60 kW = 60000 W, 200 m3/h = 0.0556 m3/s, head 10 m', p4711);
ok(t.inline.find(i => i.kind === 'relief_valve').set_p_high_Pa === 600000, 'C01: safety valve set pressure 6 bar = 600000 Pa');
ok(t.lines.find(l => l.line_no === '47127').insulation_thickness_m === 0.08, 'C01: insulation 80 mm = 0.08 m');
ok(t.lines.find(l => l.line_no === '47125').from_tag === 'P4712', 'C01: relief line 47125 starts at a tee; traced upstream to pump P4712');
const h1007 = t.pid_layout.find(r => r.tag === 'H1007');
ok(h1007.pid_x === 28 && h1007.pid_y === 28.7, 'C01: H1007 at X 140 mm, Y 153.5 mm on a 297 mm sheet -> pid (28, 28.7) with 5 mm per unit, y down', h1007);
t = imp('C02V03-VER.EX02.xml');
ok(t.pid_layout.length && t.equipment[0].tag === 'K-2750', 'C02 (drawing units m): tag "K 2750" written as K-2750, positions read');
const k2750 = t.pid_layout.find(r => r.tag === 'K-2750');
ok(k2750 && k2750.pid_x > 0 && k2750.pid_x < 84 && k2750.pid_y > 0 && k2750.pid_y < 60, 'C02: metres converted, the position lies on the A3 sheet (0-84 x 0-59.4 units)', k2750);
ok(D.toSI(212, 'DegreeFahrenheit').value === 100 && D.toSI(60, 'Bar').value === 6e6 && D.toSI(300, 'Kelvin').value === 26.85 && D.toSI(1, 'Furlong') === null, 'unit conversion hand checks (212 F = 100 degC, 60 bar = 6 MPa, 300 K = 26.85 degC, unknown unit refused)');
const existing = D.importDexpi(fs.readFileSync(path.join(SAMPLES, 'P01V01-VER.EX01.xml'), 'utf8'), {assets: [{tag: 'P4712', x_m: 5}]}, {forceLite: true});
ok(existing.report.some(x => /P4712 is already in the project/.test(x.text)), 'existing machine is named in the report');

// ---------- 3. round trip of the example project ----------
const xml1 = D.exportDexpi(EX, {date: '2026-12-27T12:00:00Z'});
fs.writeFileSync(path.join(OUT, 'example.dexpi.xml'), xml1);
const back = D.importDexpi(xml1, {assets: []}, {forceLite: true});
ok(!back.error && back.own, 'example export reads back as our own file', back.error);
ok(same(back.tables.equipment, EX.assets), 'round trip: machines (assets) equal, all ' + EX.assets.length + ' rows and columns', back.tables.equipment.find((r, i) => !same(r, EX.assets[i])));
['lines', 'inline', 'loops', 'pid_layout'].forEach(k => ok(same(back.tables[k], EX[k]), 'round trip: ' + k + ' equal (' + EX[k].length + ' rows)', back.tables[k].find((r, i) => !same(r, EX[k][i]))));
// with P&ID positions: use auto-arrange
const EXL = JSON.parse(JSON.stringify(EX)); EXL.pid_layout = CORE.PID.autoArrange(EXL);
const backL = D.importDexpi(D.exportDexpi(EXL), {assets: []}, {forceLite: true});
ok(EXL.pid_layout.length > 30 && same(backL.tables.pid_layout, EXL.pid_layout), 'round trip with ' + EXL.pid_layout.length + ' auto-arranged P&ID positions: pid_layout equal', backL.tables.pid_layout.find((r, i) => !same(r, EXL.pid_layout[i])));
ok(['equipment', 'lines', 'inline', 'loops'].every(k => same(backL.tables[k], k === 'equipment' ? EXL.assets : EXL[k])), 'round trip with positions: other tables still equal');
// odd values survive: quotes, <, &, line break, unicode, extra column
const ODD = JSON.parse(JSON.stringify(EX)); ODD.assets[0].name = 'A "quoted" <name> & more\nline 2 – Ü'; ODD.assets[0].my_extra = 'kept'; ODD.lines[0].medium = "water's";
const backO = D.importDexpi(D.exportDexpi(ODD), {assets: []}, {forceLite: true});
ok(same(backO.tables.equipment[0], ODD.assets[0]) && backO.tables.lines[0].medium === "water's", 'round trip keeps quotes, <, &, line breaks, unicode and extra columns', backO.tables.equipment[0]);
// the same file read as plain DEXPI (planner attributes ignored): the standard DEXPI part alone carries the structure
const pure = D.importDexpi(xml1, {assets: []}, {forceLite: true, ignoreOwnAttributes: true}).tables;
ok(same(pure.equipment.map(e => e.tag), EX.assets.map(a => a.tag)), 'plain DEXPI read: all machine tags come back');
const bij = ['1.1', '1.3', '1.4', '1.5', '1.6', '1.7', '1.9', '1.10', '2.1', '2.4', '2.5', '2.6', '2.7', '4.1', '4.2', '4.3', '4.4', '4.6', '5.1', '5.2', '5.3', '5.4', '7.1', '7.4'];
ok(EX.assets.filter(a => bij.indexOf(a.chapter) >= 0).every(a => pure.equipment.find(e => e.tag === a.tag).chapter === a.chapter), 'plain DEXPI read: chapters with a one-to-one DEXPI class come back');
ok(EX.lines.every((l, i) => { const q = pure.lines[i]; return q && (l.line_no ? q.line_no === l.line_no : /^NEW-/.test(q.line_no)) && q.from_tag === l.from_tag && q.to_tag === l.to_tag && q.size_DN === l.size_DN && q.medium === l.medium && q.line_class === l.line_class; }), 'plain DEXPI read: every line has the same number, ends, DN, medium and class (blank number -> NEW-n)', pure.lines);
const valvesEX = EX.inline.filter(i => i.kind !== 'instrument');
ok(valvesEX.every(v => { const q = pure.inline.find(x => x.tag === v.tag); return q && q.kind === v.kind && q.line_no === v.line_no; }), 'plain DEXPI read: every valve keeps tag, kind and line');
ok(EX.lines.every(l => { const a = valvesEX.filter(v => v.line_no === l.line_no).sort((x, y) => x.position - y.position).map(v => v.tag); const b = pure.inline.filter(v => v.kind !== 'instrument' && v.line_no === l.line_no).sort((x, y) => x.position - y.position).map(v => v.tag); return same(a, b); }), 'plain DEXPI read: valves keep their order along each line');
const instEX = EX.inline.filter(i => i.kind === 'instrument');
ok(instEX.every(v => { const q = pure.inline.find(x => x.tag === v.tag); return q && q.kind === 'instrument' && q.line_no === v.line_no && (v.line_no || q.watches_tag === v.watches_tag) && q.location === ({plc: 'shared', dcs: 'shared'}[v.location] || v.location); }), 'plain DEXPI read: instruments keep tag, line, watched machine (off-line ones) and location (PLC/DCS read as shared)');
ok(EX.loops.every(l => { const mem = l.tags.split(' > ').filter(t => EX.inline.some(i => i.tag === t)); const q = pure.loops.find(x => mem.every(t => x.tags.split(' > ').indexOf(t) >= 0)); return q && same(q.tags.split(' > '), mem) && q.type === l.type; }), 'plain DEXPI read: every loop keeps its instrument and valve members in order, and its type', pure.loops);
// export is deterministic
ok(D.exportDexpi(EX, {date: '2026-12-27T12:00:00Z'}) === xml1, 'export twice gives the same text');
const rep = D.exportDexpi(EX, {withReport: true});
ok(typeof rep.xml === 'string' && rep.report.some(x => /CustomEquipment/.test(x.text)), 'export report says which machines became CustomEquipment');
// merge after confirmation: nothing changed before, existing machines kept
const before = JSON.stringify(EX);
const sample = D.importDexpi(fs.readFileSync(path.join(SAMPLES, 'C01V04-VER.EX01.xml'), 'utf8'), EX, {forceLite: true});
ok(JSON.stringify(EX) === before, 'import does not change the existing project');
const m = D.mergeDexpi(EX, sample);
ok(m.added === 5 && m.project.assets.length === EX.assets.length + 5 && m.project.lines.length === 12 && JSON.stringify(EX) === before, 'merge adds the 5 new machines, replaces the P&ID tables, leaves the input untouched');
const m2 = D.mergeDexpi(EX, sample, {mode: 'add'});
ok(m2.project.lines.length === EX.lines.length + 12 && m2.project.inline.length === EX.inline.length + 15, 'merge mode "add" keeps the old P&ID rows and adds the new ones');
const mp = CORE.normalizeProject(m.project);
ok(CORE.PID.validate(mp).length === 0, 'merged project passes the planner P&ID data check (no broken references)', CORE.PID.validate(mp).slice(0, 5));

// ---------- 4. our export is valid Proteus / DEXPI structure ----------
// every element-in-element pair and every XML attribute name we write must also occur in the DEXPI 1.3 reference files
const ref = new Set(), refAttr = new Set();
files.filter(f => !/^DEXPI12/.test(f)).forEach(f => { (function w(n) { n.children.forEach(c => { ref.add(n.name + '>' + c.name); Object.keys(c.attrs).forEach(a => refAttr.add(c.name + '@' + a)); w(c); }); })(D.parseXmlLite(fs.readFileSync(path.join(SAMPLES, f), 'utf8'))); });
const mine = new Set(), mineAttr = new Set();
(function w(n) { n.children.forEach(c => { mine.add(n.name + '>' + c.name); Object.keys(c.attrs).forEach(a => mineAttr.add(c.name + '@' + a)); w(c); }); })(D.parseXmlLite(D.exportDexpi(EXL)));
const badPairs = Array.from(mine).filter(x => !ref.has(x)), badAttrs = Array.from(mineAttr).filter(x => !refAttr.has(x));
ok(badPairs.length === 0, 'export: every element nesting (' + mine.size + ' kinds) also occurs in the DEXPI 1.3 reference files', badPairs);
ok(badAttrs.length === 0, 'export: every XML attribute (' + mineAttr.size + ' kinds) also occurs in the DEXPI 1.3 reference files', badAttrs);
fs.writeFileSync(path.join(OUT, 'example-arranged.dexpi.xml'), D.exportDexpi(EXL, {date: '2026-12-27T12:00:00Z'}));
const pyEx = python([path.join(OUT, 'example.dexpi.xml'), path.join(OUT, 'example-arranged.dexpi.xml')]);
ok(!pyEx[0].error && pyEx[0].equipment === EX.assets.length && pyEx[0].systems === EX.lines.length && pyEx[0].valves === valvesEX.length && pyEx[0].instruments === instEX.length && pyEx[0].loops === EX.loops.length,
  'Python ElementTree reads our export: ' + EX.assets.length + ' machines, ' + EX.lines.length + ' lines, ' + valvesEX.length + ' valves, ' + instEX.length + ' instruments, ' + EX.loops.length + ' loops', pyEx[0]);
ok(pyEx[0].simple_lines.every(s => { const l = EX.lines.find(x => x.line_no === s.line_no && x.from_tag === s.from && x.to_tag === s.to); return !!l; }), 'Python: every exported line runs between the right machines', pyEx[0].simple_lines.filter(s => !EX.lines.some(x => x.line_no === s.line_no && x.from_tag === s.from && x.to_tag === s.to)));
ok(!pyEx[1].error && pyEx[1].equipment === EX.assets.length, 'Python reads the export with positions too');

// ---------- 5. malformed and hostile files give a clean error, never a crash ----------
const c01 = fs.readFileSync(path.join(SAMPLES, 'C01V04-VER.EX01.xml'), 'utf8');
const bad = {
  'empty text': '',
  'not text at all': null,
  'cut-off file (first half of C01)': c01.slice(0, Math.floor(c01.length / 2)),
  'wrong closing tag': '<PlantModel><Equipment ID="a"></Equipmen></PlantModel>',
  'bare &': '<PlantModel><Equipment ID="a&b"/></PlantModel>',
  'two roots': '<PlantModel/><PlantModel/>',
  'unquoted attribute': '<PlantModel><Equipment ID=a/></PlantModel>',
  'entity bomb (DTD)': '<?xml version="1.0"?><!DOCTYPE l [<!ENTITY a "aaaa"><!ENTITY b "&a;&a;&a;">]><PlantModel>&b;</PlantModel>',
  'binary garbage': String.fromCharCode.apply(null, Array.from({length: 400}, (_, i) => (i * 37) % 256)),
  'HTML page': '<!DOCTYPE html><html><body><p>Not found</p></body></html>',
  'draw.io file': '<mxfile><diagram><mxGraphModel/></diagram></mxfile>',
  'JSON': '{"assets": []}'
};
Object.keys(bad).forEach(k => {
  let r, threw = null;
  try { r = D.importDexpi(bad[k], EX, {forceLite: true}); } catch (e) { threw = e; }
  ok(!threw && r && typeof r.error === 'string' && r.error.length > 10 && r.report.length === 1 && r.report[0].level === 'error' && Object.values(r.tables).every(x => x.length === 0), 'malformed (' + k + '): clean error, empty tables: ' + (r && r.error ? r.error.slice(0, 90) : ''), threw ? String(threw) : r);
});
const emptyModel = D.importDexpi('<PlantModel><PlantInformation Units="mm"/></PlantModel>', null, {forceLite: true});
ok(!emptyModel.error && Object.values(emptyModel.tables).every(x => x.length === 0), 'an empty but valid PlantModel imports as nothing, without error');
const deep = '<PlantModel>' + '<Equipment ID="x">'.repeat(3000) + '</Equipment>'.repeat(3000) + '</PlantModel>';
let deepR; try { deepR = D.importDexpi(deep, null, {forceLite: true}); } catch (e) { deepR = {threw: String(e)}; }
ok(deepR && !deepR.threw, 'very deep nesting (3000 levels) does not crash', deepR && deepR.threw);

// ---------- 6. deterministic: same input, same output ----------
const r1 = D.importDexpi(c01, EX, {forceLite: true}), r2 = D.importDexpi(c01, EX, {forceLite: true});
ok(same(r1, r2), 'importing the same file twice gives identical tables and report');

results.summary = {pass, fail};
fs.writeFileSync(path.join(OUT, 'results.json'), JSON.stringify(results, null, 1));
console.log(pass + ' passed, ' + fail + ' failed');
process.exitCode = fail ? 1 : 0;
