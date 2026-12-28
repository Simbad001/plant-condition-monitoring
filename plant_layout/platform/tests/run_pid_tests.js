// Tests for the P&ID layer and the document import (27 Dec). Run:  node run_pid_tests.js   (from this folder; no packages)
// Writes js_pid.json (P&ID check results on the example) for pid_check.py to compare.
'use strict';
const fs = require('fs');
const path = require('path');
const zlib = require('zlib');

const HERE = __dirname;
const html = fs.readFileSync(path.join(HERE, '..', 'index.html'), 'utf8');
const core = html.split('// ==CORE START==')[1].split('// ==CORE END==')[0];
const CORE = new Function(core + '\nreturn CORE;')();
const json = id => JSON.parse(html.match(new RegExp('<script id="' + id + '" type="application/json">([\\s\\S]*?)</script>'))[1]);
const EX = CORE.normalizeProject(json('example-data'));
const EXDIR = path.join(HERE, '..', '..', 'example');
const OLD = path.join(HERE, 'fixtures', 'old-v1');
const PID = CORE.PID, IMP = CORE.IMP;

let pass = 0, fail = 0;
function ok(cond, name, extra) { if (cond) pass++; else { fail++; console.log('FAIL:', name, extra !== undefined ? JSON.stringify(extra).slice(0, 500) : ''); } }
const same = (a, b) => JSON.stringify(a) === JSON.stringify(b);
const readCsvs = (dir, names) => names.map(t => ({name: t + '.csv', text: fs.readFileSync(path.join(dir, t + '.csv'), 'utf8')}));
function sameTable(a, b, cols) { if (a.length !== b.length) return false; for (let i = 0; i < a.length; i++) for (const c of cols) { const x = a[i][c], y = b[i][c]; if (typeof x === 'number' || typeof y === 'number' ? !(Math.abs(Number(x) - Number(y)) < 1e-9 || (x === '' && y === '')) : String(x) !== String(y)) return false; } return true; }

// ---------- 1. backward compatibility: the old v1 project (before the P&ID) loads unchanged ----------
const oldJson = JSON.parse(fs.readFileSync(path.join(OLD, 'example-project.json'), 'utf8'));
ok(oldJson.lines === undefined && oldJson.inline === undefined, 'fixture is an old project without P&ID tables');
const oldP = CORE.normalizeProject(oldJson);
ok(Object.keys(CORE.COLS).every(t => sameTable(oldP[t], oldJson[t].map(CORE.NORM[t]), CORE.COLS[t])), 'old JSON project: the 4 layout tables load unchanged');
ok(oldP.lines.length === 0 && oldP.inline.length === 0 && oldP.loops.length === 0 && oldP.pid_layout.length === 0, 'old JSON project: P&ID tables are empty');
ok(same(oldP.rules, oldJson.rules) && oldP.settings.cabinet_tag === 'PLC-01', 'old JSON project: rules and settings kept');
const oldCsv = CORE.csvsToProject(readCsvs(OLD, ['areas', 'assets', 'connections', 'sensors']), CORE.normalizeProject({}));
ok(oldCsv.notes.length === 4 && oldCsv.notes.every(n => / read as (areas|assets|connections|sensors) /.test(n)), 'old 4 CSV files still recognised as the 4 layout tables', oldCsv.notes);
const oldCsvP = CORE.normalizeProject(oldCsv.project);
ok(Object.keys(CORE.COLS).every(t => sameTable(oldCsvP[t], oldP[t], CORE.COLS[t])), 'old CSV files = old JSON project');
ok(CORE.detectTable(['from_tag', 'to_tag', 'kind', 'chapter', 'length_m', 'medium', 'size', 'route_points']) === 'connections', 'connections.csv header still detected as connections (not lines)');
ok(CORE.validate(oldP, null).length === 0 && PID.validate(oldP).length === 0, 'old project passes both data checks');
ok(PID.checks(oldP).rules.find(r => r.id === 'line_id').findings.length === 0, 'old project: no line findings (it has no lines)');
const exp4 = CORE.projectToCSVs(EX);
ok(Object.keys(exp4).length === 4 && !/line_no/.test(exp4.connections), 'layout export still writes exactly the 4 old tables');

// ---------- 1b. free drawing marks (text notes, plain lines; idea taken from plan_monitor, rewritten) ----------
ok(Array.isArray(oldP.markup) && oldP.markup.length === 0, 'old project: markup list is empty');
const mk = CORE.normalizeProject({markup: [{kind: 'text', x_m: '3', y_m: 4, text: 'Fire exit'}, {kind: 'line', x_m: 0, y_m: 0, x2_m: 10, y2_m: 0}, null, {kind: 'odd', text: '<b>x</b>', size_m: 99}]});
ok(mk.markup.length === 3 && mk.markup[0].x_m === 3 && mk.markup[1].x2_m === 10 && mk.markup[2].kind === 'text' && mk.markup[2].size_m === 5 && mk.markup[2].text === '<b>x</b>', 'markup normaliser: numbers, kinds, size limit, text kept as plain text', mk.markup);
ok(same(CORE.normalizeProject(JSON.parse(JSON.stringify(mk))).markup, mk.markup), 'markup JSON round trip');
ok(Object.keys(CORE.projectToCSVs(mk)).length === 4, 'markup does not change the 4-table CSV export');
// plan_monitor importer needs: format 'plant-cm-project', arrays areas and assets; it copies unknown keys (lines, inline, loops, pid_layout, markup) through unchanged
const exJ = JSON.parse(JSON.stringify(EX));
ok(exJ.format === 'plant-cm-project' && Array.isArray(exJ.areas) && Array.isArray(exJ.assets) && exJ.assets.every(a => typeof a.x_m === 'number' && typeof a.y_m === 'number' && a.chapter !== undefined && a.consequence !== undefined && a.monitoring !== undefined && a.duty !== undefined) && exJ.connections.every(c => c.from_tag && c.to_tag && c.kind), 'project file keeps every field the plan_monitor importer reads');

