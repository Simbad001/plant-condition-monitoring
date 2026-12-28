// Identity labels (QR codes and RFID) for every level of the plant hierarchy (28 Dec).
// Plain JavaScript. Browser: window.PCM_LABELS (needs lib/qrcode-generator.js loaded first for QR codes).
// Node: module.exports (finds lib/qrcode-generator.js by itself).
//
// What it does:
//  1. build(project)      -> the hierarchy: plant > area > machine > component > measurement point > sensor,
//                            plus lines (under their area) and inline items (under their machine, else line area).
//  2. sync(project, opt)  -> gives every node a stable ID in the project table `labels`. Existing IDs are kept,
//                            new ones are added, nothing is renumbered, rows of deleted items stay (shown as orphans).
//  3. QR codes as SVG, a printable label sheet (HTML, sizes in mm), an RFID programming list (CSV),
//     pairRfid() and readScan() (QR text, typed ID, RFID chip UID or a plain tag -> the item).
//
// ID form: MC-26-7Q4K9M-C = level prefix, year (2 digits), 6 random characters, check character.
// The ID form follows a common asset-label pattern; the code is new.
(function (root) {
'use strict';

const VERSION = 'labels 2026-12-28';

// ---------- alphabet and check character ----------
// 31 characters (a prime number). No I L O (look like 1 and 0), no Y Z (swapped by scanners typing US layout into a
// German keyboard), no symbols, so a keyboard-mode scanner or RFID reader types the ID correctly on any layout.
const ALPHABET = '0123456789ABCDEFGHJKMNPQRSTUVWX';
const N = 31;
// Level prefixes. The prefix is part of the check: its position in this list is the first value of the checked string,
// so a label read with the wrong level (MC instead of MP) fails the check too.
const LEVELS = [
  {kind: 'plant', prefix: 'PL', name: 'Plant'},
  {kind: 'area', prefix: 'AR', name: 'Area'},
  {kind: 'machine', prefix: 'MC', name: 'Machine'},
  {kind: 'component', prefix: 'CP', name: 'Component'},
  {kind: 'point', prefix: 'MP', name: 'Measurement point'},
  {kind: 'sensor', prefix: 'SN', name: 'Sensor'},
  {kind: 'inline', prefix: 'IL', name: 'Inline item'},
  {kind: 'line', prefix: 'LN', name: 'Line'}
];
const BY_KIND = {}, BY_PREFIX = {};
LEVELS.forEach((l, i) => { l.value = i + 1; BY_KIND[l.kind] = l; BY_PREFIX[l.prefix] = l; });

function val(c) { const v = ALPHABET.indexOf(c); if (v < 0) throw new Error('Invalid character "' + c + '" in ID.'); return v; }
// Weighted mod-31 check. Values v1..vn (v1 = level value, then year and random part) get weights 1..n, and the check
// character c gets weight n+1, chosen so that the whole weighted sum is 0 mod 31. Because 31 is prime and every weight is
// below 31, ANY single wrong character (check character included) changes the sum by d*w, never 0 mod 31; swapping two
// neighbours changes it by (a-b), never 0 unless they are equal. So both errors are always caught.
function inv(a) { for (let x = 1; x < N; x++) if ((a * x) % N === 1) return x; throw new Error('no inverse'); }
function checkChar(levelValue, body) {
  let s = levelValue % N;
  for (let i = 0; i < body.length; i++) s += val(body[i]) * (i + 2);
  const w = body.length + 2;
  return ALPHABET[((N - s % N) % N) * inv(w % N) % N];
}
function format(prefix, year, rand) { return prefix + '-' + year + '-' + rand + '-' + checkChar(BY_PREFIX[prefix].value, year + rand); }

// random characters without bias: bytes >= 248 (= 8 x 31) are thrown away
function randomBytes(n) {
  const c = (typeof globalThis !== 'undefined' && globalThis.crypto && globalThis.crypto.getRandomValues) ? globalThis.crypto : null;
  if (c) return c.getRandomValues(new Uint8Array(n));
  if (typeof require === 'function') return new Uint8Array(require('crypto').randomBytes(n));
  throw new Error('no random source');
}
function newId(kind, opt) {
  opt = opt || {};
  const lv = BY_KIND[kind]; if (!lv) throw new Error('unknown level ' + kind);
  const d = opt.date ? new Date(opt.date) : new Date();
  const year = String(d.getFullYear() % 100).padStart(2, '0');
  const rnd = opt.random || randomBytes;
  for (let tries = 0; tries < 100; tries++) {
    let s = '';
    while (s.length < 6) { const b = rnd(12); for (let i = 0; i < b.length && s.length < 6; i++) if (b[i] < 248) s += ALPHABET[b[i] % N]; }
    const id = format(lv.prefix, year, s);
    if (!opt.taken || !opt.taken.has(id)) return id;
  }
  throw new Error('could not find a free ID');
}

// Read an ID from whatever a scanner typed: optional URN prefix, a phone link (the ID is the last 11 characters),
// any separators (a garbled "-" such as "ß" is dropped), lower case, O->0 and I/L->1 in the body.
// Returns {id, kind, prefix} or null when it is not a valid ID (wrong check character, unknown prefix, bad length).
const ID_RE = /^([A-Z]{2})(\d{2})([0-9A-X]{6})([0-9A-X])$/;
function parseId(raw) {
  const t = String(raw === undefined || raw === null ? '' : raw).trim();
  if (!t) return null;
  // separators are removed BEFORE upper-casing: "ß" would otherwise become "SS"
  let s = t.replace(/^urn:pcm:/i, '').replace(/[^0-9A-Za-z]/g, '').toUpperCase();
  if (/^https?/i.test(t) || s.length > 11) s = s.slice(-11);
  if (s.length !== 11) return null;
  const prefix = s.slice(0, 2), body = s.slice(2).replace(/O/g, '0').replace(/[IL]/g, '1');
  const m = (prefix + body).match(ID_RE);
  if (!m || !BY_PREFIX[prefix]) return null;
  if ((m[3] + m[4]).split('').some(c => ALPHABET.indexOf(c) < 0)) return null;
  if (checkChar(BY_PREFIX[prefix].value, m[2] + m[3]) !== m[4]) return null;
  return {id: format(prefix, m[2], m[3]), kind: BY_PREFIX[prefix].kind, prefix};
}

// ---------- QR content ----------
// "urn": URN:PCM:<ID> (the smallest code, read by scanners and by this page). "link": <published base>/id/<ID>, which a
// phone camera opens. A link base must be https and must not be a preview or local address, because a printed label
// lives for years. Without a valid base the content falls back to the URN and says why.
const URN = 'URN:PCM:';
const LINK_PATH = '/id/';
const PREVIEW_HOST = /^(localhost|127\.\d+\.\d+\.\d+|0\.0\.0\.0|\[::1\]|10\.\d+\.\d+\.\d+|192\.168\.\d+\.\d+|172\.(1[6-9]|2\d|3[01])\.\d+\.\d+)$|\.local$|\.localhost$|(^|\.)(lovableproject\.com|lovableproject-dev\.com|gpt-eng\.com|gptengineer\.run|ngrok\.io|ngrok-free\.app|trycloudflare\.com)$|^(id-preview(-[a-z0-9]+)?|project|preview)--|^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}/i;
function isPreviewHost(h) { return PREVIEW_HOST.test(String(h || '')); }
function linkBase(raw) {
  const s = String(raw || '').trim();
  if (!s) return {base: null, why: 'No link address set: the codes carry the plain ID (URN).'};
  let host, proto, rest;
  // the part after the host is kept, so a static host can use a hash route: https://host/plant/#  ->  https://host/plant/#/id/<ID>
  const m = s.match(/^([a-z]+):\/\/([^\/?#\s]+)(\S*)$/i);
  if (!m) return {base: null, why: '"' + s + '" is not a valid address.'};
  proto = m[1].toLowerCase(); host = m[2].replace(/:\d+$/, '').replace(/^.*@/, '').toLowerCase(); rest = m[3].replace(/\/+$/, '');
  if (proto !== 'https') return {base: null, why: 'The link address must start with https://.'};
  if (/@/.test(m[2])) return {base: null, why: 'The link address must not contain a user name or password.'};
  if (isPreviewHost(host)) return {base: null, why: host + ' is a local or preview address. Printed labels must point to the published address.'};
  return {base: 'https://' + m[2].toLowerCase() + rest, why: 'Phone links point to https://' + m[2].toLowerCase() + rest + '. Open one on a phone before printing many.'};
}
function payload(id, content, base) {
  if (content === 'link') { const b = linkBase(base); if (b.base) return b.base + LINK_PATH + id; }
  return URN + id;
}

// ---------- QR code (lib/qrcode-generator.js by Kazuhiko Arase, MIT) ----------
let QRLIB = null;
function qrLib() {
  if (QRLIB) return QRLIB;
  if (root && typeof root.qrcode === 'function') QRLIB = root.qrcode;
  else if (typeof require === 'function') { try { QRLIB = require('../lib/qrcode-generator.js'); } catch (e) { /* not found */ } }
  if (!QRLIB) throw new Error('QR library lib/qrcode-generator.js is not loaded.');
  // text to bytes as UTF-8 (the library's default keeps only the low 8 bits of each character, which breaks umlauts)
  if (QRLIB.stringToBytesFuncs && QRLIB.stringToBytesFuncs['UTF-8']) QRLIB.stringToBytes = QRLIB.stringToBytesFuncs['UTF-8'];
  return QRLIB;
}
// Byte mode, error correction level M (about 15 % of the code may be damaged), smallest version that fits.
function qrMatrix(text) {
  const q = qrLib()(0, 'M');
  q.addData(String(text), 'Byte');
  q.make();
  const n = q.getModuleCount(), m = [];
  for (let r = 0; r < n; r++) { const row = []; for (let c = 0; c < n; c++) row.push(q.isDark(r, c) ? 1 : 0); m.push(row); }
  return {size: n, version: (n - 17) / 4, ecc: 'M', matrix: m};
}
// SVG in module units with a 4-module quiet zone; sizeMm sets the printed size (quiet zone included).
// Dark modules are joined into one path, one rectangle per horizontal run: "M x y h len v1 h -len z".
function qrSvg(text, sizeMm) {
  const q = qrMatrix(text), n = q.size, Q = 4, W = n + 2 * Q;
  let d = '';
  for (let r = 0; r < n; r++) {
    let c = 0;
    while (c < n) {
      if (!q.matrix[r][c]) { c++; continue; }
      let e = c; while (e < n && q.matrix[r][e]) e++;
      d += 'M' + (c + Q) + ' ' + (r + Q) + 'h' + (e - c) + 'v1h-' + (e - c) + 'z';
      c = e;
    }
  }
  const sz = sizeMm ? ' width="' + sizeMm + 'mm" height="' + sizeMm + 'mm"' : '';
  return '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ' + W + ' ' + W + '"' + sz + ' shape-rendering="crispEdges" data-qr-version="' + q.version + '">' +
    '<rect width="' + W + '" height="' + W + '" fill="#fff"/><path fill="#000" d="' + d + '"/></svg>';
}

// ---------- components per machine-guide chapter ----------
// Where the list comes from: a short hand-written list per chapter, read from the failure modes of that chapter in the
// machine guide (the catalogue rows: e.g. chapter 2.1 "rolling bearing damage", "stator winding insulation" ->
// DE bearing, NDE bearing, stator winding, rotor). It is a first, simple list, not a full breakdown; edit COMPONENTS to change it.
// Each entry: [code, name, sensor codes that are placed on this component]. A measurement point goes to the first
// component that takes its sensor type; else it stays on the machine. A sensors row with a `component` column (the code)
// overrides this guess.
const BRG = (t) => [['DEB', 'DE bearing', t || ['vib', 'prx', 'tmp', 'ult', 'oil']], ['NDEB', 'NDE bearing', []]];
const MOTOR = [['DEB', 'DE bearing', ['vib', 'prx', 'tmp', 'ult']], ['NDEB', 'NDE bearing', []], ['STAT', 'Stator winding', ['ele', 'thg']], ['ROT', 'Rotor', ['spd']]];
const GEARS = (extra) => [['INB', 'Input shaft bearings', ['vib', 'tmp', 'ult']], ['OUTB', 'Output shaft bearings', []], ['GEAR', 'Gear mesh', ['oil', 'ana']]].concat(extra || []);
const COMPONENTS = {
  '1.1': BRG().concat([['SEAL', 'Mechanical seal', []], ['IMP', 'Impeller and casing', ['prs', 'flw']]]),
  '1.2': BRG().concat([['SEAL', 'Shaft seal', []], ['ELEM', 'Pumping elements', ['prs', 'flw']]]),
  '1.3': BRG().concat([['IMP', 'Impeller', ['prs', 'flw']]]),
  '1.4': BRG().concat([['BLADE', 'Blades and hub', ['prs', 'flw']]]),
  '1.5': [['JB', 'Journal bearings', ['vib', 'prx', 'tmp']], ['THR', 'Thrust bearing', []], ['SEAL', 'Shaft seals', []], ['IMP', 'Impellers', ['prs', 'flw']]],
  '1.6': BRG().concat([['ROTOR', 'Screw rotors', ['prs', 'flw']], ['OSEP', 'Oil separator', ['ana']]]),
  '1.7': [['CRANK', 'Crankshaft and main bearings', ['vib', 'tmp', 'oil']], ['VALV', 'Cylinder valves', ['prs', 'ult']], ['RING', 'Piston rings and packing', []]],
  '1.8': BRG().concat([['ELEM', 'Rotors or vanes', ['prs']]]),
  '1.9': BRG().concat([['GEAR', 'Gear unit', ['ana']], ['SEAL', 'Shaft seal', []], ['IMP', 'Impeller and shaft', []]]),
  '1.10': BRG().concat([['BOWL', 'Bowl or drum', ['spd']], ['SEAL', 'Seals', []]]),
  '2.1': MOTOR, '2.2': MOTOR, '2.3': MOTOR,
  '2.4': [['DEB', 'DE bearing', ['vib', 'tmp', 'ult']], ['NDEB', 'NDE bearing', []], ['ARM', 'Armature and commutator', ['ele', 'spd']], ['BRUSH', 'Brushes', ['thg']]],
  '2.5': [['JB', 'Journal bearings', ['vib', 'prx', 'tmp', 'oil']], ['THR', 'Thrust bearing', []], ['BLADE', 'Rotor and blades', ['spd']], ['GOV', 'Governor and trip valves', ['prs']]],
  '2.6': [['JB', 'Journal bearings', ['vib', 'prx', 'oil']], ['COMB', 'Combustor', ['tmp']], ['BLADE', 'Compressor and turbine blades', ['spd', 'prs']]],
  '2.7': [['CRANK', 'Crankshaft and bearings', ['vib', 'oil']], ['CYL', 'Cylinders and valves', ['prs', 'tmp']], ['INJ', 'Fuel injection', []]],
  '2.8': BRG(['vib', 'tmp']).concat([['ROTG', 'Rotating group', ['prs', 'flw', 'spd']]]),
  '3.1': [['BRG', 'Rolling-element bearing', ['vib', 'tmp', 'ult']], ['LUB', 'Lubrication', ['oil']]],
  '3.2': [['SHELL', 'Bearing shell', ['vib', 'prx', 'tmp']], ['LUB', 'Oil supply', ['prs', 'oil']]],
  '3.3': GEARS(), '3.4': GEARS([['PLAN', 'Planet stage', []]]), '3.5': GEARS([['WORM', 'Worm and wheel', []]]),
  '3.6': [['ELEM', 'Flexible element', ['vib', 'thg']], ['HUB', 'Hubs and keys', []]],
  '3.7': [['BELT', 'Belts', ['thg', 'spd']], ['PUL', 'Pulleys', ['vib']]],
  '3.8': [['CHAIN', 'Chain', ['spd']], ['SPR', 'Sprockets', ['vib']]],
  '3.9': [['FB', 'Front bearings', ['vib', 'tmp']], ['RB', 'Rear bearings', []], ['DRAW', 'Drawbar and tool clamp', ['frc']]],
  '4.1': [['TUBE', 'Tube bundle', ['tmp', 'prs', 'flw']], ['SHELL', 'Shell and nozzles', ['vis']]],
  '4.2': [['PLATE', 'Plate pack', ['tmp', 'prs', 'flw']], ['GASK', 'Gaskets', ['vis']]],
  '4.3': [['FANB', 'Fan bearings', ['vib', 'tmp']], ['BUND', 'Tube bundle', ['prs', 'thg']], ['DRIVE', 'Fan drive', []]],
  '4.4': [['FILL', 'Fill and drift eliminators', ['vis']], ['BASIN', 'Basin and water', ['lvl', 'ana']], ['FAN', 'Fan', ['vib']]],
  '4.5': [['DRUM', 'Drum and water side', ['lvl', 'ana', 'prs']], ['TUBES', 'Tubes', ['tmp', 'vis']], ['BURN', 'Burner', ['flw']]],
  '4.6': [['COIL', 'Radiant coil', ['tmp', 'thg']], ['BURN', 'Burners', ['flw', 'prs']], ['REFR', 'Refractory', ['vis']]],
  '5.1': [['SHELL', 'Shell and heads', ['vis', 'prs', 'tmp']], ['NOZ', 'Nozzles and supports', []]],
  '5.2': [['SHELL', 'Shell and floor', ['vis', 'lvl']], ['ROOF', 'Roof and vents', []]],
  '5.3': [['SHELL', 'Shell', ['prs', 'tmp', 'vis']], ['INT', 'Internals', []]],
  '5.4': [['ELEM', 'Filter element', ['prs']], ['HOUS', 'Housing', ['vis']]],
  '6.1': [['PIPE', 'Pipe wall', ['vis', 'ult', 'thg']], ['SUPP', 'Supports', []]],
  '6.2': [['BODY', 'Body and trim', ['ult', 'prs', 'flw']], ['ACT', 'Actuator and positioner', ['spd']]],
  '6.3': [['BODY', 'Body and seat', ['ult']], ['ACT', 'Actuator', ['spd']]],
  '6.4': [['SEAT', 'Seat and disc', ['ult', 'vis']], ['SPRG', 'Spring and bonnet', []]],
  '6.5': [['TRAP', 'Trap internals', ['ult', 'tmp', 'thg']]],
  '6.6': [['DRYER', 'Dryer', ['ana']], ['NET', 'Network and leaks', ['ult', 'prs', 'flw']]],
  '7.1': [['DRVP', 'Drive pulley', ['vib', 'tmp']], ['BELT', 'Belt', ['vis', 'spd']], ['IDL', 'Idlers', ['ult', 'thg']]],
  '7.2': [['SCREW', 'Screw and trough', []], ['BRG', 'End bearings', ['vib', 'tmp']]],
  '7.3': [['BELT', 'Belt and buckets', ['spd']], ['HEAD', 'Head pulley and bearings', ['vib', 'tmp']]],
  '7.4': [['ROPE', 'Wire rope', ['vis']], ['HOIST', 'Hoist gearbox and brake', ['vib', 'oil']], ['TRAV', 'Travel wheels', []]],
  '7.5a': [['JNT', 'Joint gears and motors', ['ele', 'vib', 'tmp']], ['CABLE', 'Cable dress pack', ['vis']]],
  '7.5b': [['DRIVE', 'Wheel drives', ['ele']], ['BAT', 'Battery', ['tmp']], ['HEAD', 'Sensor head', []]],
  '7.6': [['MAST', 'Mast and chains', ['vis']], ['DRIVE', 'Drive and wheels', ['ele']], ['BAT', 'Battery', ['tmp']]],
  '8.1': [['SPDL', 'Spindle', ['vib', 'tmp']], ['AXES', 'Axes and ball screws', ['spd']], ['COOL', 'Coolant system', []]],
  '8.2': [['FRAME', 'Frame', ['frc']], ['HYD', 'Hydraulics or flywheel', ['prs']], ['CLUT', 'Clutch and brake', []]],
  '8.3': [['SCREW', 'Screw and barrel', ['tmp', 'prs']], ['CLAMP', 'Clamp unit', ['frc']], ['HYD', 'Hydraulics', ['oil']]],
  '8.4': [['SCREW', 'Screw and barrel', ['tmp', 'prs']], ['GEAR', 'Gearbox', ['vib', 'oil']]],
  '8.5': [['ROLL', 'Roll shell', ['vib', 'thg']], ['BRG', 'Roll bearings', ['tmp', 'ult']]],
  '8.6': [['PUMP', 'Pump', ['vib', 'prs', 'flw']], ['OIL', 'Oil and filters', ['ana', 'oil', 'tmp']], ['ACC', 'Accumulator', []]],
  '9.1': [['WIND', 'Windings', ['ele', 'tmp']], ['OIL', 'Oil and bushings', ['ana', 'oil']], ['TAP', 'Tap changer', []], ['COOL', 'Coolers', ['thg', 'prs', 'flw']]],
  '9.2': [['BRK', 'Breakers', ['ele', 'ult']], ['BUS', 'Busbars and joints', ['thg', 'tmp']]],
  '9.3': [['PWR', 'Power stage', ['ele', 'tmp']], ['COOL', 'Cooling fans', ['thg']]],
  '9.4': [['CABLE', 'Cable run', ['ele', 'thg']], ['TERM', 'Terminations', []]],
  '9.5': [['BAT', 'Battery strings', ['tmp', 'ele']], ['INV', 'Inverter', ['thg']]],
  '10.2': [['PSU', 'Power supply', ['ele', 'tmp']], ['IO', 'I/O cards', []]],
  '10.3': [['LOGIC', 'Logic solver', ['ele']], ['IO', 'I/O cards', []]]
  // 10.1 (sensors and transmitters): no components, an instrument is the smallest unit.
};

// sensor type text (sensors.csv) -> short code; the point_id ending (P-101A-VIB) is the fallback
const SENSOR_CODES = [
  ['oil', /lab sample|oil sample|oil \//i], ['thg', /thermograph|ir camera/i], ['ana', /analy[sz]er/i], ['vib', /vibration|accelerometer/i],
  ['prx', /proximity|key ?phasor/i], ['tmp', /temperature|\brtd\b|thermocouple/i], ['prs', /pressure/i], ['flw', /\bflow\b/i],
  ['ele', /electrical|current|voltage|insulation/i], ['vis', /visual|\bndt\b|inspection/i], ['ult', /ultrasound|acoustic/i], ['spd', /speed|position/i],
  ['lvl', /\blevel\b/i], ['frc', /force|strain|weight/i], ['oth', /other/i]];
const PORTABLE = {oil: 1, thg: 1, vis: 1, ult: 1}; // measured on the walk with a portable instrument: point label only, no sensor
function sensorCode(row) {
  const t = str(row && row.sensor);
  for (const [c, re] of SENSOR_CODES) if (re.test(t)) return c;
  const m = str(row && row.point_id).match(/-([A-Z]{3})$/i);
  return m ? m[1].toLowerCase() : 'oth';
}

// ---------- hierarchy ----------
const str = v => (v === undefined || v === null) ? '' : String(v).trim();
const keyOf = (kind, tag) => kind + ':' + tag;

function build(project) {
  const p = project || {};
  const nodes = [], byKey = new Map();
  const add = (kind, tag, parentKey, name, extra) => {
    const key = keyOf(kind, tag);
    if (!tag || byKey.has(key)) return byKey.get(key) || null; // no tag or used twice: first one wins (the data check reports doubles)
    const n = Object.assign({key, kind, prefix: BY_KIND[kind].prefix, level: BY_KIND[kind].name, tag, parent: parentKey || '', parent_tag: '', name: name || '', id: ''}, extra || {});
    nodes.push(n); byKey.set(key, n); return n;
  };
  const plant = add('plant', 'PLANT', '', str(p.name) || 'Plant');
  (p.areas || []).forEach(a => add('area', str(a.area_id), plant.key, str(a.name), {area: str(a.area_id)}));
  const areaKey = id => byKey.has(keyOf('area', id)) ? keyOf('area', id) : plant.key;
  // machines: first all of them under their area, then machines with a parent_tag move under that machine
  const assets = (p.assets || []).filter(a => str(a.tag));
  assets.forEach(a => add('machine', str(a.tag), areaKey(str(a.area_id)), str(a.name), {chapter: str(a.chapter), area: str(a.area_id)}));
  assets.forEach(a => {
    const n = byKey.get(keyOf('machine', str(a.tag))), pt = str(a.parent_tag);
    if (n && pt && pt !== n.tag && byKey.has(keyOf('machine', pt)) && !isAncestor(byKey, n.key, keyOf('machine', pt))) n.parent = keyOf('machine', pt);
  });
  // components from the chapter list
  assets.forEach(a => (COMPONENTS[str(a.chapter)] || []).forEach(([code, name]) =>
    add('component', str(a.tag) + '/' + code, keyOf('machine', str(a.tag)), name, {chapter: str(a.chapter), area: str(a.area_id), code})));
  // measurement points (sensors table) and the sensor fitted at each fixed point
  (p.sensors || []).forEach(s => {
    const pid = str(s.point_id), tag = str(s.tag), mk = keyOf('machine', tag);
    if (!pid) return;
    const m = byKey.get(mk), code = sensorCode(s);
    let parent = m ? mk : plant.key, basis = m ? 'machine' : 'no machine found';
    if (m) {
      const list = COMPONENTS[m.chapter] || [];
      const own = str(s.component).toUpperCase();
      const hit = own ? list.find(c => c[0] === own) : list.find(c => c[2].indexOf(code) >= 0);
      if (hit) { parent = keyOf('component', tag + '/' + hit[0]); basis = own ? 'component column' : 'guessed from sensor type'; }
    }
    add('point', pid, parent, str(s.sensor), {sensor_code: code, area: m ? m.area : '', basis});
    if (!PORTABLE[code]) add('sensor', pid + '/SN', keyOf('point', pid), str(s.sensor) + ' (fitted sensor)', {sensor_code: code, area: m ? m.area : ''});
  });
  // lines: under the area of the upstream machine (else the downstream one, else the plant)
  const lineByNo = new Map();
  (p.lines || []).forEach(l => {
    const no = str(l.line_no); if (!no) return;
    const ends = [str(l.from_tag), str(l.to_tag)].map(t => byKey.get(keyOf('machine', t))).filter(Boolean);
    const ar = ends.length ? areaOfNode(byKey, ends[0]) : '';
    const n = add('line', no, ar ? keyOf('area', ar) : plant.key, [str(l.medium), str(l.size_DN) ? 'DN' + str(l.size_DN) : ''].filter(Boolean).join(' '), {area: ar, from_tag: str(l.from_tag), to_tag: str(l.to_tag)});
    if (n) lineByNo.set(no, {line: l, node: n, ends});
  });
  // inline items: under the machine they watch, else the upstream (or downstream) machine of their line, else the line's area
  (p.inline || []).forEach(i => {
    const tag = str(i.tag); if (!tag) return;
    const w = byKey.get(keyOf('machine', str(i.watches_tag)));
    const ln = lineByNo.get(str(i.line_no));
    let parent = plant.key;
    if (w) parent = w.key;
    else if (ln && ln.ends.length) parent = ln.ends[0].key;
    else if (ln) parent = ln.node.parent;
    add('inline', tag, parent, str(i.name) || str(i.kind), {inline_kind: str(i.kind), line_no: str(i.line_no), area: areaOfNode(byKey, byKey.get(parent)) || ''});
  });
  nodes.forEach(n => { const pn = byKey.get(n.parent); n.parent_tag = pn ? pn.tag : ''; if (!n.area) n.area = areaOfNode(byKey, n) || ''; });
  // depth-first order (plant, area, its machines, each with its components, points and sensors), used for sheets and lists
  const kids = new Map(); nodes.forEach(n => { if (!kids.has(n.parent)) kids.set(n.parent, []); kids.get(n.parent).push(n); });
  let k = 0; const walk = n => { n.order = k++; (kids.get(n.key) || []).forEach(walk); };
  walk(plant); nodes.forEach(n => { if (n.order === undefined) n.order = k++; });
  return {nodes, byKey};
}
function isAncestor(byKey, maybeAncestorKey, key) {
  for (let k = key, i = 0; k && i < 50; i++) { if (k === maybeAncestorKey) return true; const n = byKey.get(k); k = n ? n.parent : ''; }
  return false;
}
function areaOfNode(byKey, n) {
  for (let i = 0; n && i < 50; i++) { if (n.kind === 'area') return n.tag; if (n.area) return n.area; n = byKey.get(n.parent); }
  return '';
}

// ---------- labels table ----------
// labels: id, kind, tag, parent_id, rfid_uid, created. `tag` is the stable key of the item (see docs/labels.md).
const LABEL_COLS = ['id', 'kind', 'tag', 'parent_id', 'rfid_uid', 'created'];
function normLabel(r) {
  r = r || {};
  const o = {id: str(r.id).toUpperCase(), kind: str(r.kind).toLowerCase(), tag: str(r.tag), parent_id: str(r.parent_id).toUpperCase(), rfid_uid: r.rfid_uid ? canonicalUid(r.rfid_uid) : '', created: str(r.created)};
  Object.keys(r).forEach(k => { if (LABEL_COLS.indexOf(k) < 0) o[k] = r[k]; }); // extra columns are kept
  return o;
}
function normLabels(list) { return (Array.isArray(list) ? list : []).map(normLabel).filter(r => r.id && r.kind && r.tag); }

// Give every node an ID. Kept: rows whose (kind, tag) still exist. Added: new nodes. Rows of items that are gone stay
// in the table (orphans), so their printed labels never get a new meaning. parent_id is refreshed (moving an item is not
// renumbering). Returns a report; project.labels is changed in place (created if missing).
function sync(project, opt) {
  opt = opt || {};
  const tree = build(project);
  const rows = normLabels(project.labels);
  const byKind = new Map(rows.map(r => [keyOf(r.kind, r.tag), r]));
  const taken = new Set(rows.map(r => r.id));
  const date = opt.date ? new Date(opt.date) : new Date();
  const created = date.toISOString().slice(0, 10);
  const added = [], kept = [];
  tree.nodes.forEach(n => {
    let r = byKind.get(n.key);
    if (r) { kept.push(r.id); }
    else {
      const id = newId(n.kind, {date, random: opt.random, taken});
      taken.add(id);
      r = normLabel({id, kind: n.kind, tag: n.tag, parent_id: '', rfid_uid: '', created});
      rows.push(r); byKind.set(n.key, r); added.push(id);
    }
    n.id = r.id; n.rfid_uid = r.rfid_uid;
  });
  let moved = 0;
  tree.nodes.forEach(n => { const pn = tree.byKey.get(n.parent), r = byKind.get(n.key), pid = pn ? pn.id : ''; if (r.parent_id !== pid) { if (r.parent_id) moved++; r.parent_id = pid; } });
  const live = new Set(tree.nodes.map(n => n.key));
  const orphans = rows.filter(r => !live.has(keyOf(r.kind, r.tag))).map(r => r.id);
  const changed = added.length > 0 || moved > 0 || !Array.isArray(project.labels) || normLabels(project.labels).length !== project.labels.length;
  project.labels = rows;
  return {nodes: tree.nodes, byKey: tree.byKey, added, kept, moved, orphans, labels: rows, changed};
}

// Renames: call these when the planner renames something, so the item keeps its ID (and its printed label).
// renameTag works whether it is called before or after the planner's own renameTag (it checks both spellings).
function renameTag(project, oldT, newT) {
  oldT = str(oldT); newT = str(newT); if (!oldT || !newT || oldT === newT) return 0;
  const sens = project.sensors || [];
  const pointOf = pid => sens.some(s => (str(s.tag) === oldT || str(s.tag) === newT) && (str(s.point_id) === pid || str(s.point_id) === newT + pid.slice(oldT.length)));
  let n = 0;
  normLabelsInPlace(project).forEach(r => {
    let t = r.tag;
    if ((r.kind === 'machine' || r.kind === 'inline') && t === oldT) t = newT;
    else if (r.kind === 'component' && t.indexOf(oldT + '/') === 0) t = newT + t.slice(oldT.length);
    else if ((r.kind === 'point' || r.kind === 'sensor') && t.indexOf(oldT + '-') === 0 && pointOf(t.replace(/\/SN$/, ''))) t = newT + t.slice(oldT.length);
    if (t !== r.tag) { r.tag = t; n++; }
  });
  return n;
}
function renameKey(project, kind, oldKey, newKey) {
  let n = 0;
  normLabelsInPlace(project).forEach(r => {
    if (r.kind === kind && r.tag === oldKey) { r.tag = newKey; n++; }
    if (kind === 'point' && r.kind === 'sensor' && r.tag === oldKey + '/SN') { r.tag = newKey + '/SN'; n++; }
  });
  return n;
}
const renameArea = (p, o, n) => renameKey(p, 'area', str(o), str(n));
const renameLine = (p, o, n) => renameKey(p, 'line', str(o), str(n));
function normLabelsInPlace(project) { project.labels = normLabels(project.labels); return project.labels; }

// ---------- RFID ----------
// HF 13.56 MHz, ISO 15693 (NFC-V) or NFC-Forum tags. One spelling per chip: upper-case hex without separators, MSB first.
// ISO 15693 UIDs are 8 bytes and start with E0; Android / Web NFC report them LSB first ("..:04:E0"), so those are reversed.
function canonicalUid(raw) {
  const t = str(raw), s = t.replace(/[\s:.\-]/g, '').toUpperCase();
  if (!/^[0-9A-F]+$/.test(s)) return t.toUpperCase();
  if (s.length === 16 && s.indexOf('E0') !== 0 && s.slice(-2) === 'E0') return s.match(/../g).reverse().join('');
  return s;
}
const revBytes = h => (h.match(/../g) || []).reverse().join('');
function hexToDec(h) { try { return BigInt('0x' + h).toString(10); } catch (e) { return ''; } }
// Every spelling a reader may send for one chip: hex in both byte orders and the decimal number some cheap keyboard
// readers type. Used for lookups only, so a chip paired with one reader opens with another.
function uidCandidates(raw) {
  const s = canonicalUid(raw), out = new Set([s]);
  if (/^[0-9A-F]+$/.test(s) && s.length % 2 === 0) [s, revBytes(s)].forEach(h => { out.add(h); out.add(canonicalUid(h)); const d = hexToDec(h); if (d) out.add(d); });
  if (/^\d+$/.test(s)) {
    let hex = ''; try { hex = BigInt(s).toString(16).toUpperCase(); } catch (e) { /* not a number */ }
    [8, 14, 16].forEach(len => { if (hex && hex.length <= len) { const h = hex.padStart(len, '0'); out.add(h); out.add(revBytes(h)); out.add(canonicalUid(h)); } });
  }
  return [...out].filter(Boolean);
}
// Pair a chip with an ID. Refused when the ID is unknown, the UID is not hex, or the chip already belongs to another ID.
function pairRfid(project, id, uid) {
  const rows = normLabelsInPlace(project);
  const pid = parseId(id), want = pid ? pid.id : str(id).toUpperCase();
  const r = rows.find(x => x.id === want);
  if (!r) return {ok: false, note: 'ID ' + str(id) + ' is not in the labels table. Create the labels first.'};
  const u = canonicalUid(uid);
  if (!/^[0-9A-F]{8,32}$/.test(u) || u.length % 2) return {ok: false, note: 'The chip UID "' + str(uid) + '" is not 4 to 16 bytes of hex.'};
  const cand = new Set(uidCandidates(u));
  const other = rows.find(x => x !== r && x.rfid_uid && uidCandidates(x.rfid_uid).some(c => cand.has(c)));
  if (other) return {ok: false, note: 'This chip is already paired with ' + other.id + ' (' + other.tag + '). Unpair it there first.'};
  const was = r.rfid_uid; r.rfid_uid = u;
  return {ok: true, id: r.id, uid: u, note: (was && was !== u ? 'Chip changed from ' + was + ' to ' + u : 'Chip ' + u + ' paired') + ' with ' + r.id + ' (' + r.tag + ').'};
}
function unpairRfid(project, id) { const r = normLabelsInPlace(project).find(x => x.id === str(id).toUpperCase()); if (r) r.rfid_uid = ''; return !!r; }

// What a scan means: a QR text / typed ID (with or without URN or link), an RFID chip UID, or a plain tag as the last try.
// Returns {via, id, label, node} or {via: 'none', note}. Pass a built tree (from sync) to get the node; else it is built.
function readScan(project, text, tree) {
  const raw = str(text);
  if (!raw) return {via: 'none', note: 'Nothing scanned.'};
  const rows = normLabels(project.labels);
  const t = tree || build(project);
  const nodeOf = r => r ? (t.byKey.get(keyOf(r.kind, r.tag)) || null) : null;
  const pid = parseId(raw);
  if (pid) {
    const r = rows.find(x => x.id === pid.id);
    return r ? {via: 'id', id: r.id, label: r, node: nodeOf(r), note: nodeOf(r) ? '' : 'This ID belongs to an item that no longer exists (' + r.tag + ').'}
      : {via: 'none', id: pid.id, note: 'Valid ID ' + pid.id + ', but it is not in this project.'};
  }
  if (/^[0-9A-Fa-f:\s.\-]{8,}$/.test(raw) || /^\d{8,}$/.test(raw)) {
    const cand = new Set(uidCandidates(raw));
    const r = rows.find(x => x.rfid_uid && uidCandidates(x.rfid_uid).some(c => cand.has(c)));
    if (r) return {via: 'uid', id: r.id, label: r, node: nodeOf(r)};
  }
  const up = raw.toUpperCase();
  const n = t.nodes.find(x => x.tag.toUpperCase() === up && x.kind !== 'plant');
  if (n) { const r = rows.find(x => x.kind === n.kind && x.tag === n.tag); return {via: 'tag', id: r ? r.id : '', label: r || null, node: n}; }
  return {via: 'none', note: 'Not an ID, not a paired chip and not a tag: "' + raw.slice(0, 60) + '".'};
}

// Web NFC (Chrome on Android, https only): write the payload as an NDEF text record and read it back.
function webNfcAvailable() { return !!(root && root.NDEFReader); }
async function writeNfcText(text, timeoutMs) {
  if (!webNfcAvailable()) return {written: false, verified: false, uid: '', note: 'This device cannot write NFC (Web NFC needs Chrome on Android).'};
  const ctl = new AbortController(), timer = setTimeout(() => ctl.abort(), timeoutMs || 20000);
  try {
    const r = new root.NDEFReader();
    await r.write({records: [{recordType: 'text', data: text}]}, {signal: ctl.signal});
    const back = await new Promise((res, rej) => {
      r.onreading = e => res({uid: canonicalUid(e.serialNumber || ''), text: e.message.records.map(x => x.data ? new TextDecoder(x.encoding || 'utf-8').decode(x.data) : '').join('')});
      r.onreadingerror = () => rej(new Error('chip could not be read'));
      r.scan({signal: ctl.signal}).catch(rej);
    });
    const ok = back.text.trim() === text;
    return {written: true, verified: ok, uid: back.uid, note: ok ? 'Written and read back.' : 'Written, but the read-back differs: write again.'};
  } catch (e) {
    return {written: false, verified: false, uid: '', note: 'Not written (' + (e && e.message || 'cancelled') + ').'};
  } finally { clearTimeout(timer); ctl.abort(); }
}

// ---------- filters, sheet, CSV ----------
// opt.levels: list of kinds (default all but plant); opt.area: area_id (default all)
function pick(res, opt) {
  opt = opt || {};
  const levels = opt.levels && opt.levels.length ? opt.levels : LEVELS.map(l => l.kind).filter(k => k !== 'plant');
  return res.nodes.filter(n => levels.indexOf(n.kind) >= 0 && (!opt.area || n.area === opt.area)).sort((a, b) => a.order - b.order);
}
// Label stock (mm). Machines, areas, lines, the plant and components get 50 x 25 mm; points, sensors and inline items 25 x 25 mm.
const STOCK = {
  large: {w: 50, h: 25, qr: 21, cols: 4, rows: 11, note: '50 x 25 mm, 4 x 11 on A4'},
  small: {w: 25, h: 25, qr: 16, cols: 8, rows: 11, note: '25 x 25 mm, 8 x 11 on A4'}
};
const SIZE_OF = {plant: 'large', area: 'large', machine: 'large', line: 'large', component: 'large', point: 'small', sensor: 'small', inline: 'small'};
const esc = s => str(s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
function labelHtml(n, size, content, base) {
  const st = STOCK[size], pl = payload(n.id, content, base), qr = qrSvg(pl, st.qr);
  const lv = BY_KIND[n.kind];
  if (size === 'large') {
    return '<div class="lb L">' + qr + '<div class="tx"><div class="lv">' + esc(lv.name) + '</div><div class="tg">' + esc(n.tag) + '</div>' +
      '<div class="nm">' + esc(n.name) + '</div><div class="id">' + esc(n.id) + '</div></div></div>';
  }
  return '<div class="lb S">' + qr + '<div class="tg">' + esc(lv.prefix + ' ' + n.tag) + '</div><div class="nm">' + esc(n.name) + '</div><div class="id">' + esc(n.id) + '</div></div>';
}
// A printable HTML page. Each stock size gets its own A4 pages; print at 100 % (no "fit to page").
function sheetHtml(res, opt) {
  opt = opt || {};
  const list = pick(res, opt);
  const content = opt.content === 'link' ? 'link' : 'urn';
  const lb = linkBase(opt.linkBase);
  const groups = {large: [], small: []};
  list.forEach(n => groups[SIZE_OF[n.kind]].push(n));
  let body = '';
  ['large', 'small'].forEach(size => {
    const g = groups[size], st = STOCK[size], per = st.cols * st.rows;
    for (let i = 0; i < g.length; i += per) {
      body += '<section class="page ' + size + '">' + g.slice(i, i + per).map(n => labelHtml(n, size, content, opt.linkBase)).join('') + '</section>';
    }
  });
  const info = list.length + ' labels (' + groups.large.length + ' of ' + STOCK.large.note + ', ' + groups.small.length + ' of ' + STOCK.small.note + '). ' +
    'QR content: ' + (content === 'link' && lb.base ? 'link' : 'plain ID (URN)') + '. ' + (content === 'link' ? lb.why : '') + ' Print at 100 %, no scaling.';
  return '<!DOCTYPE html><html><head><meta charset="utf-8"><title>' + esc(opt.title || 'Labels') + '</title><style>' +
    '@page{size:A4;margin:0}body{margin:0;font-family:Arial,Helvetica,sans-serif;color:#000}' +
    '.info{font-size:11px;padding:4mm 10mm}@media print{.info{display:none}}' +
    '.page{width:210mm;height:297mm;box-sizing:border-box;display:grid;align-content:start;page-break-after:always;break-after:page}' +
    '.page.large{padding:11mm 5mm;grid-template-columns:repeat(4,50mm);grid-auto-rows:25mm}' +
    '.page.small{padding:11mm 5mm;grid-template-columns:repeat(8,25mm);grid-auto-rows:25mm}' +
    '.lb{box-sizing:border-box;overflow:hidden;outline:0.1mm dotted #bbb}' +
    '.lb.L{display:flex;align-items:center;padding:2mm 1.5mm 2mm 1mm}.lb.L svg{flex:none}' +
    '.lb.L .tx{padding-left:1mm;min-width:0;line-height:1.15}.lv{font-size:2.2mm;color:#333}.tg{font-size:3.4mm;font-weight:bold;word-break:break-all}' +
    '.nm{font-size:2.2mm;max-height:5mm;overflow:hidden}.id{font-family:Consolas,monospace;font-size:2.6mm;font-weight:bold;margin-top:0.6mm;white-space:nowrap}' +
    '.lb.S{text-align:center;padding:0.8mm;line-height:1.05}.lb.S svg{display:block;margin:0 auto}' +
    '.lb.S .tg{font-size:2mm;white-space:nowrap;overflow:hidden}.lb.S .nm{font-size:1.6mm;white-space:nowrap;overflow:hidden;max-height:2mm}.lb.S .id{font-size:2.1mm;margin-top:0.2mm}' +
    '</style></head><body><div class="info">' + esc(info) + '</div>' + body + '</body></html>';
}
function csvCell(v) { const s = str(v); return /[",\n\r;]/.test(s) ? '"' + s.replace(/"/g, '""') + '"' : s; }
// RFID programming list. payload = the NDEF text record to write (same text as the QR code). parent = parent item's tag.
function rfidCsv(res, opt) {
  opt = opt || {};
  const list = pick(res, opt);
  const head = ['id', 'kind', 'tag', 'parent', 'payload', 'rfid_uid'];
  const lines = [head.join(',')].concat(list.map(n => [n.id, n.kind, n.tag, n.parent_tag, payload(n.id, opt.content, opt.linkBase), n.rfid_uid || ''].map(csvCell).join(',')));
  return lines.join('\r\n') + '\r\n';
}
// labels table as CSV (same columns as the project table)
function labelsCsv(project) { return [LABEL_COLS.join(',')].concat(normLabels(project.labels).map(r => LABEL_COLS.map(c => csvCell(r[c])).join(','))).join('\r\n') + '\r\n'; }

const api = {VERSION, ALPHABET, LEVELS, BY_KIND, BY_PREFIX, COMPONENTS, LABEL_COLS, STOCK, SIZE_OF, URN, LINK_PATH,
  checkChar, newId, parseId, format, isPreviewHost, linkBase, payload, qrMatrix, qrSvg, sensorCode,
  build, sync, normLabel, normLabels, renameTag, renameArea, renameLine, renameKey,
  canonicalUid, uidCandidates, pairRfid, unpairRfid, readScan, webNfcAvailable, writeNfcText,
  pick, sheetHtml, rfidCsv, labelsCsv};
if (typeof module !== 'undefined' && module.exports) module.exports = api;
if (root) root.PCM_LABELS = api;
})(typeof window !== 'undefined' ? window : (typeof globalThis !== 'undefined' ? globalThis : null));
