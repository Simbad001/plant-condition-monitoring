// Tests for modules/pid-rules.js (P&ID design checks, 27 Dec). Run:  node run_rules_tests.js   (from this folder; no packages)
// 1. rule table complete (id, group, what, why, severity, source, "example rule, verify")
// 2. helpers agree with the planner core in index.html (ISA tag reading, criticality, catalogue needs)
// 3. the 5 old rules give exactly the old 7 findings on ../example (and the same as CORE.PID.checks)
// 4. clean fixture: no findings; each defect fixture: its rule fires
// 5. findings of the new rules on ../example, each with an explanation
// Writes rules_results.json (findings per rule) for rules_check.py (independent Python version) to compare.
'use strict';
const fs = require('fs');
const path = require('path');
const HERE = __dirname;
const html = fs.readFileSync(path.join(HERE, '..', 'index.html'), 'utf8');
const CORE = new Function(html.split('// ==CORE START==')[1].split('// ==CORE END==')[0] + '\nreturn CORE;')();
const embedded = id => { const a = '<script id="' + id + '" type="application/json">'; const i = html.indexOf(a) + a.length; return JSON.parse(html.slice(i, html.indexOf('</script>', i))); };
const CAT = embedded('catalogue-data');
const R = require(path.join(HERE, '..', 'modules', 'pid-rules.js'));
const FIX = path.join(HERE, 'fixtures', 'pid-rules');
const EXDIR = path.join(HERE, '..', '..', 'example');

let pass = 0, fail = 0;
function ok(cond, name, extra) { if (cond) pass++; else { fail++; console.log('FAIL:', name, extra !== undefined ? JSON.stringify(extra).slice(0, 600) : ''); } }
const same = (a, b) => JSON.stringify(a) === JSON.stringify(b);
const tagsBy = res => { const o = {}; res.rules.forEach(r => { o[r.id] = r.findings.map(f => f.tag); }); return o; };

// ---------- 1. rule table ----------
const ids = R.RULES.map(r => r.id);
ok(new Set(ids).size === ids.length, 'rule ids are unique');
ok(R.RULES.every(r => r.id && r.group && r.title && r.what && r.why && ['high', 'medium', 'low'].indexOf(r.severity) >= 0 && r.source && r.verify === 'example rule, verify' && typeof r.check === 'function'),
  'every rule has id, group, title, what, why, severity, source, verify = "example rule, verify" and check()');
const NEW = R.RULES.filter(r => R.LEGACY.indexOf(r.id) < 0);
ok(NEW.length >= 30 && NEW.length <= 40, 'between 30 and 40 new rules', NEW.length);
const groups = Array.from(new Set(NEW.map(r => r.group)));
ok(['overpressure', 'isolation', 'control loops', 'safety functions', 'pumps and compressors', 'tanks', 'lines', 'monitoring coverage'].every(g => groups.indexOf(g) >= 0), 'all 8 asked groups present', groups);
ok(R.RULES.every(r => !/http/.test(r.source) || /paid, link only/.test(r.source)), 'links appear only for paid standards (free sources are local files)');

// ---------- 2. helpers = planner core ----------
const EX = CORE.normalizeProject(embedded('example-data'));
const disk = CORE.normalizeProject(CORE.csvsToProject(['areas', 'assets', 'connections', 'sensors', 'lines', 'inline', 'loops']
  .map(t => ({name: t + '.csv', text: fs.readFileSync(path.join(EXDIR, t + '.csv'), 'utf8')})), CORE.normalizeProject({})).project);