// ---------- 2. new tables: CSV and JSON round trips ----------
const pc = CORE.pidToCSVs(EX);
ok(same(Object.keys(pc), ['lines', 'inline', 'loops', 'pid-layout']), 'P&ID export writes 4 table files');
const back = CORE.csvsToProject(Object.keys(pc).map(k => ({name: k + '.csv', text: pc[k]})), EX);
ok(back.notes.every(n => / read as (lines|inline|loops|pid_layout) /.test(n)), 'P&ID tables recognised from their headers', back.notes);
const bp = CORE.normalizeProject(back.project);
['lines', 'inline', 'loops'].forEach(t => ok(sameTable(bp[t], EX[t], CORE.PID_COLS[t]), 'CSV round trip keeps ' + t + ' (' + EX[t].length + ' rows)'));
const disk = CORE.normalizeProject(CORE.csvsToProject(readCsvs(EXDIR, ['areas', 'assets', 'connections', 'sensors', 'lines', 'inline', 'loops']), CORE.normalizeProject({})).project);
['lines', 'inline', 'loops'].forEach(t => ok(sameTable(disk[t], EX[t], CORE.PID_COLS[t]), 'example ' + t + '.csv (Python) read by the page = embedded example'));
ok(EX.lines.length === 16 && EX.inline.length === 29 && EX.loops.length === 6, 'example size: 16 lines, 29 inline items, 6 loops', [EX.lines.length, EX.inline.length, EX.loops.length]);
const jr = CORE.normalizeProject(JSON.parse(JSON.stringify(EX)));
ok(['lines', 'inline', 'loops', 'pid_layout'].every(t => same(jr[t], EX[t])), 'project JSON round trip keeps the P&ID tables');
const ex3 = JSON.parse(JSON.stringify(EX)); ex3.lines[0].owner = 'kept, "quoted"';
ok(CORE.normalizeProject(CORE.csvsToProject([{name: 'l.csv', text: CORE.pidToCSVs(ex3).lines}], EX).project).lines[0].owner === 'kept, "quoted"', 'extra column on lines.csv kept');
ok(CORE.detectTable(['tag', 'pid_x', 'pid_y']) === 'pid_layout' && CORE.detectTable(['loop_id', 'tags']) === 'loops' && CORE.detectTable(['tag', 'kind', 'line_no', 'position', 'chapter']) === 'inline', 'header detection of pid_layout, loops, inline');

// ---------- 3. normalisers ----------
const nl = CORE.PID_NORM.lines({line_no: ' CW-1 ', size_DN: 'DN200', flow_direction: '->'});
ok(nl.size_DN === 200 && nl.flow_direction === 'forward' && nl.line_no === 'CW-1', 'DN200 -> 200, "->" -> forward, trimmed');
ok(CORE.dnOf('8"') === 200 && CORE.dnOf('3/4in') === 20 && CORE.dnOf('150') === 150 && CORE.dnOf('') === '', 'inch sizes -> DN (8" = 200, 3/4in = 20)');
ok(CORE.normDir('rev') === 'reverse' && CORE.normDir('both') === 'both' && CORE.normDir('') === '', 'flow direction aliases');
const ni = CORE.PID_NORM.inline({tag: 'X', kind: 'Control valve', line_no: 'L1'});
ok(ni.kind === 'control_valve' && ni.chapter === '6.2' && ni.position === 0.5, 'kind "Control valve" -> control_valve, chapter 6.2, default position 0.5');
ok(CORE.normKind('PSV') === 'relief_valve' && CORE.normKind('non-return valve') === 'check_valve' && CORE.normKind('hand valve') === 'manual_valve' && CORE.normKind('filter') === 'strainer', 'kind aliases');
const nlp = CORE.PID_NORM.loops({loop_id: 'S1', tags: 'A; B,C -> D', type: 'SIS'});
ok(nlp.tags === 'A > B > C > D' && nlp.type === 'safety' && nlp.chapter === '10.3', 'loop tags split on ; , -> and SIS -> safety, chapter 10.3');
ok(CORE.PID_NORM.loops({loop_id: 'C', tags: 'a b'}).chapter === '10.2', 'control loop -> chapter 10.2');

// ---------- 4. ISA 5.1 tag letters ----------
const cls = t => { const c = PID.classifyTag(t); return c ? c.kind + '/' + c.role : null; };
const isa = {'PT-101': 'instrument/sensor', 'PDT-101': 'instrument/sensor', 'LIC-401': 'instrument/controller', 'TSH-601': 'instrument/switch', 'PSL-2': 'instrument/switch', 'VT-602': 'instrument/sensor',
  'ZT-201': 'instrument/sensor', 'AT-105': 'instrument/sensor', 'XV-201': 'onoff_valve/final', 'PSV-601': 'relief_valve/final', 'FCV-109': 'control_valve/final', 'LV-401': 'control_valve/final',
  'HV-101A': 'manual_valve/final', 'NRV-601': 'check_valve/final', 'P-101A': 'equipment/equipment', 'TK-1': 'equipment/equipment', 'FY-10': 'instrument/logic', 'HELLO': null};
