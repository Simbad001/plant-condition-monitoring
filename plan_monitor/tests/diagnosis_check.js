// Tests the simulator, diagnosis and inspection robot taken directly from the prototype page.
// Run: node diagnosis_check.js [path to index.html]
const fs = require('fs'), path = require('path');
const file = process.argv[2] || path.join(__dirname, '../app/index.html');
const src = fs.readFileSync(file, 'utf8').split('\n');
const part = (from, to) => {
  const i = src.findIndex(l => l.startsWith(from)), j = src.findIndex(l => l.startsWith(to));
  if (i < 0 || j < 0) throw new Error('Code marker not found: ' + from);
  return src.slice(i, j).join('\n');
};
const S = new Function(
  part('const V=', 'const PL=') + ';let live={},day=0,bot={i:0,at:null,q:[]},plan;' + part('const rnd', 'const NM') + ';' + part('const num1', 'function parts') + '\n' + part('// ---- from finding', '// ---- real data') +
  `;return{TY,RB,forecast,diagnose,BOT,EX,BX,newBrg,identify,spectra,L,step,look,hop,mark,robotCause,nextDay(){day++},today:()=>day,
    reset(machines,type='wheeled'){live={};day=0;bot={i:0,at:null,q:[]};plan={machines,route:machines.map(m=>m.id),patrol:true,bot:type}}}`)();
const { TY, RB, L, step, look } = S;

// 1. Fixed sensors
let correct = 0, runs = 0, faults = 0, falseAlarms = 0, healthyDays = 0;
for (const [type, t] of Object.entries(TY)) {
  if (RB[type].length !== t.f.length) throw new Error('Robot data missing for ' + type);
  t.f.forEach((fault, i) => {
    faults++;
    for (let r = 0; r < 50; r++) {
      const m = { id: 'x', type }; S.reset([m]); L(m).f = i;
      for (let d = 0; d < fault[2] + 10; d++) step(m);
      const k = look(m); runs++;
      if (k.dg && k.dg.f.length === 1 && k.dg.f[0] === i) correct++;
    }
  });
  for (let r = 0; r < 50; r++) {
    const m = { id: 'h', type }; S.reset([m]); L(m);
    for (let d = 0; d < 365; d++) { step(m); healthyDays++; if (look(m).st) falseAlarms++; }
  }
}
console.log(`${Object.keys(TY).length} machine types, ${faults} faults`);
console.log(`Fixed sensors, correct diagnoses: ${correct} of ${runs}`);
console.log(`Fixed sensors, false alarms: ${falseAlarms} in ${healthyDays} healthy machine-days`);

