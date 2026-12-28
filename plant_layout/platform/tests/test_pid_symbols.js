// node tests/test_pid_symbols.js - every symbol of modules/pid-symbols.js returns well-formed SVG and stays in its box.
// Also checks: the page's old symbol names still resolve, label radii of the old names are unchanged,
// signal lines, guessSymbol, and that docs/symbol-sheet.svg is well-formed.
const fs = require('fs'); const path = require('path');
const Y = require('../modules/pid-symbols.js');
let pass = 0, fail = 0;
const ok = (c, name, got) => { if (c) pass++; else { fail++; console.log('FAIL ' + name + (got !== undefined ? '  got: ' + JSON.stringify(got) : '')); } };

// a small XML well-formedness check: balanced tags, quoted attributes, no NaN/undefined/Infinity values
function wellFormed(xml) {
  const stack = []; const re = /<(\/?)([a-zA-Z][\w:-]*)((?:\s+[\w:-]+="[^"<]*")*)\s*(\/?)>|<!--[\s\S]*?-->|<\?[\s\S]*?\?>/g;
  let m, last = 0, err = '';
  while ((m = re.exec(xml))) {
    const between = xml.slice(last, m.index); if (/[<>]/.test(between)) { err = 'stray < or > near ' + between.slice(0, 40); break; }
    last = re.lastIndex; if (!m[2]) continue;
    if (/="(?:[^"]*\b(?:NaN|undefined|Infinity)\b[^"]*)"/.test(m[3] || '')) { err = 'bad value in <' + m[2] + m[3] + '>'; break; }
    if (m[1]) { if (stack.pop() !== m[2]) { err = 'unbalanced </' + m[2] + '>'; break; } } else if (!m[4]) stack.push(m[2]);
  }
  if (!err && /[<>]/.test(xml.slice(last))) err = 'stray < or > at the end';
  if (!err && stack.length) err = 'unclosed <' + stack.join(', <') + '>';
  return err;
}
// bounding box of the element specs (curves are inside the hull of their control points)
function bbox(els) {
  let x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity;
  const add = (x, y, pad) => { pad = pad || 0; x0 = Math.min(x0, x - pad); y0 = Math.min(y0, y - pad); x1 = Math.max(x1, x + pad); y1 = Math.max(y1, y + pad); };
  els.forEach(([t, a, txt]) => {
    const sw = (+a['stroke-width'] || 0) / 2, n = v => +v || 0;
    if (t === 'circle') { add(n(a.cx) - n(a.r), n(a.cy) - n(a.r), sw); add(n(a.cx) + n(a.r), n(a.cy) + n(a.r), sw); }
    else if (t === 'ellipse') { add(n(a.cx) - n(a.rx), n(a.cy) - n(a.ry), sw); add(n(a.cx) + n(a.rx), n(a.cy) + n(a.ry), sw); }
    else if (t === 'rect') { add(n(a.x), n(a.y), sw); add(n(a.x) + n(a.width), n(a.y) + n(a.height), sw); }
    else if (t === 'line') { add(n(a.x1), n(a.y1), sw); add(n(a.x2), n(a.y2), sw); }
    else if (t === 'polyline' || t === 'polygon') String(a.points).trim().split(/\s+/).forEach(p => { const [x, y] = p.split(',').map(Number); add(x, y, sw); });
    else if (t === 'path') { if (/[a-z]/.test(a.d.replace(/e-?\d/g, ''))) throw new Error('relative path commands are not allowed in symbols: ' + a.d); if (/A/.test(a.d)) throw new Error('arcs not allowed in symbol paths'); const nums = a.d.match(/-?\d*\.?\d+/g).map(Number); for (let i = 0; i + 1 < nums.length; i += 2) add(nums[i], nums[i + 1], sw); }
    else if (t === 'text') { const s = +a['font-size'], w = 0.62 * s * String(txt).length; const x = n(a.x), y = n(a.y); const xa = a['text-anchor'] === 'start' ? x : x - w / 2; add(xa, y - 0.78 * s); add(xa + w, y + 0.22 * s); }
  });
  return [x0, y0, x1, y1];
}
const keys = Y.list().map(s => s.key);
ok(keys.length >= 70, 'at least 70 symbols', keys.length);
const variants = [{}, {fill: '#fecaca', stroke: '#b91c1c'}, {tag: 'PDIC-1001A', location: 'field'}, {tag: 'TT-201', location: 'plc'}, {actuator: 'piston'}];
keys.forEach(k => variants.forEach((o, vi) => {
  const p = Y.parts(k, o); const svg = '<svg xmlns="http://www.w3.org/2000/svg">' + Y.elsToSVG(p.els) + '</svg>';
  const e = wellFormed(svg); ok(!e, k + ' v' + vi + ' well-formed SVG', e);
  ok(p.els.length > 0 && typeof p.r === 'number' && p.r > 0, k + ' v' + vi + ' draws something and returns R');
  const b = bbox(p.els), B = p.box, tol = 0.02;
  ok(b[0] >= B[0] - tol && b[1] >= B[1] - tol && b[2] <= B[2] + tol && b[3] <= B[3] + tol, k + ' v' + vi + ' fits its box ' + JSON.stringify(B), b.map(v => Math.round(v * 100) / 100));
}));
// instrument bubbles in every location the page uses
['field', 'panel', 'local', 'shared', 'plc', 'dcs', 'sis', 'interlock', 'computer', 'aux'].forEach(loc => {
  const p = Y.parts('instrument', {location: loc, tag: 'FIC-101A'}); const b = bbox(p.els);
  ok(!wellFormed('<svg>' + Y.elsToSVG(p.els) + '</svg>') && b[0] >= -1.72 && b[2] <= 1.72 && b[1] >= -1.72 && b[3] <= 1.72, 'instrument location ' + loc, b);
});
// the page's old names: still found (not the fallback box) and the same label radius R
const OLD = {pump: 2.2, compressor: 2.2, fan: 2.2, hx: 2.2, tower: 2.8, vessel: 2.2, tank: 2.4, filter: 1.6, header: 2.2, agitator: 2.2, motor: 1.4, control_valve: 1.2, onoff_valve: 1.2, manual_valve: 1.2, check_valve: 1.2, relief_valve: 1.4, instrument: 1.4, box: 2};
Object.keys(OLD).forEach(k => { const p = Y.parts(k, {tag: 'PT-101'}); ok(p.key === k && p.r === OLD[k], 'old name ' + k + ' kept, R = ' + OLD[k], [p.key, p.r]); });
ok(Y.parts('strainer').key === 'strainer', 'strainer kept (now drawn as a Y strainer)');
ok(Y.parts('no-such-thing').key === 'box', 'unknown name -> box (as the page)');
ok(Y.parts('PSV').key === 'relief_valve' && Y.parts('nrv').key === 'check_valve', 'aliases');
// signal lines
Object.keys(Y.SIGNALS).forEach(t => { const els = Y.signalLine(t, 0, 0, 10, 4); ok(els.length >= 1 && !wellFormed('<svg>' + Y.elsToSVG(els) + '</svg>'), 'signal line ' + t); });
// words -> symbol
[['Ball valve DN50', 'ball_valve'], ['butterfly', 'butterfly_valve'], ['PSV on V-301', 'relief_valve'], ['3-way diverting valve', 'three_way_valve'], ['Y-strainer', 'strainer'],
 ['shell and tube cooler', 'shell_tube_hx'], ['floating roof tank', 'floating_roof_tank'], ['Coriolis meter', 'flowmeter_coriolis'], ['solenoid valve', 'solenoid_valve'], ['spectacle blind', 'spectacle_blind'], ['random words', '']]
  .forEach(([s, want]) => ok(Y.guessSymbol(s) === want, 'guessSymbol ' + s + ' -> ' + want, Y.guessSymbol(s)));
// contact sheet
const sheet = path.join(__dirname, '..', 'docs', 'symbol-sheet.svg');
if (fs.existsSync(sheet)) { const e = wellFormed(fs.readFileSync(sheet, 'utf8').replace(/^<\?xml[^>]*>\s*/, '')); ok(!e, 'docs/symbol-sheet.svg well-formed', e); }
else ok(false, 'docs/symbol-sheet.svg exists (run node tools/make_symbol_sheet.js)');
console.log('pid-symbols tests: ' + pass + ' passed, ' + fail + ' failed (' + keys.length + ' symbols, ' + Object.keys(Y.SIGNALS).length + ' signal line types)');
process.exit(fail ? 1 : 0);