const isaBad = Object.keys(isa).filter(t => cls(t) !== isa[t]);
ok(!isaBad.length, 'ISA letters: 18 tags classified as expected', isaBad.map(t => t + '=' + cls(t)));

// ---------- 5. P&ID checks on the example (expected counts worked out by hand from make_example.py) ----------
const ck = PID.checks(EX);
const counts = Object.fromEntries(ck.rules.map(r => [r.id, r.findings.length]));
ok(same(counts, {relief: 2, isolation: 1, unlinked: 1, sis_final: 1, line_id: 2}) && ck.total === 7, 'example checks: relief 2, isolation 1, unlinked 1, safety-loop final element 1, line id 2 (total 7)', counts);
const tagsOf = id => ck.rules.find(r => r.id === id).findings.map(f => f.tag).sort();
ok(same(tagsOf('relief'), ['P-101A', 'P-101B']), 'no relief valve: the two cooling-water pumps (compressors and receiver have PSVs)', tagsOf('relief'));
ok(same(tagsOf('isolation'), ['FCV-109']) && /downstream/.test(ck.rules[1].findings[0].text), 'FCV-109 lacks downstream isolation; LV-401 and TCV-201 pass');
ok(same(tagsOf('unlinked'), ['AT-105']), 'unlinked instrument: AT-105 (controllers in loops count as linked)');
ok(same(tagsOf('sis_final'), ['SIF-602']), 'safety loop without final element: SIF-602');
ok(same(tagsOf('line_id'), ['CW-110', 'line 16']), 'line without direction (CW-110) and without number (line 16)', tagsOf('line_id'));
ok(PID.validate(EX).length === 0, 'example P&ID data check: no problems', PID.validate(EX));
// hand-made changes move the counts as expected
const m1 = JSON.parse(JSON.stringify(EX)); m1.inline.push(CORE.PID_NORM.inline({tag: 'PSV-103', kind: 'relief_valve', line_no: 'CW-103', position: 0.1}));
ok(PID.checks(m1).rules[0].findings.length === 1, 'adding a PSV on CW-103 (pump A discharge) leaves only P-101B');
const m2 = JSON.parse(JSON.stringify(EX)); m2.inline = m2.inline.filter(i => i.tag !== 'HV-108');
ok(PID.checks(m2).rules[1].findings.map(f => f.tag).sort().join() === 'FCV-109,TCV-201', 'removing HV-108 makes TCV-201 fail too');
const m3 = JSON.parse(JSON.stringify(EX)); m3.lines.find(l => l.line_no === 'MU-401').flow_direction = 'reverse';
ok(PID.checks(m3).rules[1].findings.length === 1, 'reversed line: positions are counted from the other end, LV-401 still has both sides');
const m4 = JSON.parse(JSON.stringify(EX)); m4.loops.find(l => l.loop_id === 'SIF-602').tags = 'VT-602 > VSH-602 > M-602';
ok(PID.checks(m4).rules[3].findings.length === 0, 'adding motor M-602 as final element clears SIF-602');
const bad = JSON.parse(JSON.stringify(EX)); bad.inline.push({tag: 'P-101A', kind: 'manual_valve', line_no: 'NOPE', position: 2}); bad.loops.push({loop_id: 'LIC-401', tags: 'GHOST', type: 'control'});
const bv = PID.validate(CORE.normalizeProject(bad)).map(i => i.text).join(' | ');
ok(/used twice.*P-101A/.test(bv) && /NOPE does not exist/.test(bv) && /0 to 1/.test(bv) && /Loop id used twice/.test(bv) && /GHOST/.test(bv), 'P&ID data check finds duplicate tag, unknown line, bad position, duplicate loop, unknown member', bv);
fs.writeFileSync(path.join(HERE, 'js_pid.json'), JSON.stringify(Object.fromEntries(ck.rules.map(r => [r.id, r.findings.map(f => f.tag).sort()])), null, 1));

// ---------- 6. auto-arrange and geometry ----------
const lay = PID.autoArrange(EX); const L = Object.fromEntries(lay.map(r => [r.tag, r]));
ok(same(lay, PID.autoArrange(EX)), 'auto-arrange is repeatable');
const chain = (ts) => ts.every((t, i) => i === 0 || L[ts[i - 1]].pid_x < L[t].pid_x);
ok(chain(['FAN-401', 'CT-401', 'P-101A', 'FS-101', 'E-201', 'XV-201', 'TCV-201']) && chain(['E-201', 'CP-601', 'R-601', 'AF-601', 'AIR-601']), 'machines run left to right along the flow (cooling loop and air chain)');
ok(EX.assets.filter(a => [1, 4, 5, 6].indexOf(parseInt(a.chapter, 10)) >= 0).every(a => L[a.tag]), 'every process machine gets a position');
ok(L['M-101A'] && Math.abs(L['M-101A'].pid_x - L['P-101A'].pid_x) < 4 && L['M-101A'].pid_y > L['P-101A'].pid_y, 'motor drawn just below its pump (found through the shaft chain)');
const geo = PID.geometry(EX, []);
ok(geo.onLine.length === EX.inline.filter(i => i.line_no).length, 'every item with a line number is drawn on its line', geo.onLine.length);
ok(geo.signals.length === EX.loops.reduce((s, l) => s + CORE.loopTags(l).length - 1, 0), 'one signal line between each pair of loop members (11)', geo.signals.length);
ok(geo.segs.length === EX.lines.length && geo.segs.find(s => s.line.line_no === 'MU-401').open === 'start', 'all 16 lines drawn; MU-401 starts at the battery limit');
const held = PID.geometry(EX, [{tag: 'CT-401', pid_x: 1, pid_y: 2}]).nodes.find(n => n.tag === 'CT-401');
ok(held.x === 1 && held.y === 2, 'a saved P&ID position overrides the automatic one');

