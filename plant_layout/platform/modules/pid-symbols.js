/* pid-symbols.js - P&ID symbols as SVG, for the planner's P&ID view.
 * SIMPLIFIED, VERIFY AGAINST THE STANDARD. The symbols are drawn from widely known public descriptions of
 * ISO 10628-2 and ISA 5.1 style drawings, not from the standards themselves (both are paid documents).
 * They are for learning and planning; check every symbol against the standard your project uses.
 * Open points per group: docs/symbols-verify.md. Picture of all symbols: docs/symbol-sheet.svg.
 *
 * Browser: window.PCM_SYMBOLS. Node: module.exports.
 * Same call shape as the page's drawSymbol(g, sym, o):
 *   PCM_SYMBOLS.drawSymbol(g, sym, o) -> R   (draws into the SVG group g, returns the label radius R:
 *   the page writes the tag at y = R + 1.25 below the centre)
 *   o: {fill, stroke, sw (stroke width), location (instruments), tag (instruments), actuator (control valves)}
 * Units are the page's drawing units: a pump is a circle of radius 2.2, a valve body is 2.4 wide.
 * Valves and inline items are drawn along the x axis (flow from left to right); the page turns the group.
 * Also: toSVG(sym, o) -> SVG text (node or browser), parts(sym, o) -> element list, SYMBOLS (catalogue),
 *   signalLine(type, x1, y1, x2, y2, o) -> element list, drawSignal(g, ...), guessSymbol(text), list().
 */
