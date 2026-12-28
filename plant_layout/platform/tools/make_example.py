"""Write the EXAMPLE plant layout (cooling water + compressed air utility block).

Everything here is an EXAMPLE: positions, sizes, consequences, settings and
rules are invented for teaching, not taken from a real plant.

Writes to  plant_layout/example/:
  areas.csv, assets.csv, connections.csv, sensors.csv  (the 4-table model)
  lines.csv, inline.csv, loops.csv                     (P&ID tables, stage 1 addition 27 Dec)
  example-project.json                                 (same data + settings + function-block rules)

sensors.csv is generated from machine-catalogue.csv with tools/sensor_rules.json:
one measuring point per machine per sensor type (online + route types; 'data'
types need no new sensor). Online points are wired to the cabinet PLC-01.

Run:  python -I make_example.py
"""
import csv
import json
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))
LAYOUT = os.path.normpath(os.path.join(HERE, '..', '..'))          # plant_layout
ROOT = os.path.normpath(os.path.join(LAYOUT, '..'))                 # project root
CATALOGUE = os.path.join(ROOT, 'machine_guide', 'machine-catalogue.csv')
OUT = os.path.join(LAYOUT, 'example')

AREA_COLS = ['area_id', 'name', 'x_m', 'y_m', 'w_m', 'h_m', 'level', 'hazard_zone', 'access']
ASSET_COLS = ['tag', 'name', 'chapter', 'type_variant', 'area_id', 'x_m', 'y_m', 'z_m',
              'parent_tag', 'duty', 'consequence', 'monitoring']
CONN_COLS = ['from_tag', 'to_tag', 'kind', 'chapter', 'length_m', 'medium', 'size', 'route_points']
SENSOR_COLS = ['point_id', 'tag', 'sensor', 'x_m', 'y_m', 'z_m', 'junction_box']

# area_id, name, x, y (south-west corner, m), w, h (m), level, hazard zone, access
AREAS = [
    ('A-PUMP', 'Pump house (example)', 0, 0, 24, 14, 0, 'none', 'walk'),
    ('A-CT', 'Cooling tower yard (example)', 28, 0, 22, 16, 0, 'none', 'walk'),
    ('A-COMP', 'Compressor room (example)', 0, 18, 24, 14, 0, 'none', 'walk'),
    ('A-ELEC', 'Electrical room (example)', 28, 20, 16, 12, 0, 'none', 'permit'),
]

