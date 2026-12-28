// P&ID design checks for the plant layout planner (27 Dec, stage 2).
// EXAMPLE RULES, VERIFY. These are simple checks on the drawing data. They are not a HAZOP, not a design review and not a
// standard. Each rule names a free source that explains WHY the point matters; the rule itself (what exactly counts as
// "found") is our own simplification and must be checked by an engineer before anyone relies on it.
//
// Plain JavaScript, no packages. Browser: window.PCM_RULES. Node: module.exports.
// Input: a planner project (the normalised P object: assets, connections, sensors, lines, inline, loops).
// Optional second argument ctx = {catalogue: <the #catalogue-data JSON>, critical_share: 1/3}.
// Output of run(): {rules: [{id, group, title, what, why, severity, source, verify, skipped, findings: [{rule, tag, text, fix}]}], total}
// The output keeps the shape the P&ID tab already shows (rule.title, rule.findings, finding.tag, finding.text).
(function (root) {
'use strict';

// ---------- small helpers ----------
const str = v => (v === undefined || v === null) ? '' : String(v).trim();
const low = v => str(v).toLowerCase();
const chOf = a => str(a && a.chapter);
const fam = ch => parseInt(ch, 10);
function loopTags(l) { return str(l && l.tags).split(/\s*(?:->|>|;|,|\s)\s*/).map(t => t.trim()).filter(Boolean); }
const lineName = (l, i) => l.line_no || ('line ' + (i + 1)); // same tag form as the old line_id rule, so the P&ID tab can jump to it

// ---------- ISA 5.1 tag reading (same tables and logic as CORE.PID.classifyTag in index.html; the tests compare both) ----------
const ISA_FIRST = {A: 'analysis', B: 'burner / flame', C: 'conductivity', D: 'density', E: 'voltage', F: 'flow', G: 'gauging / position', H: 'hand', I: 'current', J: 'power',
  K: 'time', L: 'level', M: 'moisture', N: 'user choice', O: 'user choice', P: 'pressure', Q: 'quantity', R: 'radiation', S: 'speed', T: 'temperature', U: 'multivariable',
  V: 'vibration', W: 'weight / force', X: 'unclassified', Y: 'event / state', Z: 'position'};
const ISA_MOD = {D: 'differential', F: 'ratio', Q: 'total', S: 'safety', K: 'rate of change', J: 'scan'};
const ISA_FUNC = {A: 'alarm', B: 'user choice', C: 'controller', E: 'sensor element', G: 'gauge / glass', H: 'high', I: 'indicator', K: 'control station', L: 'low', M: 'middle',
  N: 'user choice', O: 'orifice', P: 'test point', R: 'recorder', S: 'switch', T: 'transmitter', U: 'multifunction', V: 'valve', W: 'well', X: 'unclassified', Y: 'relay / compute', Z: 'final element driver'};
const EQUIP_PREFIX = {P: '1.1', PU: '1.1', K: '1.6', CP: '1.6', COMP: '1.6', B: '1.3', BL: '1.3', FAN: '1.3', AG: '1.9', MX: '1.9', E: '4.1', HX: '4.1', HE: '4.1', AC: '4.3',
  CT: '4.4', H: '4.6', V: '5.1', D: '5.1', R: '5.3', T: '5.2', TK: '5.2', F: '5.4', FL: '5.4', M: '2.1', MOT: '2.1', GB: '3.3', TR: '9.1', VFD: '9.3', SWG: '9.2', PLC: '10.2',
  AF: '5.4', FS: '5.4', TCV: '6.2', XV: '6.3', PSV: '6.4', AIR: '6.6', C: '3.6'};
function splitTag(tag) {
  const m = str(tag).toUpperCase().match(/^([A-Z]{1,6})[-_ ]?(\d{1,5})([A-Z]{0,2})$/);
  return m ? {letters: m[1], number: m[2], suffix: m[3]} : null;
}
function isaParts(L) {
  if (!L || L.length < 2 || !ISA_FIRST[L[0]]) return null;
  let i = 1; const mods = [];
  if (L.length > 2 && ISA_MOD[L[1]] && !(L[1] === 'S' && /^[HL]+$/.test(L.slice(2)))) { mods.push(L[1]); i = 2; }
  const fn = L.slice(i).split('');
  if (!fn.length || !fn.every(c => ISA_FUNC[c])) return null;
  return {first: L[0], mods, fn};
}
function classifyTag(tag) {
  const s = splitTag(tag); if (!s) return null;
  const L = s.letters;
  if (/^(NRV|CHV|CKV|NR)$/.test(L)) return {kind: 'check_valve', chapter: '6.3', role: 'final'};
  if (/^(PSV|PRV|TSV|SRV|RV|PSE|TRV)$/.test(L)) return {kind: 'relief_valve', chapter: '6.4', role: 'final'};
  if (/^(XV|SDV|ESDV|BDV|UV|HCV_ONOFF)$/.test(L)) return {kind: 'onoff_valve', chapter: '6.3', role: 'final'};
  if (/^(HV|BV|GV)$/.test(L)) return {kind: 'manual_valve', chapter: '6.3', role: 'final'};
  if (/^(STR|STN|FLT|YS)$/.test(L)) return {kind: 'strainer', chapter: '5.4', role: 'equipment'};
  if (/^[ADFLPTSWH]D?C?V$/.test(L) && L !== 'HV') return {kind: 'control_valve', chapter: '6.2', role: 'final'};
  const ip = isaParts(L);
  if (ip && L.length >= 2 && !EQUIP_PREFIX[L]) {
    const f = ip.fn.join('');
    let role = 'indicator';
    if (/C/.test(f)) role = 'controller';
    else if (/^S/.test(f)) role = 'switch';
    else if (/T|E/.test(f)) role = 'sensor';
    else if (/Y/.test(f)) role = 'logic';
    else if (/Z/.test(f)) role = 'final';
    return {kind: 'instrument', chapter: '10.1', role, first: ip.first, fn: f};
  }
  if (EQUIP_PREFIX[L]) {
    const ch = EQUIP_PREFIX[L];
    if (ch === '6.2') return {kind: 'control_valve', chapter: ch, role: 'final'};
    if (ch === '6.3') return {kind: 'onoff_valve', chapter: ch, role: 'final'};
    if (ch === '6.4') return {kind: 'relief_valve', chapter: ch, role: 'final'};
    if (ch === '10.1') return {kind: 'instrument', chapter: ch, role: 'sensor'};
    return {kind: 'equipment', chapter: ch, role: 'equipment'};
  }
  if (ip) return {kind: 'instrument', chapter: '10.1', role: 'indicator', first: ip.first, fn: ip.fn.join('')};
  return null;
}
const firstLetter = tag => { const s = splitTag(tag); return s ? s.letters[0] : ''; };

// ---------- word lists (our own, EXAMPLE; extend for a real plant) ----------
const RE = {
  gas: /\b(air|gas|steam|vapou?r|nitrogen|n2|oxygen|o2|hydrogen|h2|ia|pa|flue|co2|argon)\b/i,
  hot: /steam|condensate|\bhot\b|thermal oil|heat transfer|hot oil/i,
  hazardous: /flammable|hydrocarbon|gasoline|petrol|diesel|naphtha|fuel|solvent|methanol|ethanol|acetone|toluene|benzene|hexane|propane|butane|\blpg\b|natural gas|hydrogen|ammonia|chlorine|\bh2s\b|sulphide|sulfide|\bacid\b|caustic|toxic|hot oil|thermal oil|steam/i,
  lowFlash: /gasoline|petrol|naphtha|solvent|methanol|ethanol|acetone|toluene|benzene|hexane|crude|flash ?point ?< ?23|flammable/i,
  traced: /trac|electric(al)? heat|\bET\b|\bST\b|jacket/i,
  lockedOpen: /locked[ -]?open|\bLO\b|car[ -]?seal(ed)?[ -]?open|\bCSO\b/i,
  failPos: /fail[ -]?(open|closed?|last|safe|in place|as[ -]is|position)|\bF[OCL]\b|\bFAI\b|\bFLI\b/i,
  drain: /drain|bleed|blow ?down|\bVD\b|\bDV\b|steam trap|auto[ -]?drain/i,
  bleed: /bleed|vent|drain/i,
  vent: /vent|\bPVV\b|breather|flame arrest|conservation/i,
  arrester: /flame[ -]?arrest|\bFA\b|arrestor|arrester/i,
  minflow: /min(imum)?[ -]?flow|recirc|kick[ -]?back|spill[ -]?back|\bARC\b/i,
  surge: /surge|\bUIC\b|recycle|blow[ -]?off|anti[ -]?surge/i,
  voting: /\b[1-3]oo[1-3]\b|vot(e|ing)|redundan/i,
  dbb: /\bDBB\b|double block|spade|blind|spectacle|positive isolation|removable spool/i,
  stated: /\S/
};
const field = (o, k) => str(o && o[k]);
const textOf = o => [o && o.name, o && o.type_variant, o && o.description, o && o.normal_position, o && o.tag].map(str).join(' ');

// ---------- chapters ----------
const CH = {
  centrifugalPump: ['1.1'], pdPump: ['1.2'], pumps: ['1.1', '1.2'],
  compressors: ['1.5', '1.6', '1.7'], pdCompressors: ['1.6', '1.7'], centrifugalCompressor: ['1.5'],
  rotating: ['1.1', '1.2', '1.5', '1.6', '1.7', '1.8'],
  exchangers: ['4.1', '4.2'], shellTube: ['4.1'],
  vessels: ['5.1', '5.3'], tank: ['5.2'], drainNeeded: ['5.1', '5.2', '5.3', '5.4'],
  maintainable: ['1.1', '1.2', '1.5', '1.6', '1.7', '1.8', '4.1', '4.2', '4.3', '5.1', '5.2', '5.3', '5.4'],
  final: ['6.2', '6.3', '6.4', '9.2', '9.3']
};
const isIn = (a, list) => !!a && list.indexOf(chOf(a)) >= 0;

// ---------- project index ----------
function build(p, ctx) {
  const assets = p.assets || [], lines = p.lines || [], inline = p.inline || [], loops = p.loops || [], connections = p.connections || [], sensors = p.sensors || [];
  const A = new Map(assets.map(a => [a.tag, a]));
  const I = new Map(inline.map(i => [i.tag, i]));
  const L = new Map(); lines.forEach(l => { if (l.line_no) L.set(l.line_no, l); });
  const dir = l => str(l.flow_direction);
  const ends = l => dir(l) === 'reverse' ? {up: l.to_tag, down: l.from_tag} : {up: l.from_tag, down: l.to_tag};
  const pos = i => { const n = Number(i.position); return i.position === '' || i.position === undefined || !isFinite(n) ? 0.5 : n; };
  const upPos = (l, q) => dir(l) === 'reverse' ? 1 - q : q;
  const touching = t => lines.filter(l => l.from_tag === t || l.to_tag === t);
  const outLines = t => lines.filter(l => ends(l).up === t || (dir(l) === 'both' && (l.from_tag === t || l.to_tag === t)));
  const inLines = t => lines.filter(l => ends(l).down === t || (dir(l) === 'both' && (l.from_tag === t || l.to_tag === t)));
  const far = (l, t) => l.from_tag === t ? l.to_tag : l.from_tag;
  const itemsOn = l => l.line_no ? inline.filter(i => i.line_no === l.line_no) : [];
  // distance of an item from machine t along line l (0 = at t, 1 = far end)
  const dFrom = (l, i, t) => { const q = pos(i); return l.from_tag === t ? q : 1 - q; };
  const loopsOf = t => loops.filter(l => loopTags(l).indexOf(t) >= 0);
  const kindOf = t => { const i = I.get(t); if (i) return i.kind; const a = A.get(t); if (a) { const c = classifyTag(t); if (c && c.kind !== 'equipment' && c.kind !== 'instrument' && c.chapter === a.chapter) return c.kind; if (chOf(a) === '6.2') return 'control_valve'; if (chOf(a) === '6.4') return 'relief_valve'; } return ''; };
  const roleOf = t => {
    const i = I.get(t);
    if (i) {
      if (['control_valve', 'onoff_valve', 'relief_valve', 'check_valve', 'manual_valve'].indexOf(i.kind) >= 0) return 'final';
      if (i.kind === 'instrument') { const c = classifyTag(t); return c ? c.role : 'indicator'; }
      return 'equipment';
    }
    const a = A.get(t);
    if (a) {
      if (chOf(a) === '10.1') return 'sensor';
      if (chOf(a) === '10.2' || chOf(a) === '10.3') return 'logic';
      if (CH.final.indexOf(chOf(a)) >= 0 || fam(chOf(a)) === 2) return 'final';
      return 'equipment';
    }
    return '';
  };
  const isSensorRole = r => r === 'sensor' || r === 'switch';
  // a switch placed in a PLC / SIS / panel (e.g. TSH-601 'trip logic') is the trip comparator after a transmitter, not a second field sensor
  const isFieldSensor = t => { const r = roleOf(t); if (r === 'sensor') return true; if (r !== 'switch') return false; const i = I.get(t); return !(i && /plc|sis|panel|dcs|shared/.test(String(i.location || '').toLowerCase())); };
  const isLogicRole = r => r === 'controller' || r === 'logic';
  const isFinal = t => {
    const i = I.get(t);
    if (i) { if (['control_valve', 'onoff_valve', 'relief_valve'].indexOf(i.kind) >= 0) return true; if (i.kind === 'instrument') { const c = classifyTag(i.tag); return !!(c && c.role === 'final'); } return false; }
    const a = A.get(t); return !!a && (CH.final.indexOf(chOf(a)) >= 0 || fam(chOf(a)) === 2);
  };
  const isoItem = i => i.kind === 'manual_valve' || i.kind === 'onoff_valve';
  const blockItem = i => i.kind === 'manual_valve' || i.kind === 'onoff_valve' || i.kind === 'control_valve';
  const lockedOpen = i => RE.lockedOpen.test(str(i.normal_position) + ' ' + str(i.name));
  const isoAsset = t => { const a = A.get(t); return !!a && chOf(a) === '6.3'; };
  // instruments measuring machine t: inline instruments with watches_tag t, plus transmitter machines (10.1) with parent t
  const instrumentsOf = t => inline.filter(i => i.kind === 'instrument' && i.watches_tag === t).map(i => i.tag)
    .concat(assets.filter(a => chOf(a) === '10.1' && a.parent_tag === t).map(a => a.tag));
  return {p, ctx: ctx || {}, assets, lines, inline, loops, connections, sensors, A, I, L, dir, ends, pos, upPos, touching, outLines, inLines, far, itemsOn, dFrom,
    loopsOf, kindOf, roleOf, isSensorRole, isFieldSensor, isLogicRole, isFinal, isoItem, blockItem, lockedOpen, isoAsset, instrumentsOf};
}

// A relief device that protects machine t and cannot be valved off from it.
function reliefReachable(x, t) {
  if (x.inline.some(i => i.kind === 'relief_valve' && i.watches_tag === t && !i.line_no)) return true;
  for (const l of x.touching(t)) {
    const items = x.itemsOn(l);
    for (const r of items.filter(i => i.kind === 'relief_valve')) {
      const dr = x.dFrom(l, r, t);
      const between = items.filter(i => i !== r && (x.blockItem(i) || i.kind === 'check_valve') && x.dFrom(l, i, t) < dr && !x.lockedOpen(i));
      if (!between.length) return true;
    }
    const b = x.A.get(x.far(l, t));
    if (b && chOf(b) === '6.4' && !items.some(i => (x.blockItem(i) || i.kind === 'check_valve') && !x.lockedOpen(i))) return true;
  }
  // relief machine mounted on t with no line drawn between them
  return x.assets.some(b => chOf(b) === '6.4' && b.parent_tag === t && !x.lines.some(l => (l.from_tag === t && l.to_tag === b.tag) || (l.to_tag === t && l.from_tag === b.tag)));
}

// ---------- sources (free ones are in "05 Standards (previews)", paid ones are links only) ----------
const SRC = {
  DOE1018_1: 'US DOE-HDBK-1018/1-93 Mechanical Science vol. 1, Module 3 Pumps (free, energy.gov; file in 05 Standards (previews)/P&ID checks)',
  DOE1018_2: 'US DOE-HDBK-1018/2-93 Mechanical Science vol. 2, Module 4 Valves (free, energy.gov; file in P&ID checks)',
  DOE1016: 'US DOE-HDBK-1016/1-93 Engineering Symbology, Prints and Drawings vol. 1, P&ID chapter (free, energy.gov; file in P&ID checks)',
  DOE_AIR: 'US DOE Improving Compressed Air System Performance sourcebook, 3rd ed. 2016 (free, energy.gov; file in 05 Standards (previews))',
  DOE_PUMP: 'US DOE Improving Pumping System Performance sourcebook, 2nd ed. 2006 (free, energy.gov; file in 05 Standards (previews))',
  HSG39: 'HSE HSG39 Compressed air safety, 2nd ed. 1998 (free, hse.gov.uk; file in 05 Standards (previews))',
  L122: 'HSE L122 Safety of pressure systems, Pressure Systems Safety Regulations 2000 ACOP, 2nd ed. 2014 (free, hse.gov.uk; file in 05 Standards (previews))',
  HSG253: 'HSE HSG253 The safe isolation of plant and equipment, 2nd ed. 2006 (free, hse.gov.uk; file in P&ID checks)',
  HSG176: 'HSE HSG176 Storage of flammable liquids in tanks, 2nd ed. 2015 (free, hse.gov.uk; file in P&ID checks)',
  HSG238: 'HSE HSG238 Out of control: why control systems go wrong, 2nd ed. 2003 (free, hse.gov.uk; file in P&ID checks)',
  OSHA119: 'US OSHA 29 CFR 1910.119 Process safety management, (d)(3) process safety information (free, ecfr.gov; file in P&ID checks) and OSHA 3132 booklet',
  CSB_WIL: 'US CSB Williams Geismar reboiler rupture case study, 2016 (free, csb.gov; file in P&ID checks)',
  CSB_CAP: 'US CSB CAPECO tank terminal overfill final report, 2015 (free, csb.gov; file in P&ID checks)',
  SIS103: 'Project module 10.3 Safety instrumented system (machine_guide/m10_3_sis.py)',
  CAT: 'Project machine catalogue (machine_guide/machine-catalogue.csv, embedded in index.html) and the planner criticality',
  API520: 'API 520 Part I/II, sizing and installation of pressure-relieving devices (paid, link only: https://www.api.org/products-and-services/standards)',
  API521: 'API 521 / ISO 23251 Pressure-relieving and depressuring systems (paid, link only: https://www.api.org/products-and-services/standards)',
  API2350: 'API 2350 Overfill protection for storage tanks (paid, link only: https://www.api.org/products-and-services/standards)',
  IEC61511: 'IEC 61511 / ISA 84 Functional safety, SIS for the process industry (paid, link only: https://webstore.iec.ch/en/publication/24241)',
  ISA51: 'ISA 5.1 Instrumentation symbols and identification (paid, link only: https://www.isa.org/standards-and-publications/isa-standards)',
  ISO10628: 'ISO 10628-2 Diagrams for the chemical and petrochemical industry, graphical symbols (paid, link only: https://www.iso.org/standard/51841.html)',
  PRACTICE: 'Common practice; no free standard found that states it as a rule'
};
const S = (...keys) => keys.map(k => SRC[k] || k).join('; ');
const VERIFY = 'example rule, verify';

// ---------- the rules ----------
const RULES = [];
function rule(def) { RULES.push(Object.assign({verify: VERIFY, needs: ''}, def)); }
const F = (id, tag, text, fix) => ({rule: id, tag, text, fix});

// ===== Legacy: the 5 example rules of stage 1, ported unchanged (same findings and texts as CORE.PID.checks) =====
const PRESSURE_SOURCES = ['1.1', '1.2', '1.5', '1.6', '1.7', '5.1', '5.3'];
rule({id: 'relief', group: 'legacy (stage 1)', title: 'Relief valve on each pressure source (pump discharge, compressor, vessel)', severity: 'high',
  what: 'Every pressure source (chapters 1.1, 1.2, 1.5, 1.6, 1.7, 5.1, 5.3) has a relief valve on a line leaving it, or on the machine itself.',
  why: 'A blocked outlet can push pressure above what the casing and pipe can hold. Broad first check; OP-01 to OP-07 look closer.',
  source: S('L122', 'OSHA119', 'API520'),
  check(x) {
    const out = [];
    x.assets.forEach(a => {
      if (PRESSURE_SOURCES.indexOf(a.chapter) < 0) return;
      const vessel = a.chapter === '5.1' || a.chapter === '5.3';
      const own = x.lines.filter(l => { const e = x.ends(l); return e.up === a.tag || (vessel && e.down === a.tag) || (l.flow_direction === 'both' && (l.from_tag === a.tag || l.to_tag === a.tag)); });
      const nos = new Set(own.map(l => l.line_no).filter(Boolean));
      let ok = x.inline.some(i => i.kind === 'relief_valve' && ((i.line_no && nos.has(i.line_no)) || i.watches_tag === a.tag));
      if (!ok) ok = x.assets.some(b => b.chapter === '6.4' && (b.parent_tag === a.tag ||
        own.some(l => l.from_tag === b.tag || l.to_tag === b.tag) ||
        x.connections.some(c => (c.from_tag === a.tag && c.to_tag === b.tag) || (vessel && c.to_tag === a.tag && c.from_tag === b.tag))));
      if (!ok) out.push(F('relief', a.tag, a.tag + ' (chapter ' + a.chapter + (vessel ? ', vessel' : ', pressure source') + '): no relief valve found ' + (vessel ? 'on the vessel or its lines' : 'on its discharge line(s)') + '.',
        'Add a relief valve (inline kind relief_valve, or a 6.4 machine) sized for the blocked-outlet case, or record why none is needed.'));
    });
    return out;
  }});
rule({id: 'isolation', group: 'legacy (stage 1)', title: 'Isolation valves on both sides of each control valve', severity: 'medium',
  what: 'Every control valve has an isolation valve (manual or on/off) upstream and downstream on the same line.',
  why: 'So the control valve can be removed for repair without draining the system.',
  source: S('HSG253'),
  check(x) {
    const out = [];
    const isoKind = k => k === 'manual_valve' || k === 'onoff_valve';
    x.inline.filter(i => i.kind === 'control_valve').forEach(cv => {
      const l = x.L.get(cv.line_no);
      if (!l) { out.push(F('isolation', cv.tag, cv.tag + ': control valve is not on a known line, so its isolation cannot be checked.', 'Put the control valve on a numbered line.')); return; }
      const s = x.upPos(l, Number(cv.position)); const e = x.ends(l);
      const on = x.inline.filter(i => i !== cv && i.line_no === l.line_no && isoKind(i.kind)).map(i => x.upPos(l, Number(i.position)));
      const up = on.some(q => q < s) || x.isoAsset(e.up), down = on.some(q => q > s) || x.isoAsset(e.down);
      if (!up || !down) out.push(F('isolation', cv.tag, cv.tag + ' on line ' + l.line_no + ': no isolation valve ' + (!up && !down ? 'upstream or downstream' : !up ? 'upstream' : 'downstream') + '.', 'Add a manual isolation valve on the missing side.'));
    });
    x.assets.filter(a => a.chapter === '6.2').forEach(cv => {
      const ins = x.lines.filter(l => x.ends(l).down === cv.tag), outs = x.lines.filter(l => x.ends(l).up === cv.tag);
      const conIn = x.connections.filter(c => c.to_tag === cv.tag && (c.kind === 'pipe' || c.kind === 'air')), conOut = x.connections.filter(c => c.from_tag === cv.tag && (c.kind === 'pipe' || c.kind === 'air'));
      const sideOk = (ls, cs, endKey) => ls.length ? ls.some(l => x.inline.some(i => i.line_no && i.line_no === l.line_no && isoKind(i.kind)) || x.isoAsset(x.ends(l)[endKey])) : cs.some(c => x.isoAsset(endKey === 'up' ? c.from_tag : c.to_tag));
      const up = sideOk(ins, conIn, 'up'), down = sideOk(outs, conOut, 'down');
      if (!up || !down) out.push(F('isolation', cv.tag, cv.tag + ' (control valve machine): no isolation valve ' + (!up && !down ? 'upstream or downstream' : !up ? 'upstream' : 'downstream') + '.', 'Add a manual isolation valve on the missing side.'));
    });
    return out;
  }});
rule({id: 'unlinked', group: 'legacy (stage 1)', title: 'Instruments not linked to any machine', severity: 'low',
  what: 'Every instrument names the machine it measures (watches_tag; parent_tag for transmitter machines).',
  why: 'Without the link the reading cannot be used for that machine\'s condition monitoring or alarms.',
  source: S('CAT', 'ISA51'),
  check(x) {
    const out = [];
    const inLoop = new Set(); x.loops.forEach(l => loopTags(l).forEach(t => inLoop.add(t)));
    x.inline.filter(i => i.kind === 'instrument').forEach(i => {
      if (i.watches_tag && x.A.has(i.watches_tag)) return;
      const c = classifyTag(i.tag); const role = c ? c.role : '';
      if ((role === 'controller' || role === 'logic') && inLoop.has(i.tag)) return;
      out.push(F('unlinked', i.tag, i.tag + ': ' + (i.watches_tag ? 'watches "' + i.watches_tag + '", which is not a machine' : 'no machine in "watches_tag"') + '.', 'Fill watches_tag with the machine this instrument measures.'));
    });
    x.assets.filter(a => a.chapter === '10.1').forEach(a => {
      if (a.parent_tag && x.A.has(a.parent_tag)) return;
      out.push(F('unlinked', a.tag, a.tag + ' (transmitter machine): no parent machine set (parent_tag).', 'Fill parent_tag with the machine this transmitter measures.'));
    });
    return out;
  }});
rule({id: 'sis_final', group: 'legacy (stage 1)', title: 'Safety loops without a final element', severity: 'high',
  what: 'A safety loop contains a valve, motor or switchgear (chapters 6.2, 6.3, 6.4, 9.2, 9.3, family 2) to act on.',
  why: 'A trip that has nothing to act on cannot bring the plant to a safe state.',
  source: S('SIS103', 'HSG238', 'IEC61511'),
  check(x) {
    return x.loops.filter(l => l.type === 'safety').filter(l => !loopTags(l).some(t => x.isFinal(t))).map(l =>
      F('sis_final', l.loop_id, 'Safety loop ' + l.loop_id + ' (' + loopTags(l).join(' > ') + '): no final element (valve, motor or drive trip) in the loop.', 'Add the valve, motor or drive the trip acts on as the last member of the loop.'));
  }});
rule({id: 'line_id', group: 'legacy (stage 1)', title: 'Lines without a number or flow direction', severity: 'low',
  what: 'Every line has a line number and a flow direction.',
  why: 'The line number links the drawing to the line list and isolation lists; the direction decides upstream and downstream in all other checks.',
  source: S('DOE1016', 'ISO10628'),
  check(x) {
    const out = [];
    x.lines.forEach((l, i) => {
      const miss = [];
      if (!l.line_no) miss.push('no line number');
      if (['forward', 'reverse', 'both'].indexOf(l.flow_direction) < 0) miss.push('no flow direction');
      if (miss.length) out.push(F('line_id', l.line_no || ('line ' + (i + 1)), (l.line_no || 'Line ' + (i + 1)) + ' (' + (l.from_tag || 'battery limit') + ' to ' + (l.to_tag || 'battery limit') + '): ' + miss.join(' and ') + '.', 'Give the line a unique number and a flow direction (forward, reverse or both).'));
    });
    return out;
  }});

// ===== OP: overpressure protection =====
// PD machine: relief on each discharge line, upstream of the first block valve (or on the machine)
function pdDischargeCheck(x, id, chapters, word) {
  const out = [];
  x.assets.filter(a => isIn(a, chapters)).forEach(m => {
    const dl = x.outLines(m.tag); if (!dl.length) return;
    const onMachine = x.inline.some(i => i.kind === 'relief_valve' && i.watches_tag === m.tag && !i.line_no) || x.assets.some(b => chOf(b) === '6.4' && b.parent_tag === m.tag && !x.touching(m.tag).some(l => x.far(l, m.tag) === b.tag && x.itemsOn(l).some(x.blockItem)));
    if (onMachine) return;
    const bad = dl.filter(l => {
      const items = x.itemsOn(l);
      const blocks = items.filter(x.blockItem).map(i => x.dFrom(l, i, m.tag));
      const farT = x.far(l, m.tag);
      const firstBlock = blocks.length ? Math.min.apply(null, blocks) : (x.isoAsset(farT) ? 1 : Infinity);
      if (items.some(i => i.kind === 'relief_valve' && x.dFrom(l, i, m.tag) < firstBlock)) return false;
      if (x.A.has(farT) && chOf(x.A.get(farT)) === '6.4') return false;
      // HSG39 para 14: outlet piped straight to a receiver with no shut-off or non-return valve -> the receiver valve can serve
      if (firstBlock === Infinity && !items.some(i => i.kind === 'check_valve') && farT && reliefReachable(x, farT)) return false;
      return true;
    });
    if (bad.length) out.push(F(id, m.tag, m.tag + ' (' + word + ', chapter ' + chOf(m) + '): no relief valve between the machine and the first block valve on ' + bad.map(l => l.line_no || '(unnumbered line to ' + x.far(l, m.tag) + ')').join(', ') + '.',
      'Put a relief valve on the discharge line upstream of the first block valve (or on the machine), relieving to a safe place.'));
  });
  return out;
}
rule({id: 'OP-01', group: 'overpressure', title: 'Relief on positive-displacement pump discharge', severity: 'high', needs: 'lines',
  what: 'Each positive-displacement pump (1.2) has a relief valve on every discharge line, upstream of the first block valve, or on the pump itself.',
  why: 'A PD pump keeps pushing the same volume against a closed valve, so pressure rises until something bursts. DOE: "positive displacement pumps are normally fitted with relief valves on the upstream side of their discharge valves".',
  source: S('DOE1018_1') + ' (Module 3, "Positive displacement pump protection", PDF p. 122); ' + S('API520'),
  check: x => pdDischargeCheck(x, 'OP-01', CH.pdPump, 'positive-displacement pump')});
rule({id: 'OP-02', group: 'overpressure', title: 'Relief on positive-displacement compressor discharge', severity: 'high', needs: 'lines',
  what: 'Each screw or piston compressor (1.6, 1.7) has a relief valve on every discharge line upstream of any isolating or non-return valve. A compressor piped straight to a receiver with no valve between may use the receiver relief.',
  why: 'HSG39: where an isolating valve is fitted between compressor and receiver, the compressor side must have its own safety valve; DOE: install the relief valve upstream of any isolation valve.',
  source: S('HSG39') + ' (paras 14-15, p. 7); ' + S('DOE_AIR') + ' (p. 56)',
  check: x => pdDischargeCheck(x, 'OP-02', CH.pdCompressors, 'positive-displacement compressor')});
rule({id: 'OP-03', group: 'overpressure', title: 'Vessel relief cannot be valved off', severity: 'high', needs: 'lines',
  what: 'Each pressure vessel, column or reactor (5.1, 5.3) has a relief device on the vessel or on a line to it with no closed-able valve (manual, on/off, control or check) between the vessel and the relief, unless that valve is stated locked open.',
  why: 'A relief valve behind a closed valve protects nothing. At Williams Geismar (2013) a heat exchanger blocked in from its relief valve was heated and ruptured; 2 people died.',
  source: S('CSB_WIL', 'L122', 'API521'),
  check(x) {
    return x.assets.filter(a => isIn(a, CH.vessels) && x.touching(a.tag).length).filter(v => !reliefReachable(x, v.tag)).map(v =>
      F('OP-03', v.tag, v.tag + ' (vessel, chapter ' + chOf(v) + '): no relief device that stays connected when the valves around it are closed.', 'Fit a relief valve on the vessel itself, or remove the valve between vessel and relief, or state it locked open (normal_position "locked open").'));
  }});
rule({id: 'OP-04', group: 'overpressure', title: 'Shell-and-tube exchanger: tube rupture case covered', severity: 'medium', needs: 'lines',
  what: 'Each shell-and-tube exchanger (4.1) has a relief device on the low-pressure side (on the exchanger or its lines), or the asset states how tube rupture is covered (column tube_rupture, e.g. "LP side design pressure >= 10/13 of HP side").',
  why: 'If a tube bursts, the high-pressure fluid enters the low-pressure side. The usual check (the "10/13 rule") is in API 521, which is paid; here we only check that the case is answered.',
  source: S('API521', 'OSHA119'),
  check(x) {
    return x.assets.filter(a => isIn(a, CH.shellTube)).filter(e => !field(e, 'tube_rupture') && !reliefReachable(x, e.tag)).map(e =>
      F('OP-04', e.tag, e.tag + ' (shell-and-tube exchanger): no relief device and no tube-rupture note.', 'Add a relief on the low-pressure side, or fill tube_rupture with the reason none is needed.'));
  }});
rule({id: 'OP-05', group: 'overpressure', title: 'Thermal relief on heated liquid lines that can be blocked in', severity: 'medium', needs: 'lines',
  what: 'A liquid line that is heat traced or jacketed and has two closed-able valves (or a valve and a valve machine at its end) has a thermal relief valve between them.',
  why: 'Liquid trapped between two closed valves expands when heated; a small temperature rise gives a very large pressure rise. This is how the Williams Geismar reboiler failed.',
  source: S('CSB_WIL') + ' (liquid thermal expansion, p. 14); ' + S('API521'),
  check(x) {
    const out = [];
    x.lines.forEach((l, n) => {
      if (RE.gas.test(str(l.medium))) return;
      const traced = RE.traced.test(str(l.insulation)) || (field(l, 'tracing') && !/^none$/i.test(field(l, 'tracing')));
      if (!traced) return;
      const items = x.itemsOn(l);
      const pts = items.filter(x.blockItem).map(i => x.pos(i));
      if (x.isoAsset(l.from_tag)) pts.push(0); if (x.isoAsset(l.to_tag)) pts.push(1);
      if (pts.length < 2) return;
      const lo = Math.min.apply(null, pts), hi = Math.max.apply(null, pts);
      if (items.some(i => i.kind === 'relief_valve' && x.pos(i) > lo && x.pos(i) < hi)) return;
      out.push(F('OP-05', lineName(l, n), (l.line_no || 'Line ' + (n + 1) + ' (' + l.from_tag + ' to ' + l.to_tag + ')') + ': heated liquid line can be blocked in between two valves and has no thermal relief between them.', 'Add a small thermal relief valve (TSV) between the valves, or a hole/bypass in one valve, and show it on the P&ID.'));
    });
    return out;
  }});
rule({id: 'OP-06', group: 'overpressure', title: 'Heat exchanger that can be fully blocked in has a relief', severity: 'high', needs: 'lines',
  what: 'An exchanger (4.1, 4.2) whose every line can be closed (a block valve on the line, a valve machine at the far end, or a check valve on an inlet) has a relief device it cannot be valved off from, or states thermal_relief.',
  why: 'A blocked-in exchanger is still heated by the other stream. This is the Williams Geismar case: reboiler isolated from its relief valve, heated, ruptured.',
  source: S('CSB_WIL') + ' (key issue: overpressure protection, pp. 5 and 14); ' + S('API521'),
  check(x) {
    return x.assets.filter(a => isIn(a, CH.exchangers)).filter(e => {
      const ls = x.touching(e.tag); if (ls.length < 2) return false;
      const closable = l => x.itemsOn(l).some(x.blockItem) || x.isoAsset(x.far(l, e.tag)) || (x.ends(l).down === e.tag && x.itemsOn(l).some(i => i.kind === 'check_valve'));
      return ls.every(closable) && !reliefReachable(x, e.tag) && !field(e, 'thermal_relief');
    }).map(e => F('OP-06', e.tag, e.tag + ' (exchanger): every line can be closed, and no relief valve stays connected to it.', 'Add a relief valve on the exchanger (shell side or the side that can be blocked), or state thermal_relief with the reason.'));
  }});
// thermal reliefs (TSV/TRV or named thermal) protect a trapped section between two valves, not the upstream machine
const isThermalRelief = i => /^(TSV|TRV)$/.test((splitTag(i.tag) || {}).letters || '') || /thermal/i.test(str(i.name));
rule({id: 'OP-07', group: 'overpressure', title: 'No closed-able valve between a relief valve and what it protects', severity: 'high', needs: 'lines',
  what: 'On every line with a relief valve, there is no manual, on/off, control or check valve between the protected end and the relief valve, unless it is stated locked open. Thermal reliefs (TSV, TRV, or named thermal) are left to OP-05.',
  why: 'Relief must not be isolable from the equipment it protects while that equipment is in use (L122: protective devices not isolated while the plant operates). A locked-open valve depends on people; CSB notes it is less reliable.',
  source: S('L122') + ' (written scheme / operation, p. 42); ' + S('CSB_WIL', 'DOE_AIR') + ' (p. 56); ' + S('API520'),
  check(x) {
    const out = [];
    x.lines.forEach(l => {
      const items = x.itemsOn(l);
      const prot = x.ends(l).up;
      items.filter(i => i.kind === 'relief_valve' && !isThermalRelief(i)).forEach(r => {
        const dr = x.dFrom(l, r, prot);
        const bad = items.filter(i => i !== r && (x.blockItem(i) || i.kind === 'check_valve') && x.dFrom(l, i, prot) < dr && !x.lockedOpen(i));
        if (bad.length) out.push(F('OP-07', r.tag, r.tag + ' on ' + l.line_no + ': ' + bad.map(i => i.tag).join(', ') + ' can cut it off from ' + (prot || 'the battery limit') + '.', 'Move the relief valve upstream of the valve, or mark the valve locked open (normal_position) and add it to the locked-valve list.'));
      });
      const b = x.A.get(l.to_tag);
      if (b && chOf(b) === '6.4') {
        const bad = items.filter(i => (x.blockItem(i) || i.kind === 'check_valve') && !x.lockedOpen(i));
        if (bad.length) out.push(F('OP-07', b.tag, b.tag + ': ' + bad.map(i => i.tag).join(', ') + ' on line ' + l.line_no + ' can cut it off from ' + l.from_tag + '.', 'Remove the valve or mark it locked open.'));
      }
    });
    return out;
  }});

// ===== IS: isolation and maintenance =====
rule({id: 'IS-01', group: 'isolation', title: 'Double block and bleed on hazardous lines', severity: 'medium', needs: 'lines',
  what: 'A line carrying a hazardous medium (flammable, toxic, corrosive, steam, by keyword) into maintainable equipment has two isolation valves and a bleed (a valve named bleed, vent or drain), or states the method in a column isolation (DBB, spade, blind, spectacle).',
  why: 'HSG253: double block and bleed is the most secure valved isolation; single block and bleed should not be the final isolation for work on live plant with hazardous substances.',
  source: S('HSG253') + ' (paras 119-120, pp. 25-27)',
  check(x) {
    const out = [];
    x.lines.forEach((l, n) => {
      if (!RE.hazardous.test(str(l.medium))) return;
      const eq = [l.from_tag, l.to_tag].filter(t => isIn(x.A.get(t), CH.maintainable));
      if (!eq.length) return;
      if (RE.dbb.test(field(l, 'isolation')) || eq.every(t => RE.dbb.test(field(x.A.get(t), 'isolation')))) return;
      const items = x.itemsOn(l);
      const iso = items.filter(x.isoItem).filter(i => !RE.bleed.test(textOf(i)));
      const bleed = items.some(i => RE.bleed.test(textOf(i)));
      if (iso.length >= 2 && bleed) return;
      out.push(F('IS-01', lineName(l, n), lineName(l, n) + ' (' + str(l.medium) + ', to ' + eq.join(' and ') + '): ' + iso.length + ' isolation valve(s)' + (bleed ? '' : ' and no bleed') + '; double block and bleed or a positive isolation is not shown.', 'Show two block valves with a bleed between them, or a spade/spectacle blind, or state the isolation method.'));
    });
    return out;
  }});
// machines of the same chapter that feed the same downstream machine (duty + spare)
function parallelGroups(x, chapters) {
  const g = new Map();
  x.assets.filter(a => isIn(a, chapters)).forEach(m => x.outLines(m.tag).forEach(l => {
    const d = x.far(l, m.tag); if (!d) return;
    const k = chOf(m) + '>' + d; if (!g.has(k)) g.set(k, new Set()); g.get(k).add(m.tag);
  }));
  const par = new Set(); g.forEach(s => { if (s.size > 1) s.forEach(t => par.add(t)); });
  return par;
}
rule({id: 'IS-02', group: 'isolation', title: 'Duty/spare pumps and compressors can be isolated', severity: 'medium', needs: 'lines',
  what: 'A pump or compressor that has a parallel partner (same chapter, same downstream machine) has an isolation valve on every line it touches (or a valve machine at the far end). Check valves do not count.',
  why: 'A spare is only useful if one machine can be opened while the other runs. That needs tight isolation on suction, discharge and cooling lines.',
  source: S('HSG253') + ' (isolation for work on live plant); ' + S('HSG39') + ' (para 15)',
  check(x) {
    const par = parallelGroups(x, CH.rotating); const out = [];
    par.forEach(t => {
      const bad = x.touching(t).filter(l => !x.itemsOn(l).some(x.isoItem) && !x.isoAsset(x.far(l, t)));
      if (bad.length) out.push(F('IS-02', t, t + ' (has a parallel spare): no isolation valve on ' + bad.map(l => l.line_no || '(unnumbered line)').join(', ') + '.', 'Add a manual isolation valve on each listed line so this machine can be worked on while its partner runs.'));
    });
    return out;
  }});
rule({id: 'IS-03', group: 'isolation', title: 'In-line flow meters and strainers can be isolated', severity: 'low', needs: 'lines',
  what: 'A flow element or transmitter (tag starting with F, function T, E or I) or an inline strainer on a line has an isolation valve upstream and downstream (or a valve machine at that end).',
  why: 'Removing an in-line meter or cleaning a strainer opens the pipe. HSG253 Appendix 9 treats instrument removal like any other break into a live system.',
  source: S('HSG253') + ' (Appendix 9, p. 75; p. 28)',
  check(x) {
    const out = [];
    x.inline.filter(i => i.line_no && (i.kind === 'strainer' || (i.kind === 'instrument' && firstLetter(i.tag) === 'F' && /^F[A-Z]?[TEI]/.test((splitTag(i.tag) || {}).letters || '')))).forEach(m => {
      const l = x.L.get(m.line_no); if (!l) return;
      const s = x.upPos(l, x.pos(m)); const e = x.ends(l);
      const on = x.itemsOn(l).filter(i => i !== m && x.isoItem(i)).map(i => x.upPos(l, x.pos(i)));
      const up = on.some(q => q < s) || x.isoAsset(e.up), down = on.some(q => q > s) || x.isoAsset(e.down);
      if (!up || !down) out.push(F('IS-03', m.tag, m.tag + ' on ' + l.line_no + ': no isolation valve ' + (!up && !down ? 'upstream or downstream' : !up ? 'upstream' : 'downstream') + '.', 'Add an isolation valve on the missing side (or a bypass) so the item can be removed.'));
    });
    return out;
  }});
rule({id: 'IS-04', group: 'isolation', title: 'Drains on vessels, tanks and filters', severity: 'low', needs: 'lines',
  what: 'Each vessel, tank, column, filter or strainer (5.1-5.4) shows a drain: an item named drain, bleed or blowdown (or an auto drain machine) on it or on its lines, or a column drain is filled in.',
  why: 'Equipment must be drained to a safe place before it is opened. HSG39 asks for a drain on every air receiver; L122 asks for drainage of low points; HSG253 section 8 covers draining before work.',
  source: S('HSG39') + ' (para 35, p. 11); ' + S('L122') + ' (p. 21); ' + S('HSG253') + ' (section 8)',
  check(x) {
    return x.assets.filter(a => isIn(a, CH.drainNeeded) && x.touching(a.tag).length).filter(v => {
      if (field(v, 'drain')) return false;
      if (x.inline.some(i => RE.drain.test(textOf(i)) && (i.watches_tag === v.tag || x.touching(v.tag).some(l => l.line_no && l.line_no === i.line_no)))) return false;
      if (x.assets.some(b => b.parent_tag === v.tag && RE.drain.test(textOf(b)))) return false;
      return true;
    }).map(v => F('IS-04', v.tag, v.tag + ' (chapter ' + chOf(v) + '): no drain shown.', 'Add a drain valve (or automatic drain) at the low point, piped to a safe place, or fill the drain column.'));
  }});
rule({id: 'IS-05', group: 'isolation', title: 'Normal position of manual and on/off valves stated', severity: 'low', needs: 'lines',
  what: 'Every manual and on/off valve on a line states its normal position (open, closed, locked open, locked closed).',
  why: 'The P&ID shows the normal line-up. The overpressure and isolation checks need to know which valves are normally closed or locked.',
  source: S('DOE1016') + ' (valve position symbols: locked open, locked closed, fail open, fail closed); ' + S('ISO10628'),
  check(x) {
    return x.inline.filter(i => x.isoItem(i) && !str(i.normal_position)).map(i => F('IS-05', i.tag, i.tag + ': normal position not stated.', 'Fill normal_position (open, closed, locked open, locked closed).'));
  }});

// ===== CL: control loops =====
const controlLoops = x => x.loops.filter(l => l.type !== 'safety');
rule({id: 'CL-01', group: 'control loops', title: 'Control loop has sensor, controller and final element', severity: 'medium', needs: 'loops',
  what: 'Each control loop contains a sensor (transmitter, element or switch), a controller (or PLC/DCS logic) and a final element (valve, motor or drive).',
  why: 'A loop with a missing part cannot control. Typical drawing errors are a controller with no transmitter or a loop drawn to nothing.',
  source: S('HSG238') + ' (control system = sensor, logic, final element); ' + S('DOE1016', 'ISA51'),
  check(x) {
    const out = [];
    controlLoops(x).forEach(l => {
      const t = loopTags(l); const roles = t.map(x.roleOf);
      const miss = [];
      if (!roles.some(x.isSensorRole)) miss.push('sensor');
      if (!roles.some(x.isLogicRole)) miss.push('controller');
      if (!t.some(x.isFinal)) miss.push('final element');
      if (miss.length) out.push(F('CL-01', l.loop_id, 'Control loop ' + l.loop_id + ' (' + t.join(' > ') + '): no ' + miss.join(', no ') + '.', 'Add the missing member(s) to the loop tags.'));
    });
    return out;
  }});
rule({id: 'CL-02', group: 'control loops', title: 'No orphan controllers', severity: 'low', needs: 'loops',
  what: 'Every controller instrument (function letter C, e.g. FIC, LIC) is a member of a loop.',
  why: 'A controller that is in no loop has no stated input and output; either the loop is missing from the loop list or the controller is left over.',
  source: S('DOE1016', 'ISA51'),
  check(x) {
    const inLoop = new Set(); x.loops.forEach(l => loopTags(l).forEach(t => inLoop.add(t)));
    return x.inline.filter(i => i.kind === 'instrument' && x.roleOf(i.tag) === 'controller' && !inLoop.has(i.tag)).map(i => F('CL-02', i.tag, i.tag + ': controller is not in any loop.', 'Add a loop (sensor > ' + i.tag + ' > final element) or remove the controller.'));
  }});
rule({id: 'CL-03', group: 'control loops', title: 'Loop members in signal order', severity: 'low', needs: 'loops',
  what: 'In each loop the first member is a sensor or switch and the last member is a final element (order sensor > controller > final element).',
  why: 'The planner and the operator display follow the signal from the first to the last tag; a wrong order hides which device acts.',
  source: S('HSG238', 'ISA51'),
  check(x) {
    return x.loops.filter(l => { const t = loopTags(l); return t.length >= 2 && (!x.isSensorRole(x.roleOf(t[0])) || !x.isFinal(t[t.length - 1])) && t.some(m => x.isSensorRole(x.roleOf(m))) && t.some(x.isFinal); })
      .map(l => F('CL-03', l.loop_id, 'Loop ' + l.loop_id + ' (' + loopTags(l).join(' > ') + '): members are not in the order sensor > controller > final element.', 'Re-order the tags.'));
  }});
rule({id: 'CL-04', group: 'control loops', title: 'Fail-safe position of actuated valves stated', severity: 'medium', needs: 'lines',
  what: 'Every control valve and actuated on/off valve (inline or machine) states what it does on loss of air or power: fail open, fail closed or fail last (column fail_position, or FO/FC/FL in its name or type).',
  why: 'HSG238: failure of a control system should lead to a fail-safe condition. The fail position must be chosen on purpose and shown on the P&ID.',
  source: S('HSG238') + ' (p. 46); ' + S('DOE1016') + ' (fail-open / fail-closed valve symbols, p. 51)',
  check(x) {
    const out = [];
    const stated = o => !!field(o, 'fail_position') || RE.failPos.test(textOf(o));
    x.inline.filter(i => i.kind === 'control_valve' || i.kind === 'onoff_valve').filter(i => !stated(i)).forEach(i => out.push(F('CL-04', i.tag, i.tag + ' (' + i.kind.replace('_', ' ') + '): fail position not stated.', 'Fill fail_position (FO, FC or FL) after deciding the safe state.')));
    x.assets.filter(a => { const k = x.kindOf(a.tag); return (chOf(a) === '6.2' || chOf(a) === '6.3') && (k === 'control_valve' || k === 'onoff_valve'); }).filter(a => !stated(a))
      .forEach(a => out.push(F('CL-04', a.tag, a.tag + ' (' + x.kindOf(a.tag).replace('_', ' ') + ' machine): fail position not stated.', 'Fill fail_position (FO, FC or FL) after deciding the safe state.')));
    return out;
  }});
rule({id: 'CL-05', group: 'control loops', title: 'Every control valve is driven by a loop', severity: 'low', needs: 'loops',
  what: 'Each control valve (inline or machine 6.2) is a member of a loop.',
  why: 'A control valve with no loop has no stated signal; the loop list is incomplete or the valve is really a manual valve.',
  source: S('HSG238', 'ISA51'),
  check(x) {
    const inLoop = new Set(); x.loops.forEach(l => loopTags(l).forEach(t => inLoop.add(t)));
    const cvs = x.inline.filter(i => i.kind === 'control_valve').map(i => i.tag).concat(x.assets.filter(a => chOf(a) === '6.2').map(a => a.tag));
    return cvs.filter(t => !inLoop.has(t)).map(t => F('CL-05', t, t + ': control valve is in no loop.', 'Add the loop that drives it, or change it to a manual valve.'));
  }});
rule({id: 'CL-06', group: 'control loops', title: 'Controller and sensor measure the same variable', severity: 'low', needs: 'loops',
  what: 'In a control loop the first ISA letter of the controller equals that of the sensor (LIC with LT, FIC with FT, ...), unless the loop description says cascade, ratio, override or surge, or the controller is multivariable (U, e.g. UIC anti-surge).',
  why: 'A mismatch (e.g. LIC fed by a PT) is usually a wrong tag or a wiring error on the drawing.',
  source: S('ISA51', 'DOE1016'),
  check(x) {
    const out = [];
    controlLoops(x).forEach(l => {
      if (/cascade|ratio|override|split|surge/i.test(str(l.description))) return;
      const t = loopTags(l);
      const c = t.find(m => x.roleOf(m) === 'controller'), s = t.find(m => x.isSensorRole(x.roleOf(m)));
      if (!c || !s) return;
      const a = firstLetter(c), b = firstLetter(s);
      if (a && b && a !== b && a !== 'U') out.push(F('CL-06', l.loop_id, 'Loop ' + l.loop_id + ': controller ' + c + ' (' + (ISA_FIRST[a] || a) + ') is fed by ' + s + ' (' + (ISA_FIRST[b] || b) + ').', 'Correct the tag or the loop members, or state cascade/ratio in the description.'));
    });
    return out;
  }});

// ===== SI: safety instrumented functions =====
const safetyLoops = x => x.loops.filter(l => l.type === 'safety');
const votingStated = l => RE.voting.test(str(l.description) + ' ' + field(l, 'voting'));
rule({id: 'SI-01', group: 'safety functions', title: 'No sensor shared between control and safety without voting stated', severity: 'high', needs: 'loops',
  what: 'A sensor used in a safety loop is not also used in a control loop, unless the safety loop states its voting/justification (e.g. 2oo3, column voting).',
  why: 'If the control loop\'s sensor fails, the same failure would cause the demand and disable the trip. HSG238 and IEC 61511 ask for protection separate from control.',
  source: S('HSG238') + ' (separation of control and protection, p. 10); ' + S('SIS103', 'IEC61511'),
  check(x) {
    const ctl = new Set(); controlLoops(x).forEach(l => loopTags(l).forEach(t => ctl.add(t)));
    const out = [];
    safetyLoops(x).forEach(l => { if (votingStated(l)) return; loopTags(l).filter(t => x.isFieldSensor(t) && ctl.has(t)).forEach(t => out.push(F('SI-01', l.loop_id, 'Safety loop ' + l.loop_id + ': sensor ' + t + ' is also used by a control loop.', 'Give the trip its own sensor, or state the voting and why sharing is acceptable.'))); });
    return out;
  }});
rule({id: 'SI-02', group: 'safety functions', title: 'No final element or logic shared between control and safety without a note', severity: 'medium', needs: 'loops',
  what: 'A valve, drive or logic device used in a safety loop is not also a member of a control loop, unless the safety loop description says how the trip is kept separate (e.g. separate solenoid, contactor, STO, "shared final element").',
  why: 'A shared control valve or drive can fail in a way that both causes the upset and blocks the trip.',
  source: S('HSG238') + ' (p. 10); ' + S('SIS103', 'IEC61511'),
  check(x) {
    const ctl = new Set(); controlLoops(x).forEach(l => loopTags(l).forEach(t => ctl.add(t)));
    const out = [];
    safetyLoops(x).forEach(l => {
      if (/solenoid|contactor|\bSTO\b|safe torque|shared final|separate trip/i.test(str(l.description))) return;
      loopTags(l).filter(t => (x.isFinal(t) || x.isLogicRole(x.roleOf(t))) && ctl.has(t)).forEach(t => out.push(F('SI-02', l.loop_id, 'Safety loop ' + l.loop_id + ': ' + t + ' is also a member of a control loop.', 'Use a separate final element or state the separate trip path (solenoid, contactor, STO) in the description.')));
    });
    return out;
  }});
rule({id: 'SI-03', group: 'safety functions', title: 'Safety logic not in the control system', severity: 'high', needs: 'loops',
  what: 'The logic of a safety loop is not a controller (letter C), not located on the shared control display (location shared or DCS) and not a standard PLC/DCS machine (10.2).',
  why: 'The SIS logic solver must be independent of the basic process control system, so one failure cannot remove both control and protection.',
  source: S('HSG238') + ' (p. 10; p. 29 example of hard-wired protection separate from the PLC); ' + S('SIS103', 'IEC61511'),
  check(x) {
    const out = [];
    safetyLoops(x).forEach(l => loopTags(l).forEach(t => {
      const i = x.I.get(t), a = x.A.get(t);
      const bad = (i && i.kind === 'instrument' && (x.roleOf(t) === 'controller' || (x.isLogicRole(x.roleOf(t)) && /shared|dcs/.test(low(i.location))))) || (a && chOf(a) === '10.2');
      if (bad) out.push(F('SI-03', l.loop_id, 'Safety loop ' + l.loop_id + ': ' + t + ' is part of the control system (' + (a ? 'PLC/DCS machine 10.2' : (i.location || 'controller')) + ').', 'Run the trip in a separate safety logic solver (10.3) or hard-wired relay logic, and show it so.'));
    }));
    return out;
  }});
rule({id: 'SI-04', group: 'safety functions', title: 'Safety loops linked to the 10.3 SIS module', severity: 'medium', needs: 'loops',
  what: 'Each safety loop has chapter 10.3, and the project contains a safety instrumented system machine (chapter 10.3) so the SIS is on the monitoring plan.',
  why: 'The 10.3 module watches proof-test age, bypass hours, partial-stroke time and spurious trips. Without a 10.3 machine none of this is planned for the trips on the drawing.',
  source: S('SIS103', 'IEC61511'),
  check(x) {
    const sl = safetyLoops(x); if (!sl.length) return [];
    const out = sl.filter(l => str(l.chapter) && str(l.chapter) !== '10.3').map(l => F('SI-04', l.loop_id, 'Safety loop ' + l.loop_id + ': chapter is ' + l.chapter + ', not 10.3.', 'Set chapter 10.3.'));
    if (!x.assets.some(a => chOf(a) === '10.3')) out.push(F('SI-04', sl[0].loop_id, sl[0].loop_id + (sl.length > 1 ? ' and ' + (sl.length - 1) + ' more safety loop(s)' : '') + ': no safety instrumented system machine (chapter 10.3) in the project, so proof tests and bypasses are not monitored.', 'Add the SIS logic solver as a machine with chapter 10.3 (e.g. SIS-01) and link the trip logic to it.'));
    return out;
  }});
rule({id: 'SI-05', group: 'safety functions', title: 'Safety loop has a sensor; redundant sensors state their voting', severity: 'medium', needs: 'loops',
  what: 'Each safety loop has at least one sensor or switch. If it has two or more, the voting (1oo2, 2oo3, ...) is stated in the description or a voting column.',
  why: 'Without a sensor the trip cannot see the demand. With redundant sensors the voting decides both safety and spurious trips, and the 10.3 module checks the deviation between them.',
  source: S('SIS103') + ' (2oo3 transmitters, voting discrepancy); ' + S('IEC61511'),
  check(x) {
    const out = [];
    safetyLoops(x).forEach(l => {
      const ss = loopTags(l).filter(x.isFieldSensor);
      if (!ss.length) out.push(F('SI-05', l.loop_id, 'Safety loop ' + l.loop_id + ': no sensor or switch.', 'Add the trip sensor as the first member.'));
      else if (ss.length >= 2 && !votingStated(l)) out.push(F('SI-05', l.loop_id, 'Safety loop ' + l.loop_id + ': ' + ss.length + ' sensors (' + ss.join(', ') + ') but no voting stated.', 'State the voting, e.g. "2oo3" in the description.'));
    });
    return out;
  }});

// ===== PC: pumps and compressors =====
rule({id: 'PC-01', group: 'pumps and compressors', title: 'Minimum flow protection on centrifugal pumps', severity: 'medium', needs: 'lines',
  what: 'Each centrifugal pump (1.1) has a minimum-flow path: a recirculation line back to its source, an item named minimum flow / recirculation on its discharge, or a column min_flow stating how it is protected.',
  why: 'A centrifugal pump running against a closed valve churns the same water and overheats. DOE: provide a recirculation line from the pump discharge, upstream of the discharge valve, back to the supply.',
  source: S('DOE1018_1') + ' (Module 3, "Centrifugal pump protection", PDF p. 109); ' + S('DOE_PUMP'),
  check(x) {
    return x.assets.filter(a => isIn(a, CH.centrifugalPump) && x.touching(a.tag).length).filter(pm => {
      if (field(pm, 'min_flow')) return false;
      const src = new Set(x.inLines(pm.tag).map(l => x.far(l, pm.tag)).filter(Boolean));
      const outs = x.outLines(pm.tag);
      if (outs.some(l => RE.minflow.test(str(l.line_no) + ' ' + str(l.medium) + ' ' + field(l, 'service')) || src.has(x.far(l, pm.tag)))) return false;
      if (outs.some(l => x.itemsOn(l).some(i => RE.minflow.test(textOf(i))))) return false;
      return true;
    }).map(pm => F('PC-01', pm.tag, pm.tag + ' (centrifugal pump): no minimum-flow protection shown.', 'Add a minimum-flow recirculation line (with orifice or valve) back to the suction source, or state min_flow (e.g. "flow cannot fall below minimum because ...").'));
  }});
rule({id: 'PC-02', group: 'pumps and compressors', title: 'Check valve on the discharge of parallel machines or machines feeding a vessel', severity: 'medium', needs: 'lines',
  what: 'A pump or compressor with a parallel partner, or one that discharges into a vessel or tank, has a check (non-return) valve on each discharge line.',
  why: 'Without it the running machine drives flow backwards through the stopped one, or the vessel empties back through it. HSG39 shows non-return valves between compressor and receiver.',
  source: S('HSG39') + ' (figure p. 10, para 14); ' + S('DOE1018_2') + ' (check valves)',
  check(x) {
    const par = parallelGroups(x, CH.rotating.filter(c => c !== '1.8'));
    const out = [];
    x.assets.filter(a => isIn(a, ['1.1', '1.2', '1.5', '1.6', '1.7'])).forEach(m => {
      const outs = x.outLines(m.tag);
      const bad = outs.filter(l => (par.has(m.tag) || isIn(x.A.get(x.far(l, m.tag)), ['5.1', '5.2', '5.3'])) && !x.itemsOn(l).some(i => i.kind === 'check_valve') && x.kindOf(x.far(l, m.tag)) !== 'check_valve');
      if (bad.length) out.push(F('PC-02', m.tag, m.tag + ': no check valve on discharge ' + bad.map(l => l.line_no || '(unnumbered)').join(', ') + '.', 'Add a check valve on the discharge, between the machine and its isolation valve.'));
    });
    return out;
  }});
rule({id: 'PC-03', group: 'pumps and compressors', title: 'Strainer protecting pumps', severity: 'low', needs: 'lines',
  what: 'A positive-displacement pump (1.2) has a strainer on its suction (inline strainer, or a filter machine 5.4 as the source). A centrifugal pump (1.1) has a strainer on its suction or discharge side (inline or a 5.4 machine next to it).',
  why: 'Solids damage close-clearance PD pumps quickly; a clogged strainer is one of the blocked-flow causes DOE names. For centrifugal pumps a strainer either side is accepted because cooling-water systems often filter after the pump.',
  source: S('DOE1018_1') + ' (PDF p. 122 clogged strainer; Module 5 filters and strainers in vol. 2); ' + S('PRACTICE'),
  check(x) {
    const out = [];
    const hasStr = (ls, t) => ls.some(l => x.itemsOn(l).some(i => i.kind === 'strainer') || chOf(x.A.get(x.far(l, t))) === '5.4');
    x.assets.filter(a => isIn(a, CH.pumps) && x.touching(a.tag).length).forEach(pm => {
      const pd = chOf(pm) === '1.2';
      const ok = pd ? hasStr(x.inLines(pm.tag), pm.tag) : hasStr(x.touching(pm.tag), pm.tag);
      if (!ok) out.push(F('PC-03', pm.tag, pm.tag + ': no strainer ' + (pd ? 'on the suction' : 'on the suction or discharge side') + '.', 'Add a strainer (and its differential-pressure reading) on the ' + (pd ? 'suction' : 'suction or discharge') + ' line.'));
    });
    return out;
  }});
rule({id: 'PC-04', group: 'pumps and compressors', title: 'Anti-surge loop on centrifugal compressors', severity: 'high', needs: 'loops',
  what: 'Each centrifugal compressor (1.5) has a control loop whose id or description mentions surge, recycle or blow-off and that includes an instrument on the compressor or its lines, or the asset states anti_surge.',
  why: 'Below its minimum flow a centrifugal compressor surges: flow reverses, vibration rises and the machine can be damaged. DOE: control systems unload or blow off to avoid surge.',
  source: S('DOE_AIR') + ' (p. 14)',
  check(x) {
    return x.assets.filter(a => isIn(a, CH.centrifugalCompressor)).filter(c => {
      if (field(c, 'anti_surge')) return false;
      const near = new Set(x.instrumentsOf(c.tag).concat(x.touching(c.tag).flatMap(l => x.itemsOn(l).map(i => i.tag))).concat([c.tag]));
      return !x.loops.some(l => RE.surge.test(l.loop_id + ' ' + str(l.description)) && loopTags(l).some(t => near.has(t)));
    }).map(c => F('PC-04', c.tag, c.tag + ' (centrifugal compressor): no anti-surge loop.', 'Add the anti-surge loop (flow/pressure transmitters > surge controller > recycle or blow-off valve).'));
  }});
rule({id: 'PC-05', group: 'pumps and compressors', title: 'High discharge temperature trip on compressors', severity: 'high', needs: 'loops',
  what: 'Each compressor (1.5-1.7) has a temperature trip: a safety loop with a temperature sensor on the compressor or its discharge line, or a temperature switch (TSH/TSHH) watching it, or a column temp_trip.',
  why: 'HSG39: large compressors should have a thermal protective device near the discharge that shuts the compressor down automatically; hot oil-laden air can ignite.',
  source: S('HSG39') + ' (para 18, p. 7)',
  check(x) {
    return x.assets.filter(a => isIn(a, CH.compressors)).filter(c => {
      if (field(c, 'temp_trip')) return false;
      const near = new Set(x.instrumentsOf(c.tag).concat(x.outLines(c.tag).flatMap(l => x.itemsOn(l).filter(i => i.kind === 'instrument').map(i => i.tag))));
      const tNear = Array.from(near).filter(t => firstLetter(t) === 'T');
      if (tNear.some(t => x.roleOf(t) === 'switch')) return false;
      return !safetyLoops(x).some(l => loopTags(l).some(t => tNear.indexOf(t) >= 0));
    }).map(c => F('PC-05', c.tag, c.tag + ' (compressor): no high discharge temperature trip.', 'Add a temperature trip (TT > TSHH logic > motor stop) on the discharge and list it as a safety loop.'));
  }});
rule({id: 'PC-06', group: 'pumps and compressors', title: 'Cooling-water protection on water-cooled compressors', severity: 'medium', needs: 'lines',
  what: 'A compressor (1.5-1.7) with a liquid line (cooling water) has a flow or temperature instrument on that line, or a column coolant_protection.',
  why: 'HSG39: a water-cooled compressor needs a thermostat on the cooling water outlet that shuts it down, and a flow detector where the thermostat does not see "no flow".',
  source: S('HSG39') + ' (para 22, p. 8)',
  check(x) {
    return x.assets.filter(a => isIn(a, CH.compressors)).filter(c => {
      if (field(c, 'coolant_protection')) return false;
      const wl = x.touching(c.tag).filter(l => str(l.medium) && !RE.gas.test(str(l.medium)));
      if (!wl.length) return false;
      return !wl.some(l => x.itemsOn(l).some(i => i.kind === 'instrument' && /^[FT]/.test(firstLetter(i.tag))));
    }).map(c => F('PC-06', c.tag, c.tag + ' (water-cooled compressor): no flow or temperature instrument on its cooling-water line.', 'Add a cooling-water flow switch or outlet temperature trip on the cooling line.'));
  }});

// ===== TK: tanks =====
const tankMedium = (x, t) => [field(t, 'medium'), str(t.type_variant), str(t.name)].concat(x.touching(t.tag).map(l => str(l.medium))).join(' ');
// level measurements only: LY (relay/compute) and LIC (controller) do not measure
const levelInstr = (x, t) => x.instrumentsOf(t.tag).filter(i => firstLetter(i) === 'L' && ['sensor', 'switch', 'indicator'].indexOf(x.roleOf(i)) >= 0);
rule({id: 'TK-01', group: 'tanks', title: 'Level measurement on every storage tank', severity: 'medium',
  what: 'Each storage tank (5.2) has a level instrument (tag starting with L) watching it.',
  why: 'HSG176: the contents of each tank should be measured (gauging) so filling can be controlled.',
  source: S('HSG176') + ' (contents measurement, paras 133-137, pp. 33-34); ' + S('API2350'),
  check(x) {
    return x.assets.filter(a => isIn(a, CH.tank)).filter(t => !levelInstr(x, t).length).map(t => F('TK-01', t.tag, t.tag + ' (tank): no level instrument.', 'Add a level transmitter (LT) with watches_tag = ' + t.tag + '.'));
  }});
rule({id: 'TK-02', group: 'tanks', title: 'Independent high-high level trip that stops the filling', severity: 'high',
  what: 'Each storage tank (5.2) that is filled by a line has a high-high level device separate from the gauging instrument (a second L instrument, a switch LSHH, or one in a safety loop), and that safety loop acts on a valve or pump on the filling side.',
  why: 'HSG176: the high-high level trip should be independent of the gauging system. CAPECO (2009): no independent high-level alarm and no automatic overfill prevention; a gasoline tank overfilled and exploded.',
  source: S('HSG176') + ' (para 138, p. 34); ' + S('CSB_CAP') + ' (key findings, p. 11); ' + S('API2350'),
  check(x) {
    const out = [];
    x.assets.filter(a => isIn(a, CH.tank) && x.inLines(a.tag).length).forEach(t => {
      const lv = levelInstr(x, t);
      const sl = safetyLoops(x).filter(l => loopTags(l).some(m => lv.indexOf(m) >= 0));
      const hh = lv.filter(m => /^L(S|A)HH?$/.test((splitTag(m) || {}).letters || '') || sl.some(l => loopTags(l).indexOf(m) >= 0));
      const gauges = lv.filter(m => hh.indexOf(m) < 0);
      if (!hh.length) { out.push(F('TK-02', t.tag, t.tag + ' (tank): no high-high level trip.', 'Add an independent LSHH/LT in a safety loop that closes the inlet valve or stops the filling pump.')); return; }
      const ctl = new Set(); controlLoops(x).forEach(l => loopTags(l).forEach(m => ctl.add(m)));
      if (!gauges.length && hh.every(m => ctl.has(m))) { out.push(F('TK-02', t.tag, t.tag + ' (tank): the high-high device ' + hh.join(', ') + ' is also the gauging/control instrument, so it is not independent.', 'Add a separate high-high level sensor.')); return; }
      const fill = new Set(); x.inLines(t.tag).forEach(l => { x.itemsOn(l).forEach(i => fill.add(i.tag)); const u = x.far(l, t.tag); if (u) { fill.add(u); x.assets.filter(b => b.parent_tag === u).forEach(b => fill.add(b.tag)); } });
      if (!sl.some(l => loopTags(l).some(m => x.isFinal(m) && (fill.has(m) || fill.has(str((x.A.get(m) || {}).parent_tag)))))) out.push(F('TK-02', t.tag, t.tag + ' (tank): the high-high level trip does not act on a valve or pump on the filling side.', 'Make the safety loop close the inlet valve or stop the filling pump.'));
    });
    return out;
  }});
rule({id: 'TK-03', group: 'tanks', title: 'Vent on every storage tank', severity: 'medium',
  what: 'Each storage tank (5.2) shows a vent (item or machine named vent, breather, PVV or flame arrester on it or its lines), or a column vent is filled in.',
  why: 'HSG176: tanks need vents sized for filling, emptying and thermal breathing, or they are damaged by pressure or vacuum.',
  source: S('HSG176') + ' (vents, paras 141-146, pp. 34-35); ' + S('API2350'),
  check(x) {
    return x.assets.filter(a => isIn(a, CH.tank)).filter(t => !field(t, 'vent') && !x.inline.some(i => RE.vent.test(textOf(i)) && (i.watches_tag === t.tag || x.touching(t.tag).some(l => l.line_no && l.line_no === i.line_no))) && !x.assets.some(b => b.parent_tag === t.tag && RE.vent.test(textOf(b))))
      .map(t => F('TK-03', t.tag, t.tag + ' (tank): no vent shown.', 'Show the vent (open vent or pressure/vacuum valve) on the tank, or fill the vent column.'));
  }});
rule({id: 'TK-04', group: 'tanks', title: 'Flame arrester on vents of tanks with low-flashpoint liquids', severity: 'high',
  what: 'A fixed-roof storage tank (5.2) whose medium is a low-flashpoint flammable liquid (keyword list, or column flashpoint_C below 23) shows a flame arrester on its vent, or a column flame_arrester.',
  why: 'HSG176: a flame arrester should normally be fitted at the vent of a fixed-roof tank holding a liquid with flashpoint below 23 degC, so that a flame outside cannot enter the tank.',
  source: S('HSG176') + ' (para 145, p. 35)',
  check(x) {
    return x.assets.filter(a => isIn(a, CH.tank) && !/floating/i.test(str(a.type_variant))).filter(t => {
      const fp = Number(field(t, 'flashpoint_C'));
      const flam = (field(t, 'flashpoint_C') !== '' && isFinite(fp)) ? fp < 23 : RE.lowFlash.test(tankMedium(x, t));
      if (!flam || field(t, 'flame_arrester')) return false;
      return !x.inline.some(i => RE.arrester.test(textOf(i)) && (i.watches_tag === t.tag || x.touching(t.tag).some(l => l.line_no && l.line_no === i.line_no))) && !x.assets.some(b => b.parent_tag === t.tag && RE.arrester.test(textOf(b)));
    }).map(t => F('TK-04', t.tag, t.tag + ' (tank, low-flashpoint liquid): no flame arrester on the vent.', 'Add a flame arrester at the vent outlet and plan its regular cleaning.'));
  }});

// ===== LN: lines =====
rule({id: 'LN-01', group: 'lines', title: 'Line size stated', severity: 'low', needs: 'lines',
  what: 'Every line has a nominal size (size_DN, a number above 0).',
  why: 'The line list, valve sizes, relief capacity and isolation planning all need the size.',
  source: S('DOE1016', 'ISO10628', 'OSHA119'),
  check: x => x.lines.map((l, i) => [l, i]).filter(([l]) => !(Number(l.size_DN) > 0)).map(([l, i]) => F('LN-01', lineName(l, i), lineName(l, i) + ': no size.', 'Fill size_DN (DN in mm, or inch such as 6").'))});
rule({id: 'LN-02', group: 'lines', title: 'Line spec: piping class and medium stated', severity: 'low', needs: 'lines',
  what: 'Every line has a piping class (line_class) and a medium.',
  why: 'The class fixes pressure rating and material; OSHA PSI asks for materials of construction and design codes. Without it nobody can check a spec break.',
  source: S('OSHA119') + ' ((d)(3)(i)(A) materials of construction, (F) design codes); ' + S('DOE1016'),
  check: x => x.lines.map((l, i) => [l, i]).filter(([l]) => !str(l.line_class) || !str(l.medium)).map(([l, i]) => F('LN-02', lineName(l, i), lineName(l, i) + ': ' + [!str(l.line_class) ? 'no piping class' : '', !str(l.medium) ? 'no medium' : ''].filter(Boolean).join(' and ') + '.', 'Fill line_class and medium.'))});
rule({id: 'LN-03', group: 'lines', title: 'Insulation / tracing stated', severity: 'low', needs: 'lines',
  what: 'Every line states its insulation or tracing ("none" counts as stated).',
  why: 'Insulation and tracing change heat loss, personnel protection, corrosion under insulation inspection and the thermal-relief check (OP-05).',
  source: S('DOE1016', 'ISO10628'),
  check: x => x.lines.map((l, i) => [l, i]).filter(([l]) => !str(l.insulation) && !field(l, 'tracing')).map(([l, i]) => F('LN-03', lineName(l, i), lineName(l, i) + ': insulation / tracing not stated.', 'Fill insulation (none, H, P, heat traced ...).'))});
rule({id: 'LN-04', group: 'lines', title: 'Hot lines are insulated or guarded', severity: 'low', needs: 'lines',
  what: 'A line with a hot medium (steam, condensate, hot oil, by keyword) or leaving a compressor, boiler or fired heater has insulation other than "none".',
  why: 'Surfaces above about 60 degC can burn on touch; compressor discharge lines also carry hot air (HSG39 thermal hazards).',
  source: S('PRACTICE') + '; ' + S('HSG39') + ' (hazards of hot discharge)',
  check: x => x.lines.map((l, i) => [l, i]).filter(([l]) => (RE.hot.test(str(l.medium)) || isIn(x.A.get(x.ends(l).up), ['1.5', '1.6', '1.7', '4.5', '4.6'])) && (!str(l.insulation) || /^(none|no|-)$/i.test(str(l.insulation))))
    .map(([l, i]) => F('LN-04', lineName(l, i), lineName(l, i) + ' (' + (str(l.medium) || 'from ' + l.from_tag) + '): hot line with no insulation or guard.', 'Add personnel-protection insulation or a guard, and state it.'))});

// ===== MC: monitoring coverage (links the P&ID and the condition monitoring plan) =====
const LETTER_CODE = {V: 'VIB', T: 'TMP', P: 'PRS', F: 'FLW', L: 'LVL', S: 'SPD', A: 'ANA', E: 'ELE', I: 'ELE', J: 'ELE', W: 'FRC', Z: 'PRX'};
function catIndex(cat) {
  if (!cat || !cat.rows) return null;
  const cols = cat.cols || []; const byChapter = new Map();
  cat.rows.forEach(r => { const o = {}; cols.forEach((c, i) => { o[c] = r[i] || ''; }); if (!byChapter.has(o.chapter)) byChapter.set(o.chapter, []); byChapter.get(o.chapter).push(o); });
  const rules = (cat.rules || []).map(r => Object.assign({}, r, {re: new RegExp(r.pattern, 'i')}));
  return {byChapter, rules};
}
function needsOf(idx, chapter) { // same logic as CORE.chapterNeeds
  const rows = idx.byChapter.get(chapter) || []; const have = new Set();
  rows.forEach(r => { const c = idx.rules.filter(q => q.code !== 'OTH' && q.re.test(r.sensor)).map(q => q.code); (c.length ? c : ['OTH']).forEach(k => have.add(k)); });
  return idx.rules.filter(r => have.has(r.code)).map(r => ({code: r.code, label: r.label, how: r.how}));
}
function criticality(x) { // same algorithm as CORE.criticality
  const assets = x.assets; const byTag = x.A; const groups = new Map();
  x.connections.forEach(c => {
    if (c.kind === 'signal' || !byTag.has(c.from_tag) || !byTag.has(c.to_tag) || c.from_tag === c.to_tag) return;
    const key = c.kind + '|' + byTag.get(c.from_tag).chapter;
    if (!groups.has(c.to_tag)) groups.set(c.to_tag, new Map());
    const g = groups.get(c.to_tag); if (!g.has(key)) g.set(key, []); if (g.get(key).indexOf(c.from_tag) < 0) g.get(key).push(c.from_tag);
  });
  const res = assets.map(m => {
    const failed = new Set([m.tag]); let changed = true;
    while (changed) { changed = false; for (const a of assets) { if (failed.has(a.tag) || !groups.has(a.tag)) continue; for (const feeds of groups.get(a.tag).values()) { if (feeds.every(t => failed.has(t))) { failed.add(a.tag); changed = true; break; } } } }
    failed.delete(m.tag);
    const deps = assets.filter(a => failed.has(a.tag)).map(a => a.tag);
    const cons = Number(m.consequence) || 3; const df = m.duty === 'standby' ? 0.5 : 1;
    const depCons = deps.reduce((s, t) => s + (Number(byTag.get(t).consequence) || 3), 0);
    return {tag: m.tag, consequence: cons, score: df * (cons + depCons), n_dependents: deps.length};
  });
  res.sort((a, b) => (b.score - a.score) || (a.tag < b.tag ? -1 : a.tag > b.tag ? 1 : 0));
  res.forEach((r, i) => { r.rank = i + 1; });
  return res;
}
// critical = in the top third of the criticality list (ties included) or consequence 5
function criticalSet(x) {
  const cr = criticality(x); if (!cr.length) return {set: new Set(), cr};
  const share = Number(x.ctx.critical_share) || 1 / 3;
  const cut = cr[Math.max(0, Math.ceil(cr.length * share) - 1)].score;
  return {set: new Set(cr.filter(r => r.score >= cut || r.consequence >= 5).map(r => r.tag)), cr};
}
function coveredCodes(x, tag) {
  const idx = x.cat; const labelCode = new Map(idx.rules.map(r => [r.label, r.code]));
  const have = new Set(x.sensors.filter(s => s.tag === tag).map(s => labelCode.get(s.sensor) || s.sensor));
  x.instrumentsOf(tag).forEach(t => { const c = LETTER_CODE[firstLetter(t)]; if (c) have.add(c); });
  return have;
}
rule({id: 'MC-01', group: 'monitoring coverage', title: 'Critical machines have the monitoring points their catalogue rows ask for', severity: 'medium', needs: 'catalogue',
  what: 'Each critical machine (top third of the planner criticality list, or consequence 5) has a sensor point or a P&ID instrument for every online or route sensor type its catalogue chapter asks for.',
  why: 'The catalogue lists the failure modes of each machine type and the reading that shows each one early. A critical machine missing one of those readings can fail unseen.',
  source: S('CAT'),
  check(x) {
    const {set} = criticalSet(x); const out = [];
    x.assets.filter(a => set.has(a.tag)).forEach(a => {
      const need = needsOf(x.cat, chOf(a)).filter(n => n.how !== 'data');
      const have = coveredCodes(x, a.tag);
      const miss = need.filter(n => !have.has(n.code));
      if (miss.length) out.push(F('MC-01', a.tag, a.tag + ' (critical, chapter ' + chOf(a) + '): no point for ' + miss.map(n => n.label).join(', ') + '.', 'Add the missing sensor points (Plan tab "Generate points" does this from the catalogue) or a P&ID instrument with watches_tag = ' + a.tag + '.'));
    });
    return out;
  }});
rule({id: 'MC-02', group: 'monitoring coverage', title: 'Critical machines are monitored', severity: 'medium', needs: 'catalogue',
  what: 'A critical machine (as in MC-01) does not have monitoring "none".',
  why: 'Monitoring "none" means the machine is left out of both the online system and the walk route.',
  source: S('CAT'),
  check(x) {
    const {set} = criticalSet(x);
    return x.assets.filter(a => set.has(a.tag) && low(a.monitoring) === 'none').map(a => F('MC-02', a.tag, a.tag + ' (critical): monitoring is "none".', 'Set monitoring to online or route.'));
  }});
rule({id: 'MC-03', group: 'monitoring coverage', title: 'P&ID instrument readings are used by the monitoring plan', severity: 'low', needs: 'catalogue',
  what: 'When a P&ID instrument watches a machine and measures a variable the machine\'s catalogue chapter asks for, the machine also has a sensor point of that type in the monitoring plan.',
  why: 'This is the link from P&ID to monitoring: a process transmitter that already exists can feed the condition monitoring instead of a new sensor, but only if the plan knows about it.',
  source: S('CAT', 'ISA51'),
  check(x) {
    const out = []; const labelCode = new Map(x.cat.rules.map(r => [r.label, r.code]));
    x.inline.filter(i => i.kind === 'instrument' && i.watches_tag && x.A.has(i.watches_tag)).forEach(i => {
      const code = LETTER_CODE[firstLetter(i.tag)]; if (!code) return;
      const a = x.A.get(i.watches_tag);
      if (!needsOf(x.cat, chOf(a)).some(n => n.code === code && n.how !== 'data')) return;
      if (x.sensors.some(s => s.tag === a.tag && (labelCode.get(s.sensor) || s.sensor) === code)) return;
      out.push(F('MC-03', i.tag, i.tag + ': measures ' + code + ' on ' + a.tag + ', which its catalogue chapter asks for, but the monitoring plan has no ' + code + ' point for ' + a.tag + '.', 'Add a sensor point for ' + a.tag + ' (type ' + code + ') and note that ' + i.tag + ' is its source.'));
    });
    return out;
  }});

// ---------- runner ----------
function run(project, ctx) {
  const x = build(project || {}, ctx);
  x.cat = catIndex(x.ctx.catalogue);
  const rules = RULES.map(r => {
    const meta = {id: r.id, group: r.group, title: r.title, what: r.what, why: r.why, severity: r.severity, source: r.source, verify: r.verify, skipped: '', findings: []};
    if (r.needs === 'catalogue' && !x.cat) { meta.skipped = 'no catalogue given'; return meta; }
    try { meta.findings = r.check(x) || []; } catch (e) { meta.skipped = 'rule error: ' + e.message; }
    return meta;
  });
  return {rules, total: rules.reduce((s, r) => s + r.findings.length, 0), version: VERSION};
}
const VERSION = 'pid-rules 2026-12-27';
const LEGACY = ['relief', 'isolation', 'unlinked', 'sis_final', 'line_id'];
const api = {VERSION, RULES, LEGACY, SOURCES: SRC, run, classifyTag, splitTag, loopTags, criticality: p => criticality(build(p || {}, {})), needsOf: (cat, ch) => needsOf(catIndex(cat), ch)};
if (typeof module !== 'undefined' && module.exports) module.exports = api;
if (root) root.PCM_RULES = api;
})(typeof window !== 'undefined' ? window : (typeof globalThis !== 'undefined' ? globalThis : null));
