// Builds the small test projects for modules/pid-rules.js:  node build_fixtures.js   (from any folder; no packages)
// clean.json      = a small invented plant (gasoline tank, 2 duty/spare pumps, PD pump, vessel, exchanger, 2 compressors)
//                   that passes every rule.
// <rule id>.json  = the clean plant with ONE planted defect for that rule. "expect" names the rule that must fire.
// All tags, sizes and values are EXAMPLE values. The sensor points are made from the catalogue in index.html.
'use strict';
const fs = require('fs');
const path = require('path');
const HERE = __dirname;
const PLATFORM = path.join(HERE, '..', '..', '..');
const html = fs.readFileSync(path.join(PLATFORM, 'index.html'), 'utf8');
const embedded = id => { const a = '<script id="' + id + '" type="application/json">'; const i = html.indexOf(a) + a.length; return JSON.parse(html.slice(i, html.indexOf('</script>', i))); };
const CAT = embedded('catalogue-data');
const R = require(path.join(PLATFORM, 'modules', 'pid-rules.js'));

// ---------- the clean plant ----------
const A = (tag, name, chapter, extra) => Object.assign({tag, name, chapter, type_variant: '', area_id: 'A1', x_m: 0, y_m: 0, z_m: 0, parent_tag: '', duty: 'running', consequence: 3, monitoring: 'online'}, extra || {});
const assets = [
  A('TK-101', 'Gasoline storage tank', '5.2', {type_variant: 'fixed-roof tank, gasoline (example)', consequence: 4}),
  A('PVV-101', 'Pressure/vacuum vent valve with flame arrester', '6.4', {parent_tag: 'TK-101', monitoring: 'route'}),
  A('P-101A', 'Transfer pump A', '1.1'), A('P-101B', 'Transfer pump B', '1.1', {duty: 'standby'}),
  A('M-101A', 'Motor pump A', '2.1', {parent_tag: 'P-101A'}), A('M-101B', 'Motor pump B', '2.1', {parent_tag: 'P-101B', duty: 'standby'}),
  A('P-401', 'Dosing pump (PD)', '1.2'), A('M-401', 'Motor dosing pump', '2.1', {parent_tag: 'P-401'}),
  A('V-201', 'Day vessel', '5.1', {consequence: 4}),
  A('E-301', 'Product cooler', '4.1', {tube_rupture: 'LP side design pressure >= 10/13 of HP side (example)'}),
  A('K-501', 'Gas compressor', '1.5', {consequence: 5}), A('M-501', 'Motor gas compressor', '2.1', {parent_tag: 'K-501'}),
  A('CP-601', 'Screw compressor', '1.6'), A('M-601', 'Motor screw compressor', '2.1', {parent_tag: 'CP-601'}),
  A('V-502', 'Gas buffer vessel', '5.1', {consequence: 4}),
  A('SIS-01', 'Safety logic solver', '10.3', {type_variant: 'certified safety PLC (example)', consequence: 5})
];
const C = (from_tag, to_tag, kind, medium) => ({from_tag, to_tag, kind, chapter: '', length_m: '', medium: medium || '', size: '', route_points: ''});
const connections = [
  C('M-101A', 'P-101A', 'shaft'), C('M-101B', 'P-101B', 'shaft'), C('M-401', 'P-401', 'shaft'), C('M-501', 'K-501', 'shaft'), C('M-601', 'CP-601', 'shaft'),
  C('TK-101', 'P-101A', 'pipe', 'gasoline'), C('TK-101', 'P-101B', 'pipe', 'gasoline'), C('P-101A', 'V-201', 'pipe', 'gasoline'), C('P-101B', 'V-201', 'pipe', 'gasoline'),
  C('TK-101', 'P-401', 'pipe', 'gasoline'), C('P-401', 'V-201', 'pipe', 'gasoline'), C('V-201', 'E-301', 'pipe', 'gasoline'),
  C('K-501', 'V-502', 'pipe', 'natural gas'), C('CP-601', 'V-502', 'pipe', 'natural gas'), C('V-502', 'K-501', 'pipe', 'natural gas')
];
const Ln = (line_no, from_tag, to_tag, medium, size_DN, extra) => Object.assign({line_no, from_tag, to_tag, medium, size_DN, line_class: 'B1 (example)', insulation: 'none', flow_direction: 'forward'}, extra || {});
const DBB = {isolation: 'DBB (example)'};
const lines = [
  Ln('100-GA-001', 'TK-101', 'P-101A', 'gasoline', 100, DBB), Ln('100-GA-002', 'TK-101', 'P-101B', 'gasoline', 100, DBB),
  Ln('80-GA-003', 'P-101A', 'V-201', 'gasoline', 80, DBB), Ln('80-GA-004', 'P-101B', 'V-201', 'gasoline', 80, DBB),
  Ln('50-GA-005', 'P-101A', 'TK-101', 'gasoline (minimum flow)', 50, DBB), Ln('50-GA-006', 'P-101B', 'TK-101', 'gasoline (minimum flow)', 50, DBB),
  Ln('80-GA-007', 'V-201', 'E-301', 'gasoline', 80, DBB),
  Ln('80-GA-008', 'E-301', '', 'gasoline', 80, {insulation: 'heat traced (electric)'}),
  Ln('40-GA-009', 'TK-101', 'P-401', 'gasoline', 40, DBB), Ln('25-GA-010', 'P-401', 'V-201', 'gasoline', 25, DBB),
  Ln('150-NG-011', 'K-501', 'V-502', 'natural gas', 150, Object.assign({insulation: 'P (personnel protection)'}, DBB)),
  Ln('100-NG-012', 'V-502', 'K-501', 'natural gas (anti-surge recycle)', 100, DBB),
  Ln('25-CW-013', '', 'K-501', 'cooling water', 25),
  Ln('80-NG-014', 'CP-601', 'V-502', 'natural gas', 80, Object.assign({insulation: 'P (personnel protection)'}, DBB)),
  Ln('100-GA-015', '', 'TK-101', 'gasoline', 100, DBB)
];
const I = (tag, kind, line_no, position, extra) => Object.assign({tag, kind, line_no, position, chapter: '', watches_tag: '', name: '', location: kind === 'instrument' ? 'field' : '', normal_position: ''}, extra || {});
const OPEN = {normal_position: 'open'}, CLOSED = {normal_position: 'closed'};
const inline = [
  I('HV-101D', 'manual_valve', '100-GA-001', 0.02, {name: 'TK-101 drain', normal_position: 'closed'}),
  I('HV-001A', 'manual_valve', '100-GA-001', 0.3, OPEN), I('STR-001A', 'strainer', '100-GA-001', 0.6), I('HV-002A', 'manual_valve', '100-GA-001', 0.8, OPEN),
  I('HV-001B', 'manual_valve', '100-GA-002', 0.3, OPEN), I('STR-001B', 'strainer', '100-GA-002', 0.6), I('HV-002B', 'manual_valve', '100-GA-002', 0.8, OPEN),
  I('PSV-003A', 'relief_valve', '80-GA-003', 0.1, CLOSED), I('NRV-003A', 'check_valve', '80-GA-003', 0.2), I('HV-003A', 'manual_valve', '80-GA-003', 0.4, OPEN),
  I('PSV-003B', 'relief_valve', '80-GA-004', 0.1, CLOSED), I('NRV-003B', 'check_valve', '80-GA-004', 0.2), I('HV-003B', 'manual_valve', '80-GA-004', 0.4, OPEN),
  I('NRV-005A', 'check_valve', '50-GA-005', 0.2), I('HV-005A', 'manual_valve', '50-GA-005', 0.5, OPEN),
  I('NRV-005B', 'check_valve', '50-GA-006', 0.2), I('HV-005B', 'manual_valve', '50-GA-006', 0.5, OPEN),
  I('PSV-201', 'relief_valve', '', '', {watches_tag: 'V-201', name: 'V-201 relief valve (on the vessel)', normal_position: 'closed'}),
  I('HV-007D', 'manual_valve', '80-GA-007', 0.05, {name: 'V-201 drain', normal_position: 'closed'}), I('HV-007', 'manual_valve', '80-GA-007', 0.5, OPEN),
  I('PSV-301', 'relief_valve', '', '', {watches_tag: 'E-301', name: 'E-301 shell relief valve', normal_position: 'closed'}),
  I('TT-008', 'instrument', '80-GA-008', 0.3, {watches_tag: 'E-301', name: 'Cooler outlet temperature'}),
  I('HV-008A', 'manual_valve', '80-GA-008', 0.4, OPEN), I('HV-008C', 'manual_valve', '80-GA-008', 0.45, {name: 'bleed between blocks', normal_position: 'closed'}),
  I('TCV-008', 'control_valve', '80-GA-008', 0.6, {fail_position: 'FC'}), I('TSV-008', 'relief_valve', '80-GA-008', 0.7, {name: 'thermal relief', normal_position: 'closed'}),
  I('HV-008B', 'manual_valve', '80-GA-008', 0.8, OPEN), I('TIC-008', 'instrument', '', '', {location: 'shared', name: 'Cooler outlet temperature controller'}),
  I('HV-009', 'manual_valve', '40-GA-009', 0.3, OPEN), I('STR-009', 'strainer', '40-GA-009', 0.6), I('HV-009B', 'manual_valve', '40-GA-009', 0.8, OPEN),
  I('PSV-010', 'relief_valve', '25-GA-010', 0.1, CLOSED), I('NRV-010', 'check_valve', '25-GA-010', 0.2), I('HV-010', 'manual_valve', '25-GA-010', 0.5, OPEN),
  I('TT-011', 'instrument', '150-NG-011', 0.05, {watches_tag: 'K-501', name: 'Compressor discharge temperature'}),
  I('PSV-011', 'relief_valve', '150-NG-011', 0.1, CLOSED), I('NRV-011', 'check_valve', '150-NG-011', 0.2), I('HV-011', 'manual_valve', '150-NG-011', 0.5, OPEN),
  I('FT-011', 'instrument', '', '', {watches_tag: 'K-501', name: 'Compressor suction flow (anti-surge)'}),
  I('UIC-011', 'instrument', '', '', {location: 'shared', name: 'Anti-surge controller'}),
  I('TSHH-011', 'instrument', '', '', {watches_tag: 'K-501', location: 'sis', name: 'High-high discharge temperature trip logic'}),
  I('PSV-502', 'relief_valve', '', '', {watches_tag: 'V-502', name: 'V-502 relief valve', normal_position: 'closed'}),
  I('HV-012D', 'manual_valve', '100-NG-012', 0.05, {name: 'V-502 drain', normal_position: 'closed'}),
  I('HV-012A', 'manual_valve', '100-NG-012', 0.2, OPEN), I('FV-012', 'control_valve', '100-NG-012', 0.5, {fail_position: 'FO', name: 'Anti-surge recycle valve'}), I('HV-012B', 'manual_valve', '100-NG-012', 0.8, OPEN),
  I('HV-013', 'manual_valve', '25-CW-013', 0.2, OPEN), I('FT-013', 'instrument', '25-CW-013', 0.5, {watches_tag: 'K-501', name: 'Cooling water flow'}), I('HV-013B', 'manual_valve', '25-CW-013', 0.8, OPEN),
  I('TT-014', 'instrument', '80-NG-014', 0.05, {watches_tag: 'CP-601', name: 'Screw compressor discharge temperature'}),
  I('PSV-014', 'relief_valve', '80-NG-014', 0.1, CLOSED), I('NRV-014', 'check_valve', '80-NG-014', 0.2), I('HV-014', 'manual_valve', '80-NG-014', 0.5, OPEN),
  I('TSH-014', 'instrument', '', '', {watches_tag: 'CP-601', location: 'sis', name: 'High discharge temperature trip logic'}),
  I('HV-015A', 'manual_valve', '100-GA-015', 0.2, OPEN), I('LV-101', 'control_valve', '100-GA-015', 0.4, {fail_position: 'FC'}),
  I('HV-015B', 'manual_valve', '100-GA-015', 0.6, OPEN), I('XV-101', 'onoff_valve', '100-GA-015', 0.8, {fail_position: 'FC', normal_position: 'open'}),
  I('LT-101', 'instrument', '', '', {watches_tag: 'TK-101', name: 'Tank level (gauging)'}),
  I('LIC-101', 'instrument', '', '', {location: 'shared', name: 'Tank level controller'}),
  I('LSHH-101', 'instrument', '', '', {watches_tag: 'TK-101', name: 'Independent high-high level switch'}),
  I('LY-101', 'instrument', '', '', {watches_tag: 'TK-101', location: 'sis', name: 'Overfill trip logic'})
];
const Lp = (loop_id, tags, type, description) => ({loop_id, tags, type, chapter: type === 'safety' ? '10.3' : '10.2', description});
const loops = [
  Lp('LIC-101', 'LT-101 > LIC-101 > LV-101', 'control', 'Tank filling level control (example)'),
  Lp('TIC-008', 'TT-008 > TIC-008 > TCV-008', 'control', 'Cooler outlet temperature (example)'),
  Lp('UIC-011', 'FT-011 > UIC-011 > FV-012', 'control', 'Anti-surge control by recycle valve (example)'),
  Lp('SIF-101', 'LSHH-101 > LY-101 > XV-101', 'safety', 'Tank overfill trip closes the inlet valve (example)'),
  Lp('SIF-501', 'TT-011 > TSHH-011 > M-501', 'safety', 'Gas compressor high discharge temperature trip (example)'),
  Lp('SIF-601', 'TT-014 > TSH-014 > M-601', 'safety', 'Screw compressor high discharge temperature trip (example)')
];
const sensors = [];
assets.forEach(a => R.needsOf(CAT, a.chapter).filter(n => n.how !== 'data').forEach(n => sensors.push({point_id: a.tag + '-' + n.code, tag: a.tag, sensor: n.label, x_m: 0, y_m: 0, z_m: 0, junction_box: n.how === 'online' ? 'JB-1' : ''})));
const clean = {format: 'plant-cm-project', version: 1, name: 'pid-rules fixture: clean plant (EXAMPLE)', example: true, notes: 'Invented test plant. Passes every rule in modules/pid-rules.js.',
  expect: '', areas: [{area_id: 'A1', name: 'Test area', x_m: 0, y_m: 0, w_m: 50, h_m: 30, level: 0, hazard_zone: '', access: 'walk'}], assets, connections, sensors, lines, inline, loops};