# tag, name, chapter, type_variant, area, x, y, parent, duty, consequence (1-5), monitoring
ASSETS = [
    ('TR-01', 'Main transformer', '9.1', 'oil-filled, 1000 kVA (example)', 'A-ELEC', 31, 29, '', 'running', 5, 'online'),
    ('SWG-01', 'LV main switchgear', '9.2', 'LV switchboard 400 V (example)', 'A-ELEC', 35.5, 29, '', 'running', 5, 'online'),
    ('PLC-01', 'PLC + marshalling cabinet', '10.2', 'PLC rack with I/O (example)', 'A-ELEC', 40.5, 29, '', 'running', 5, 'online'),
    ('VFD-101A', 'Drive pump A', '9.3', '75 kW low-voltage drive (example)', 'A-ELEC', 31, 23, '', 'running', 3, 'online'),
    ('VFD-101B', 'Drive pump B', '9.3', '75 kW low-voltage drive (example)', 'A-ELEC', 35.5, 23, '', 'standby', 3, 'online'),
    ('VFD-401', 'Drive tower fan', '9.3', '30 kW low-voltage drive (example)', 'A-ELEC', 40.5, 23, '', 'running', 3, 'online'),
    ('M-101A', 'Motor pump A', '2.1', 'LV induction motor 75 kW (example)', 'A-PUMP', 3, 10, 'P-101A', 'running', 3, 'online'),
    ('C-101A', 'Coupling pump A', '3.6', 'disc pack coupling (example)', 'A-PUMP', 6.5, 10, 'P-101A', 'running', 3, 'route'),
    ('P-101A', 'Cooling water pump A', '1.1', 'end-suction, 75 kW (example)', 'A-PUMP', 10, 10, '', 'running', 4, 'online'),
    ('M-101B', 'Motor pump B', '2.1', 'LV induction motor 75 kW (example)', 'A-PUMP', 3, 5, 'P-101B', 'standby', 3, 'online'),
    ('C-101B', 'Coupling pump B', '3.6', 'disc pack coupling (example)', 'A-PUMP', 6.5, 5, 'P-101B', 'standby', 3, 'route'),
    ('P-101B', 'Cooling water pump B', '1.1', 'end-suction, 75 kW (example)', 'A-PUMP', 10, 5, '', 'standby', 4, 'online'),
    ('FS-101', 'Cooling water strainer', '5.4', 'basket strainer DN200 (example)', 'A-PUMP', 14.5, 7.5, '', 'running', 3, 'route'),
    ('E-201', 'Plate heat exchanger', '4.2', 'gasketed plate HX (example)', 'A-PUMP', 18.5, 7.5, '', 'running', 4, 'online'),
    ('XV-201', 'HX outlet isolation valve', '6.3', 'butterfly valve DN200 (example)', 'A-PUMP', 22, 7.5, '', 'running', 2, 'route'),
    ('TCV-201', 'Tower return control valve', '6.2', 'globe control valve DN200 (example)', 'A-PUMP', 22, 11.5, '', 'running', 3, 'online'),
    ('TT-201', 'HX outlet temperature transmitter', '10.1', 'RTD transmitter 4-20 mA (example)', 'A-PUMP', 18.5, 3, 'E-201', 'running', 2, 'online'),
    ('CT-401', 'Cooling tower cell', '4.4', 'induced-draught counterflow cell (example)', 'A-CT', 40, 6, '', 'running', 4, 'route'),
    ('M-401', 'Motor tower fan', '2.1', 'LV induction motor 30 kW (example)', 'A-CT', 32, 12, 'FAN-401', 'running', 3, 'online'),
    ('GB-401', 'Tower fan gearbox', '3.3', 'right-angle fan gearbox (example)', 'A-CT', 36, 12, 'FAN-401', 'running', 3, 'online'),
    ('FAN-401', 'Tower fan', '1.4', 'axial fan 6 m diameter (example)', 'A-CT', 40, 12, 'CT-401', 'running', 4, 'online'),
    ('LT-401', 'Basin level transmitter', '10.1', 'radar level 4-20 mA (example)', 'A-CT', 45, 4, 'CT-401', 'running', 2, 'online'),
    ('M-601', 'Motor compressor 1', '2.1', 'LV induction motor 90 kW (example)', 'A-COMP', 3, 29, 'CP-601', 'running', 3, 'online'),
    ('CP-601', 'Screw compressor 1', '1.6', 'oil-injected screw, 90 kW (example)', 'A-COMP', 7, 29, '', 'running', 4, 'online'),
    ('M-602', 'Motor compressor 2', '2.1', 'LV induction motor 90 kW (example)', 'A-COMP', 3, 22, 'CP-602', 'standby', 3, 'online'),
    ('CP-602', 'Screw compressor 2', '1.6', 'oil-injected screw, 90 kW (example)', 'A-COMP', 7, 22, '', 'standby', 4, 'online'),
    ('R-601', 'Air receiver', '5.1', 'vertical receiver 5 m3, 10 bar (example)', 'A-COMP', 12, 25.5, '', 'running', 4, 'route'),
    ('PSV-601', 'Receiver relief valve', '6.4', 'spring safety valve (example)', 'A-COMP', 12, 30, 'R-601', 'running', 4, 'route'),
    ('AF-601', 'Air filter + dryer filter', '5.4', 'coalescing filter (example)', 'A-COMP', 16.5, 25.5, '', 'running', 3, 'route'),
    ('AIR-601', 'Compressed-air header', '6.6', 'plant air header DN80 (example)', 'A-COMP', 21, 25.5, '', 'running', 5, 'route'),
    ('PT-601', 'Header pressure transmitter', '10.1', 'pressure transmitter 0-16 bar (example)', 'A-COMP', 21, 30, 'AIR-601', 'running', 2, 'online'),
]