// ---------- 7. draw.io P&ID export and re-import ----------
const dx = PID.toDrawio(EX, [], 10);
ok(/mxgraph\.pid\.pumps\.centrifugal_pump_1/.test(dx) && /mxgraph\.pid2valves\.valve;valveType=globe;actuator=diaph/.test(dx) && /mxgraph\.pid2inst\.sharedCont/.test(dx) && /dashed=1/.test(dx), 'export uses draw.io P&ID shape names (pump, control valve, shared display) and dashed signal lines');
const dr = PID.parseDrawioPid(dx, {scale: 10});
ok(!dr.error && dr.own === true && dr.guessed.length === 0, 'own export is recognised: nothing guessed', dr.notes);
['lines', 'inline', 'loops'].forEach(t => ok(same(dr.project[t], EX[t]), 'draw.io round trip keeps ' + t));
const g0 = new Map(geo.nodes.map(n => [n.tag, n]));
ok(dr.project.pid_layout.every(r => g0.has(r.tag) && Math.abs(g0.get(r.tag).x - r.pid_x) < 0.11 && Math.abs(g0.get(r.tag).y - r.pid_y) < 0.11), 'draw.io round trip keeps P&ID positions (0.1 grid unit)');
ok(dr.project.assets.every(a => { const o = EX.assets.find(x => x.tag === a.tag); return o && o.chapter === a.chapter; }), 'draw.io round trip keeps machine tags and chapters');
const merged = PID.mergePid(EX, dr.project);
ok(merged.added === 0 && merged.project.assets.length === EX.assets.length && same(merged.project.assets, EX.assets), 'merging the re-imported P&ID keeps all machines unchanged');
const comp = zlib.deflateRawSync(Buffer.from(encodeURIComponent(dx.match(/<mxGraphModel[\s\S]*<\/mxGraphModel>/)[0]))).toString('base64');
const crr = PID.parseDrawioPid('<mxfile><diagram id="c" name="P">' + comp + '</diagram></mxfile>', {});
ok(crr.compressed && same(PID.parseDrawioPid(decodeURIComponent(zlib.inflateRawSync(Buffer.from(crr.data, 'base64')).toString()), {scale: 10}).project.lines, EX.lines), 'compressed P&ID file detected and reads the same after unpacking');
// a P&ID drawn by hand in draw.io (no planner data): shapes and edges, valves sitting in the pipe
const foreign = `<mxfile host="app.diagrams.net"><diagram id="a" name="P&amp;ID"><mxGraphModel><root><mxCell id="0"/><mxCell id="1" parent="0"/>
<mxCell id="p" value="P-201" style="shape=mxgraph.pid.pumps.centrifugal_pump_1;html=1;" vertex="1" parent="1"><mxGeometry x="100" y="200" width="40" height="40" as="geometry"/></mxCell>
<mxCell id="v1" value="HV-201" style="shape=mxgraph.pid2valves.valve;valveType=gate;actuator=man;" vertex="1" parent="1"><mxGeometry x="200" y="210" width="24" height="16" as="geometry"/></mxCell>
<mxCell id="v2" value="FV-201" style="shape=mxgraph.pid2valves.valve;valveType=globe;actuator=diaph;" vertex="1" parent="1"><mxGeometry x="300" y="210" width="24" height="16" as="geometry"/></mxCell>
<mxCell id="t" value="TK-202 tank" style="shape=mxgraph.pid.vessels.tank;" vertex="1" parent="1"><mxGeometry x="420" y="180" width="60" height="80" as="geometry"/></mxCell>
<mxCell id="i1" value="PT 201" style="shape=mxgraph.pid2inst.discInst;mounting=field;" vertex="1" parent="1"><mxGeometry x="150" y="205" width="28" height="28" as="geometry"/></mxCell>
<mxCell id="i2" value="FIC-201" style="shape=mxgraph.pid2inst.sharedCont;mounting=room;" vertex="1" parent="1"><mxGeometry x="250" y="80" width="28" height="28" as="geometry"/></mxCell>
<mxCell id="x" value="Box with no tag" style="rounded=1;" vertex="1" parent="1"><mxGeometry x="600" y="600" width="40" height="40" as="geometry"/></mxCell>
<mxCell id="e1" value="4&quot;-CW-201" style="endArrow=block;" edge="1" parent="1" source="p" target="v1"><mxGeometry relative="1" as="geometry"/></mxCell>
<mxCell id="e2" value="" style="endArrow=block;" edge="1" parent="1" source="v1" target="v2"><mxGeometry relative="1" as="geometry"/></mxCell>
<mxCell id="e3" value="" style="endArrow=block;" edge="1" parent="1" source="v2" target="t"><mxGeometry relative="1" as="geometry"/></mxCell>
<mxCell id="e4" value="" style="endArrow=block;" edge="1" parent="1" source="t" target="x"><mxGeometry relative="1" as="geometry"/></mxCell>
<mxCell id="s1" value="" style="dashed=1;" edge="1" parent="1" source="i1" target="i2"><mxGeometry relative="1" as="geometry"/></mxCell>
<mxCell id="s2" value="" style="dashed=1;" edge="1" parent="1" source="i2" target="v2"><mxGeometry relative="1" as="geometry"/></mxCell>
</root></mxGraphModel></diagram></mxfile>`;
const fr = PID.parseDrawioPid(foreign, {scale: 10}); const fp = fr.project;
const fa = Object.fromEntries(fp.assets.map(a => [a.tag, a])), fi = Object.fromEntries(fp.inline.map(i => [i.tag, i]));
ok(fa['P-201'] && fa['P-201'].chapter === '1.1' && fa['TK-202'] && fa['TK-202'].chapter === '5.2', 'hand P&ID: pump and tank shapes -> machines 1.1 and 5.2', fp.assets);
ok(fp.lines.length === 2 && fp.lines[0].line_no === '4"-CW-201' && fp.lines[0].from_tag === 'P-201' && fp.lines[0].to_tag === 'TK-202', 'pipe running through two valves joined into one line, number read from the label', fp.lines);
ok(fi['HV-201'] && fi['HV-201'].kind === 'manual_valve' && fi['HV-201'].line_no === '4"-CW-201' && Math.abs(fi['HV-201'].position - 0.33) < 0.01 && fi['FV-201'].kind === 'control_valve' && Math.abs(fi['FV-201'].position - 0.67) < 0.01, 'gate valve -> manual valve at 0.33, globe + diaphragm -> control valve at 0.67', fi);
ok(fi['PT-201'] && fi['PT-201'].kind === 'instrument' && fi['PT-201'].line_no === '4"-CW-201' && fi['FIC-201'].location === 'shared', 'field instrument placed on the nearest line; shared-display bubble -> location shared', [fi['PT-201'], fi['FIC-201']]);
ok(fp.loops.length === 1 && fp.loops[0].tags === 'PT-201 > FIC-201 > FV-201' && fp.loops[0].loop_id === 'FIC-201' && fp.loops[0].type === 'control', 'loop guessed from dashed lines: sensor > controller > valve', fp.loops);
ok(fp.lines[1].line_no === 'NEW-1' && fr.guessed.some(g => /GUESSED/.test(g)) && fr.guessed.some(g => /X-001/.test(g)) && fr.notes.some(n => /GUESSED/.test(n)), 'import report lists guesses: loop, automatic tag, unnumbered line', fr.guessed);