// ---------- one planted defect per rule ----------
const copy = o => JSON.parse(JSON.stringify(o));
const item = (p, t) => p.inline.find(i => i.tag === t);
const drop = (p, t) => { p.inline = p.inline.filter(i => i.tag !== t); };
const line = (p, n) => p.lines.find(l => l.line_no === n);
const loop = (p, id) => p.loops.find(l => l.loop_id === id);
const asset = (p, t) => p.assets.find(a => a.tag === t);
const DEFECTS = {
  relief: ['P-101A discharge relief PSV-003A removed', p => drop(p, 'PSV-003A')],
  isolation: ['LV-101 upstream isolation HV-015A removed', p => drop(p, 'HV-015A')],
  unlinked: ['TT-008 has no watches_tag', p => { item(p, 'TT-008').watches_tag = ''; }],
  sis_final: ['SIF-101 lost its final element XV-101', p => { loop(p, 'SIF-101').tags = 'LSHH-101 > LY-101'; }],
  line_id: ['line 25-CW-013 has no flow direction', p => { line(p, '25-CW-013').flow_direction = ''; }],
  'OP-01': ['PD pump relief PSV-010 moved downstream of block valve HV-010', p => { item(p, 'PSV-010').position = 0.7; }],
  'OP-02': ['screw compressor relief PSV-014 moved downstream of block valve HV-014', p => { item(p, 'PSV-014').position = 0.7; }],
  'OP-03': ['V-502 relief PSV-502 removed (line reliefs sit behind check valves)', p => drop(p, 'PSV-502')],
  'OP-04': ['E-301: tube_rupture note and shell relief PSV-301 removed', p => { asset(p, 'E-301').tube_rupture = ''; drop(p, 'PSV-301'); }],
  'OP-05': ['thermal relief TSV-008 on the heat-traced line removed', p => drop(p, 'TSV-008')],
  'OP-06': ['E-301 shell relief PSV-301 removed; both its lines can be closed', p => drop(p, 'PSV-301')],
  'OP-07': ['manual valve HV-003X put between P-101A and its relief PSV-003A', p => { p.inline.push(I('HV-003X', 'manual_valve', '80-GA-003', 0.05, OPEN)); }],
  'IS-01': ['bleed HV-008C removed from the hazardous line 80-GA-008', p => drop(p, 'HV-008C')],
  'IS-02': ['isolation HV-005B removed from the spare pump\'s minimum-flow line', p => drop(p, 'HV-005B')],
  'IS-03': ['FT-013 downstream isolation HV-013B removed', p => drop(p, 'HV-013B')],
  'IS-04': ['V-502 drain HV-012D removed', p => drop(p, 'HV-012D')],
  'IS-05': ['HV-007 normal position blank', p => { item(p, 'HV-007').normal_position = ''; }],
  'CL-01': ['loop LIC-101 lost its transmitter LT-101', p => { loop(p, 'LIC-101').tags = 'LIC-101 > LV-101'; }],
  'CL-02': ['controller PIC-099 added in no loop', p => { p.inline.push(I('PIC-099', 'instrument', '', '', {location: 'shared', watches_tag: 'V-201', name: 'Orphan pressure controller'})); }],
  'CL-03': ['loop UIC-011 members in the wrong order', p => { loop(p, 'UIC-011').tags = 'UIC-011 > FT-011 > FV-012'; }],
  'CL-04': ['FV-012 fail position blank', p => { item(p, 'FV-012').fail_position = ''; }],
  'CL-05': ['control valve PCV-099 added (isolated, fail position stated) but in no loop', p => { p.inline.push(I('PCV-099', 'control_valve', '80-GA-007', 0.7, {fail_position: 'FC'}), I('HV-099', 'manual_valve', '80-GA-007', 0.9, OPEN)); }],
  'CL-06': ['loop TIC-008 fed by flow transmitter FT-013', p => { loop(p, 'TIC-008').tags = 'FT-013 > TIC-008 > TCV-008'; }],
  'SI-01': ['control loop TIC-008 uses the trip sensor TT-011', p => { loop(p, 'TIC-008').tags = 'TT-011 > TIC-008 > TCV-008'; }],
  'SI-02': ['shutdown valve XV-101 also put in control loop LIC-101', p => { loop(p, 'LIC-101').tags = 'LT-101 > LIC-101 > LV-101 > XV-101'; }],
  'SI-03': ['overfill trip logic LY-101 placed on the shared control display', p => { item(p, 'LY-101').location = 'shared'; }],
  'SI-04': ['safety logic solver SIS-01 (10.3) removed', p => { p.assets = p.assets.filter(a => a.tag !== 'SIS-01'); p.sensors = p.sensors.filter(s => s.tag !== 'SIS-01'); }],
  'SI-05': ['second level transmitter LT-102 added to SIF-101 with no voting stated', p => { p.inline.push(I('LT-102', 'instrument', '', '', {watches_tag: 'TK-101', name: 'Second level transmitter'})); loop(p, 'SIF-101').tags = 'LSHH-101 > LT-102 > LY-101 > XV-101'; }],
  'PC-01': ['minimum-flow line 50-GA-005 of P-101A removed', p => { p.lines = p.lines.filter(l => l.line_no !== '50-GA-005'); p.inline = p.inline.filter(i => i.line_no !== '50-GA-005'); }],
  'PC-02': ['check valve NRV-010 on the PD pump discharge into V-201 removed', p => drop(p, 'NRV-010')],
  'PC-03': ['suction strainer STR-009 of the PD pump removed', p => drop(p, 'STR-009')],
  'PC-04': ['anti-surge loop renamed to plain flow control', p => { const l = loop(p, 'UIC-011'); l.loop_id = 'LOOP-011'; l.description = 'Compressor flow control (example)'; }],
  'PC-05': ['gas compressor temperature trip SIF-501 and TSHH-011 removed', p => { p.loops = p.loops.filter(l => l.loop_id !== 'SIF-501'); drop(p, 'TSHH-011'); }],
  'PC-06': ['cooling-water flow transmitter FT-013 removed', p => drop(p, 'FT-013')],
  'TK-01': ['both level instruments now watch V-201 instead of TK-101', p => { item(p, 'LT-101').watches_tag = 'V-201'; item(p, 'LSHH-101').watches_tag = 'V-201'; }],
  'TK-02': ['overfill trip SIF-101 and LSHH-101 removed', p => { p.loops = p.loops.filter(l => l.loop_id !== 'SIF-101'); drop(p, 'LSHH-101'); drop(p, 'LY-101'); }],
  'TK-03': ['tank vent PVV-101 removed', p => { p.assets = p.assets.filter(a => a.tag !== 'PVV-101'); p.sensors = p.sensors.filter(s => s.tag !== 'PVV-101'); }],
  'TK-04': ['tank vent PVV-101 has no flame arrester', p => { asset(p, 'PVV-101').name = 'Pressure/vacuum vent valve'; }],
  'LN-01': ['line 25-CW-013 has no size', p => { line(p, '25-CW-013').size_DN = ''; }],
  'LN-02': ['line 25-CW-013 has no piping class', p => { line(p, '25-CW-013').line_class = ''; }],
  'LN-03': ['line 25-CW-013 insulation blank', p => { line(p, '25-CW-013').insulation = ''; }],
  'LN-04': ['compressor discharge line 150-NG-011 not insulated', p => { line(p, '150-NG-011').insulation = 'none'; }],
  'MC-01': ['vibration points of the critical compressor K-501 removed', p => { p.sensors = p.sensors.filter(s => !(s.tag === 'K-501' && /^Vibration/.test(s.sensor))); }],
  'MC-02': ['critical compressor K-501 set to monitoring none', p => { asset(p, 'K-501').monitoring = 'none'; }],
  'MC-03': ['flow point of K-501 removed although FT-011 measures its flow', p => { p.sensors = p.sensors.filter(s => !(s.tag === 'K-501' && s.sensor === 'Flow')); }]
};

if (require.main === module) {
  const ids = R.RULES.map(r => r.id);
  const missing = ids.filter(id => !DEFECTS[id]); const extra = Object.keys(DEFECTS).filter(id => ids.indexOf(id) < 0);
  if (missing.length || extra.length) { console.error('Fixture list does not match the rules. Missing: ' + missing.join(', ') + ' Extra: ' + extra.join(', ')); process.exit(1); }
  fs.writeFileSync(path.join(HERE, 'clean.json'), JSON.stringify(clean, null, 1) + '\n');
  ids.forEach(id => {
    const p = copy(clean); DEFECTS[id][1](p);
    p.name = 'pid-rules fixture: ' + id + ' (EXAMPLE)'; p.expect = id; p.notes = 'Planted defect: ' + DEFECTS[id][0] + '.';
    fs.writeFileSync(path.join(HERE, id + '.json'), JSON.stringify(p, null, 1) + '\n');
  });
  console.log('Wrote clean.json and ' + ids.length + ' defect fixtures to ' + HERE);
}
module.exports = {clean, DEFECTS};