// 2. Robot only: 20 machines without fixed sensors, 2 stops per day, one fault
const seen = [], missed = [], mixed = [];
for (const [type, t] of Object.entries(TY)) t.f.forEach((fault, i) => {
  let found = 0, named = 0;
  for (let r = 0; r < 20; r++) {
    const ms = Array.from({ length: 20 }, (_, n) => ({ id: 'm' + n, type, fixed: false })), bad = ms[7];
    S.reset(ms); L(bad).f = i;
    for (let d = 0; d < 120; d++) { S.nextDay(); ms.forEach(step); S.hop(); S.hop(); ms.forEach(S.mark); }
    if (ms.some(m => m !== bad && L(m).max)) throw new Error('Robot false alarm: ' + type);
    if (L(bad).hits > 1) { found++; if (S.robotCause(bad)[0]?.i === i) named++; }
  }
  (found === 20 ? seen : found ? mixed : missed).push(`${t.n}: ${fault[0]}${found && named < found ? ` (cause named in ${named} of ${found})` : ''}`);
});
console.log(`Robot, faults confirmed: ${seen.length} of ${faults}, no false alarm on healthy machines`);
if (mixed.length) console.log('Sometimes found:', mixed.join('; '));
console.log('Not visible to the robot:', missed.join('; '));
console.log('Cause not always clear:', seen.filter(x => x.includes('(cause')).join('; ') || 'none');
// 3. Inspection robot types: which faults can each one confirm? 10 machines, 4 stops per day, 5 runs per fault
for (const [bk, b] of Object.entries(S.BOT)) {
  let ok = 0, all = 0; const wall = [];
  for (const [type, t] of Object.entries(TY)) t.f.forEach((fault, i) => {
    all++; let found = 0;
    for (let r = 0; r < 5; r++) {
      const ms = Array.from({ length: 10 }, (_, n) => ({ id: 'm' + n, type, fixed: false })), bad = ms[4];
      S.reset(ms, bk); L(bad).f = i;
      for (let d = 0; d < 120; d++) { S.nextDay(); ms.forEach(step); for (let h = 0; h < 4; h++) S.hop(); ms.forEach(S.mark); }
      if (ms.some(m => m !== bad && L(m).max)) throw new Error('False alarm: ' + bk + ' ' + type);
      if (L(bad).hits > 1) { found++; if (L(bad).ins.th >= 8) wall.push(1); }
    }
    if (found === 5) ok++;
  });
  console.log(`${b.n}: confirms ${ok} of ${all} faults${wall.length ? ', including tank corrosion by wall thickness' : ''}`);
}
// 4. Which bearing? Every bearing and kind of damage of every rotating machine, 20 runs each at 80% severity or more
{
  const run = known => { let ok = 0, place = 0, all = 0, wrong = {}; for (const [type, X] of Object.entries(S.BX)) { const fi = TY[type].f.findIndex(f => f[0] === 'Bearing wear');
    X.forEach((_, b) => ['outer', 'inner', 'ball'].forEach(k => { for (let r = 0; r < 20; r++) {
      const m = { id: 'x', type, spec: known ? S.EX[type] : {}, brg: S.newBrg(type, known) }; S.reset([m]); Object.assign(L(m), { f: fi, b, r: k }); for (let d = 0; d < TY[type].f[fi][2] * .8; d++) step(m);
      const id = S.identify(m, S.spectra(m)); all++; if (id.i === b) place++; if (id.i === b && id.k === k) ok++; else wrong[type + ' ' + b + ' ' + k] = (wrong[type + ' ' + b + ' ' + k] || 0) + 1; } })); }
    return { ok, place, all, wrong }; };
  const a = run(true), u = run(false); console.log(`Bearing data complete: bearing and damage correct in ${a.ok} of ${a.all}`, a.wrong); console.log(`Bearing data unknown: position correct in ${u.place} of ${u.all}, damage named in ${u.ok}`);
  let fa = 0, n = 0; for (const type of Object.keys(S.BX)) for (let r = 0; r < 500; r++) { const m = { id: 'h', type, spec: S.EX[type], brg: S.newBrg(type, true) }; S.reset([m]); L(m); n++; if (S.identify(m, S.spectra(m)).i != null) fa++; } console.log(`Healthy machines with a bearing wrongly reported: ${fa} of ${n}`);
}
// 5. Diagnosis under real operating conditions
{
  const pick = a => a[Math.random() * a.length | 0], types = Object.keys(TY), same = (a, b) => a.length === b.length && a.every(x => b.includes(x));
  // speed, load and stops change every few days on healthy machines
  let fa = 0, days = 0, byType = {};
  for (const type of types) for (let r = 0; r < 50; r++) { const m = { id: 'h', type }; S.reset([m]); const l = L(m);
    for (let d = 0; d < 365; d++) { if (Math.random() < .2) { l.on = Math.random() < .8 ? 1 : 0; l.sp = .5 + Math.random() * .6; l.ld = .4 + Math.random() * .7; } step(m); days++; if (look(m).st) { fa++; byType[type] = (byType[type] || 0) + 1; } } }
  console.log(`Changing speed, load and stops, false alarms: ${fa} in ${days} healthy machine-days`, byType);
  // one fault at changing speed and load
  let ok = 0, amb = 0, wrong = 0, unk = 0, none = 0, n = 0; const bad = {};
  for (const type of types) TY[type].f.forEach((f, i) => { for (let r = 0; r < 50; r++) { const m = { id: 'x', type }; S.reset([m]); const l = L(m); l.f = i;
    for (let d = 0; d < f[2] + 10; d++) { if (Math.random() < .2) { l.sp = .5 + Math.random() * .6; l.ld = .4 + Math.random() * .7; } step(m); }
    const g = look(m).dg; n++; if (!g) none++; else if (same(g.f, [i])) { ok++; if (g.alt.length) amb++; } else { g.kind === 'unknown' ? unk++ : wrong++; bad[f[0] + ' (' + type + ')'] = (bad[f[0] + ' (' + type + ')'] || 0) + 1; } } });
  console.log(`One fault at changing speed and load: ${ok} of ${n} named (${amb} with a second possibility), ${unk} "unknown", ${wrong} wrong, ${none} missed`, bad);
  // two faults at once
  let o2 = 0, inc = 0, u2 = 0, w2 = 0, n2 = 0;
  for (const type of types) TY[type].f.forEach((_, a) => TY[type].f.forEach((_, b) => { if (b <= a) return; for (let r = 0; r < 50; r++) { const m = { id: 'x', type }; S.reset([m]); Object.assign(L(m), { f: a, f2: b }); for (let d = 0; d < 90; d++) step(m);
    const g = look(m).dg; n2++; if (g && same(g.f, [a, b])) o2++; else if (g && g.kind === 'unknown') u2++; else if (g && [g.f, ...g.alt].some(x => same(x, [a, b]))) inc++; else w2++; } }));
  console.log(`Two faults at once: ${o2} of ${n2} both named first, ${inc} listed as a possibility, ${u2} "unknown", ${w2} wrong or only one named`);
  // a fault the monitor does not know: each fault is removed from its list in turn
  let un = 0, mis = 0, hedged = 0, nm = 0, n3 = 0; const D = S.diagnose;
  for (const type of types) TY[type].f.forEach((f, i) => { for (let r = 0; r < 50; r++) { const m = { id: 'x', type }; S.reset([m]); L(m).f = i; D.skip = [i]; for (let d = 0; d < f[2] + 10; d++) step(m); const g = look(m).dg; n3++; if (!g) nm++; else if (g.kind === 'unknown') un++; else if (g.alt.length) hedged++; else mis++; } }); D.skip = null;
  console.log(`Fault missing from the list: ${un} of ${n3} "unknown", ${hedged} uncertain, ${mis} given a wrong name, ${nm} not seen`);
  // stopped machines and signals that move in the harmless direction
  let so = 0; for (const type of types) for (let r = 0; r < 50; r++) { const m = { id: 'x', type }; S.reset([m]); L(m).on = 0; for (let d = 0; d < 30; d++) { step(m); if (look(m).st) so++; } } console.log(`Stopped healthy machines, false alarms: ${so}`);
  { const m = { id: 'x', type: 'pump' }; S.reset([m]); const l = L(m); for (let d = 0; d < 6; d++) { step(m); l.h[0][l.h[0].length - 1] *= .6; } const k = look(m); console.log(`Vibration 40% lower than normal: state ${k.st}, reported as a reading to check: ${k.odd.includes(0)}`); }
}
// 6. Naming the fault on the first day of a warning, and bearings at other speeds
{
  let ok = 0, amb = 0, unk = 0, wrong = 0, n = 0;
  for (const [type, t] of Object.entries(TY)) t.f.forEach((f, i) => { for (let r = 0; r < 50; r++) { const m = { id: 'x', type }; S.reset([m]); L(m).f = i; let k; for (let d = 0; d < 200; d++) { step(m); k = look(m); if (k.st) break; } const g = k.dg; n++; if (!g) continue; if (g.kind === 'unknown') unk++; else if (g.f.length === 1 && g.f[0] === i && !g.alt.length) ok++; else if ([g.f, ...g.alt].some(x => x.length === 1 && x[0] === i)) amb++; else wrong++; } });
  console.log(`On the first warning day: ${ok} of ${n} named, ${amb} listed as one of several, ${unk} "unknown", ${wrong} wrong`);
  let b1 = 0, pl = 0, all = 0; for (const [type, X] of Object.entries(S.BX)) { const fi = TY[type].f.findIndex(f => f[0] === 'Bearing wear'); X.forEach((_, b) => ['outer', 'inner', 'ball'].forEach(k => { for (let r = 0; r < 20; r++) { const m = { id: 'x', type, spec: S.EX[type], brg: S.newBrg(type, true) }; S.reset([m]); Object.assign(L(m), { f: fi, b, r: k, sp: .5 + Math.random() * .6 }); for (let d = 0; d < TY[type].f[fi][2] * .8; d++) step(m); const id = S.identify(m, S.spectra(m)); all++; if (id.i === b) pl++; if (id.i === b && id.k === k) b1++; } })); }
  console.log(`Bearings at 50 to 110% speed, real speed up to 1% off: bearing ${pl} of ${all}, bearing and damage ${b1} of ${all}`);
}
/* n3 marker */
// 7. Early signs and forecast
{
  let ed = 0, dd = 0; for (const type of Object.keys(TY)) for (let r = 0; r < 50; r++) { const m = { id: 'h', type }; S.reset([m]); L(m); for (let d = 0; d < 365; d++) { step(m); dd++; if (look(m).early.length) ed++; } }
  const lead = []; let n = 0, seen = 0, fc = 0, inside = 0, none = 0;
  for (const [type, t] of Object.entries(TY)) t.f.forEach((f, i) => { for (let r = 0; r < 20; r++) { const m = { id: 'x', type }; S.reset([m]); L(m).f = i; let e = null, w = null, a = null, F = null; for (let d = 0; d < 200 && a == null; d++) { step(m); const k = look(m); if (e == null && k.early.length) e = d; if (k.st && w == null) { w = d; } if (w != null && F == null && k.st === 1) { k.ss = k.st; const q = S.forecast(m, k); if (q && !q.none) F = [d, q]; } if (k.st === 2) a = d; } n++; if (w != null && e != null && e < w) { seen++; lead.push((w - e) / f[2]); } if (a != null && F) { fc++; const x = a - F[0]; if (x >= F[1].lo * .8 - 1 && (F[1].hi == null || x <= F[1].hi * 1.2 + 1)) inside++; } else if (a != null) none++; } });
  lead.sort((a, b) => a - b); console.log(`Early sign, healthy machines: ${ed} of ${dd} machine-days; seen before the warning in ${seen} of ${n} faults, median lead ${(lead[lead.length >> 1] * 100).toFixed(0)}% of the fault's growth time`);
  console.log(`Forecast of the alarm date on the first possible warning day: actual date in or near the range in ${inside} of ${fc}, no forecast in ${none}`);
}
/* n4 marker */
// 8. Ideas from cm_engine: one-day spikes and stuck sensors
{
  const run = (type, f, days) => { const m = { id: 'x', type }; S.reset([m]); const l = L(m); let hit = 0, name = 0, stuck = 0; for (let d = 0; d < days; d++) { step(m); f(l, d); const k = look(m); if (k.st) hit++; if (k.dg) name++; if (k.stuck?.length) stuck++; } return { hit, name, stuck }; };
  let sp = 0, n = 0, st = 0, sn = 0, det = 0; for (const [type, t] of Object.entries(TY)) for (let i = 0; i < t.s.length; i++) for (let r = 0; r < 10; r++) {
    n++; if (run(type, (l, d) => { if (d === 20) l.h[i][l.h[i].length - 1] = t.s[i][2] * (/^(Eff|Flow|U-val|Wall|Batt)/.test(t.s[i][0]) ? .3 : t.s[i][3] ** 6); }, 40).hit) sp++;
    const q = run(type, (l, d) => { if (d >= 20) l.h[i][l.h[i].length - 1] = t.s[i][2] * (/^(Eff|Flow|U-val|Wall|Batt)/.test(t.s[i][0]) ? 1 / t.s[i][3] ** 3 : t.s[i][3] ** 3); }, 40); st += q.hit; sn += 20; if (q.stuck >= 17) det++; }
  console.log(`One-day spike, false alarms: ${sp} of ${n} signals. Stuck sensor at a bad value: recognised in ${det} of ${n}, wrongly judged on ${st} of ${sn} days`);
}
process.exit(correct / runs > 0.99 && falseAlarms / healthyDays < 0.0001 ? 0 : 1);
