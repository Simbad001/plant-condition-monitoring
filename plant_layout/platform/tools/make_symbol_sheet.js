// node tools/make_symbol_sheet.js -> docs/symbol-sheet.svg : every symbol of modules/pid-symbols.js with its key and name,
// grouped, plus the signal line types. The dashed grey square in each cell is the symbol's declared box.
const fs = require('fs'); const path = require('path');
const Y = require('../modules/pid-symbols.js');
const esc = s => String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
const S = 9, CW = 150, CH = 120, COLS = 8, PAD = 20;   // S = px per drawing unit
const groups = [];
Y.list().forEach(s => { let g = groups.find(x => x.name === s.group); if (!g) groups.push(g = {name: s.group, items: []}); g.items.push(s); });
let y = 70; const out = [];
groups.forEach(g => {
  out.push('<text x="' + PAD + '" y="' + (y + 16) + '" font-size="16" font-weight="700" fill="#0f172a">' + esc(g.name) + '</text>'); y += 26;
  g.items.forEach((s, i) => {
    const cx = PAD + (i % COLS) * CW + CW / 2, cy = y + Math.floor(i / COLS) * CH + 48;
    const b = s.box;
    out.push('<rect x="' + (PAD + (i % COLS) * CW + 2) + '" y="' + (y + Math.floor(i / COLS) * CH + 2) + '" width="' + (CW - 4) + '" height="' + (CH - 4) + '" fill="#f8fafc" stroke="#e2e8f0"/>');
    const sc = Math.min(22, 72 / Math.max(b[2] - b[0], b[3] - b[1])); // each symbol scaled to fill its cell (the scale is written in the cell)
    out.push('<text x="' + (PAD + (i % COLS) * CW + CW - 8) + '" y="' + (y + Math.floor(i / COLS) * CH + 14) + '" font-size="8" text-anchor="end" fill="#94a3b8">x' + Math.round(sc) + '</text>');
    out.push('<g transform="translate(' + cx + ',' + (cy - ((b[1] + b[3]) / 2) * sc) + ') scale(' + sc + ')">' +
      '<rect x="' + b[0] + '" y="' + b[1] + '" width="' + (b[2] - b[0]) + '" height="' + (b[3] - b[1]) + '" fill="none" stroke="#cbd5e1" stroke-width="0.05" stroke-dasharray="0.2 0.15"/>' +
      Y.toSVG(s.key, {tag: /^inst|^instrument$/.test(s.key) ? 'FIC-101' : '', location: 'field'}) + '</g>');
    out.push('<text x="' + cx + '" y="' + (cy + 46) + '" font-size="10" text-anchor="middle" fill="#334155" font-family="monospace">' + esc(s.key) + '</text>');
    const name = s.name.length > 30 ? s.name.slice(0, 29) + '…' : s.name;
    out.push('<text x="' + cx + '" y="' + (cy + 59) + '" font-size="9" text-anchor="middle" fill="#64748b">' + esc(name) + '</text>');
  });
  y += Math.ceil(g.items.length / COLS) * CH + 14;
});
out.push('<text x="' + PAD + '" y="' + (y + 16) + '" font-size="16" font-weight="700" fill="#0f172a">signal lines</text>'); y += 30;
Object.keys(Y.SIGNALS).forEach((t, i) => {
  const yy = y + i * 28;
  out.push('<g transform="translate(' + (PAD + 10) + ',' + yy + ') scale(' + S + ')">' + Y.elsToSVG(Y.signalLine(t, 0, 0, 24, 0, {sw: 0.12})) + '</g>');
  out.push('<text x="' + (PAD + 250) + '" y="' + (yy + 4) + '" font-size="11" fill="#334155"><tspan font-family="monospace">' + t + '</tspan>  ' + esc(Y.SIGNALS[t]) + '</text>');
});
y += Object.keys(Y.SIGNALS).length * 28 + 20;
const W = PAD * 2 + COLS * CW;
const svg = '<?xml version="1.0" encoding="UTF-8"?>\n<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + y + '" viewBox="0 0 ' + W + ' ' + y + '" font-family="Arial, sans-serif">' +
  '<rect width="' + W + '" height="' + y + '" fill="#fff"/>' +
  '<text x="' + PAD + '" y="30" font-size="20" font-weight="700" fill="#0f172a">P&amp;ID symbols, modules/pid-symbols.js (' + Y.list().length + ' symbols)</text>' +
  '<text x="' + PAD + '" y="52" font-size="12" fill="#b91c1c">Simplified, drawn from public descriptions of ISO 10628-2 / ISA 5.1 practice. Verify against the standard (docs/symbols-verify.md). Dashed square = the box the symbol must stay in.</text>' +
  out.join('\n') + '\n</svg>\n';
const file = path.join(__dirname, '..', 'docs', 'symbol-sheet.svg'); fs.mkdirSync(path.dirname(file), {recursive: true}); fs.writeFileSync(file, svg);
console.log('wrote ' + file + ' (' + Y.list().length + ' symbols, ' + W + ' x ' + y + ' px)');