// ---------- 8. document import: tag finder ----------
const tf = IMP.findTagsInText('PUMP P-101A DISCH 4"-CW-101-A1 TO PT-101, FV-201 AND PSV-601; DN200 6" DWG-1001 REV 2 TIC201 LINE DN150-CW-102 ISO-9001').map(f => f.type + ':' + f.text);
ok(same(tf, ['tag:P-101A', 'line:4"-CW-101-A1', 'tag:PT-101', 'tag:FV-201', 'tag:PSV-601', 'tag:TIC-201', 'line:DN150-CW-102']), 'tag finder: tags and line numbers found; DN200, DWG-1001, REV, ISO-9001 ignored', tf);
const items = [{str: 'PT-', x: 100, y: 50, w: 30, h: 10}, {str: '101', x: 130, y: 50, w: 30, h: 10}, {str: 'P-101A', x: 400, y: 300, w: 60, h: 10}, {str: 'note text', x: 10, y: 500, w: 80, h: 10}];
const fc = IMP.findTagsInItems(items, 1000, 800, 'test');
ok(fc.length === 2 && fc[0].tag === 'PT-101' && fc[0].place === 'instrument' && Math.abs(fc[0].x_frac - 0.13) < 0.02 && fc[1].place === 'machine' && fc[1].chapter === '1.1', 'text pieces split inside a tag are joined; positions as page fractions', fc);
// ---------- 9. DXF ----------
const DXF = ['0', 'SECTION', '2', 'HEADER', '9', '$INSUNITS', '70', '4', '0', 'ENDSEC', '0', 'SECTION', '2', 'ENTITIES',
  '0', 'LINE', '8', '0', '10', '0', '20', '0', '11', '10000', '21', '0',
  '0', 'LWPOLYLINE', '8', '0', '90', '4', '70', '1', '10', '0', '20', '0', '10', '2000', '20', '0', '10', '2000', '20', '1000', '10', '0', '20', '1000',
  '0', 'CIRCLE', '8', '0', '10', '5000', '20', '500', '40', '400',
  '0', 'TEXT', '8', '0', '10', '100', '20', '1200', '40', '150', '1', 'P-101A',
  '0', 'MTEXT', '8', '0', '10', '3000', '20', '2000', '40', '120', '3', '{\\fArial|b0;PT-101}', '1', '\\PFV-201 on 4"-CW-101',
  '0', 'INSERT', '8', '0', '2', 'PSV-601', '10', '6000', '20', '800',
  '0', 'ARC', '8', '0', '10', '1', '20', '1', '40', '1', '50', '0', '51', '90',
  '0', 'ENDSEC', '0', 'EOF'].join('\r\n');
