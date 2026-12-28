// pid-dexpi.js - DEXPI (Proteus XML) P&ID import and export for the plant layout planner.
// Written 27 Dec 2026. Plain JavaScript, no packages.
// Browser: <script src="modules/pid-dexpi.js"></script> sets window.PCM_DEXPI.
// Node:    const D = require('./modules/pid-dexpi.js');
//
// importDexpi(xmlText, existingProject, opts) -> {tables:{equipment, lines, inline, loops, pid_layout}, report:[{level, text}], stats, own, error?}
//   Reads the file only. It never changes existingProject. Use mergeDexpi() after the user has confirmed the report.
// exportDexpi(project, opts) -> xmlText (DEXPI 1.3 / Proteus 4.1.1 structure). With opts.withReport -> {xml, report}.
// mergeDexpi(project, result, opts) -> {project, added, kept}  (new machines added, existing machines kept, P&ID tables replaced)
//
// Units: lengths in m, nominal sizes as DN (mm), pressure in Pa, temperature in degC, flow in m3/s, power in W,
// speed in 1/s, area in m2, volume in m3, percent as a fraction 0-1. P&ID positions (pid_layout) are drawing units:
// 1 unit = opts.mmPerUnit mm of the DEXPI drawing sheet (default 5 mm), y pointing down like the P&ID view.
// The downloaded file is only parsed as XML text. Nothing in it is executed. DTDs with entity declarations are refused.
(function (root, factory) {
  const api = factory();
  if (typeof module === 'object' && module.exports) module.exports = api;
  if (typeof window !== 'undefined') window.PCM_DEXPI = api;
})(this, function () {
  'use strict';

  const OWN_SET = 'PlantCMAttributes';          // our own attribute set: makes our own files read back exactly
  const MM_PER_UNIT = 5;
  const MAX_CHARS = 60 * 1024 * 1024;

  // ---------------------------------------------------------------- XML reading
  // Node tree: {name (local name, no prefix), qname, attrs, children, text, parent}
  const ENT = {lt: '<', gt: '>', amp: '&', quot: '"', apos: "'"};
  function lineOf(s, i) { let n = 1; for (let k = 0; k < i && k < s.length; k++) if (s.charCodeAt(k) === 10) n++; return n; }
  function xmlErr(s, i, msg) { const e = new Error('line ' + lineOf(s, i) + ': ' + msg); e.xml = true; return e; }
  function decode(s, src, at) {
    if (s.indexOf('&') < 0) return s;
    return s.replace(/&([^;&\s]{0,12});?/g, (m, name) => {
      if (m[m.length - 1] !== ';') throw xmlErr(src, at, 'a "&" that does not start an entity (write &amp;)');
      if (ENT[name] !== undefined) return ENT[name];
      let code = NaN;
      if (/^#x[0-9a-fA-F]+$/.test(name)) code = parseInt(name.slice(2), 16);
      else if (/^#[0-9]+$/.test(name)) code = parseInt(name.slice(1), 10);
      if (!isFinite(code) || code > 0x10FFFF) throw xmlErr(src, at, 'unknown entity &' + name + ';');
      return String.fromCodePoint(code);
    });
  }
  const NAME_RE = /^[A-Za-z_:][\w.:-]*/;
  function parseXmlLite(text) {
    let s = String(text == null ? '' : text);
    if (s.charCodeAt(0) === 0xFEFF) s = s.slice(1);
    const doc = {name: '#document', qname: '#document', attrs: {}, children: [], text: '', parent: null};
    const stack = [doc]; let i = 0; const n = s.length;
    const top = () => stack[stack.length - 1];
    while (i < n) {
      const lt = s.indexOf('<', i);
      const chunk = s.slice(i, lt < 0 ? n : lt);
      if (chunk) {
        if (stack.length > 1) top().text += decode(chunk, s, i);
        else if (chunk.trim()) throw xmlErr(s, i, 'text outside the root element');
      }
      if (lt < 0) break;
      if (s.startsWith('<!--', lt)) { const e = s.indexOf('-->', lt + 4); if (e < 0) throw xmlErr(s, lt, 'comment is not closed'); i = e + 3; continue; }
      if (s.startsWith('<![CDATA[', lt)) { const e = s.indexOf(']]>', lt + 9); if (e < 0 || stack.length < 2) throw xmlErr(s, lt, 'bad CDATA section'); top().text += s.slice(lt + 9, e); i = e + 3; continue; }
      if (s.startsWith('<?', lt)) { const e = s.indexOf('?>', lt + 2); if (e < 0) throw xmlErr(s, lt, 'processing instruction is not closed'); i = e + 2; continue; }
      if (s.startsWith('<!', lt)) {
        const e = s.indexOf('>', lt + 2); if (e < 0) throw xmlErr(s, lt, 'declaration is not closed');
        if (/^<!DOCTYPE/i.test(s.slice(lt, lt + 9)) && s.slice(lt, e).indexOf('[') >= 0) throw xmlErr(s, lt, 'a DTD with its own declarations is not accepted (entity expansion risk)');
        i = e + 1; continue;
      }
      if (s[lt + 1] === '/') {
        const m = /^<\/([A-Za-z_:][\w.:-]*)\s*>/.exec(s.slice(lt, lt + 300));
        if (!m) throw xmlErr(s, lt, 'bad closing tag');
        if (stack.length < 2 || top().qname !== m[1]) throw xmlErr(s, lt, 'closing tag </' + m[1] + '> does not match ' + (stack.length < 2 ? 'any open element' : '<' + top().qname + '>'));
        stack.pop(); i = lt + m[0].length; continue;
      }
      // opening tag
      const nm = NAME_RE.exec(s.slice(lt + 1, lt + 301));
      if (!nm) throw xmlErr(s, lt, 'a "<" that does not start a tag (write &lt;)');
      if (stack.length === 1 && doc.children.length) throw xmlErr(s, lt, 'a second root element <' + nm[0] + '>');
      let j = lt + 1 + nm[0].length; const attrs = {}; let selfClose = false;
      for (;;) {
        const ws = /^\s*/.exec(s.slice(j, j + 1000))[0]; j += ws.length;
        if (j >= n) throw xmlErr(s, lt, 'tag <' + nm[0] + '> is not closed');
        if (s[j] === '>') { j++; break; }
        if (s[j] === '/' && s[j + 1] === '>') { selfClose = true; j += 2; break; }
        if (!ws) throw xmlErr(s, j, 'missing space between attributes in <' + nm[0] + '>');
        const an = NAME_RE.exec(s.slice(j, j + 300));
        if (!an) throw xmlErr(s, j, 'bad attribute in <' + nm[0] + '>');
        j += an[0].length;
        const eq = /^\s*=\s*/.exec(s.slice(j, j + 200));
        if (!eq) throw xmlErr(s, j, 'attribute ' + an[0] + ' has no value');
        j += eq[0].length;
        const q = s[j]; if (q !== '"' && q !== "'") throw xmlErr(s, j, 'attribute ' + an[0] + ' value is not quoted');
        const e = s.indexOf(q, j + 1); if (e < 0) throw xmlErr(s, j, 'attribute ' + an[0] + ' value is not closed');
        const raw = s.slice(j + 1, e);
        if (raw.indexOf('<') >= 0) throw xmlErr(s, j, 'a "<" inside the value of ' + an[0]);
        if (Object.prototype.hasOwnProperty.call(attrs, an[0])) throw xmlErr(s, j, 'attribute ' + an[0] + ' appears twice');
        attrs[an[0]] = decode(raw.replace(/[\t\n\r]/g, ' '), s, j);   // literal tabs and line breaks become spaces (XML 1.0, 3.3.3); &#10; stays a line break
        j = e + 1;
      }
      const node = {name: nm[0].replace(/^.*:/, ''), qname: nm[0], attrs, children: [], text: '', parent: top()};
      top().children.push(node);
      if (!selfClose) stack.push(node);
      i = j;
    }
    if (stack.length > 1) throw xmlErr(s, n, 'element <' + top().qname + '> is not closed (the file may be cut off)');
    if (!doc.children.length) throw xmlErr(s, 0, 'no root element (empty or not XML)');
    return doc;
  }
  // Browser path: DOMParser, then the same node tree
  function domToTree(el, parent) {
    const attrs = {}; for (let k = 0; k < el.attributes.length; k++) attrs[el.attributes[k].name] = el.attributes[k].value;
    const node = {name: el.localName, qname: el.nodeName, attrs, children: [], text: '', parent};
    for (let c = el.firstChild; c; c = c.nextSibling) {
      if (c.nodeType === 1) node.children.push(domToTree(c, node));
      else if (c.nodeType === 3 || c.nodeType === 4) node.text += c.nodeValue;
    }
    return node;
  }
  function parseXml(text, opts) {
    const s = String(text == null ? '' : text);
    if (/<!ENTITY/i.test(s)) throw new Error('the file declares its own XML entities; this is refused (entity expansion risk)');
    if (!(opts && opts.forceLite) && typeof DOMParser !== 'undefined') {
      const dom = new DOMParser().parseFromString(s, 'application/xml');
      const pe = dom.getElementsByTagName('parsererror')[0];
      if (pe || !dom.documentElement) throw new Error((pe && pe.textContent || 'the browser could not read the XML').replace(/\s+/g, ' ').trim().slice(0, 300));
      const doc = {name: '#document', qname: '#document', attrs: {}, children: [], text: '', parent: null};
      doc.children.push(domToTree(dom.documentElement, doc));
      return doc;
    }
    return parseXmlLite(s);
  }

  // ---------------------------------------------------------------- tree helpers
  const kids = (n, name) => n.children.filter(c => !name || c.name === name);
  const kid = (n, name) => n.children.find(c => c.name === name) || null;
  function findAll(n, name, out) { out = out || []; for (const c of n.children) { if (c.name === name) out.push(c); findAll(c, name, out); } return out; }
  function walk(n, fn) { fn(n); for (const c of n.children) walk(c, fn); }
  function ancestor(n, name) { for (let p = n.parent; p; p = p.parent) if (p.name === name) return p; return null; }
  const num = v => { const x = Number(String(v).replace(',', '.')); return isFinite(x) ? x : NaN; };
  const r3 = x => Math.round(x * 1000) / 1000;
  const r9 = x => Number(x.toPrecision(12));
  const str = v => (v === undefined || v === null) ? '' : String(v).trim();
  function words(cls) { const w = String(cls || '').replace(/([a-z0-9])([A-Z])/g, '$1 $2').replace(/([A-Z])([A-Z][a-z])/g, '$1 $2').toLowerCase(); return w.charAt(0).toUpperCase() + w.slice(1); }

  // generic attributes directly on an element: {Name: [{value, units, format, lang}]}
  function gaList(n, set) {
    const out = {};
    for (const g of kids(n, 'GenericAttributes')) {
      const s = g.attrs.Set || '';
      if (set ? s !== set : s === OWN_SET) continue;
      for (const a of kids(g, 'GenericAttribute')) {
        const nm = a.attrs.Name; if (!nm) continue;
        (out[nm] = out[nm] || []).push({value: a.attrs.Value !== undefined ? a.attrs.Value : '', units: a.attrs.Units || '', format: a.attrs.Format || '', lang: a.attrs.Language || ''});
      }
    }
    return out;
  }
  function ga(list, name) {
    const v = list[name]; if (!v || !v.length) return '';
    const en = v.find(x => /^en/i.test(x.lang)) || v.find(x => !x.lang) || v[0];
    return str(en.value);
  }
  function ownRow(n) {
    const g = kids(n, 'GenericAttributes').find(x => x.attrs.Set === OWN_SET);
    if (!g) return null;
    const row = {};
    for (const a of kids(g, 'GenericAttribute')) {
      const nm = a.attrs.Name; if (!nm) continue;
      const v = a.attrs.Value !== undefined ? a.attrs.Value : '';
      row[nm] = a.attrs.Format === 'double' && v !== '' && isFinite(Number(v)) ? Number(v) : v;
    }
    return row;
  }
  function assocs(n, type) { return kids(n, 'Association').filter(a => !type || a.attrs.Type === type).map(a => a.attrs.ItemID).filter(Boolean); }

  // ---------------------------------------------------------------- units to SI
  const UNITS = {
    millimetre: [0.001, 'm'], millimeter: [0.001, 'm'], mm: [0.001, 'm'], centimetre: [0.01, 'm'], metre: [1, 'm'], meter: [1, 'm'], m: [1, 'm'], kilometre: [1000, 'm'],
    inch: [0.0254, 'm'], foot: [0.3048, 'm'],
    metresquared: [1, 'm2'], millimetresquared: [1e-6, 'm2'], squaremetre: [1, 'm2'],
    metrecubed: [1, 'm3'], cubicmetre: [1, 'm3'], litre: [0.001, 'm3'],
    metrecubedperhour: [1 / 3600, 'm3_s'], metrecubedpersecond: [1, 'm3_s'], metrecubedperminute: [1 / 60, 'm3_s'], litrepersecond: [0.001, 'm3_s'], litreperminute: [1 / 60000, 'm3_s'], litreperhour: [1 / 3600000, 'm3_s'],
    kilogramperhour: [1 / 3600, 'kg_s'], kilogrampersecond: [1, 'kg_s'], tonneperhour: [1000 / 3600, 'kg_s'], kilogram: [1, 'kg'], tonne: [1000, 'kg'],
    bar: [1e5, 'Pa'], millibar: [100, 'Pa'], pascal: [1, 'Pa'], kilopascal: [1000, 'Pa'], megapascal: [1e6, 'Pa'], bargauge: [1e5, 'Pa'], barg: [1e5, 'Pa'],
    degreecelsius: [1, 'degC'], kelvin: [1, 'degC', -273.15], degreefahrenheit: [5 / 9, 'degC', -32 * 5 / 9],
    watt: [1, 'W'], kilowatt: [1000, 'W'], megawatt: [1e6, 'W'],
    reciprocalminute: [1 / 60, '1_s'], revolutionperminute: [1 / 60, '1_s'], reciprocalsecond: [1, '1_s'], hertz: [1, '1_s'],
    percent: [0.01, 'frac'], volt: [1, 'V'], kilovolt: [1000, 'V'], ampere: [1, 'A']
  };
  function toSI(value, units) {
    const u = UNITS[String(units || '').toLowerCase().replace(/[^a-z]/g, '')];
    const x = num(value);
    if (!u || !isFinite(x)) return null;
    return {value: r9(x * u[0] + (u[2] || 0)), unit: u[1]};
  }
  const NICE = {UpperLimitDesignPressure: 'design_p_max', LowerLimitDesignPressure: 'design_p_min', UpperLimitDesignTemperature: 'design_T_max', LowerLimitDesignTemperature: 'design_T_min',
    UpperLimitOperatingPressure: 'oper_p_max', LowerLimitOperatingPressure: 'oper_p_min', UpperLimitOperatingTemperature: 'oper_T_max', LowerLimitOperatingTemperature: 'oper_T_min',
    DesignVolumeFlowRate: 'design_flow', DesignPressureHead: 'design_head', DesignShaftPower: 'design_power', DesignRotationalSpeed: 'design_speed', DesignHeatFlowRate: 'design_heat',
    DesignHeatTransferArea: 'design_area', 'NominalCapacity(Volume)': 'capacity', NominalCapacityVolume: 'capacity', SetPressureHigh: 'set_p_high', SetPressureLow: 'set_p_low',
    InsulationThickness: 'insulation_thickness', Height: 'height', InsideDiameter: 'inside_diameter', CylinderLength: 'cylinder_length', TubeLength: 'tube_length', Inclination: 'inclination'};
  // copy every attribute that has units into SI columns; returns list of names that could not be converted
  function unitColumns(list, row, report, what) {
    for (const name of Object.keys(list)) {
      const a = list[name].find(x => x.units);
      if (!a || a.value === '' || name === 'NominalDiameter') continue;
      const si = toSI(a.value, a.units);
      if (!si) { report('warn', what + ': attribute ' + name + ' = ' + a.value + ' ' + a.units + ' was not copied (unit not known to the importer).'); continue; }
      row[(NICE[name] || 'dexpi_' + name.replace(/[^\w]+/g, '_')) + '_' + si.unit] = si.value;
    }
  }

  // ---------------------------------------------------------------- class maps
  // DEXPI equipment class -> machine-guide chapter. Exact names first, then word rules (marked as guessed).
  const EQ_EXACT = {
    CentrifugalPump: '1.1', ReciprocatingPump: '1.2', RotaryPump: '1.2', DisplacementPump: '1.2', ScrewPump: '1.2', GearPump: '1.2', DiaphragmPump: '1.2', LiquidRingVacuumPump: '1.8', VacuumPump: '1.8',
    CentrifugalFan: '1.3', RadialFan: '1.3', CentrifugalBlower: '1.3', Blower: '1.3', Fan: '1.3', AxialFan: '1.4', AxialBlower: '1.4',
    CentrifugalCompressor: '1.5', AxialCompressor: '1.5', RotaryCompressor: '1.6', ScrewCompressor: '1.6', ReciprocatingCompressor: '1.7',
    Agitator: '1.9', Mixer: '1.9', StaticMixer: '1.9', Centrifuge: '1.10', DecanterCentrifuge: '1.10',
    AlternatingCurrentMotor: '2.1', ElectricMotor: '2.1', Motor: '2.1', DirectCurrentMotor: '2.4', SteamTurbine: '2.5', GasTurbine: '2.6', CombustionEngine: '2.7',
    Gearbox: '3.3', GearBox: '3.3',
    TubularHeatExchanger: '4.1', ShellAndTubeHeatExchanger: '4.1', PlateHeatExchanger: '4.2', PlateAndShellHeatExchanger: '4.2', SpiralHeatExchanger: '4.2',
    AirCoolingSystem: '4.3', AirCooledHeatExchanger: '4.3', CoolingTower: '4.4', WetCoolingTower: '4.4', DryCoolingTower: '4.4',
    Boiler: '4.5', SteamGenerator: '4.5', Furnace: '4.6', FiredHeater: '4.6',
    PressureVessel: '5.1', Vessel: '5.1', Tank: '5.2', Silo: '5.2', ProcessColumn: '5.3', Column: '5.3', Reactor: '5.3',
    Filter: '5.4', LiquidFilter: '5.4', GasFilter: '5.4', Strainer: '5.4',
    Conveyor: '7.1', BeltConveyor: '7.1', ScrewConveyor: '7.2', BucketElevator: '7.3', Crane: '7.4', Hoist: '7.4',
    Transformer: '9.1'
  };
  const EQ_WORDS = [[/VacuumPump/, '1.8'], [/CentrifugalPump/, '1.1'], [/Pump/, '1.2'], [/Displacer/, '1.2'], [/AxialFan|AxialBlower/, '1.4'], [/Fan|Blower/, '1.3'], [/ReciprocatingCompressor/, '1.7'],
    [/ScrewCompressor|RotaryCompressor/, '1.6'], [/Compressor/, '1.5'], [/Agitator|Mixer/, '1.9'], [/Centrifuge/, '1.10'], [/DirectCurrentMotor/, '2.4'], [/Motor/, '2.1'],
    [/SteamTurbine/, '2.5'], [/GasTurbine/, '2.6'], [/Engine/, '2.7'], [/PlateHeatExchanger|Plate.*Exchanger/, '4.2'], [/AirCool/, '4.3'], [/CoolingTower/, '4.4'], [/HeatExchanger|Exchanger|Evaporator|Condenser/, '4.1'],
    [/Boiler|SteamGenerator/, '4.5'], [/Furnace|Heater/, '4.6'], [/Column|Reactor/, '5.3'], [/Tank|Silo/, '5.2'], [/Vessel|Drum|Separator/, '5.1'], [/Filter|Strainer/, '5.4'],
    [/Conveyor/, '7.1'], [/Crane|Hoist/, '7.4'], [/Gear/, '3.3']];
  function chapterOfClass(cls) {
    if (EQ_EXACT[cls]) return {ch: EQ_EXACT[cls], how: 'mapped'};
    for (const [re, ch] of EQ_WORDS) if (re.test(cls)) return {ch, how: 'guessed'};
    return {ch: '', how: 'none'};
  }
  // chapter -> DEXPI class used when exporting (CustomEquipment where DEXPI has no clear class)
  const CH_CLASS = {'1.1': 'CentrifugalPump', '1.2': 'ReciprocatingPump', '1.3': 'CentrifugalFan', '1.4': 'AxialFan', '1.5': 'CentrifugalCompressor', '1.6': 'RotaryCompressor',
    '1.7': 'ReciprocatingCompressor', '1.9': 'Agitator', '1.10': 'Centrifuge', '2.1': 'AlternatingCurrentMotor', '2.2': 'AlternatingCurrentMotor', '2.3': 'AlternatingCurrentMotor', '2.4': 'DirectCurrentMotor',
    '2.5': 'SteamTurbine', '2.6': 'GasTurbine', '2.7': 'CombustionEngine', '4.1': 'TubularHeatExchanger', '4.2': 'PlateHeatExchanger', '4.3': 'AirCoolingSystem', '4.4': 'CoolingTower',
    '4.5': 'SteamGenerator', '4.6': 'Furnace', '5.1': 'PressureVessel', '5.2': 'Tank', '5.3': 'ProcessColumn', '5.4': 'Filter', '7.1': 'Conveyor', '7.4': 'Crane'};
  const CLASS_URI = {PipingNetworkSystem: 'http://data.posccaesar.org/rdl/RDS270359', PipingNetworkSegment: 'http://data.posccaesar.org/rdl/RDS267704', Nozzle: 'http://data.posccaesar.org/rdl/RDS415214',
    CentrifugalPump: 'http://data.posccaesar.org/rdl/RDS416834', GlobeValve: 'http://data.posccaesar.org/rdl/RDS416204', BallValve: 'http://data.posccaesar.org/rdl/RDS416654',
    SwingCheckValve: 'http://data.posccaesar.org/rdl/RDS610424', GateValve: 'http://data.posccaesar.org/rdl/RDS416069'};
  const uri = cls => CLASS_URI[cls] || 'http://sandbox.dexpi.org/rdl/' + cls;
  const AU = name => 'http://sandbox.dexpi.org/rdl/' + name;

  // piping component class -> inline kind (null = fitting, not an inline item of the planner)
  function kindOfPiping(cls, actuated) {
    if (/Safety|Relief|RuptureDisc|BurstingDisc|Breather|FlameArrester/i.test(cls)) return /FlameArrester/i.test(cls) ? null : 'relief_valve';
    if (/Check/i.test(cls)) return 'check_valve';
    if (/Strainer|Filter/i.test(cls)) return 'strainer';
    if (/Valve|Cock/i.test(cls)) {
      if (actuated) return /Ball|Butterfly|Gate|Plug|ShutOff|Shutoff/i.test(cls) ? 'onoff_valve' : 'control_valve';
      if (/^OperatedValve$|ControlValve/i.test(cls)) return 'control_valve';
      return 'manual_valve';
    }
    return null;
  }
  const KIND_CLASS = {control_valve: 'GlobeValve', onoff_valve: 'BallValve', relief_valve: 'SpringLoadedGlobeSafetyValve', check_valve: 'SwingCheckValve', manual_valve: 'GateValve', strainer: 'Strainer'};
  const KIND_CHAPTER = {control_valve: '6.2', onoff_valve: '6.3', relief_valve: '6.4', check_valve: '6.3', manual_valve: '6.3', strainer: '5.4', instrument: '10.1'};

  // ISA / IEC 62424 instrument tag <-> DEXPI category, modifier, functions, number
  function splitInstTag(tag) {
    const m = /^([A-Z]+)[\s-]*([0-9][\w.\/-]*)?$/i.exec(str(tag));
    if (!m) return null;
    const L = m[1].toUpperCase();
    const cat = L[0]; let mod = '', fn = L.slice(1);
    if (fn.length > 1 && /^[DFQKJM]/.test(fn)) { mod = fn[0]; fn = fn.slice(1); }
    return {cat, mod, fn, number: m[2] || ''};
  }
  const LOC_OUT = {field: 'Field', panel: 'LocalPanel', local: 'LocalPanel', shared: 'CentralLocation', dcs: 'CentralLocation', plc: 'CentralLocation'};
  function locIn(v) { const s = str(v).toLowerCase(); if (!s) return ''; if (/field/.test(s)) return 'field'; if (/central|control ?room|ccr/.test(s)) return 'shared'; if (/local|panel/.test(s)) return 'panel'; return ''; }
  const cleanTag = t => str(t).replace(/[\s,;>]+/g, '-').replace(/-+/g, '-').replace(/^-|-$/g, '');

  // ---------------------------------------------------------------- import
  function emptyTables() { return {equipment: [], lines: [], inline: [], loops: [], pid_layout: []}; }
  function importDexpi(xmlText, existingProject, opts) {
    opts = opts || {};
    const report = []; const R = (level, text) => report.push({level, text});
    const fail = msg => ({tables: emptyTables(), report: [{level: 'error', text: msg}], stats: {}, own: false, error: msg});
    if (typeof xmlText !== 'string' || !xmlText.trim()) return fail('The file is empty.');
    if (xmlText.length > MAX_CHARS) return fail('The file is larger than ' + (MAX_CHARS / 1048576) + ' MB; it was not read.');
    let doc;
    try { doc = parseXml(xmlText, opts); } catch (e) { return fail('The file is not well-formed XML, so nothing was imported. ' + e.message); }
    const pm = doc.children[0];
    if (!pm || pm.name !== 'PlantModel') return fail('The root element is <' + (pm ? pm.qname : '?') + '>, not <PlantModel>: this is not a Proteus / DEXPI P&ID file.');
    try { return readPlantModel(pm, existingProject, opts, report, R); }
    catch (e) { return fail('The DEXPI file could not be read: ' + (e && e.message ? e.message : String(e))); }
  }

  function readPlantModel(pm, existing, opts, report, R) {
    const mmPerUnit = Number(opts.mmPerUnit) || MM_PER_UNIT;
    // the shape catalogue holds symbol definitions (they look like Equipment and PipingComponent elements): leave it out
    const shapeCat = pm.children.filter(c => c.name === 'ShapeCatalogue');
    pm = Object.assign({}, pm, {children: pm.children.filter(c => c.name !== 'ShapeCatalogue')});
    pm.children.forEach(c => { c.parent = pm; });
    const info = kid(pm, 'PlantInformation');
    const ia = info ? info.attrs : {};
    const unitsName = str(ia.Units || 'mm');
    const UF = {mm: 1, millimetre: 1, millimeter: 1, cm: 10, centimetre: 10, m: 1000, metre: 1000, meter: 1000, inch: 25.4, in: 25.4, ft: 304.8, foot: 304.8, feet: 304.8};
    let toMM = UF[unitsName.toLowerCase()];
    if (!toMM) { toMM = 1; R('warn', 'Drawing units "' + unitsName + '" are not known; millimetres were assumed for the P&ID positions.'); }
    const version = str(ia.ApplicationVersion) || (str(ia.SchemaVersion) === '4.0.1' ? '1.2 (Proteus 4.0.1)' : '');
    R('info', 'File: ' + (str(ia.Application) || 'Proteus') + ' ' + (version || '(version not stated)') + ', schema ' + (str(ia.SchemaVersion) || '?') + ', from "' + (str(ia.OriginatingSystem) || 'unknown tool') + '". Drawing units: ' + unitsName + '.');

    // index every element with an ID
    const byId = new Map(); let dupIds = 0;
    walk(pm, n => { const id = n.attrs && n.attrs.ID; if (id) { if (byId.has(id)) dupIds++; else byId.set(id, n); } });
    if (dupIds) R('warn', dupIds + ' element IDs appear more than once; the first one was used.');
    const own = !opts.ignoreOwnAttributes && (() => { let f = false; walk(pm, n => { if (!f && n.name === 'GenericAttributes' && n.attrs.Set === OWN_SET) f = true; }); return f; })();
    if (own) R('info', 'The file carries planner data (attribute set ' + OWN_SET + '): it was written by this planner, so tables are read back exactly.');

    const exAssets = new Set(((existing && existing.assets) || []).map(a => a.tag));
    const usedTags = new Set();
    function uniqueTag(t, what) {
      let u = t, k = 2; while (usedTags.has(u)) u = t + '-' + (k++);
      if (u !== t) R('guess', what + ': tag "' + t + '" is used twice in the file; this one was renamed "' + u + '".');
      usedTags.add(u); return u;
    }

    // ----- positions (drawing extent, y flipped)
    let ext = null;
    const dr = kid(pm, 'Drawing'); const ex = dr && kid(dr, 'Extent');
    if (ex && kid(ex, 'Min') && kid(ex, 'Max')) ext = {minX: num(kid(ex, 'Min').attrs.X), maxY: num(kid(ex, 'Max').attrs.Y)};
    if (!ext || !isFinite(ext.minX) || !isFinite(ext.maxY)) {
      let minX = Infinity, maxY = -Infinity;
      walk(pm, n => { if (n.name === 'Location') { const x = num(n.attrs.X), y = num(n.attrs.Y); if (isFinite(x)) minX = Math.min(minX, x); if (isFinite(y)) maxY = Math.max(maxY, y); } });
      ext = isFinite(minX) ? {minX, maxY} : {minX: 0, maxY: 0};
    }
    function posOf(n) {
      const p = kid(n, 'Position'); const l = p && kid(p, 'Location'); if (!l) return null;
      const x = num(l.attrs.X), y = num(l.attrs.Y); if (!isFinite(x) || !isFinite(y)) return null;
      return {pid_x: r3((x - ext.minX) * toMM / mmPerUnit), pid_y: r3((ext.maxY - y) * toMM / mmPerUnit)};
    }

    const T = emptyTables();
    const stats = {equipment: 0, subEquipment: 0, nozzles: 0, systems: 0, segments: 0, pipingComponents: 0, valves: 0, fittings: 0, instruments: 0, loops: 0, actuatingSystems: 0, signalGenerating: 0};
    const ownPidOrder = [];
    const meta = kid(pm, 'MetaData'); const metaRow = meta && own ? ownRow(meta) : null;

    // ----- equipment
    const allEq = findAll(pm, 'Equipment');
    const mainEq = allEq.filter(e => !ancestor(e, 'Equipment'));
    stats.equipment = mainEq.length; stats.subEquipment = allEq.length - mainEq.length;
    const endTag = new Map();      // any ID inside a machine (nozzle, chamber, ...) -> machine tag
    let eqN = 0, placeholderN = 0; const unmappedEq = {}; const guessedEq = [];
    for (const e of mainEq) {
      const cls = str(e.attrs.ComponentClass) || 'Equipment';
      const o = own ? ownRow(e) : null;
      let row;
      if (o && o.tag !== undefined) { row = o; usedTags.add(row.tag); }
      else {
        const g = gaList(e);
        let tag = str(e.attrs.TagName) || ga(g, 'TagNameAssignmentClass') || (ga(g, 'TagNamePrefixAssignmentClass') + ga(g, 'TagNameSequenceNumberAssignmentClass') + ga(g, 'TagNameSuffixAssignmentClass'));
        if (!tag) { const lab = kids(e, 'Label').find(l => /TagName/i.test(l.attrs.ComponentClass || '')); const tx = lab && findAll(lab, 'Text')[0]; tag = tx ? str(tx.attrs.String) : ''; if (tag) R('guess', 'Machine ' + e.attrs.ID + ': tag "' + tag + '" was read from its drawing label (no tag attribute).'); }
        if (!tag) { tag = 'EQ-' + (++eqN); R('guess', 'Machine ' + (e.attrs.ID || cls) + ' has no tag; it was named "' + tag + '".'); }
        const ct = cleanTag(tag); if (ct !== tag) R('info', 'Tag "' + tag + '" was written as "' + ct + '" (spaces and the signs , ; > split tags in loops).');
        tag = uniqueTag(ct, 'Machine ' + e.attrs.ID);
        const c = chapterOfClass(cls);
        if (c.how === 'guessed') guessedEq.push(tag + ' (' + cls + ' -> ' + c.ch + ')');
        if (c.how === 'none') unmappedEq[cls] = (unmappedEq[cls] || 0) + 1;
        const desc = ga(g, 'EquipmentDescriptionAssignmentClass');
        row = {tag, name: desc || words(cls), chapter: c.ch, type_variant: 'DEXPI ' + cls, area_id: '', x_m: 0, y_m: 0, z_m: 0, parent_tag: '', duty: 'running', consequence: 3, monitoring: 'route'};
        // design data in SI: the machine's own attributes, then its sub-parts (chambers) if they all agree
        unitColumns(g, row, R, 'Machine ' + tag);
        const subs = findAll(e, 'Equipment');
        const subVals = {};
        for (const s of subs) { const tmp = {}; unitColumns(gaList(s), tmp, () => {}, ''); for (const k of Object.keys(tmp)) (subVals[k] = subVals[k] || []).push(tmp[k]); }
        for (const k of Object.keys(subVals)) {
          if (row[k] !== undefined) continue;
          const vals = subVals[k]; const same = vals.every(v => v === vals[0]);
          if (same) row[k] = vals[0];
          else R('warn', 'Machine ' + tag + ': ' + k + ' differs between its sub-parts (' + vals.join(', ') + '); not copied.');
        }
        row.dexpi_class = cls; row.dexpi_id = str(e.attrs.ID);
        if (exAssets.has(tag)) R('info', 'Machine ' + tag + ' is already in the project; on merge the project row is kept and the DEXPI data is ignored.');
        else placeholderN++;
      }
      T.equipment.push(row);
      walk(e, n => { if (n.attrs && n.attrs.ID) endTag.set(n.attrs.ID, row.tag); if (n.name === 'Nozzle') stats.nozzles++; });
      const p = posOf(e); if (p) { if (own) ownPidOrder.push({tag: row.tag, p}); else T.pid_layout.push({tag: row.tag, pid_x: p.pid_x, pid_y: p.pid_y}); }
    }
    if (!own) {
      // layout positions are not in a P&ID: place new machines in a row south of the plan
      let k = 0;
      T.equipment.forEach(r => { if (!exAssets.has(r.tag)) { r.x_m = (k % 10) * 4; r.y_m = -8 - Math.floor(k / 10) * 4; k++; } });
      if (placeholderN) R('guess', placeholderN + ' new machines got placeholder plan positions in rows south of the plan (y below 0 m): a P&ID has no plant layout positions. Move them to their real places.');
      if (stats.subEquipment) R('info', stats.subEquipment + ' sub-parts of machines (' + Array.from(new Set(allEq.filter(e => ancestor(e, 'Equipment')).map(e => e.attrs.ComponentClass))).join(', ') + ') are counted with their machine, not as machines.');
      if (guessedEq.length) R('guess', 'Chapter guessed from the DEXPI class name: ' + guessedEq.join('; ') + '.');
      Object.keys(unmappedEq).forEach(c => R('warn', unmappedEq[c] + ' machines of DEXPI class ' + c + ' have no chapter: pick one.'));
      if (T.equipment.length) R('info', 'Machines get duty = running, consequence = 3, monitoring = route as defaults. Check them.');
    }

    // ----- actuating systems: which valves are actuated, and which valve each actuating system moves
    const asValves = new Map();    // ActuatingSystem ID -> [item IDs it refers to]
    const actuated = new Set();
    for (const as of findAll(pm, 'ActuatingSystem')) {
      stats.actuatingSystems++;
      const refs = [];
      walk(as, n => { if (n.name === 'Association' && /refers to/i.test(n.attrs.Type || '')) refs.push(n.attrs.ItemID); });
      asValves.set(as.attrs.ID, refs); refs.forEach(r => actuated.add(r));
    }

    // ----- piping: segments, chains, graph
    const systems = findAll(pm, 'PipingNetworkSystem');
    stats.systems = systems.length;
    const ITEM = new Set(['PipingComponent', 'PipeOffPageConnector', 'PipeConnectorSymbol', 'PropertyBreak', 'InlinePrimaryElement']);
    const compInfo = new Map();     // item ID -> {node, sys index, seg}
    const segs = [];
    systems.forEach((sys, si) => {
      for (const seg of findAll(sys, 'PipingNetworkSegment')) {
        if (ancestor(seg, 'PipingNetworkSystem') !== sys) continue;
        stats.segments++;
        const items = seg.children.filter(c => c.attrs.ID && (ITEM.has(c.name) || kid(c, 'ConnectionPoints')));
        items.forEach(c => compInfo.set(c.attrs.ID, {node: c, si, seg}));
        const conns = kids(seg, 'Connection');
        if (conns.length > 1) R('warn', 'Segment ' + seg.attrs.ID + ' has ' + conns.length + ' Connection elements; only the first was used.');
        const c0 = conns[0];
        const from = c0 && str(c0.attrs.FromID), to = c0 && str(c0.attrs.ToID);
        const chain = [from || '#open-start-' + seg.attrs.ID];
        items.forEach(c => { if (c.attrs.ID !== from && c.attrs.ID !== to) chain.push(c.attrs.ID); });
        chain.push(to || '#open-end-' + seg.attrs.ID);
        if (!c0) R('warn', 'Segment ' + seg.attrs.ID + ' has no Connection; both its ends were read as open ends.');
        segs.push({seg, si, chain, hasArrow: findAll(seg, 'PipeFlowArrow').length > 0});
      }
    });
    stats.pipingComponents = Array.from(compInfo.values()).filter(c => c.node.name === 'PipingComponent').length;
    const gOut = new Map(), gIn = new Map();
    const addE = (m, a, b) => { if (!m.has(a)) m.set(a, []); if (m.get(a).indexOf(b) < 0) m.get(a).push(b); };
    segs.forEach(s => { for (let k = 0; k + 1 < s.chain.length; k++) { addE(gOut, s.chain[k], s.chain[k + 1]); addE(gIn, s.chain[k + 1], s.chain[k]); } });
    const clsOf = id => id.startsWith('#open') ? 'open' : endTag.has(id) ? 'eq' : compInfo.has(id) ? (compInfo.get(id).node.name === 'PipingComponent' || compInfo.get(id).node.name === 'InlinePrimaryElement' ? 'comp' : 'bl') : (byId.has(id) ? 'other' : 'missing');
    let missingRefs = 0;
    function trace(id, dir) { // follow the global graph to the first machine; returns tag or ''
      const m = dir > 0 ? gOut : gIn; const seen = new Set([id]); let cur = [id];
      for (let step = 0; step < 300 && cur.length; step++) {
        const nxt = [];
        for (const u of cur) for (const v of (m.get(u) || [])) { if (seen.has(v)) continue; seen.add(v); if (endTag.has(v)) return endTag.get(v); nxt.push(v); }
        cur = nxt;
      }
      return '';
    }

    // ----- lines
    const lineOfComp = new Map();   // component ID -> {line_no, position}
    const segLine = new Map();      // segment ID -> line_no of the first line made from its system
    const lineNos = new Set(); let newN = 0;
    const flowGuess = []; const branchLines = []; const tracedEnds = [];
    systems.forEach((sys, si) => {
      const ss = segs.filter(s => s.si === si);
      const o = own ? ownRow(sys) : null;
      const g = gaList(sys); const g1 = ss.length ? gaList(ss[0].seg) : {};
      const pick = name => ga(g, name) || ga(g1, name);
      // local graph of this system
      const lo = new Map(), li = new Map(), nodes = [];
      ss.forEach(s => { s.chain.forEach(id => { if (nodes.indexOf(id) < 0) nodes.push(id); }); for (let k = 0; k + 1 < s.chain.length; k++) { addE(lo, s.chain[k], s.chain[k + 1]); addE(li, s.chain[k + 1], s.chain[k]); } });
      const inSys = id => compInfo.has(id) && compInfo.get(id).si === si;
      const roots = nodes.filter(id => !(li.get(id) || []).length);
      const ends = nodes.filter(id => !(lo.get(id) || []).length);
      const realEnd = id => { const c = clsOf(id); if (c === 'missing') return true; if (c === 'comp' && inSys(id)) return false; return true; };
      let real = ends.filter(realEnd);
      if (!real.length && ends.length) real = [ends[ends.length - 1]];
      // a path from a root to each real end
      function pathTo(e) {
        const prev = new Map([[e, null]]); let cur = [e]; let found = null;
        while (cur.length && !found) { const nxt = []; for (const u of cur) { if (roots.indexOf(u) >= 0) { found = u; break; } for (const v of (li.get(u) || [])) if (!prev.has(v)) { prev.set(v, u); nxt.push(v); } } cur = nxt; }
        if (!found) return [e];
        const p = [found]; let x = found; while (prev.get(x) !== null && prev.get(x) !== undefined) { x = prev.get(x); p.push(x); }
        return p;
      }
      const paths = real.map(pathTo);
      roots.forEach(r => { if (!paths.some(p => p[0] === r)) { // root not used: walk forward to any end
        const p = [r]; const seen = new Set([r]); let u = r;
        for (let k = 0; k < 500; k++) { const nx = (lo.get(u) || []).find(v => !seen.has(v)); if (!nx) break; p.push(nx); seen.add(nx); u = nx; }
        paths.push(p); } });
      if (!paths.length) paths.push([]);
      const endTagOf = (id, dir) => {
        const c = clsOf(id);
        if (c === 'eq') return endTag.get(id);
        if (c === 'missing') { missingRefs++; return ''; }
        if (c === 'comp' && !inSys(id)) { const t = trace(id, dir); tracedEnds.push((dir < 0 ? 'start' : 'end') + ' of line in ' + sys.attrs.ID + ' is a ' + compInfo.get(id).node.attrs.ComponentClass + ' on another line; traced ' + (dir < 0 ? 'upstream' : 'downstream') + ' to ' + (t || 'no machine (left blank)')); return t; }
        return '';
      };
      let base = o ? null : cleanTag(pick('LineNumberAssignmentClass'));
      paths.forEach((p, k) => {
        let row;
        if (o && k === 0) row = Object.assign({}, o);
        else {
          let ln = base;
          if (!ln) { ln = 'NEW-' + (++newN); R('guess', 'Piping system ' + sys.attrs.ID + ' has no line number; it was named "' + ln + '".'); base = ln; }
          if (k > 0) { ln = base + '-B' + (k + 1); branchLines.push(ln); }
          // nominal size as DN
          let dn = pick('NominalDiameterNumericalValueRepresentationAssignmentClass');
          const typ = pick('NominalDiameterTypeRepresentationAssignmentClass');
          if (!dn) { const m = /(DN|NPS)?\s*([\d.\/]+)/i.exec(pick('NominalDiameterRepresentationAssignmentClass')); if (m) dn = m[2]; }
          let size = dn === '' ? '' : num(dn);
          if (dn !== '' && /NPS|inch|"/i.test(typ + pick('NominalDiameterRepresentationAssignmentClass'))) { const INCH_DN = {0.5: 15, 0.75: 20, 1: 25, 1.5: 40, 2: 50, 3: 80, 4: 100, 6: 150, 8: 200, 10: 250, 12: 300}; size = INCH_DN[num(dn)] || Math.round(num(dn) * 25); }
          if (dn === '' && (g.NominalDiameter || g1.NominalDiameter)) { const a = (g.NominalDiameter || g1.NominalDiameter)[0]; const si2 = toSI(a.value, a.units); if (si2 && si2.unit === 'm') { size = Math.round(si2.value * 1000); R('guess', 'Line ' + ln + ': DN ' + size + ' taken from NominalDiameter ' + a.value + ' ' + a.units + '.'); } }
          if (size !== '' && !isFinite(size)) { R('warn', 'Line ' + ln + ': nominal size "' + dn + '" is not a number; kept blank.'); size = ''; }
          row = {line_no: ln, from_tag: '', to_tag: '', medium: pick('FluidCodeAssignmentClass'), size_DN: size, line_class: pick('PipingClassCodeAssignmentClass'),
            insulation: pick('InsulationTypeAssignmentClass') || '', flow_direction: 'forward'};
          const ins = (g.InsulationThickness || g1.InsulationThickness || [])[0];
          if (ins) { const si3 = toSI(ins.value, ins.units); if (si3 && si3.unit === 'm') row.insulation_thickness_m = si3.value; }
          row.dexpi_system = str(sys.attrs.ID);
          if (p.length) { row.from_tag = endTagOf(p[0], -1); row.to_tag = endTagOf(p[p.length - 1], +1); }
        }
        if (row.line_no && lineNos.has(row.line_no)) { const u = row.line_no + '-' + (k + 2); R('guess', 'Line number ' + row.line_no + ' is used twice; this one was named ' + u + '.'); row.line_no = u; }
        if (row.line_no) lineNos.add(row.line_no);
        if (!(o && k === 0) && !ss.some(s => s.hasArrow)) flowGuess.push(row.line_no);
        T.lines.push(row);
        if (k === 0) ss.forEach(s => segLine.set(s.seg.attrs.ID, row.line_no));
        // components along this path, evenly spaced in flow order
        const L = p.length;
        p.forEach((id, idx) => { if (inSys(id) && !lineOfComp.has(id)) lineOfComp.set(id, {line_no: row.line_no, position: L > 1 ? r3(idx / (L - 1)) : 0.5}); });
      });
      // components on dead-end stubs of this system: give them the main line, at the branch point
      ss.forEach(s => s.chain.forEach((id, idx) => {
        if (!inSys(id) || lineOfComp.has(id)) return;
        let at = null; for (let k = idx - 1; k >= 0 && !at; k--) at = lineOfComp.get(s.chain[k]) || null;
        if (!at) { const before = gIn.get(s.chain[0]) || []; for (const b of before) if (lineOfComp.has(b)) { at = lineOfComp.get(b); break; } }
        lineOfComp.set(id, at ? {line_no: at.line_no, position: at.position, stub: true} : {line_no: T.lines.length ? T.lines[T.lines.length - 1].line_no : '', position: 0.5, stub: true});
      }));
    });
    if (!own) {
      if (stats.systems) R('info', stats.systems + ' piping systems with ' + stats.segments + ' segments became ' + T.lines.length + ' lines. A line runs from the machine at its start to the machine at its end; a blank end is a battery limit (off-page connector or open end).');
      if (branchLines.length) R('guess', 'Piping systems with branches (tees) were split into one line per branch end: ' + branchLines.join(', ') + '. Check the from/to of these lines.');
      tracedEnds.forEach(t => R('guess', t.charAt(0).toUpperCase() + t.slice(1) + '.'));
      if (flowGuess.length) R('guess', 'Flow direction "forward" (from the segment Connection From -> To order) was assumed for ' + flowGuess.length + ' lines with no flow arrow: ' + flowGuess.slice(0, 30).join(', ') + (flowGuess.length > 30 ? ', ...' : '') + '.');
      if (missingRefs) R('warn', missingRefs + ' line ends point to IDs that are not in the file; those ends were left blank.');
      if (T.lines.length) R('info', 'Positions of valves on a line are evenly spaced in flow order: DEXPI gives the order of items on a line, not their distance.');
    }

    // ----- inline valves and strainers from piping components
    const valveTag = new Map();     // component ID -> inline tag
    const fittings = {}; let stubN = 0;
    const numCount = {};
    for (const [id, c] of compInfo) { if (c.node.name !== 'PipingComponent') continue; const nb = cleanTag(ga(gaList(c.node), 'PipingComponentNumberAssignmentClass') || c.node.attrs.TagName || ''); if (nb) numCount[nb] = (numCount[nb] || 0) + 1; }
    let vN = 0;
    const pendingInline = [];
    for (const [id, c] of compInfo) {
      if (c.node.name !== 'PipingComponent' && c.node.name !== 'InlinePrimaryElement') continue;
      const cls = str(c.node.attrs.ComponentClass);
      const o = own ? ownRow(c.node) : null;
      if (o && o.tag !== undefined) { pendingInline.push({node: c.node, row: o}); valveTag.set(id, o.tag); usedTags.add(o.tag); continue; }
      const kind = kindOfPiping(cls, actuated.has(id));
      if (!kind) { fittings[cls] = (fittings[cls] || 0) + 1; stats.fittings++; continue; }
      stats.valves++;
      const g = gaList(c.node);
      const at = lineOfComp.get(id) || {line_no: '', position: 0.5};
      let nb = cleanTag(ga(g, 'PipingComponentNumberAssignmentClass') || c.node.attrs.TagName || '');
      let tag;
      if (nb && numCount[nb] === 1) tag = nb;
      else if (nb) { tag = (at.line_no ? at.line_no + '-' : '') + nb; R('guess', 'Valve number "' + nb + '" is used ' + numCount[nb] + ' times in the file; ' + cls + ' ' + id + ' was named "' + tag + '".'); }
      else { tag = 'V-' + (++vN); R('guess', cls + ' ' + id + ' has no number; it was named "' + tag + '".'); }
      tag = uniqueTag(tag, cls + ' ' + id);
      if (actuated.has(id)) R('guess', tag + ' (' + cls + ') has an actuator: read as ' + kind + '.');
      if (at.stub) stubN++;
      const nmc = ga(g, 'PipingComponentNameAssignmentClass');
      const row = {tag, kind, line_no: at.line_no, position: at.position, chapter: KIND_CHAPTER[kind], watches_tag: '', name: words(cls) + (nmc ? ' ' + nmc : ''), location: '', normal_position: ''};
      unitColumns(g, row, R, 'Valve ' + tag);
      row.dexpi_class = cls; row.dexpi_id = id;
      valveTag.set(id, tag);
      pendingInline.push({node: c.node, row});
    }
    if (stubN) R('guess', stubN + ' valves sit on short dead-end branches (drains, vents, instrument stubs); they were put on the main line at the branch point.');
    const fk = Object.keys(fittings);
    if (fk.length) R('info', 'Fittings are not planner items and were skipped: ' + fk.map(k => fittings[k] + ' x ' + k).join(', ') + '.');

    // ----- instruments (ProcessInstrumentationFunction)
    const pifs = findAll(pm, 'ProcessInstrumentationFunction');
    stats.instruments = pifs.length;
    stats.signalGenerating = findAll(pm, 'ProcessSignalGeneratingFunction').length;
    const pifTag = new Map(); let iN = 0; const unlinked = [];
    const psgfLoc = new Map();      // PIF ID -> located-in item ID (sensing point)
    for (const sg of findAll(pm, 'ProcessSignalGeneratingFunction')) {
      const loc = assocs(sg, 'is located in')[0];
      let pifId = sg.parent && sg.parent.name === 'ProcessInstrumentationFunction' ? sg.parent.attrs.ID : '';
      if (!pifId) { // linked by a measuring line
        const ml = assocs(sg, 'is logical start of')[0]; const mln = ml && byId.get(ml);
        if (mln) pifId = assocs(mln, 'has logical end')[0] || '';
      }
      if (pifId && loc && !psgfLoc.has(pifId)) psgfLoc.set(pifId, loc);
    }
    for (const p of pifs) {
      const o = own ? ownRow(p) : null;
      if (o && o.tag !== undefined) { pendingInline.push({node: p, row: o}); pifTag.set(p.attrs.ID, o.tag); usedTags.add(o.tag); const ps = posOf(p); if (ps) ownPidOrder.push({tag: o.tag, p: ps}); continue; }
      const g = gaList(p);
      const cat = ga(g, 'ProcessInstrumentationFunctionCategoryAssignmentClass'), mod = ga(g, 'ProcessInstrumentationFunctionModifierAssignmentClass'), fn = ga(g, 'ProcessInstrumentationFunctionsAssignmentClass');
      const nb = ga(g, 'ProcessInstrumentationFunctionNumberAssignmentClass');
      let tag = (cat || fn) ? (cat + mod + fn).toUpperCase() + (nb ? '-' + nb : '') : '';
      if (str(p.attrs.TagName) && str(p.attrs.TagName) !== tag) { if (tag) R('info', 'Instrument ' + p.attrs.ID + ': TagName "' + p.attrs.TagName + '" differs from its letters and number; "' + tag + '" was used.'); else tag = str(p.attrs.TagName); }
      if (!tag) { tag = 'I-' + (++iN); R('guess', 'Instrument ' + p.attrs.ID + ' has no letters or number; it was named "' + tag + '".'); }
      tag = uniqueTag(cleanTag(tag), 'Instrument ' + p.attrs.ID);
      const loc = locIn(ga(g, 'LocationSpecialization'));
      const row = {tag, kind: 'instrument', line_no: '', position: '', chapter: '10.1', watches_tag: '', name: 'Instrument ' + (cat + mod + fn) + (nb ? ' ' + nb : ''), location: loc || 'field', normal_position: ''};
      if (!loc) R('guess', 'Instrument ' + tag + ': no location given; "field" was assumed.');
      // sensing point -> machine or line
      const at = psgfLoc.get(p.attrs.ID);
      if (at) {
        const c = clsOf(at);
        if (c === 'eq') row.watches_tag = endTag.get(at);
        else if (lineOfComp.has(at)) { const l = lineOfComp.get(at); row.line_no = l.line_no; row.position = l.position; }
        else if (segLine.has(at)) { row.line_no = segLine.get(at); row.position = 0.5; R('guess', 'Instrument ' + tag + ' measures on a whole segment of line ' + row.line_no + '; position 0.5 (middle) was assumed.'); }
      }
      if (!row.watches_tag) unlinked.push(tag + (row.line_no ? ' (on line ' + row.line_no + ')' : ''));
      unitColumns(g, row, R, 'Instrument ' + tag);
      row.dexpi_class = 'ProcessInstrumentationFunction'; row.dexpi_id = str(p.attrs.ID);
      pifTag.set(p.attrs.ID, tag);
      pendingInline.push({node: p, row});
      if (!row.line_no) { const ps = posOf(p); if (ps) T.pid_layout.push({tag, pid_x: ps.pid_x, pid_y: ps.pid_y}); }
    }
    if (!own) {
      if (pifs.length) R('info', pifs.length + ' instrument functions became instruments; the tag is built as category + functions + "-" + number (e.g. P + I + 4712.01 = PI-4712.01).');
      if (unlinked.length) R('guess', 'watches_tag (the machine an instrument measures) is not in DEXPI unless the sensing point is on a machine nozzle. Left blank for: ' + unlinked.join(', ') + '. Pick the machine.');
    }
    // keep document order of inline items
    const order = new Map(); let oi = 0; walk(pm, n => { order.set(n, oi++); });
    pendingInline.sort((a, b) => order.get(a.node) - order.get(b.node));
    if (own && metaRow && str(metaRow.inline_order)) {
      const ord = str(metaRow.inline_order).split(' > '); const at = t => { const k = ord.indexOf(t); return k < 0 ? 1e9 : k; };
      pendingInline.sort((a, b) => at(a.row.tag) - at(b.row.tag));
    }
    T.inline = pendingInline.map(x => x.row);

    // ----- loops (InstrumentationLoopFunction)
    const ilfs = findAll(pm, 'InstrumentationLoopFunction');
    stats.loops = ilfs.length;
    const pifIsCtl = id => { const p = byId.get(id); if (!p) return false; const g = gaList(p); return /C/.test(ga(g, 'ProcessInstrumentationFunctionsAssignmentClass')) || /^[A-Z]{1,2}I?C/.test(pifTag.get(id) || ''); };
    function finalsOf(pifId) {
      const p = byId.get(pifId); if (!p) return [];
      const afs = new Set(kids(p, 'ActuatingFunction').map(a => a.attrs.ID));
      for (const fl of findAll(pm, 'InformationFlow')) if (assocs(fl, 'has logical start').indexOf(pifId) >= 0) assocs(fl, 'has logical end').forEach(e => { const n = byId.get(e); if (n && n.name === 'ActuatingFunction') afs.add(e); });
      const out = [];
      afs.forEach(af => {
        const afn = byId.get(af); if (!afn) return;
        const sysIds = assocs(afn, 'is fulfilled by');
        for (const [asId, refs] of asValves) { const asn = byId.get(asId); if (sysIds.indexOf(asId) >= 0 || (asn && assocs(asn, 'fulfills').indexOf(af) >= 0)) refs.forEach(r => { const t = valveTag.get(r) || endTag.get(r); if (t && out.indexOf(t) < 0) out.push(t); }); }
      });
      return out;
    }
    const loopIds = new Set(); const loopGuess = [];
    for (const l of ilfs) {
      const o = own ? ownRow(l) : null;
      if (o && o.loop_id !== undefined) { T.loops.push(o); loopIds.add(o.loop_id); continue; }
      const members = assocs(l, 'is a collection including');
      for (const p of pifs) if (assocs(p, 'is a part of').indexOf(l.attrs.ID) >= 0 && members.indexOf(p.attrs.ID) < 0) members.push(p.attrs.ID);
      const pm2 = members.filter(id => pifTag.has(id));
      const sensors = pm2.filter(id => !pifIsCtl(id)), ctls = pm2.filter(pifIsCtl);
      const finals = []; pm2.forEach(id => finalsOf(id).forEach(t => { if (finals.indexOf(t) < 0) finals.push(t); }));
      const tags = sensors.map(id => pifTag.get(id)).concat(ctls.map(id => pifTag.get(id)), finals);
      const g = gaList(l); const nb = ga(g, 'InstrumentationLoopFunctionNumberAssignmentClass');
      let id = ctls.length === 1 ? pifTag.get(ctls[0]) : (nb ? 'LOOP-' + cleanTag(nb) : (tags[0] || 'LOOP-' + (loopIds.size + 1)));
      let u = id, k = 2; while (loopIds.has(u)) u = id + '-' + (k++); id = u; loopIds.add(id);
      const letters = pm2.map(x => { const p = byId.get(x); const gg = gaList(p); return ga(gg, 'ProcessInstrumentationFunctionsAssignmentClass') + '|' + (pifTag.get(x) || ''); });
      const safety = letters.some(s => /Z/.test(s.split('|')[0]) || /^[A-Z]S[HL]/.test(s.split('|')[1]));
      T.loops.push({loop_id: id, tags: tags.join(' > '), type: safety ? 'safety' : 'control', chapter: safety ? '10.3' : '10.2', description: 'From DEXPI loop ' + (nb || l.attrs.ID), dexpi_id: str(l.attrs.ID)});
      loopGuess.push(id + ' = ' + (tags.join(' > ') || '(no members)') + ' [' + (safety ? 'safety' : 'control') + ']' + (tags.length < 2 ? ' - only one member, it is a measurement, not a control loop' : ''));
    }
    // actuated valves driven by an instrument that is in no loop: make a loop so the link is not lost
    if (!own) {
      const inLoop = new Set(); T.loops.forEach(l => l.tags.split(' > ').forEach(t => inLoop.add(t)));
      for (const p of pifs) {
        const t = pifTag.get(p.attrs.ID); if (inLoop.has(t)) continue;
        const f = finalsOf(p.attrs.ID); if (!f.length) continue;
        let id = t; let k = 2; while (loopIds.has(id)) id = t + '-' + (k++); loopIds.add(id);
        T.loops.push({loop_id: id, tags: [t].concat(f).join(' > '), type: 'control', chapter: '10.2', description: 'Made from a DEXPI signal line (no loop element in the file)', dexpi_id: ''});
        loopGuess.push(id + ' = ' + [t].concat(f).join(' > ') + ' [made from a signal line]');
      }
      if (loopGuess.length) R('guess', 'Loops (order sensor > controller > final element and type guessed from the letters; Z or S+H/L = safety): ' + loopGuess.join('; ') + '.');
    }

    // ----- own files: pid_layout in the saved order
    if (own) {
      const ord = metaRow && str(metaRow.pid_layout_order) ? str(metaRow.pid_layout_order).split(' > ') : null;
      const m = new Map(ownPidOrder.map(x => [x.tag, x.p]));
      const tags = ord || ownPidOrder.map(x => x.tag);
      T.pid_layout = tags.filter(t => m.has(t)).map(t => ({tag: t, pid_x: m.get(t).pid_x, pid_y: m.get(t).pid_y}));
    }

    // ----- things in the file that are not mapped
    const known = new Set(['PlantInformation', 'Equipment', 'PipingNetworkSystem', 'ProcessInstrumentationFunction', 'InstrumentationLoopFunction', 'ActuatingSystem', 'Drawing', 'ShapeCatalogue', 'MetaData', 'PlantStructureItem']);
    const other = {}; pm.children.forEach(c => { if (!known.has(c.name)) other[c.name] = (other[c.name] || 0) + 1; });
    const ok = Object.keys(other); if (ok.length) R('warn', 'Top-level elements not read: ' + ok.map(k => other[k] + ' x ' + k).join(', ') + '.');
    if (!own) {
      const notRead = [];
      if (findAll(pm, 'PlantStructureItem').length) notRead.push('plant structure (site / area / unit), so area_id stays blank');
      if (stats.nozzles) notRead.push(stats.nozzles + ' nozzles (used only to find which machine a line ends at)');
      if (shapeCat.length || findAll(pm, 'Label').length) notRead.push('graphics: symbol catalogue, labels, line routes (CenterLine), text');
      if (findAll(pm, 'PropertyBreak').length) notRead.push('property breaks (spec breaks)');
      if (stats.signalGenerating) notRead.push(stats.signalGenerating + ' signal generating functions (primary elements) as own items: they only set where an instrument measures');
      if (notRead.length) R('info', 'Not imported: ' + notRead.join('; ') + '.');
    }
    R('info', 'Result: ' + T.equipment.length + ' machines, ' + T.lines.length + ' lines, ' + T.inline.length + ' valves and instruments (' + T.inline.filter(r => r.kind === 'instrument').length + ' instruments), ' + T.loops.length + ' loops, ' + T.pid_layout.length + ' P&ID positions. Nothing in the project changes until you confirm.');
    if (metaRow && metaRow.project_name !== undefined) stats.projectName = metaRow.project_name;
    return {tables: T, report, stats, own};
  }

  // ---------------------------------------------------------------- merge (after the user confirmed)
  function mergeDexpi(project, result, opts) {
    opts = opts || {};
    const q = JSON.parse(JSON.stringify(project || {}));
    q.assets = q.assets || [];
    const have = new Set(q.assets.map(a => a.tag)); let added = 0, kept = 0;
    result.tables.equipment.forEach(a => { if (have.has(a.tag)) kept++; else { q.assets.push(a); have.add(a.tag); added++; } });
    if (opts.mode === 'add') {
      const addRows = (t, key) => { q[t] = q[t] || []; const ks = new Set(q[t].map(r => r[key])); result.tables[t].forEach(r => { if (!r[key] || !ks.has(r[key])) q[t].push(r); }); };
      addRows('lines', 'line_no'); addRows('inline', 'tag'); addRows('loops', 'loop_id');
    } else { q.lines = result.tables.lines; q.inline = result.tables.inline; q.loops = result.tables.loops; }
    const lay = new Map((q.pid_layout || []).map(r => [r.tag, r])); result.tables.pid_layout.forEach(r => lay.set(r.tag, r)); q.pid_layout = Array.from(lay.values());
    return {project: q, added, kept};
  }

  // ---------------------------------------------------------------- export
  const esc = s => String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;')
    .replace(/\t/g, '&#9;').replace(/\n/g, '&#10;').replace(/\r/g, '&#13;').replace(/[\u0000-\u0008\u000B\u000C\u000E-\u001F]/g, '');
  function gaXml(set, list, ind) {
    if (!list.length) return '';
    return ind + '<GenericAttributes Set="' + set + '" Number="' + list.length + '">\n' + list.map(a => ind + '  <GenericAttribute Name="' + esc(a[0]) + '"' +
      (set === OWN_SET ? '' : ' AttributeURI="' + AU(a[0]) + '"') + ' Format="' + (a[2] || 'string') + '" Value="' + esc(a[1]) + '"' + (a[3] ? ' Units="' + a[3] + '"' : '') + '/>').join('\n') + '\n' + ind + '</GenericAttributes>\n';
  }
  function ownXml(row, ind) {
    const list = Object.keys(row).filter(k => k[0] !== '_' && row[k] !== undefined && row[k] !== null && typeof row[k] !== 'object')
      .map(k => [k, typeof row[k] === 'number' ? String(row[k]) : String(row[k]), typeof row[k] === 'number' && isFinite(row[k]) ? 'double' : 'string']);
    return gaXml(OWN_SET, list, ind);
  }
  function posXml(p, ind, mmPerUnit, H) {
    if (!p) return '';
    const x = r9(Number(p.pid_x) * mmPerUnit), y = r9(H - Number(p.pid_y) * mmPerUnit);
    return ind + '<Position>\n' + ind + '  <Location X="' + x + '" Y="' + y + '" Z="0"/>\n' + ind + '  <Axis X="0" Y="0" Z="1"/>\n' + ind + '  <Reference X="1" Y="0" Z="0"/>\n' + ind + '</Position>\n';
  }
  function exportDexpi(project, opts) {
    opts = opts || {};
    const p = project || {}; const report = []; const R = (level, text) => report.push({level, text});
    const mmPerUnit = Number(opts.mmPerUnit) || MM_PER_UNIT;
    const assets = p.assets || [], lines = p.lines || [], inline = p.inline || [], loops = p.loops || [];
    const layout = (opts.layout && opts.layout.length ? opts.layout : p.pid_layout) || [];
    const own = opts.ownAttributes !== false;
    const pos = new Map(layout.map(r => [r.tag, r]));
    let maxX = 0, maxY = 0; layout.forEach(r => { maxX = Math.max(maxX, Number(r.pid_x) || 0); maxY = Math.max(maxY, Number(r.pid_y) || 0); });
    const W = Math.max(420, Math.ceil((maxX * mmPerUnit + 40) / 10) * 10), H = Math.max(297, Math.ceil((maxY * mmPerUnit + 40) / 10) * 10);
    const cnt = {}; const nid = cls => cls + '-' + (cnt[cls] = (cnt[cls] || 0) + 1);
    const now = opts.date ? new Date(opts.date) : new Date();
    const date = now.toISOString().slice(0, 10), time = now.toISOString().slice(11, 19);
    const out = [];
    out.push('<?xml version="1.0" encoding="UTF-8"?>');
    out.push('<PlantModel>');
    out.push('  <PlantInformation Application="Dexpi" ApplicationVersion="1.3" Date="' + date + '" Discipline="PID" Is3D="no" OriginatingSystem="Plant CM layout planner" OriginatingSystemVendor="none (own tool)" OriginatingSystemVersion="1" SchemaVersion="4.1.1" Time="' + time + '" Units="mm">');
    out.push('    <UnitsOfMeasure/>');
    out.push('  </PlantInformation>');
    // MetaData: drawing name and (own set) the pid_layout order
    const metaList = [['DrawingNameAssignmentClass', p.name || 'Plant P&ID'], ['DrawingNumberAssignmentClass', 'PCM-PID-1']];
    out.push('  <MetaData ID="MetaData-1" ComponentClass="MetaData" ComponentClassURI="' + uri('MetaData') + '">');
    out.push(gaXml('DexpiAttributes', metaList, '    ').replace(/\n$/, ''));
    if (own) out.push(ownXml({project_name: p.name || '', pid_layout_order: layout.map(r => r.tag).join(' > '), inline_order: inline.map(r => r.tag).join(' > ')}, '    ').replace(/\n$/, ''));
    out.push('  </MetaData>');

    // equipment and their nozzles (one nozzle per line end)
    const eqId = new Map(), nozzles = new Map();   // tag -> [xml lines]
    assets.forEach(a => { nozzles.set(a.tag, []); });
    const nozzleFor = (tag) => { const id = nid('Nozzle'); const node = nid('PipingNode'); nozzles.get(tag).push('    <Nozzle ID="' + id + '" ComponentClass="Nozzle" ComponentClassURI="' + uri('Nozzle') + '">\n      <ConnectionPoints NumPoints="2">\n        <Node ID="' + id + '-DefaultNode"/>\n        <Node Type="process" ID="' + node + '"/>\n      </ConnectionPoints>\n    </Nozzle>'); return id; };
    let custom = 0;
    assets.forEach(a => { const cls = CH_CLASS[a.chapter] || 'CustomEquipment'; if (cls === 'CustomEquipment') custom++; eqId.set(a.tag, nid(cls)); });
    if (custom) R('info', custom + ' machines have a chapter with no clear DEXPI class (drives, switchgear, valves and transmitters drawn as machines, ...); they were written as CustomEquipment.');

    // inline rows by line
    const byLine = new Map(); const offLine = [];
    inline.forEach((r, i) => { if (r.line_no && lines.some(l => l.line_no === r.line_no)) { if (!byLine.has(r.line_no)) byLine.set(r.line_no, []); byLine.get(r.line_no).push(Object.assign({_i: i}, r)); } else { if (r.line_no) R('warn', 'Item ' + r.tag + ' is on line ' + r.line_no + ', which does not exist; written without a line.'); offLine.push(Object.assign({_i: i}, r)); } });
    const compId = new Map();      // inline tag -> DEXPI ID of its piping component
    const segOfLine = new Map();
    const sysXml = [];
    lines.forEach(l => {
      const sid = nid('PipingNetworkSystem'), segId = nid('PipingNetworkSegment'); segOfLine.set(l.line_no, segId);
      const da = [];
      if (l.medium) da.push(['FluidCodeAssignmentClass', l.medium]);
      if (l.line_no) da.push(['LineNumberAssignmentClass', l.line_no]);
      if (l.size_DN !== '' && l.size_DN !== undefined) { da.push(['NominalDiameterNumericalValueRepresentationAssignmentClass', String(l.size_DN)]); da.push(['NominalDiameterRepresentationAssignmentClass', 'DN ' + l.size_DN]); da.push(['NominalDiameterTypeRepresentationAssignmentClass', 'DN']); }
      if (l.line_class) da.push(['PipingClassCodeAssignmentClass', l.line_class]);
      if (l.insulation && !/^none$/i.test(l.insulation)) da.push(['InsulationTypeAssignmentClass', l.insulation]);
      const s = [];
      s.push('  <PipingNetworkSystem ID="' + sid + '" ComponentClass="PipingNetworkSystem" ComponentClassURI="' + uri('PipingNetworkSystem') + '">');
      s.push(gaXml('DexpiAttributes', da, '    ') + (own ? ownXml(l, '    ') : '') + '    <PipingNetworkSegment ID="' + segId + '" ComponentClass="PipingNetworkSegment" ComponentClassURI="' + uri('PipingNetworkSegment') + '">');
      const items = (byLine.get(l.line_no) || []).slice().sort((a, b) => (Number(a.position) || 0) - (Number(b.position) || 0) || a._i - b._i);
      items.forEach(r => {
        if (r.kind === 'instrument') return;    // instruments on a line are written as instrument functions (below), located on this segment
        const cls = KIND_CLASS[r.kind] || 'CustomPipingComponent';
        if (!KIND_CLASS[r.kind]) R('warn', 'Item ' + r.tag + ' has kind "' + r.kind + '"; written as CustomPipingComponent.');
        const id = nid(cls); compId.set(r.tag, id);
        const n1 = nid('PipingNode'), n2 = nid('PipingNode');
        const kindTxt = [['PipingComponentNumberAssignmentClass', r.tag]];
        if (r.name) kindTxt.push(['PipingComponentNameAssignmentClass', r.name]);
        s.push('      <PipingComponent ID="' + id + '" ComponentClass="' + cls + '" ComponentClassURI="' + uri(cls) + '">');
        s.push('        <ConnectionPoints FlowIn="1" FlowOut="2" NumPoints="3">\n          <Node ID="' + id + '-DefaultNode"/>\n          <Node Type="process" ID="' + n1 + '"/>\n          <Node Type="process" ID="' + n2 + '"/>\n        </ConnectionPoints>');
        const row = Object.assign({}, r); delete row._i;
        s.push((gaXml('DexpiAttributes', kindTxt, '        ') + (own ? ownXml(row, '        ') : '')).replace(/\n$/, ''));
        s.push('      </PipingComponent>');
      });
      const fromN = l.from_tag && nozzles.has(l.from_tag) ? nozzleFor(l.from_tag) : '';
      const toN = l.to_tag && nozzles.has(l.to_tag) ? nozzleFor(l.to_tag) : '';
      if (l.from_tag && !fromN) R('warn', 'Line ' + (l.line_no || '(no number)') + ': start machine ' + l.from_tag + ' does not exist; the start was written as an open end.');
      if (l.to_tag && !toN) R('warn', 'Line ' + (l.line_no || '(no number)') + ': end machine ' + l.to_tag + ' does not exist; the end was written as an open end.');
      s.push('      <Connection' + (fromN ? ' FromID="' + fromN + '" FromNode="1"' : '') + (toN ? ' ToID="' + toN + '" ToNode="1"' : '') + '/>');
      s.push('    </PipingNetworkSegment>');
      s.push('  </PipingNetworkSystem>');
      sysXml.push(s.join('\n'));
    });

    // instruments: ProcessInstrumentationFunction (+ sensing point)
    const pifId = new Map(); const pifXml = [];
    const instRows = inline.map((r, i) => Object.assign({_i: i}, r)).filter(r => r.kind === 'instrument');
    instRows.forEach(r => {
      const id = nid('ProcessInstrumentationFunction'); pifId.set(r.tag, id);
      const sp = splitInstTag(r.tag);
      if (!sp) R('warn', 'Instrument ' + r.tag + ' does not look like an ISA tag (letters + number); its letters were left blank in the DEXPI attributes.');
      const da = [];
      if (sp) { da.push(['ProcessInstrumentationFunctionCategoryAssignmentClass', sp.cat]); if (sp.mod) da.push(['ProcessInstrumentationFunctionModifierAssignmentClass', sp.mod]); da.push(['ProcessInstrumentationFunctionsAssignmentClass', sp.fn]); if (sp.number) da.push(['ProcessInstrumentationFunctionNumberAssignmentClass', sp.number]); }
      const lo = LOC_OUT[str(r.location).toLowerCase()];
      if (lo) da.push(['LocationSpecialization', lo, 'anyURI']);
      const s = [];
      s.push('  <ProcessInstrumentationFunction ID="' + id + '" ComponentClass="ProcessInstrumentationFunction" ComponentClassURI="' + uri('ProcessInstrumentationFunction') + '">');
      if (!(r.line_no && segOfLine.has(r.line_no))) { const ps = posXml(pos.get(r.tag), '    ', mmPerUnit, H); if (ps) s.push(ps.replace(/\n$/, '')); }
      const row = Object.assign({}, r); delete row._i;
      s.push((gaXml('DexpiAttributes', da, '    ') + (own ? ownXml(row, '    ') : '')).replace(/\n$/, ''));
      // sensing point: on the watched machine (a nozzle) or on the line segment
      let locIdRef = '';
      if (r.watches_tag && nozzles.has(r.watches_tag) && !(r.line_no && segOfLine.has(r.line_no))) locIdRef = nozzleFor(r.watches_tag);
      else if (r.line_no && segOfLine.has(r.line_no)) locIdRef = segOfLine.get(r.line_no);
      if (locIdRef) {
        const sg = nid('ProcessSignalGeneratingFunction');
        s.push('    <ProcessSignalGeneratingFunction ID="' + sg + '" ComponentClass="ProcessSignalGeneratingFunction" ComponentClassURI="' + uri('ProcessSignalGeneratingFunction') + '">\n      <Association Type="is located in" ItemID="' + locIdRef + '"/>\n    </ProcessSignalGeneratingFunction>');
      }
      s.push('  </ProcessInstrumentationFunction>');
      pifXml.push({id, tag: r.tag, lines: s});
    });
    if (instRows.some(r => r.line_no && r.watches_tag)) R('info', 'Instruments that sit on a line and also watch a machine: DEXPI places them on the line; the watched machine is kept only in the planner attributes.');

    // loops: InstrumentationLoopFunction + actuating systems for valve final elements
    const ilfXml = [], asXml = [];
    loops.forEach(l => {
      const id = nid('InstrumentationLoopFunction');
      const tags = str(l.tags).split(/\s*>\s*/).filter(Boolean);
      const members = tags.filter(t => pifId.has(t));
      const ctl = members.filter(t => /^[A-Z]{1,2}I?C/.test(t)); const signalFrom = ctl.length ? ctl[ctl.length - 1] : members[members.length - 1];
      const finals = tags.filter(t => compId.has(t));
      const other = tags.filter(t => !pifId.has(t) && !compId.has(t));
      if (other.length) R('info', 'Loop ' + l.loop_id + ': ' + other.join(', ') + ' is a machine (not a valve or instrument); DEXPI links loops to valves only, so this member is kept in the planner attributes only.');
      members.forEach(t => { const px = pifXml.find(x => x.tag === t); px.lines.splice(px.lines.length - 1, 0, '    <Association Type="is a part of" ItemID="' + id + '"/>'); });
      if (signalFrom && finals.length) {
        const px = pifXml.find(x => x.tag === signalFrom);
        finals.forEach(fv => {
          const af = nid('ActuatingFunction'), as = nid('ActuatingSystem'), flow = nid('SignalConveyingFunction'), ca = nid('ControlledActuator'), ovr = nid('OperatedValveReference');
          px.lines.splice(px.lines.length - 1, 0,
            '    <Association Type="is logical start of" ItemID="' + flow + '"/>',
            '    <ActuatingFunction ID="' + af + '" ComponentClass="ActuatingFunction" ComponentClassURI="' + uri('ActuatingFunction') + '">\n      <Association Type="is fulfilled by" ItemID="' + as + '"/>\n      <Association Type="is logical end of" ItemID="' + flow + '"/>\n    </ActuatingFunction>',
            '    <InformationFlow ID="' + flow + '" ComponentClass="SignalConveyingFunction" ComponentClassURI="' + uri('SignalConveyingFunction') + '">\n      <Association Type="has logical start" ItemID="' + px.id + '"/>\n      <Association Type="has logical end" ItemID="' + af + '"/>\n    </InformationFlow>');
          asXml.push('  <ActuatingSystem ID="' + as + '" ComponentClass="ActuatingSystem" ComponentClassURI="' + uri('ActuatingSystem') + '">\n    <Association Type="fulfills" ItemID="' + af + '"/>\n' +
            '    <ActuatingSystemComponent ID="' + ca + '" ComponentClass="ControlledActuator" ComponentClassURI="' + uri('ControlledActuator') + '"/>\n' +
            '    <ActuatingSystemComponent ID="' + ovr + '" ComponentClass="OperatedValveReference" ComponentClassURI="' + uri('OperatedValveReference') + '">\n      <Association Type="refers to" ItemID="' + compId.get(fv) + '"/>\n    </ActuatingSystemComponent>\n  </ActuatingSystem>');
        });
      }
      const sp = splitInstTag(l.loop_id);
      const s = ['  <InstrumentationLoopFunction ID="' + id + '" ComponentClass="InstrumentationLoopFunction" ComponentClassURI="' + uri('InstrumentationLoopFunction') + '">'];
      s.push((gaXml('DexpiAttributes', [['InstrumentationLoopFunctionNumberAssignmentClass', sp && sp.number ? sp.number : l.loop_id]], '    ') + (own ? ownXml(l, '    ') : '')).replace(/\n$/, ''));
      members.forEach(t => s.push('    <Association Type="is a collection including" ItemID="' + pifId.get(t) + '"/>'));
      s.push('  </InstrumentationLoopFunction>');
      ilfXml.push(s.join('\n'));
    });

    // write in the order of the DEXPI reference file C01: actuating systems, piping, instruments, equipment, loops, drawing
    asXml.forEach(x => out.push(x));
    sysXml.forEach(x => out.push(x));
    pifXml.forEach(x => out.push(x.lines.join('\n')));
    assets.forEach(a => {
      const id = eqId.get(a.tag); const cls = id.replace(/-\d+$/, '');
      const s = ['  <Equipment ID="' + id + '" ComponentClass="' + cls + '" ComponentClassURI="' + uri(cls) + '">'];
      const ps = posXml(pos.get(a.tag), '    ', mmPerUnit, H); if (ps) s.push(ps.replace(/\n$/, ''));
      const da = [['TagNameAssignmentClass', a.tag]];
      if (a.name) da.push(['EquipmentDescriptionAssignmentClass', a.name]);
      s.push((gaXml('DexpiAttributes', da, '    ') + (own ? ownXml(a, '    ') : '')).replace(/\n$/, ''));
      nozzles.get(a.tag).forEach(z => s.push(z));
      s.push('  </Equipment>');
      out.push(s.join('\n'));
    });
    ilfXml.forEach(x => out.push(x));
    out.push('  <Drawing Name="' + esc(p.name || 'Plant P&ID') + '" Type="PID">\n    <Extent>\n      <Min X="0" Y="0"/>\n      <Max X="' + W + '" Y="' + H + '"/>\n    </Extent>\n  </Drawing>');
    out.push('</PlantModel>');
    offLine.filter(r => r.kind !== 'instrument').forEach(r => R('warn', 'Valve or strainer ' + r.tag + ' has no (existing) line; DEXPI keeps piping items only inside a line, so it was NOT written.'));
    const written = new Set(assets.map(a => a.tag).concat(instRows.filter(r => !(r.line_no && segOfLine.has(r.line_no))).map(r => r.tag)));
    const lost = layout.filter(r => !written.has(r.tag)).map(r => r.tag);
    if (lost.length) R('warn', 'P&ID positions of ' + lost.join(', ') + ' were not written (no machine or off-line instrument with that tag).');
    const xml = out.join('\n') + '\n';
    R('info', 'Wrote ' + assets.length + ' machines, ' + lines.length + ' lines, ' + compId.size + ' valves/strainers, ' + instRows.length + ' instruments and ' + loops.length + ' loops as DEXPI 1.3 (Proteus 4.1.1). Positions: ' + layout.length + ' (1 P&ID unit = ' + mmPerUnit + ' mm).');
    if (!layout.length) R('info', 'The project has no P&ID positions (pid_layout is empty), so no Position elements were written. Run Auto-arrange first, or pass opts.layout.');
    return opts.withReport ? {xml, report} : xml;
  }

  return {importDexpi, exportDexpi, mergeDexpi, parseXmlLite, parseXml, toSI, chapterOfClass, kindOfPiping, splitInstTag, OWN_SET, MM_PER_UNIT, version: '1.0 (27 Dec 2026)'};
});