# from, to, kind, chapter of the joining element, length (blank = not measured), medium, size, route points
CONNECTIONS = [
    ('TR-01', 'SWG-01', 'cable', '9.4', '', '400 V', '', ''),
    ('SWG-01', 'VFD-101A', 'cable', '9.4', '', '400 V', '', ''),
    ('SWG-01', 'VFD-101B', 'cable', '9.4', '', '400 V', '', ''),
    ('SWG-01', 'VFD-401', 'cable', '9.4', '', '400 V', '', ''),
    ('SWG-01', 'PLC-01', 'cable', '9.4', '', '230 V', '', ''),
    ('SWG-01', 'M-601', 'cable', '9.4', '', '400 V', '', '35.5,17;3,17'),
    ('SWG-01', 'M-602', 'cable', '9.4', '', '400 V', '', '35.5,17;1,17;1,22'),
    ('VFD-101A', 'M-101A', 'cable', '9.4', '', '400 V VFD output', '', '31,16;3,16'),
    ('VFD-101B', 'M-101B', 'cable', '9.4', '', '400 V VFD output', '', '33,16.5;1.5,16.5;1.5,5'),
    ('VFD-401', 'M-401', 'cable', '9.4', '', '400 V VFD output', '', '40.5,18;32,18'),
    ('M-101A', 'C-101A', 'shaft', '', 0.4, '', '', ''),
    ('C-101A', 'P-101A', 'shaft', '', 0.4, '', '', ''),
    ('M-101B', 'C-101B', 'shaft', '', 0.4, '', '', ''),
    ('C-101B', 'P-101B', 'shaft', '', 0.4, '', '', ''),
    ('M-401', 'GB-401', 'shaft', '3.6', 3.5, '', '', ''),
    ('GB-401', 'FAN-401', 'shaft', '', 1.0, '', '', ''),
    ('FAN-401', 'CT-401', 'air', '', '', 'air through the fill', '', ''),
    ('CT-401', 'P-101A', 'pipe', '6.1', '', 'cooling water', 'DN250', '26,6;26,10'),
    ('CT-401', 'P-101B', 'pipe', '6.1', '', 'cooling water', 'DN250', '26,6;26,1.5;10,1.5'),
    ('P-101A', 'FS-101', 'pipe', '6.1', '', 'cooling water', 'DN200', '12.5,10;12.5,7.5'),
    ('P-101B', 'FS-101', 'pipe', '6.1', '', 'cooling water', 'DN200', '12.5,5;12.5,7.5'),
    ('FS-101', 'E-201', 'pipe', '6.1', '', 'cooling water', 'DN200', ''),
    ('E-201', 'XV-201', 'pipe', '6.1', '', 'cooling water', 'DN200', ''),
    ('XV-201', 'TCV-201', 'pipe', '6.1', '', 'cooling water', 'DN200', ''),
    ('TCV-201', 'CT-401', 'pipe', '6.1', '', 'cooling water', 'DN200', '25,11.5;25,8;40,8'),
    ('E-201', 'CP-601', 'pipe', '6.1', '', 'closed-loop water', 'DN50', '18.5,15.5;9,15.5;9,29'),
    ('E-201', 'CP-602', 'pipe', '6.1', '', 'closed-loop water', 'DN50', '17.5,15;9,15;9,22'),
    ('M-601', 'CP-601', 'shaft', '3.6', 0.5, '', '', ''),
    ('M-602', 'CP-602', 'shaft', '3.6', 0.5, '', '', ''),
    ('CP-601', 'R-601', 'air', '6.6', '', 'compressed air', 'DN80', '12,29'),
    ('CP-602', 'R-601', 'air', '6.6', '', 'compressed air', 'DN80', '12,22'),
    ('R-601', 'PSV-601', 'pipe', '', '', 'compressed air', 'DN50', ''),
    ('R-601', 'AF-601', 'air', '6.6', '', 'compressed air', 'DN80', ''),
    ('AF-601', 'AIR-601', 'air', '6.6', '', 'compressed air', 'DN80', ''),
    ('TT-201', 'PLC-01', 'signal', '9.4', '', '4-20 mA', '', '26,3;26,27;40.5,27'),
    ('LT-401', 'PLC-01', 'signal', '9.4', '', '4-20 mA', '', '45,27;40.5,27'),
    ('PT-601', 'PLC-01', 'signal', '9.4', '', '4-20 mA', '', '21,33;40.5,33'),
    ('PLC-01', 'TCV-201', 'signal', '9.4', '', '4-20 mA', '', '43,29;43,19;24,19;24,11.5'),
    ('PLC-01', 'VFD-401', 'signal', '9.4', '', 'fieldbus', '', ''),
]