(function (root, factory) {
  const api = factory();
  if (typeof module === 'object' && module.exports) module.exports = api;
  if (typeof window !== 'undefined') window.PCM_SYMBOLS = api;
})(this, function () {
  'use strict';
  const SVGNS = 'http://www.w3.org/2000/svg';
  const PSTROKE = '#1e293b';
  const r3 = v => Math.round(v * 1000) / 1000;
  const pts = a => a.map(p => r3(p[0]) + ',' + r3(p[1])).join(' ');
  function splitTag(tag) { const m = String(tag || '').toUpperCase().match(/^([A-Z]{1,6})[-_ ]?(\d{1,5})([A-Z]{0,2})$/); return m ? {letters: m[1], number: m[2], suffix: m[3]} : null; }

  // element specs: [tag, attrs] or ['text', attrs, content]
  function kit(o) {
    const fill = o.fill || '#fff', stroke = o.stroke || PSTROKE, sw = o.sw || 0.16;
    const base = {fill, stroke, 'stroke-width': sw}, ln = {fill: 'none', stroke, 'stroke-width': sw};
    const E = [];
    const k = {
      fill, stroke, sw, base, ln, E,
      circle: (cx, cy, r, a) => E.push(['circle', Object.assign({cx, cy, r}, base, a || {})]),
      ellipse: (cx, cy, rx, ry, a) => E.push(['ellipse', Object.assign({cx, cy, rx, ry}, base, a || {})]),
      rect: (x, y, width, height, a) => E.push(['rect', Object.assign({x, y, width, height}, base, a || {})]),
      line: (x1, y1, x2, y2, a) => E.push(['line', Object.assign({x1, y1, x2, y2}, ln, a || {})]),
      poly: (p, a) => E.push(['polyline', Object.assign({points: pts(p)}, ln, a || {})]),
      gon: (p, a) => E.push(['polygon', Object.assign({points: pts(p)}, base, a || {})]),
      path: (d, a) => E.push(['path', Object.assign({d}, ln, a || {})]),
      text: (x, y, s, size, a) => E.push(['text', Object.assign({x, y, 'font-size': size, 'text-anchor': 'middle', fill: '#0f172a', 'pointer-events': 'none', 'font-family': 'Arial, sans-serif'}, a || {}), String(s)]),
      // valve body: two triangles meeting at the centre (the classic "bow tie")
      bow: (a) => E.push(['path', Object.assign({d: 'M-1.2,-0.8 L0,0 L-1.2,0.8 Z M1.2,-0.8 L0,0 L1.2,0.8 Z'}, base, a || {})]),
    };
    return k;
  }

  // actuators on top of a valve stem (stem from 0,0 up to the actuator)
  function actuator(k, type) {
    const t = type || 'diaphragm', sw = k.sw;
    if (t === 'none') return;
    if (t === 'hand') { k.line(0, 0, 0, -1.3); k.line(-0.6, -1.3, 0.6, -1.3); return; }
    k.line(0, 0, 0, -1.6);
    if (t === 'diaphragm') { k.path('M-1,-1.6 C-1,-2.95 1,-2.95 1,-1.6 Z', {fill: k.fill}); return; }
    if (t === 'piston') { k.rect(-0.8, -2.6, 1.6, 1.0); k.line(-0.8, -2.1, 0.8, -2.1); return; }
    if (t === 'motor') { k.circle(0, -2.3, 0.7); k.text(0, -2.05, 'M', 0.75, {'font-weight': 700}); return; }
    if (t === 'solenoid') { k.rect(-0.7, -2.6, 1.4, 1.0); k.text(0, -1.82, 'S', 0.75, {'font-weight': 700}); return; }
    if (t === 'onoff') { k.rect(-0.8, -2.4, 1.6, 0.8); return; }
    if (t === 'electrohydraulic') { k.rect(-0.8, -2.6, 1.6, 1.0); k.text(0, -1.82, 'EH', 0.6, {'font-weight': 700}); return; }
    void sw;
  }

  // ---------------- the catalogue ----------------
  // each: name, group, r = label radius (returned), box = [x0, y0, x1, y1] the drawing stays inside, draw(k, o)
  const V = [-1.4, -3.1, 1.4, 1.0]; // box of a valve with an actuator
  const S = {};
  const def = (key, name, group, r, box, draw, aliases) => { S[key] = {key, name, group, r, box, draw, aliases: aliases || []}; };

  // valves
  def('gate_valve', 'Gate valve', 'valves', 1.2, [-1.3, -0.9, 1.3, 0.9], k => k.bow(), ['gate']);
  def('manual_valve', 'Manual valve (hand wheel)', 'valves', 1.2, [-1.3, -1.5, 1.3, 0.9], k => { k.bow(); actuator(k, 'hand'); }, ['hand valve', 'isolation valve']);
  def('globe_valve', 'Globe valve', 'valves', 1.2, [-1.3, -0.9, 1.3, 0.9], k => { k.bow(); k.circle(0, 0, 0.32, {fill: k.stroke}); }, ['globe']);
  def('ball_valve', 'Ball valve', 'valves', 1.2, [-1.3, -0.9, 1.3, 0.9], k => { k.bow(); k.circle(0, 0, 0.45, {fill: k.fill}); }, ['ball']);
  def('butterfly_valve', 'Butterfly valve', 'valves', 1.2, [-1.3, -1.0, 1.3, 1.0], k => { k.line(-1.0, -0.9, -1.0, 0.9); k.line(1.0, -0.9, 1.0, 0.9); k.line(-1.2, 0, -1.0, 0); k.line(1.0, 0, 1.2, 0); k.line(-0.6, 0.75, 0.6, -0.75); k.circle(0, 0, 0.18, {fill: k.stroke}); }, ['butterfly', 'bfv']);
  def('check_valve', 'Check valve (non-return)', 'valves', 1.2, [-1.3, -1.0, 1.4, 1.0], k => { k.gon([[-1.2, -0.8], [1.1, 0], [-1.2, 0.8]]); k.line(1.2, -0.9, 1.2, 0.9, {'stroke-width': k.sw * 1.5}); }, ['check', 'nrv', 'non-return', 'non return']);
  def('plug_valve', 'Plug valve', 'valves', 1.2, [-1.3, -0.9, 1.3, 0.9], k => { k.bow(); k.rect(-0.3, -0.45, 0.6, 0.9, {fill: k.fill}); }, ['plug', 'cock']);
  def('needle_valve', 'Needle valve', 'valves', 1.2, [-1.3, -1.6, 1.3, 0.9], k => { k.bow(); k.line(0, -1.5, 0, -0.3); k.gon([[-0.22, -0.55], [0.22, -0.55], [0, -0.05]], {fill: k.stroke}); k.line(-0.5, -1.5, 0.5, -1.5); }, ['needle']);
  def('three_way_valve', '3-way valve', 'valves', 1.2, [-1.3, -0.9, 1.3, 1.3], k => { k.bow(); k.gon([[-0.8, 1.2], [0.8, 1.2], [0, 0]]); }, ['3-way', 'three way', '3 way', 'diverting', 'mixing']);
  def('angle_valve', 'Angle valve', 'valves', 1.2, [-1.3, -0.9, 0.9, 1.3], k => { k.gon([[-1.2, -0.8], [0, 0], [-1.2, 0.8]]); k.gon([[-0.8, 1.2], [0.8, 1.2], [0, 0]]); }, ['angle']);
  def('relief_valve', 'Relief valve (spring)', 'valves', 1.4, [-0.9, -2.3, 1.5, 1.5], k => { k.path('M-0.8,1.4 L0,0 L0.8,1.4 Z M1.4,-0.8 L0,0 L1.4,0.8 Z', k.base); k.poly([[0, 0], [0, -0.4], [0.5, -0.7], [-0.5, -1.1], [0.5, -1.5], [-0.5, -1.9], [0, -2.2]]); }, ['psv', 'prv', 'relief', 'prd']);
  def('safety_valve', 'Safety valve (spring, lifting lever)', 'valves', 1.4, [-0.9, -2.7, 1.5, 1.5], k => { k.path('M-0.8,1.4 L0,0 L0.8,1.4 Z M1.4,-0.8 L0,0 L1.4,0.8 Z', k.base); k.poly([[0, 0], [0, -0.4], [0.5, -0.7], [-0.5, -1.1], [0.5, -1.5], [-0.5, -1.9], [0, -2.2]]); k.line(-0.8, -2.6, 0.8, -2.2); k.line(0, -2.2, 0, -2.45); }, ['safety valve', 'sv']);
  def('rupture_disc', 'Rupture (bursting) disc', 'valves', 1.2, [-1.3, -1.0, 1.3, 1.0], k => { k.line(-1.2, 0, -0.3, 0); k.line(0.3, 0, 1.2, 0); k.path('M-0.3,-0.9 Q0.5,0 -0.3,0.9'); k.line(0.3, -0.9, 0.3, 0.9); }, ['rupture', 'bursting disc']);
  def('control_valve', 'Control valve, diaphragm actuator', 'control valves', 1.2, V, (k, o) => { k.bow(); actuator(k, o.actuator || 'diaphragm'); }, ['control', 'cv', 'fcv', 'pcv', 'lcv', 'tcv']);
  def('control_valve_piston', 'Control valve, piston actuator', 'control valves', 1.2, V, k => { k.bow(); actuator(k, 'piston'); }, ['piston actuator', 'cylinder']);
  def('control_valve_motor', 'Control valve, electric motor actuator', 'control valves', 1.2, V, k => { k.bow(); actuator(k, 'motor'); }, ['motor operated', 'mov', 'electric actuator']);
  def('control_valve_eh', 'Control valve, electro-hydraulic actuator', 'control valves', 1.2, V, k => { k.bow(); actuator(k, 'electrohydraulic'); }, ['electro-hydraulic', 'hydraulic actuator']);
  def('control_valve_globe', 'Control valve, globe body, diaphragm', 'control valves', 1.2, V, k => { k.bow(); k.circle(0, 0, 0.32, {fill: k.stroke}); actuator(k, 'diaphragm'); }, []);
  def('onoff_valve', 'On/off valve (actuated)', 'control valves', 1.2, [-1.4, -2.5, 1.4, 1.0], k => { k.bow(); actuator(k, 'onoff'); }, ['on/off', 'onoff', 'xv', 'shutdown', 'sdv', 'esdv']);
  def('solenoid_valve', 'Solenoid valve', 'control valves', 1.2, V, k => { k.bow(); actuator(k, 'solenoid'); }, ['solenoid', 'sov']);

  // pumps, compressors, fans, drives
  def('pump', 'Centrifugal pump', 'pumps', 2.2, [-2.4, -2.4, 3.0, 2.7], k => { k.circle(0, 0, 2.2); k.line(0, -2.2, 2.9, -2.2); k.path('M-1.1,-1.3 L1.5,0 L-1.1,1.3 Z'); k.line(-1.6, 2.6, 1.6, 2.6); }, ['centrifugal pump', 'centrifugal_pump']);
  def('pd_pump', 'Positive displacement pump (rotary, gear)', 'pumps', 2.2, [-2.4, -2.4, 2.4, 2.7], k => { k.circle(0, 0, 2.2); k.circle(-0.65, 0, 0.75, {fill: 'none'}); k.circle(0.65, 0, 0.75, {fill: 'none'}); k.line(-1.6, 2.6, 1.6, 2.6); }, ['gear pump', 'screw pump', 'positive displacement', 'rotary pump', 'lobe pump']);
  def('reciprocating_pump', 'Positive displacement pump (reciprocating)', 'pumps', 2.2, [-2.4, -2.0, 2.4, 2.0], k => { k.rect(-2.2, -1.4, 4.4, 2.8); k.rect(-1.4, -0.7, 1.6, 1.4, {fill: 'none'}); k.line(0.2, 0, 1.8, 0); }, ['reciprocating', 'piston pump', 'plunger', 'diaphragm pump', 'metering pump', 'dosing pump']);
  def('vacuum_pump', 'Vacuum pump', 'pumps', 2.2, [-2.4, -2.4, 2.4, 2.7], k => { k.circle(0, 0, 2.2); k.poly([[-1.5, -1.1], [1.4, -0.35]]); k.poly([[-1.5, 1.1], [1.4, 0.35]]); k.line(-1.6, 2.6, 1.6, 2.6); k.text(0, 0.35, 'V', 0.9, {'font-weight': 700}); }, ['vacuum', 'ejector pump', 'liquid ring']);
  def('compressor', 'Compressor (centrifugal / axial)', 'compressors and fans', 2.2, [-2.4, -2.4, 2.4, 2.4], k => { k.circle(0, 0, 2.2); k.path('M-1.5,-1.6 L1.5,-0.8 M-1.5,1.6 L1.5,0.8'); }, ['centrifugal compressor', 'axial compressor', 'turbo compressor']);
  def('reciprocating_compressor', 'Compressor (reciprocating)', 'compressors and fans', 2.2, [-2.4, -2.4, 2.4, 2.4], k => { k.circle(0, 0, 2.2); k.rect(-0.9, -1.2, 1.8, 1.6, {fill: 'none'}); k.line(0, 0.4, 0, 1.5); }, ['reciprocating compressor', 'piston compressor']);
  def('screw_compressor', 'Compressor (rotary screw)', 'compressors and fans', 2.2, [-2.4, -2.4, 2.4, 2.4], k => { k.circle(0, 0, 2.2); k.path('M-1.4,-0.5 C-0.9,-1.1 -0.4,0.1 0.1,-0.5 C0.6,-1.1 1.1,0.1 1.4,-0.5 M-1.4,0.5 C-0.9,-0.1 -0.4,1.1 0.1,0.5 C0.6,-0.1 1.1,1.1 1.4,0.5'); }, ['screw compressor', 'rotary compressor']);
  def('blower', 'Blower (rotary lobe)', 'compressors and fans', 2.2, [-2.4, -2.4, 2.4, 2.4], k => { k.circle(0, 0, 2.2); k.ellipse(0, -0.65, 1.2, 0.5, {fill: 'none'}); k.ellipse(0, 0.65, 1.2, 0.5, {fill: 'none'}); }, ['roots blower', 'lobe blower']);
  def('fan', 'Fan (centrifugal)', 'compressors and fans', 2.2, [-2.4, -2.4, 2.4, 2.4], k => { k.circle(0, 0, 2.2); k.path('M0,0 C0.6,-1.6 1.4,-1.6 1.6,-0.6 Z M0,0 C-0.6,1.6 -1.4,1.6 -1.6,0.6 Z', {fill: k.stroke, 'stroke-width': 0.05}); }, ['centrifugal fan', 'blower fan']);
  def('axial_fan', 'Fan (axial)', 'compressors and fans', 2.2, [-2.4, -2.4, 2.4, 2.4], k => { k.circle(0, 0, 2.2); k.line(0, -1.7, 0, 1.7); k.ellipse(0, -0.9, 0.35, 0.8, {fill: k.stroke}); k.ellipse(0, 0.9, 0.35, 0.8, {fill: k.stroke}); }, ['axial fan', 'propeller fan']);
  def('motor', 'Electric motor', 'drives', 1.4, [-1.6, -1.6, 1.6, 1.6], k => { k.circle(0, 0, 1.4); k.text(0, 0.45, 'M', 1.2, {'font-weight': 700, fill: k.stroke}); }, ['electric motor', 'drive']);
  def('turbine', 'Turbine (steam / gas)', 'drives', 2.2, [-2.4, -1.9, 2.4, 1.9], k => { k.gon([[-2.2, -0.9], [2.2, -1.8], [2.2, 1.8], [-2.2, 0.9]]); }, ['steam turbine', 'gas turbine', 'expander']);
  def('agitator', 'Agitated vessel', 'vessels', 2.2, [-2.0, -3.4, 2.0, 2.6], k => { k.rect(-1.8, -2.4, 3.6, 4.8, {rx: 1.2}); k.path('M0,-3.2 L0,1 M-1,1 L1,1'); }, ['mixer', 'stirred tank', 'reactor']);

  // vessels and tanks
  def('vessel', 'Vessel, vertical', 'vessels', 2.2, [-1.8, -3.0, 1.8, 3.0], k => { k.rect(-1.6, -2.8, 3.2, 5.6, {rx: 1.5}); }, ['vertical vessel', 'drum', 'separator', 'receiver']);
  def('horizontal_vessel', 'Vessel, horizontal', 'vessels', 2.2, [-3.0, -1.8, 3.0, 2.4], k => { k.rect(-2.8, -1.6, 5.6, 3.2, {rx: 1.5}); k.line(-1.8, 1.6, -1.8, 2.3); k.line(1.8, 1.6, 1.8, 2.3); }, ['horizontal drum', 'horizontal vessel', 'bullet']);
  def('tank', 'Tank, dome roof', 'vessels', 2.4, [-2.6, -3.2, 2.6, 2.2], k => { k.rect(-2.4, -2, 4.8, 4); k.path('M-2.4,-2 Q0,-3 2.4,-2'); }, ['dome roof tank', 'storage tank']);
  def('cone_roof_tank', 'Tank, cone roof', 'vessels', 2.4, [-2.6, -3.1, 2.6, 2.2], k => { k.rect(-2.4, -2, 4.8, 4); k.poly([[-2.4, -2], [0, -2.9], [2.4, -2]]); }, ['cone roof', 'fixed roof tank']);
  def('floating_roof_tank', 'Tank, floating roof', 'vessels', 2.4, [-2.6, -2.2, 2.6, 2.2], k => { k.path('M-2.4,-2 L-2.4,2 L2.4,2 L2.4,-2', {fill: k.fill}); k.poly([[-2.4, -1.1], [-2.1, -1.4], [2.1, -1.4], [2.4, -1.1]]); k.line(-2.1, -1.4, -2.1, -1.0); k.line(2.1, -1.4, 2.1, -1.0); }, ['floating roof', 'external floating roof']);
  def('open_tank', 'Tank / basin, open top', 'vessels', 2.4, [-2.6, -2.2, 2.6, 2.2], k => { k.path('M-2.4,-2 L-2.4,2 L2.4,2 L2.4,-2', {fill: k.fill}); }, ['open tank', 'basin', 'sump', 'pit']);
  def('sphere', 'Sphere (pressure storage)', 'vessels', 2.4, [-2.6, -2.6, 2.6, 3.2], k => { k.circle(0, 0, 2.4); k.line(-1.6, 1.8, -1.9, 3.0); k.line(1.6, 1.8, 1.9, 3.0); }, ['spherical tank']);

  // heat exchangers
  def('hx', 'Heat exchanger (general)', 'heat exchangers', 2.2, [-2.4, -2.4, 2.4, 2.4], k => { k.circle(0, 0, 2.2); k.poly([[-2.2, 0], [-1.3, 0], [-0.8, -1], [0, 1], [0.8, -1], [1.3, 0], [2.2, 0]]); }, ['heat exchanger', 'exchanger', 'cooler', 'heater']);
  def('shell_tube_hx', 'Heat exchanger, shell and tube', 'heat exchangers', 2.2, [-3.4, -1.6, 3.4, 1.6], k => { k.rect(-3.2, -1.4, 6.4, 2.8, {rx: 0.6}); k.line(-2.4, -1.4, -2.4, 1.4); k.poly([[-3.2, -0.6], [2.0, -0.6], [2.6, 0], [2.0, 0.6], [-3.2, 0.6]]); }, ['shell and tube', 'shell & tube', 'tubular', 'u-tube', 'condenser', 'reboiler']);
  def('plate_hx', 'Heat exchanger, plate', 'heat exchangers', 2.2, [-1.8, -2.6, 1.8, 2.6], k => { k.rect(-1.6, -2.4, 3.2, 4.8); for (let i = -1; i <= 1; i++) k.line(i * 0.7 - 0.3, -2.4, i * 0.7 + 0.3, 2.4); }, ['plate', 'gasketed plate', 'phe']);
  def('air_cooler', 'Air cooler (fin fan)', 'heat exchangers', 2.4, [-2.8, -1.4, 2.8, 2.8], k => { k.rect(-2.6, -1.2, 5.2, 1.6); k.poly([[-2.6, -0.4], [-1.6, -0.4], [-1.2, -0.9], [-0.4, 0.1], [0.4, -0.9], [1.2, 0.1], [1.6, -0.4], [2.6, -0.4]]); k.circle(0, 1.6, 1.0); k.line(-0.8, 1.6, 0.8, 1.6); k.line(0, 0.4, 0, 0.6); }, ['air cooler', 'fin fan', 'fin-fan', 'aircooled']);
  def('cooling_tower', 'Cooling tower', 'heat exchangers', 2.8, [-3.0, -2.6, 3.0, 2.8], k => { k.gon([[-2.8, 2.6], [2.8, 2.6], [1.7, -2.4], [-1.7, -2.4]]); k.line(-1.2, -2.4, 1.2, -2.4, {'stroke-width': k.sw * 2}); k.path('M-2.4,1.2 L2.4,1.2', {'stroke-dasharray': '0.4 0.3'}); }, ['cooling tower']);
  def('tower', 'Cooling tower (page name)', 'heat exchangers', 2.8, [-3.0, -2.6, 3.0, 2.8], k => S.cooling_tower.draw(k), []);

  // columns
  def('column_tray', 'Column, trays', 'columns', 2.2, [-1.8, -4.4, 1.8, 4.4], k => { k.rect(-1.6, -4.2, 3.2, 8.4, {rx: 1.4}); for (let y = -2.4; y <= 2.5; y += 1.2) k.line(-1.6, y, 1.6, y, {'stroke-dasharray': '0.5 0.25'}); }, ['tray column', 'distillation column', 'fractionator', 'column']);
  def('column_packed', 'Column, packed', 'columns', 2.2, [-1.8, -4.4, 1.8, 4.4], k => { k.rect(-1.6, -4.2, 3.2, 8.4, {rx: 1.4}); k.line(-1.6, -2.2, 1.6, -2.2); k.line(-1.6, 1.8, 1.6, 1.8); k.line(-1.6, -2.2, 1.6, 1.8); k.line(1.6, -2.2, -1.6, 1.8); }, ['packed column', 'absorber', 'scrubber', 'stripper']);

  // filters and line items
  def('filter', 'Filter', 'filters and line items', 1.6, [-1.8, -1.8, 1.8, 1.8], k => { k.rect(-1.6, -1.6, 3.2, 3.2); k.line(-1.6, 1.6, 1.6, -1.6, {'stroke-dasharray': '0.35 0.25'}); }, ['filter', 'cartridge filter', 'bag filter']);
  def('strainer', 'Strainer, Y type (inline)', 'filters and line items', 1.2, [-1.3, -0.5, 1.3, 1.4], k => { k.line(-1.2, 0, 1.2, 0); k.gon([[-0.3, 0], [0.5, 0], [1.1, 1.2], [0.3, 1.2]], {fill: k.fill}); k.line(0.1, 0.1, 0.8, 1.1, {'stroke-dasharray': '0.2 0.15'}); k.line(-1.2, -0.4, -1.2, 0.4); k.line(1.2, -0.4, 1.2, 0.4); }, ['y strainer', 'y-strainer', 'strainer']);
  def('basket_strainer', 'Strainer, basket (inline)', 'filters and line items', 1.2, [-1.3, -1.0, 1.3, 1.4], k => { k.line(-1.2, 0, -0.8, 0); k.line(0.8, 0, 1.2, 0); k.rect(-0.8, -0.9, 1.6, 2.2); k.path('M-0.5,-0.5 L-0.5,0.9 L0.5,0.9 L0.5,-0.5', {'stroke-dasharray': '0.2 0.15'}); }, ['basket strainer', 'duplex strainer']);
  def('reducer', 'Reducer (concentric)', 'filters and line items', 1.0, [-1.3, -0.9, 1.3, 0.9], k => { k.gon([[-0.6, -0.8], [0.6, -0.45], [0.6, 0.45], [-0.6, 0.8]]); k.line(-1.2, 0, -0.6, 0); k.line(0.6, 0, 1.2, 0); }, ['reducer', 'expander', 'concentric reducer']);
  def('eccentric_reducer', 'Reducer (eccentric)', 'filters and line items', 1.0, [-1.3, -0.9, 1.3, 0.9], k => { k.gon([[-0.6, -0.8], [0.6, -0.8], [0.6, 0.1], [-0.6, 0.8]]); k.line(-1.2, 0, -0.6, 0); k.line(0.6, -0.35, 1.2, -0.35); }, ['eccentric reducer']);
  def('spectacle_blind', 'Spectacle blind', 'filters and line items', 1.2, [-0.7, -2.2, 0.7, 0.7], k => { k.line(0, -0.6, 0, -1.0); k.circle(0, 0, 0.55, {fill: k.stroke}); k.circle(0, -1.55, 0.55, {fill: k.fill}); }, ['spectacle', 'figure 8', 'figure-8', 'line blind']);
  def('blind_flange', 'Blind flange (line end)', 'filters and line items', 1.0, [-1.3, -0.9, 0.5, 0.9], k => { k.line(-1.2, 0, 0, 0); k.line(0, -0.7, 0, 0.7, {'stroke-width': k.sw * 1.6}); k.line(0.35, -0.7, 0.35, 0.7, {'stroke-width': k.sw * 1.6}); }, ['blind flange', 'blind', 'blank']);
  def('orifice', 'Orifice plate (flow element)', 'flowmeters', 1.0, [-1.3, -1.0, 1.3, 1.0], k => { k.line(-1.2, 0, 1.2, 0); k.line(-0.25, -0.9, -0.25, 0.9); k.line(0.25, -0.9, 0.25, 0.9); }, ['orifice', 'orifice plate', 'restriction orifice', 'ro', 'fe']);
  def('venturi', 'Venturi tube / flow nozzle', 'flowmeters', 1.2, [-1.3, -0.9, 1.3, 0.9], k => { k.path('M-1.2,-0.8 L-0.3,-0.35 L0.3,-0.35 L1.2,-0.8 M-1.2,0.8 L-0.3,0.35 L0.3,0.35 L1.2,0.8'); k.line(-1.2, 0, 1.2, 0, {'stroke-dasharray': '0.2 0.2'}); }, ['venturi', 'flow nozzle']);
  const meter = (txt) => k => { k.line(-1.3, 0, -0.9, 0); k.line(0.9, 0, 1.3, 0); k.rect(-0.9, -0.7, 1.8, 1.4); k.text(0, 0.22, txt, txt.length > 2 ? 0.48 : 0.6, {'font-weight': 700}); };
  def('flowmeter_mag', 'Flowmeter, magnetic', 'flowmeters', 1.2, [-1.4, -0.8, 1.4, 0.8], meter('MAG'), ['magnetic', 'magmeter', 'electromagnetic flowmeter']);
  def('flowmeter_turbine', 'Flowmeter, turbine', 'flowmeters', 1.2, [-1.4, -0.8, 1.4, 0.8], k => { k.line(-1.3, 0, -0.9, 0); k.line(0.9, 0, 1.3, 0); k.rect(-0.9, -0.7, 1.8, 1.4); k.line(-0.5, -0.5, 0.5, 0.5); k.line(-0.5, 0.5, 0.5, -0.5); k.circle(0, 0, 0.15, {fill: k.stroke}); }, ['turbine meter', 'turbine flowmeter']);
  def('flowmeter_vortex', 'Flowmeter, vortex', 'flowmeters', 1.2, [-1.4, -0.8, 1.4, 0.8], meter('VTX'), ['vortex']);
  def('flowmeter_coriolis', 'Flowmeter, Coriolis (mass)', 'flowmeters', 1.2, [-1.4, -0.8, 1.4, 1.6], k => { k.line(-1.3, 0, -0.6, 0); k.line(0.6, 0, 1.3, 0); k.path('M-0.6,0 L-0.6,1.0 Q-0.6,1.5 0,1.5 Q0.6,1.5 0.6,1.0 L0.6,0'); k.rect(-0.9, -0.7, 1.8, 0.7); k.text(0, -0.15, 'COR', 0.42, {'font-weight': 700}); }, ['coriolis', 'mass flow']);
  def('flowmeter_ultrasonic', 'Flowmeter, ultrasonic', 'flowmeters', 1.2, [-1.4, -0.8, 1.4, 0.8], meter('US'), ['ultrasonic', 'clamp-on']);
  def('rotameter', 'Variable area flowmeter (rotameter)', 'flowmeters', 1.0, [-0.8, -1.5, 0.8, 1.5], k => { k.gon([[-0.35, 1.4], [0.35, 1.4], [0.7, -1.4], [-0.7, -1.4]]); k.circle(0, 0.2, 0.2, {fill: k.stroke}); }, ['rotameter', 'variable area']);
  def('positive_displacement_meter', 'Flowmeter, positive displacement', 'flowmeters', 1.2, [-1.4, -0.8, 1.4, 0.8], meter('PD'), ['pd meter', 'oval gear']);

  // instrument bubbles: shape by location; letters on top, number below (as in the page)
  function bubble(k, o, loc) {
    const sw = k.sw, base = k.base;
    if (loc === 'shared' || loc === 'dcs' || loc === 'plc' || loc === 'sis') k.rect(-1.45, -1.45, 2.9, 2.9);
    if (loc === 'sis') k.rect(-1.6, -1.6, 3.2, 3.2, {fill: 'none'});
    if (loc === 'plc' || loc === 'sis') k.gon([[0, -1.45], [1.45, 0], [0, 1.45], [-1.45, 0]], {fill: 'none'});
    if (loc === 'interlock') k.gon([[0, -1.6], [1.6, 0], [0, 1.6], [-1.6, 0]]);
    else if (loc === 'computer') k.gon([[-1.45, 0], [-0.73, -1.3], [0.73, -1.3], [1.45, 0], [0.73, 1.3], [-0.73, 1.3]]);
    else k.circle(0, 0, 1.4, (loc === 'plc' || loc === 'sis') ? {fill: 'none'} : {});
    if (loc === 'panel' || loc === 'shared' || loc === 'dcs' || loc === 'plc' || loc === 'sis' || loc === 'computer') k.line(-1.4, 0, 1.4, 0);
    if (loc === 'aux' || loc === 'panel_rear') k.line(-1.4, 0, 1.4, 0, {'stroke-dasharray': '0.3 0.2'});
    if (loc === 'local') k.path('M-1.35,-0.15 L1.35,-0.15 M-1.35,0.15 L1.35,0.15', {'stroke-width': sw * 0.8});
    void base;
    if (loc === 'interlock' && !o.tag) { k.text(0, 0.35, 'I', 1.0, {'font-weight': 700}); return; }
    const sp = splitTag(o.tag) || {letters: o.tag || (loc === 'sis' ? 'SIS' : ''), number: '', suffix: ''};
    k.text(0, -0.25, sp.letters, sp.letters.length > 3 ? 0.62 : 0.78, {'font-weight': 700});
    k.text(0, 0.95, sp.number + (sp.suffix || ''), 0.6);
  }
  const IB = [-1.7, -1.7, 1.7, 1.7];
  def('instrument', 'Instrument (shape from o.location)', 'instrument bubbles', 1.4, IB, (k, o) => bubble(k, o, o.location || 'field'), ['transmitter', 'indicator', 'gauge', 'switch', 'controller']);
  def('inst_field', 'Instrument, field mounted', 'instrument bubbles', 1.4, IB, (k, o) => bubble(k, o, 'field'), []);
  def('inst_panel', 'Instrument, main panel (front, operator access)', 'instrument bubbles', 1.4, IB, (k, o) => bubble(k, o, 'panel'), []);
  def('inst_panel_aux', 'Instrument, behind panel / auxiliary location', 'instrument bubbles', 1.4, IB, (k, o) => bubble(k, o, 'aux'), []);
  def('inst_local_panel', 'Instrument, local panel', 'instrument bubbles', 1.4, IB, (k, o) => bubble(k, o, 'local'), []);
  def('inst_dcs', 'Shared display / control (DCS)', 'instrument bubbles', 1.4, IB, (k, o) => bubble(k, o, 'shared'), []);
  def('inst_plc', 'Programmable logic controller (PLC)', 'instrument bubbles', 1.4, IB, (k, o) => bubble(k, o, 'plc'), []);
  def('inst_sis', 'Safety instrumented system (SIS) function', 'instrument bubbles', 1.4, IB, (k, o) => bubble(k, o, 'sis'), []);
  def('inst_computer', 'Computer function', 'instrument bubbles', 1.4, IB, (k, o) => bubble(k, o, 'computer'), []);
  def('interlock', 'Interlock / logic', 'instrument bubbles', 1.6, IB, (k, o) => bubble(k, o, 'interlock'), ['interlock', 'logic', 'permissive']);

  // misc kept from the page
  def('header', 'Header / manifold', 'filters and line items', 2.2, [-3.2, -0.8, 3.2, 0.8], k => { k.rect(-3, -0.6, 6, 1.2, {rx: 0.3}); }, ['header', 'manifold', 'distributor']);
  def('box', 'Other equipment (box)', 'other', 2, [-2.2, -1.6, 2.2, 1.6], k => { k.rect(-2, -1.4, 4, 2.8, {rx: 0.4}); }, []);

  // ---------------- signal lines ----------------
  const SIGNALS = {
    pneumatic: 'Pneumatic signal (instrument air): line with pairs of short slashes',
    electric: 'Electric signal: dashed line',
    data: 'Data link / software (fieldbus, network): line with small circles',
    capillary: 'Filled system / capillary tube: line with crosses',
    hydraulic: 'Hydraulic signal: line with "L" marks',
    process: 'Process connection / mechanical link: thin solid line',
  };
  function signalLine(type, x1, y1, x2, y2, o) {
    o = o || {}; const k = kit(o), sw = o.sw || 0.1, col = o.stroke || '#7c3aed';
    const L = Math.hypot(x2 - x1, y2 - y1) || 1, ux = (x2 - x1) / L, uy = (y2 - y1) / L, nx = -uy, ny = ux, step = o.step || 2.0;
    const at = t => [x1 + ux * t, y1 + uy * t];
    const st = {stroke: col, 'stroke-width': sw, fill: 'none'};
    if (type === 'electric') { k.line(x1, y1, x2, y2, Object.assign({}, st, {'stroke-dasharray': '0.6 0.35'})); return k.E; }
    k.line(x1, y1, x2, y2, st);
    for (let t = step / 2; t < L - 0.3; t += step) {
      const [cx, cy] = at(t);
      if (type === 'pneumatic') [-0.18, 0.18].forEach(d => { const px = cx + ux * d, py = cy + uy * d; k.line(px - nx * 0.35 - ux * 0.15, py - ny * 0.35 - uy * 0.15, px + nx * 0.35 + ux * 0.15, py + ny * 0.35 + uy * 0.15, st); });
      else if (type === 'data') k.circle(cx, cy, 0.2, Object.assign({}, st, {fill: '#fff'}));
      else if (type === 'capillary') { k.line(cx - (ux + nx) * 0.25, cy - (uy + ny) * 0.25, cx + (ux + nx) * 0.25, cy + (uy + ny) * 0.25, st); k.line(cx - (ux - nx) * 0.25, cy - (uy - ny) * 0.25, cx + (ux - nx) * 0.25, cy + (uy - ny) * 0.25, st); }
      else if (type === 'hydraulic') k.text(cx + nx * 0.5, cy + ny * 0.5 + 0.2, 'L', 0.55, {fill: col});
    }
    return k.E;
  }

  // ---------------- output ----------------
  function resolve(sym) {
    if (S[sym]) return S[sym];
    const s = String(sym || '').toLowerCase();
    for (const key in S) if (S[key].aliases.indexOf(s) >= 0) return S[key];
    return S.box;
  }
  function parts(sym, o) { o = o || {}; const d = resolve(sym); const k = kit(o); d.draw(k, o); return {key: d.key, name: d.name, r: d.r, box: d.box.slice(), els: k.E}; }
  const escXml = s => String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
  const fmtAttr = v => typeof v === 'number' ? String(r3(v)) : escXml(v);
  function elsToSVG(els) { return els.map(([t, a, txt]) => '<' + t + Object.keys(a).map(n => ' ' + n + '="' + fmtAttr(a[n]) + '"').join('') + (txt !== undefined ? '>' + escXml(txt) + '</' + t + '>' : '/>')).join(''); }
  function toSVG(sym, o) { return elsToSVG(parts(sym, o).els); }
  function appendEls(g, els) {
    els.forEach(([t, a, txt]) => { const e = document.createElementNS(SVGNS, t); for (const n in a) e.setAttribute(n, typeof a[n] === 'number' ? r3(a[n]) : a[n]); if (txt !== undefined) e.textContent = txt; g.appendChild(e); });
  }
  // same call shape as the page: drawSymbol(g, sym, o) -> R
  function drawSymbol(g, sym, o) { const p = parts(sym, o); appendEls(g, p.els); return p.r; }
  function drawSignal(g, type, x1, y1, x2, y2, o) { appendEls(g, signalLine(type, x1, y1, x2, y2, o)); }
  // words (inline item name, draw.io valveType, list description) -> symbol key; '' when nothing fits
  function guessSymbol(text) {
    const s = ' ' + String(text || '').toLowerCase().replace(/[_]/g, ' ') + ' ';
    let best = '', bl = 0;
    for (const key in S) [S[key].name.toLowerCase()].concat(S[key].aliases).forEach(a => { if (a.length > bl && s.indexOf(a) >= 0 && (a.length > 3 || new RegExp('[^a-z]' + a.replace(/[^a-z0-9]/g, '\\$&') + '[^a-z]').test(s))) { best = key; bl = a.length; } });
    return best;
  }
  function list() { return Object.keys(S).map(k => ({key: k, name: S[k].name, group: S[k].group, r: S[k].r, box: S[k].box.slice(), aliases: S[k].aliases.slice()})); }

  return {drawSymbol, drawSignal, parts, toSVG, elsToSVG, signalLine, SIGNALS, SYMBOLS: S, list, guessSymbol, resolve, splitTag,
    note: 'Simplified symbols, drawn from public descriptions of ISO 10628-2 / ISA 5.1 practice. Verify against the standard.', version: '1.0 (27 Dec 2026)'};
});