const fixtureFiles = fs.readdirSync(FIX).filter(f => /\.json$/.test(f)).sort();
const fixtures = fixtureFiles.map(f => ({file: f, raw: JSON.parse(fs.readFileSync(path.join(FIX, f), 'utf8'))}));
const allTags = new Set();
[EX].concat(fixtures.map(x => x.raw)).forEach(p => { (p.assets || []).forEach(a => allTags.add(a.tag)); (p.inline || []).forEach(i => allTags.add(i.tag)); (p.loops || []).forEach(l => R.loopTags(l).forEach(t => allTags.add(t))); });
const tagDiff = Array.from(allTags).filter(t => { const a = R.classifyTag(t), b = CORE.PID.classifyTag(t); return (a ? a.kind + '/' + a.role : '') !== (b ? b.kind + '/' + b.role : ''); });
ok(tagDiff.length === 0, 'ISA tag reading = CORE.PID.classifyTag on all ' + allTags.size + ' tags of the example and fixtures', tagDiff);
ok(same(R.criticality(EX).map(c => [c.tag, c.score]), CORE.criticality(EX).map(c => [c.tag, c.score])), 'criticality = CORE.criticality on the example');
const fxClean = CORE.normalizeProject(fixtures.find(x => x.file === 'clean.json').raw);
ok(same(R.criticality(fxClean).map(c => [c.tag, c.score]), CORE.criticality(fxClean).map(c => [c.tag, c.score])), 'criticality = CORE.criticality on the clean fixture');
const idx = CORE.indexCatalogue(CAT);
const needDiff = CAT.chapters.map(c => c[0]).filter(ch => !same(R.needsOf(CAT, ch).map(n => n.code), CORE.chapterNeeds(idx, ch).map(n => n.code)));
ok(needDiff.length === 0, 'catalogue needs = CORE.chapterNeeds for all ' + CAT.chapters.length + ' chapters', needDiff);

// ---------- 3. old 5 rules unchanged ----------
const OLD7 = {relief: ['P-101A', 'P-101B'], isolation: ['FCV-109'], unlinked: ['AT-105'], sis_final: ['SIF-602'], line_id: ['CW-110', 'line 16']};
const resEx = R.run(EX, {catalogue: CAT}), resDisk = R.run(disk, {catalogue: CAT});
const legacyOf = res => { const o = {}; R.LEGACY.forEach(id => { o[id] = res.rules.find(r => r.id === id).findings.map(f => f.tag); }); return o; };
ok(same(legacyOf(resDisk), OLD7), 'old 5 rules on ../example CSVs: the same 7 findings', legacyOf(resDisk));
ok(same(legacyOf(resEx), OLD7), 'old 5 rules on the embedded example: the same 7 findings');
const core5 = CORE.PID.checks(disk);
ok(same(core5.rules.map(r => [r.id, r.findings.map(f => [f.tag, f.text])]), R.LEGACY.map(id => [id, resDisk.rules.find(r => r.id === id).findings.map(f => [f.tag, f.text])])),
  'old 5 rules: same tags AND texts as CORE.PID.checks in index.html');
ok(same(tagsBy(resEx), tagsBy(resDisk)), 'all rules: embedded example = example CSV files');
ok(resEx.rules.every(r => !r.skipped), 'no rule skipped or crashed on the example', resEx.rules.filter(r => r.skipped).map(r => r.id + ': ' + r.skipped));
ok(resEx.rules.every(r => r.findings.every(f => f.rule === r.id && f.tag && f.text && f.fix)), 'every finding has rule, tag, text and fix');

// ---------- 4. fixtures ----------
const fxRes = {};
fixtures.forEach(x => { fxRes[x.file] = R.run(CORE.normalizeProject(x.raw), {catalogue: CAT}); });
ok(fxRes['clean.json'].total === 0, 'clean fixture: no findings from any of the ' + R.RULES.length + ' rules', fxRes['clean.json'].rules.filter(r => r.findings.length).map(r => r.id));
ok(fxRes['clean.json'].rules.every(r => !r.skipped), 'clean fixture: no rule skipped');
const side = [];
R.RULES.forEach(r => {
  const f = r.id + '.json'; const res = fxRes[f];
  ok(!!res && fixtures.find(x => x.file === f).raw.expect === r.id, 'fixture ' + f + ' exists and names its rule');
  if (!res) return;
  ok(res.rules.find(q => q.id === r.id).findings.length > 0, 'rule ' + r.id + ' fires on its planted defect (' + fixtures.find(x => x.file === f).raw.notes + ')');
  const others = res.rules.filter(q => q.id !== r.id && q.findings.length).map(q => q.id);
  if (others.length) side.push(r.id + ' -> also ' + others.join(', '));
});
// no catalogue: the monitoring rules say so instead of passing silently
const noCat = R.run(EX);
ok(noCat.rules.filter(r => r.id.indexOf('MC-') === 0).every(r => r.skipped === 'no catalogue given' && !r.findings.length), 'without a catalogue the MC rules are marked skipped');
// old project without P&ID tables: nothing crashes, line rules find nothing
const oldP = CORE.normalizeProject(JSON.parse(fs.readFileSync(path.join(HERE, 'fixtures', 'old-v1', 'example-project.json'), 'utf8')));
const resOld = R.run(oldP, {catalogue: CAT});
ok(resOld.rules.every(r => !r.skipped), 'old v1 project (no P&ID tables): no rule crashes');
ok(resOld.rules.filter(r => /^(OP|IS|LN|PC-0[1236])/.test(r.id)).every(r => !r.findings.length), 'old v1 project: line-based rules find nothing (no lines drawn)');
// the runner does not change the project
const before = JSON.stringify(EX); R.run(EX, {catalogue: CAT}); ok(JSON.stringify(EX) === before, 'run() does not change the project');