const dxf = IMP.parseDXF(DXF);
ok(!dxf.error && dxf.counts.lines === 1 && dxf.counts.polylines === 1 && dxf.polys[0].closed && dxf.counts.circles === 1 && dxf.counts.texts === 2 && dxf.counts.inserts === 1, 'DXF: line, closed polyline, circle, 2 texts, 1 insert read', dxf.counts);
ok(dxf.unitName === 'mm' && dxf.unitsToM === 0.001 && dxf.bounds.maxX === 10000 && dxf.texts[1].text === 'PT-101 FV-201 on 4"-CW-101', 'DXF: units mm from $INSUNITS, bounds, MTEXT formatting removed', [dxf.unitName, dxf.bounds, dxf.texts[1]]);
ok(dxf.notes.some(n => /1 ARC/.test(n)) && dxf.notes.some(n => /block contents are not drawn/.test(n)), 'DXF: skipped entity types and block handling reported', dxf.notes);
const dc = IMP.dxfCandidates(dxf).map(c => c.tag + ':' + c.place).sort();
ok(same(dc, ['4"-CW-101:line', 'FV-201:valve', 'P-101A:machine', 'PSV-601:valve', 'PT-101:instrument']), 'DXF tag candidates from texts and block names', dc);
ok(/DWG/.test(IMP.parseDXF('AC1032\u0000\u0000binary').error || '') && /binary DXF/.test(IMP.parseDXF('AutoCAD Binary DXF\r\n\u001a').error || '') && IMP.parseDXF('hello').error, 'DWG and binary DXF give a clear "save as ASCII DXF" message');
// ---------- 10. lists (CSV) and column mapping ----------
const eq = CORE.parseCSV('Item No.;Description;Type;Area\r\nP-301;Feed pump;centrifugal pump;A1\r\n;blank tag row;;\r\nE-301;Cooler;plate heat exchanger;A1\r\nP-301;again;pump;\r\nP-101A;exists;pump;\r\nX-9;Mystery;;\r\n');
const em = IMP.guessMapping(eq[0], 'assets');
ok(em.tag === 0 && em.name === 1 && em.type_variant === 2 && em.area_id === 3, 'equipment list: columns guessed from German-Excel style headers', em);
const er = IMP.mapRows(eq, em, 'assets', {tags: new Set(EX.assets.map(a => a.tag)), lines: new Set()});
ok(er.items.length === 3 && er.items[0].chapter === '1.1' && er.items[1].chapter === '4.2' && er.items[2].chapter === '' && er.skipped.length === 3 && er.guessed === 2, 'equipment list: 3 rows in (chapters guessed from words), 3 skipped (no tag, twice, already exists)', [er.items.map(i => i.tag + ' ' + i.chapter), er.skipped]);
const il = CORE.parseCSV('Tag,Service,Instrument type,Line,Equipment\nPT-301,Discharge pressure,pressure transmitter,CW-301,P-301\nFV-301,Flow valve,,CW-301,\nMYSTERY-1,odd,,,\nHV-302,Isolation,gate valve,CW-301,\n');
const im = IMP.guessMapping(il[0], 'inline');
const ir = IMP.mapRows(il, im, 'inline', {tags: new Set(), lines: new Set()});
ok(im.tag === 0 && im.kind === 2 && im.line_no === 3 && im.watches_tag === 4 && ir.items.map(i => i.tag + ':' + i.kind).join() === 'PT-301:instrument,FV-301:control_valve,HV-302:manual_valve' && ir.skipped.length === 1 && ir.guessed === 1, 'instrument list: kinds from the type column, else from tag letters (guessed); unknown tag skipped', [im, ir.items.map(i => i.tag + ':' + i.kind), ir.skipped]);
const ll = CORE.parseCSV('Line number,From,To,Fluid,Size,Pipe class\nCW-301,P-301,E-301,cooling water,"6""",C1\nCW-302,E-301,,cooling water,DN100,C1\n,,,,,\nCW-301,x,y,,,\n');
const lr = IMP.mapRows(ll, IMP.guessMapping(ll[0], 'lines'), 'lines', {tags: new Set(), lines: new Set()});
ok(lr.items.length === 2 && lr.items[0].size_DN === 150 && lr.items[1].size_DN === 100 && lr.items[0].medium === 'cooling water' && lr.skipped.length === 1, 'line list: sizes 6" -> DN150, DN100 -> 100; repeated line skipped', [lr.items, lr.skipped]);
// ---------- 11. xlsx through SheetJS (the same file the page loads from lib/) ----------
let XLSX = null; try { XLSX = require(path.join(HERE, '..', 'lib', 'xlsx.full.min.text.js')); } catch (e) { console.log('info: SheetJS could not run in node:', e.message); }
if (XLSX) {
  const wb = XLSX.utils.book_new(); XLSX.utils.book_append_sheet(wb, XLSX.utils.aoa_to_sheet([['Title row: equipment list (example)'], ['Tag', 'Description', 'Type'], ['K-501', 'Air compressor', 'screw compressor'], ['V-501', 'Receiver', 'air receiver vessel']]), 'Equipment');
  const buf = XLSX.write(wb, {type: 'buffer', bookType: 'xlsx'});
  const wb2 = XLSX.read(buf, {type: 'buffer'}); const rows = XLSX.utils.sheet_to_json(wb2.Sheets.Equipment, {header: 1, raw: false, defval: ''}).slice(1);
  const xr = IMP.mapRows(rows, IMP.guessMapping(rows[0], 'assets'), 'assets', {tags: new Set(), lines: new Set()});
  ok(xr.items.length === 2 && xr.items[0].chapter === '1.6' && xr.items[1].chapter === '5.1', 'xlsx written and read with SheetJS 0.20.3 offline; header on row 2; chapters guessed', xr.items.map(i => i.tag + ' ' + i.chapter));
} else ok(false, 'SheetJS loads in node');
// ---------- 12. OCR helpers on a stored (hand-made) OCR result ----------
const hist = new Array(256).fill(0); for (let i = 0; i < 1000; i++) { hist[30 + (i % 11)]++; hist[200 + (i % 21)] += 3; }
const thr = IMP.otsu(hist); ok(thr >= 40 && thr < 200, 'Otsu threshold falls between the dark and light groups', thr);
const bz = IMP.binarize(new Uint8Array([10, 20, 30, 220, 230, 240])); ok(same(Array.from(bz.data), [0, 0, 0, 255, 255, 255]), 'binarize -> black / white');
ok(IMP.fixOcrWord('PT-1O1') === 'PT-101' && IMP.fixOcrWord('(FV-2O1).') === 'FV-201' && IMP.fixOcrWord('TIC-2l5') === 'TIC-215' && IMP.fixOcrWord('PUMP') === 'PUMP', 'OCR clean-up: O->0, l->1 in the number part, brackets removed');
const ocr = JSON.parse(fs.readFileSync(path.join(HERE, 'fixtures', 'ocr-sample.json'), 'utf8'));
const o0 = IMP.filterOcrWords(ocr.pass0, {W: ocr.W, H: ocr.H, rotated: 0, minConf: 60}), o9 = IMP.filterOcrWords(ocr.pass90, {W: ocr.W, H: ocr.H, rotated: 90, minConf: 60});
ok(same(o0.map(c => c.tag), ['P-101A', 'PT-101', 'FV-201', '4"-CW-101', 'TIC-201']), 'OCR filter keeps tags with confidence > 60 % (PSV-601 at 55 % dropped, PUMP / DN200 / REV-2 dropped)', o0.map(c => c.tag + ' ' + c.confidence));
const lt = o9.find(c => c.tag === 'LT-401');
ok(lt && Math.abs(lt.x_frac - 0.493) < 0.001 && Math.abs(lt.y_frac - 0.5) < 0.001 && o0.every(c => c.ocr && /OCR/.test(c.source)), 'turned-90° pass maps positions back to the upright drawing; all marked OCR', lt);
const od = IMP.dedupe(o0.concat(o9));
ok(od.length === 6 && od.find(c => c.tag === 'P-101A').confidence === 91, 'same tag found in both passes kept once (higher confidence)', od.map(c => c.tag + ' ' + c.confidence));
// ---------- 13. tag list CSV (made by hand or another tool) and the review step ----------
const tl = IMP.parseTagList('tag,kind,line_no,x_frac,y_frac,note\nP-101A,machine,,0.1,0.2,pump A\nPT-905,instrument,CW-105,0.5,0.25,\nHV-9,manual valve,CW-105,0.6,0.3,\nCW-105,line,,0.55,0.35,\n,instrument,,0.1,0.1,no tag\nTT-1,instrument,,1.4,0.2,outside\nK-9,,,0.9,0.9,\n');
ok(!tl.error && tl.items.length === 5 && tl.skipped.length === 2 && tl.items.map(i => i.place).join() === 'machine,instrument,valve,line,machine' && tl.items[2].kind === 'manual_valve', 'tag list: 5 rows read (kinds given or guessed), 2 skipped (no tag, position outside 0-1)', [tl.items.map(i => i.tag + ':' + i.place + ':' + i.kind), tl.skipped]);
ok(IMP.parseTagList('a,b\n1,2\n').error, 'tag list without the needed columns gives a clear error');
const before = JSON.stringify(EX);
const rev = IMP.applyReview(EX, tl.items.concat([{tag: 'Q-1', place: 'ignore'}]), {view: 'pid', rect: {x: 0, y: 0, w: 100, h: 50}});
ok(JSON.stringify(EX) === before, 'review step does not touch the project until applied (pure function)');
ok(rev.report.machines === 1 && rev.report.inline === 2 && rev.report.lines === 0 && rev.report.exists === 2 && rev.report.ignored === 1, 'review: K-9 machine, PT-905 and HV-9 added; P-101A and line CW-105 already exist; 1 ignored', rev.report);
const hv = rev.project.inline.find(i => i.tag === 'HV-9'), hp = rev.project.pid_layout.find(r => r.tag === 'HV-9');
ok(hv.kind === 'manual_valve' && hv.line_no === 'CW-105' && /check/.test(hv.import_note) && hp.pid_x === 60 && hp.pid_y === 15, 'review: valve keeps its line, note "check", P&ID position = fraction of the underlay');
const lv = IMP.applyReview(EX, [{tag: 'K-77', place: 'machine', chapter: '1.6', x_frac: 0.5, y_frac: 0.25, source: 't'}], {view: 'layout', rect: {x: 10, y: 0, w: 40, h: 20}});
const k77 = lv.project.assets.find(a => a.tag === 'K-77');
ok(k77.x_m === 30 && k77.y_m === 15 && k77.chapter === '1.6', 'review in the layout view: y fraction from the top -> metres north (y = 0 + 20 - 0.25 x 20 = 15 m)', k77);