# ---------- P&ID tables (stage 1 addition, 27 Dec). ALL EXAMPLE VALUES. ----------
LINE_COLS = ['line_no', 'from_tag', 'to_tag', 'medium', 'size_DN', 'line_class', 'insulation', 'flow_direction']
INLINE_COLS = ['tag', 'kind', 'line_no', 'position', 'chapter', 'watches_tag', 'name', 'location', 'normal_position']
LOOP_COLS = ['loop_id', 'tags', 'type', 'chapter', 'description']
CW1 = 'C1 carbon steel PN10 (example)'
CW2 = 'C2 stainless PN16 (example)'
IA = 'A1 galvanised PN16 (example)'
# line_no, from, to, medium, size DN, class, insulation, flow direction ('' = not set: shows the check)
LINES = [
    ('CW-101', 'CT-401', 'P-101A', 'cooling water', 250, CW1, 'none', 'forward'),
    ('CW-102', 'CT-401', 'P-101B', 'cooling water', 250, CW1, 'none', 'forward'),
    ('CW-103', 'P-101A', 'FS-101', 'cooling water', 200, CW1, 'none', 'forward'),
    ('CW-104', 'P-101B', 'FS-101', 'cooling water', 200, CW1, 'none', 'forward'),
    ('CW-105', 'FS-101', 'E-201', 'cooling water', 200, CW1, 'none', 'forward'),
    ('CW-106', 'E-201', 'XV-201', 'cooling water', 200, CW1, 'none', 'forward'),
    ('CW-107', 'XV-201', 'TCV-201', 'cooling water', 200, CW1, 'none', 'forward'),
    ('CW-108', 'TCV-201', 'CT-401', 'cooling water', 200, CW1, 'none', 'forward'),
    ('CW-109', 'E-201', 'CP-601', 'closed-loop water', 50, CW2, 'none', 'forward'),
    ('CW-110', 'E-201', 'CP-602', 'closed-loop water', 50, CW2, 'none', ''),          # example defect: no direction
    ('MU-401', '', 'CT-401', 'make-up water', 50, CW1, 'none', 'forward'),            # from the battery limit
    ('IA-601', 'CP-601', 'R-601', 'compressed air', 80, IA, 'personnel protection (hot)', 'forward'),
    ('IA-602', 'CP-602', 'R-601', 'compressed air', 80, IA, 'personnel protection (hot)', 'forward'),
    ('IA-603', 'R-601', 'AF-601', 'compressed air', 80, IA, 'none', 'forward'),
    ('IA-604', 'AF-601', 'AIR-601', 'compressed air', 80, IA, 'none', 'forward'),
    ('', 'R-601', 'PSV-601', 'compressed air', 50, IA, 'none', 'forward'),             # example defect: no line number
]
# tag, kind, line_no, position (0 = upstream end, 1 = downstream end), watches_tag, name, location, normal_position
INLINE = [
    ('HV-101A', 'manual_valve', 'CW-101', 0.8, '', 'Pump A suction isolation', '', 'open'),
    ('HV-101B', 'manual_valve', 'CW-102', 0.85, '', 'Pump B suction isolation', '', 'open'),
    ('NRV-101A', 'check_valve', 'CW-103', 0.2, '', 'Pump A discharge check valve', '', ''),
    ('HV-103A', 'manual_valve', 'CW-103', 0.45, '', 'Pump A discharge isolation', '', 'open'),
    ('NRV-101B', 'check_valve', 'CW-104', 0.2, '', 'Pump B discharge check valve', '', ''),
    ('HV-103B', 'manual_valve', 'CW-104', 0.45, '', 'Pump B discharge isolation', '', 'open'),
    ('PDT-101', 'instrument', 'CW-105', 0.15, 'FS-101', 'Strainer differential pressure', 'field', ''),
    ('PT-105', 'instrument', 'CW-105', 0.4, 'P-101A', 'Pump discharge header pressure', 'field', ''),
    ('AT-105', 'instrument', 'CW-105', 0.7, '', 'Cooling water conductivity analyser (example: left unlinked on purpose)', 'field', ''),
    ('PIC-105', 'instrument', '', '', '', 'Discharge pressure controller', 'shared', ''),
    ('TIC-201', 'instrument', '', '', '', 'HX outlet temperature controller', 'shared', ''),
    ('HV-108', 'manual_valve', 'CW-108', 0.4, '', 'Tower return isolation', '', 'open'),
    ('HV-109', 'manual_valve', 'CW-109', 0.2, '', 'Compressor 1 cooling inlet isolation', '', 'open'),
    ('FT-109', 'instrument', 'CW-109', 0.4, 'CP-601', 'Compressor 1 cooling water flow', 'field', ''),
    ('FCV-109', 'control_valve', 'CW-109', 0.65, '', 'Compressor 1 cooling flow valve (example: no downstream isolation on purpose)', '', ''),
    ('FIC-109', 'instrument', '', '', '', 'Compressor 1 cooling flow controller', 'shared', ''),
    ('HV-401A', 'manual_valve', 'MU-401', 0.2, '', 'Make-up isolation upstream', '', 'open'),
    ('LV-401', 'control_valve', 'MU-401', 0.5, '', 'Basin make-up level valve', '', ''),
    ('HV-401B', 'manual_valve', 'MU-401', 0.8, '', 'Make-up isolation downstream', '', 'open'),
    ('LIC-401', 'instrument', '', '', '', 'Basin level controller', 'shared', ''),
    ('TT-601', 'instrument', 'IA-601', 0.12, 'CP-601', 'Compressor 1 discharge temperature (safety)', 'field', ''),
    ('TSH-601', 'instrument', '', '', 'CP-601', 'Compressor 1 high temperature trip logic (in the SIS)', 'plc', ''),
    ('PSV-602', 'relief_valve', 'IA-601', 0.3, '', 'Compressor 1 discharge relief valve', '', 'closed'),
    ('NRV-601', 'check_valve', 'IA-601', 0.6, '', 'Compressor 1 discharge check valve', '', ''),
    ('PSV-603', 'relief_valve', 'IA-602', 0.3, '', 'Compressor 2 discharge relief valve', '', 'closed'),
    ('NRV-602', 'check_valve', 'IA-602', 0.6, '', 'Compressor 2 discharge check valve', '', ''),
    ('VT-601', 'instrument', '', '', 'CP-601', 'Compressor 1 vibration', 'field', ''),
    ('VT-602', 'instrument', '', '', 'CP-602', 'Compressor 2 vibration', 'field', ''),
    ('VSH-602', 'instrument', '', '', 'CP-602', 'Compressor 2 high vibration trip logic (example: no final element on purpose)', 'plc', ''),
]
INLINE_CHAPTER = {'control_valve': '6.2', 'onoff_valve': '6.3', 'relief_valve': '6.4', 'check_valve': '6.3', 'manual_valve': '6.3', 'strainer': '5.4', 'instrument': '10.1'}
# loop_id, tags in order (sensor > controller / logic > final element), type, description
LOOPS = [
    ('LIC-401', 'LT-401 > LIC-401 > LV-401', 'control', 'Cooling tower basin level by the make-up valve (example)'),
    ('PIC-105', 'PT-105 > PIC-105 > VFD-101A', 'control', 'Pump discharge pressure by drive speed (example)'),
    ('TIC-201', 'TT-201 > TIC-201 > TCV-201', 'control', 'HX outlet temperature by the tower return valve (example)'),
    ('FIC-109', 'FT-109 > FIC-109 > FCV-109', 'control', 'Compressor 1 cooling water flow (example)'),
    ('SIF-601', 'TT-601 > TSH-601 > M-601', 'safety', 'Compressor 1 high discharge temperature trip: stops motor M-601 (example)'),
    ('SIF-602', 'VT-602 > VSH-602', 'safety', 'Compressor 2 high vibration trip (example: final element missing on purpose)'),
]