// ---------- 5. new findings on the example, explained ----------
const EXPLAIN = {
  'IS-02|CP-601': 'TRUE GAP of the example: both compressors feed receiver R-601, but IA-601 has no isolation valve, so CP-601 cannot be opened while CP-602 runs.',
  'IS-02|CP-602': 'TRUE GAP: same for CP-602 (IA-602), and its cooling line CW-110 has no valve at all (CW-110 is also the planted no-direction line).',
  'IS-03|FT-109': 'SAME ROOT CAUSE as the planted FCV-109 defect: CW-109 has no isolation downstream, so the flow meter cannot be removed either.',
  'IS-04|FS-101': 'TRUE GAP: the example draws no drains at all; a basket strainer must be drained before the basket is lifted.',
  'IS-04|R-601': 'TRUE GAP: HSG39 para 35 asks for a drain on every air receiver; none is drawn.',
  'IS-04|AF-601': 'TRUE GAP: a coalescing filter collects condensate and needs a (usually automatic) drain; none is drawn.',
  'CL-04|FCV-109': 'INFORMATION GAP: the example tables have no fail_position column, so no fail position is stated for any actuated valve.',
  'CL-04|LV-401': 'INFORMATION GAP: as above.',
  'CL-04|XV-201': 'INFORMATION GAP: as above (XV = actuated on/off valve).',
  'CL-04|TCV-201': 'INFORMATION GAP: as above.',
  'SI-04|SIF-601': 'TRUE GAP: the example has two safety loops but no 10.3 safety system machine, so proof tests and bypasses are not on the monitoring plan.',
  'PC-01|P-101A': 'TRUE GAP: XV-201 and TCV-201 are in series in the main return; if either closes, only the two DN50 compressor cooling branches stay open, far below the flow of a 75 kW pump, and no minimum-flow line exists.',
  'PC-01|P-101B': 'TRUE GAP: as for P-101A.',
  'PC-05|CP-602': 'TRUE GAP: compressor 1 has a discharge temperature trip (SIF-601), compressor 2 has none.',
  'PC-06|CP-602': 'TRUE GAP: compressor 1 has cooling-water flow FT-109, compressor 2 has nothing on CW-110.'
};
const newFind = [];
resDisk.rules.filter(r => R.LEGACY.indexOf(r.id) < 0).forEach(r => r.findings.forEach(f => newFind.push({rule: r.id, tag: f.tag, text: f.text, why: EXPLAIN[r.id + '|' + f.tag] || 'NOT EXPLAINED'})));
ok(newFind.every(f => f.why !== 'NOT EXPLAINED'), 'every new finding on the example is explained', newFind.filter(f => f.why === 'NOT EXPLAINED').map(f => f.rule + ' ' + f.tag));
ok(Object.keys(EXPLAIN).every(k => newFind.some(f => f.rule + '|' + f.tag === k)), 'every explained finding still occurs (no stale explanation)');

// ---------- output ----------
const out = {rules: R.RULES.length, new_rules: NEW.length, example: tagsBy(resDisk), example_total: resDisk.total, fixtures: {}};
Object.keys(fxRes).forEach(f => { out.fixtures[f] = tagsBy(fxRes[f]); });
fs.writeFileSync(path.join(HERE, 'rules_results.json'), JSON.stringify(out, null, 1) + '\n');

console.log('\nRules: ' + R.RULES.length + ' (' + R.LEGACY.length + ' old + ' + NEW.length + ' new) in ' + (groups.length + 1) + ' groups.');
console.log('Example: ' + resDisk.total + ' findings (old 5 rules: 7, new rules: ' + newFind.length + ').');
newFind.forEach(f => console.log('  ' + f.rule + ' ' + f.tag + ': ' + f.text + '\n      -> ' + f.why));
console.log('Defect fixtures where other rules also fire (expected knock-on effects):');
side.forEach(s => console.log('  ' + s));
console.log('\n' + pass + ' passed, ' + fail + ' failed');
process.exitCode = fail ? 1 : 0;