// ---------- 14. sample drawings from the plan_monitor branch (tests/samples, invented example drawings) ----------
let SAMP = path.join(HERE, 'samples'); const sampleReport = {};
// tests/samples is not in the public repository; the same 4 drawings are in plan_monitor/example_layout there
if (!fs.existsSync(path.join(SAMP, 'layout.dxf'))) SAMP = path.join(HERE, '..', '..', '..', 'plan_monitor', 'example_layout');
const HAVE_SAMP = fs.existsSync(path.join(SAMP, 'layout.dxf'));
if (!HAVE_SAMP) console.log('info: sample drawings not found, section 14 skipped');
if (HAVE_SAMP) {
const sd = IMP.parseDXF(fs.readFileSync(path.join(SAMP, 'layout.dxf'), 'utf8'));
const sdc = IMP.dxfCandidates(sd).map(c => c.tag).sort();
sampleReport['layout.dxf'] = {counts: sd.counts, units: sd.unitName, size_m: [(sd.bounds.maxX - sd.bounds.minX) * sd.unitsToM, (sd.bounds.maxY - sd.bounds.minY) * sd.unitsToM], tags: sdc};
ok(!sd.error && sd.counts.polylines === 4 && sd.counts.inserts === 13 && sd.counts.texts === 17 && sd.unitName === 'mm', 'sample layout.dxf: 4 room outlines, 13 PUMP block inserts, 17 texts, units mm', sd.counts);
ok(same(sdc, ['B-201', 'E-201', 'GB-201', 'K-201A', 'K-201B', 'M-204', 'P-201', 'P-202A', 'P-202B', 'TK-201', 'TR-201', 'W-201', 'Z-301']), 'sample layout.dxf: all 13 machine tags found (W-201, Z-301 with unknown letter codes)', sdc);
}
(async () => {
  let pdfjs = null;
  try { globalThis.window = globalThis; pdfjs = require(path.join(HERE, '..', 'lib', 'pdf.min.js')); require(path.join(HERE, '..', 'lib', 'pdf.worker.min.js')); } catch (e) { console.log('info: pdf.js could not run in node:', e.message); }
  if (pdfjs && HAVE_SAMP) {
    const found = {};
    for (const f of ['layout.pdf', 'pump_diagram.pdf', 'system_diagram.pdf']) {
      const doc = await pdfjs.getDocument({data: new Uint8Array(fs.readFileSync(path.join(SAMP, f))), isEvalSupported: false, verbosity: 0}).promise;
      found[f] = [];
      for (let pn = 1; pn <= doc.numPages; pn++) {
        const page = await doc.getPage(pn); const vp = page.getViewport({scale: 1}); const tc = await page.getTextContent();
        const its = tc.items.filter(i => i.str.trim()).map(it => { const t = pdfjs.Util.transform(vp.transform, it.transform); return {str: it.str, x: t[4], y: t[5], w: it.width, h: Math.hypot(t[2], t[3])}; });
        found[f].push({page: pn, text_pieces: its.length, tags: IMP.findTagsInItems(its, vp.width, vp.height, 'PDF').map(c => c.tag + ' (' + c.place + (c.chapter ? ' ' + c.chapter : '') + ')')});
      }
    }
    Object.assign(sampleReport, found);
    const tagsOnly = (f, p) => found[f][p - 1].tags.map(s => s.split(' ')[0]).sort();
    ok(found['layout.pdf'].length === 2 && same(tagsOnly('layout.pdf', 1), ['A-1001', 'B-201', 'E-201', 'GB-201', 'K-201A', 'K-201B', 'M-204', 'P-201', 'P-202A', 'P-202B', 'TK-201', 'TR-201', 'W-201', 'Z-301']) && same(tagsOnly('layout.pdf', 2), ['P-901']),
      'sample layout.pdf: page 1 gives the same 13 tags as the DXF plus the drawing number A-1001 (to ignore in review); page 2 P-901', found['layout.pdf']);
    ok(found['pump_diagram.pdf'].every(pg => pg.tags.length === 0 && pg.text_pieces > 0), 'sample pump_diagram.pdf: has text (part names) but no tags', found['pump_diagram.pdf']);
    ok(same(tagsOnly('system_diagram.pdf', 1), ['C-101', 'E-102', 'P-101', 'V-777']), 'sample system_diagram.pdf: C-101, E-102, P-101, V-777', found['system_diagram.pdf']);
  } else if (HAVE_SAMP) ok(false, 'pdf.js runs in node for the PDF samples');
  if (HAVE_SAMP && fs.existsSync(path.join(HERE, 'samples'))) fs.writeFileSync(path.join(HERE, 'samples', 'sample-results.json'), JSON.stringify(sampleReport, null, 1));
  // project equipment letter codes (28 Dec): PA/BA read as instruments by default, as equipment once listed
  {
    const X = CORE.PID;
    ok(X.classifyTag('PA-101').kind === 'instrument', 'equip codes: PA-101 is an instrument by default (ISA pressure alarm)');
    ok(JSON.stringify(X.parseEquipCodes('pa BA=5.1, WA=4.1;KA=5.3 bad=9 X1')) === JSON.stringify({PA: '', BA: '5.1', WA: '4.1', KA: '5.3'}), 'equip codes: parse list, chapters, junk dropped', X.parseEquipCodes('pa BA=5.1, WA=4.1;KA=5.3 bad=9 X1'));
    ok(X.setExtraEquip('PA=1.1 BA') === 2, 'equip codes: two codes set');
    const a = X.classifyTag('PA-101'), b = X.classifyTag('BA 2001');
    ok(a.kind === 'equipment' && a.chapter === '1.1' && b.kind === 'equipment' && b.chapter === '', 'equip codes: PA-101 -> equipment 1.1, BA 2001 -> equipment without chapter', [a, b]);
    ok(X.classifyTag('PT-101').kind === 'instrument' && X.classifyTag('FCV-3').kind === 'control_valve', 'equip codes: other tags unchanged');
    X.setExtraEquip('');
    ok(X.classifyTag('PA-101').kind === 'instrument', 'equip codes: cleared again');
  }
  console.log('example P&ID checks:', JSON.stringify(counts), 'total', ck.total);
  console.log('\n' + pass + ' passed, ' + fail + ' failed');
  process.exit(fail ? 1 : 0);
})();