SETTINGS = {
    'cabinet_tag': 'PLC-01',
    'slack': 1.3,
    'start_x': 26,
    'start_y': 17,
    'walk_speed_m_s': 1.0,
    'read_time_min': 2,
    'walk_only_route': False,
    'snap_m': 0.5,
}

# Function-block rules (SimuLacrum idea), EXAMPLE only.
RULES = {
    'P-101A': {
        'enabled': True, 'join': 'AND', 'out': 'trip',
        'text': 'TRIP: both cooling-water pumps unhealthy - start emergency cooling (example rule)',
        'conds': [
            {'src_tag': 'P-101A', 'input': 'health', 'op': '<', 'value': 0.4},
            {'src_tag': 'P-101B', 'input': 'health', 'op': '<', 'value': 0.7},
        ],
    },
    'CP-601': {
        'enabled': True, 'join': 'OR', 'out': 'alarm',
        'text': 'Compressor 1 running hot or rough - check cooler and bearings (example rule)',
        'conds': [
            {'src_tag': 'CP-601', 'input': 'temp', 'op': '>', 'value': 85},
            {'src_tag': 'CP-601', 'input': 'vib', 'op': '>', 'value': 7.1},
        ],
    },
}


def fmt(v):
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    return str(v)


def write_csv(name, cols, rows):
    with open(os.path.join(OUT, name), 'w', newline='', encoding='utf-8') as f:
        w = csv.writer(f, lineterminator='\r\n')
        w.writerow(cols)
        for r in rows:
            w.writerow([fmt(r.get(c, '')) for c in cols])


def main():
    rules = json.load(open(os.path.join(HERE, 'sensor_rules.json'), encoding='utf-8'))['rules']
    cat = list(csv.DictReader(open(CATALOGUE, encoding='utf-8')))
    by_ch = {}
    for r in cat:
        by_ch.setdefault(r['chapter'], []).append(r)

    areas = [dict(zip(AREA_COLS, a)) for a in AREAS]
    assets = []
    for a in ASSETS:
        tag, name, ch, tv, area, x, y, parent, duty, cons, mon = a
        assert ch in by_ch, ch
        assets.append({'tag': tag, 'name': name, 'chapter': ch, 'type_variant': tv, 'area_id': area,
                       'x_m': x, 'y_m': y, 'z_m': 0, 'parent_tag': parent, 'duty': duty,
                       'consequence': cons, 'monitoring': mon})
    tags = {a['tag'] for a in assets}
    assert len(tags) == len(assets)
    conns = [dict(zip(CONN_COLS, c)) for c in CONNECTIONS]
    for c in conns:
        assert c['from_tag'] in tags and c['to_tag'] in tags, c

    # sensor points: one per machine per sensor type (rule order), skip 'data' types
    compiled = [(r, re.compile(r['pattern'], re.I)) for r in rules]
    sensors = []
    for a in assets:
        found = set()
        for row in by_ch[a['chapter']]:
            hit = [r['code'] for r, rx in compiled if r['code'] != 'OTH' and rx.search(row['sensor'])]
            found.update(hit or ['OTH'])
        for r, _ in compiled:
            if r['code'] in found and r['how'] != 'data':
                sensors.append({'point_id': a['tag'] + '-' + r['code'], 'tag': a['tag'], 'sensor': r['label'],
                                'x_m': a['x_m'], 'y_m': a['y_m'], 'z_m': a['z_m'],
                                'junction_box': SETTINGS['cabinet_tag'] if r['how'] == 'online' else ''})

    os.makedirs(OUT, exist_ok=True)
    write_csv('areas.csv', AREA_COLS, areas)
    write_csv('assets.csv', ASSET_COLS, assets)
    write_csv('connections.csv', CONN_COLS, conns)
    write_csv('sensors.csv', SENSOR_COLS, sensors)

    lines = [dict(zip(LINE_COLS, l)) for l in LINES]
    for l in lines:
        assert (l['from_tag'] in tags or l['from_tag'] == '') and (l['to_tag'] in tags or l['to_tag'] == ''), l
    inline = []
    for t, kind, ln, pos, watch, name, loc, norm in INLINE:
        assert t not in tags, t
        inline.append({'tag': t, 'kind': kind, 'line_no': ln, 'position': pos, 'chapter': INLINE_CHAPTER[kind],
                       'watches_tag': watch, 'name': name, 'location': loc, 'normal_position': norm})
    loops = [{'loop_id': i, 'tags': t, 'type': ty, 'chapter': '10.3' if ty == 'safety' else '10.2', 'description': d}
             for i, t, ty, d in LOOPS]
    known = tags | {i['tag'] for i in inline}
    for lp in loops:
        for t in lp['tags'].split(' > '):
            assert t in known, (lp['loop_id'], t)
    write_csv('lines.csv', LINE_COLS, lines)
    write_csv('inline.csv', INLINE_COLS, inline)
    write_csv('loops.csv', LOOP_COLS, loops)

    project = {
        'format': 'plant-cm-project', 'version': 1,
        'name': 'EXAMPLE: cooling water + compressed air utility block',
        'example': True,
        'notes': 'All positions, sizes, consequences, settings and rules are EXAMPLE values for learning, not a real plant.',
        'areas': areas, 'assets': assets, 'connections': conns, 'sensors': sensors,
        'rules': RULES, 'settings': SETTINGS,
        'lines': lines, 'inline': inline, 'loops': loops, 'pid_layout': [],
    }
    with open(os.path.join(OUT, 'example-project.json'), 'w', encoding='utf-8') as f:
        json.dump(project, f, indent=1, ensure_ascii=False)
    print('areas', len(areas), 'assets', len(assets), 'connections', len(conns), 'sensor points', len(sensors),
          '| P&ID: lines', len(lines), 'inline', len(inline), 'loops', len(loops))


if __name__ == '__main__':
    main()
