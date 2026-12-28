r"""Second, independent computation of the P&ID checks on the example (Python),
compared with the page's JavaScript results (js_pid.json from run_pid_tests.js).

Inputs are read from the CSV files on disk, not from the page:
  plant_layout/example/assets.csv, connections.csv, lines.csv, inline.csv, loops.csv

The 5 rules are EXAMPLE rules (verify):
  relief     relief valve on each pressure source (pump discharge, compressor, vessel)
  isolation  isolation valves on both sides of each control valve
  unlinked   instruments not linked to any machine
  sis_final  safety loops without a final element
  line_id    lines without a number or flow direction

Run (after node run_pid_tests.js):
  python -I pid_check.py
"""
import csv
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
EX = os.path.normpath(os.path.join(HERE, '..', '..', 'example'))


def load(name):
    with open(os.path.join(EX, name), encoding='utf-8') as f:
        return list(csv.DictReader(f))


assets = load('assets.csv')
conns = load('connections.csv')
lines = load('lines.csv')
inline = load('inline.csv')
loops = load('loops.csv')
asset = {a['tag']: a for a in assets}
for i in inline:
    i['position'] = float(i['position']) if i['position'] != '' else None

PRESSURE = {'1.1', '1.2', '1.5', '1.6', '1.7', '5.1', '5.3'}
FINAL_CH = {'6.2', '6.3', '6.4', '9.2', '9.3'}
FIRST = set('ABCDEFGHIJKLMNOPQRSTUVWXYZ')
MODS = set('DFQSKJ')
FUNCS = set('ABCEGHIKLMNOPRSTUVWXYZ')


def ends(l):
    """upstream, downstream end of a line"""
    if l['flow_direction'] == 'reverse':
        return l['to_tag'], l['from_tag']
    return l['from_tag'], l['to_tag']


def from_up(l, pos):
    return 1 - pos if l['flow_direction'] == 'reverse' else pos


def tag_role(tag):
    """role from ISA letters, written separately from the JS (only what the rules need)"""
    m = re.match(r'^([A-Z]{1,6})-?(\d{1,5})[A-Z]{0,2}$', tag.upper())
    if not m:
        return ''
    L = m.group(1)
    if L in ('XV', 'SDV', 'ESDV', 'BDV', 'PSV', 'PRV', 'TSV', 'NRV', 'HV') or re.match(r'^[ADFLPTSWH]D?C?V$', L):
        return 'final'
    if len(L) < 2 or L[0] not in FIRST:
        return ''
    rest = L[1:]
    if len(L) > 2 and L[1] in MODS and not (L[1] == 'S' and re.match(r'^[HL]+$', L[2:])):
        rest = L[2:]
    if not all(c in FUNCS for c in rest):
        return ''
    if 'C' in rest:
        return 'controller'
    if rest.startswith('S'):
        return 'switch'
    if 'T' in rest or 'E' in rest:
        return 'sensor'
    if 'Y' in rest:
        return 'logic'
    if 'Z' in rest:
        return 'final'
    return 'indicator'


def is_final(tag):
    it = next((i for i in inline if i['tag'] == tag), None)
    if it:
        if it['kind'] in ('control_valve', 'onoff_valve', 'relief_valve'):
            return True
        return it['kind'] == 'instrument' and tag_role(tag) == 'final'
    a = asset.get(tag)
    return bool(a) and (a['chapter'] in FINAL_CH or a['chapter'].split('.')[0] == '2')


def loop_tags(l):
    return [t for t in re.split(r'\s*(?:->|>|;|,|\s)\s*', l['tags']) if t]


res = {'relief': [], 'isolation': [], 'unlinked': [], 'sis_final': [], 'line_id': []}

# 1 relief valve on each pressure source
for a in assets:
    if a['chapter'] not in PRESSURE:
        continue
    vessel = a['chapter'] in ('5.1', '5.3')
    own = [l for l in lines if ends(l)[0] == a['tag'] or (vessel and ends(l)[1] == a['tag'])
           or (l['flow_direction'] == 'both' and a['tag'] in (l['from_tag'], l['to_tag']))]
    nos = {l['line_no'] for l in own if l['line_no']}
    found = any(i['kind'] == 'relief_valve' and (i['line_no'] in nos or i['watches_tag'] == a['tag']) for i in inline)
    if not found:
        for b in assets:
            if b['chapter'] != '6.4':
                continue
            if b['parent_tag'] == a['tag'] or any(b['tag'] in (l['from_tag'], l['to_tag']) for l in own) \
                    or any(c['from_tag'] == a['tag'] and c['to_tag'] == b['tag'] for c in conns) \
                    or (vessel and any(c['to_tag'] == a['tag'] and c['from_tag'] == b['tag'] for c in conns)):
                found = True
    if not found:
        res['relief'].append(a['tag'])

# 2 isolation both sides of each control valve
ISO = ('manual_valve', 'onoff_valve')
by_no = {l['line_no']: l for l in lines if l['line_no']}
for cv in [i for i in inline if i['kind'] == 'control_valve']:
    l = by_no.get(cv['line_no'])
    if not l:
        res['isolation'].append(cv['tag'])
        continue
    s = from_up(l, cv['position'])
    up_end, down_end = ends(l)
    on = [from_up(l, i['position']) for i in inline if i is not cv and i['line_no'] == l['line_no'] and i['kind'] in ISO]
    up = any(q < s for q in on) or asset.get(up_end, {}).get('chapter') == '6.3'
    down = any(q > s for q in on) or asset.get(down_end, {}).get('chapter') == '6.3'
    if not (up and down):
        res['isolation'].append(cv['tag'])
for cv in [a for a in assets if a['chapter'] == '6.2']:
    def side(ls, cs, which):
        if ls:
            return any(any(i['line_no'] == l['line_no'] and l['line_no'] and i['kind'] in ISO for i in inline)
                       or asset.get(ends(l)[0 if which == 'up' else 1], {}).get('chapter') == '6.3' for l in ls)
        return any(asset.get(c['from_tag' if which == 'up' else 'to_tag'], {}).get('chapter') == '6.3' for c in cs)
    ins = [l for l in lines if ends(l)[1] == cv['tag']]
    outs = [l for l in lines if ends(l)[0] == cv['tag']]
    cin = [c for c in conns if c['to_tag'] == cv['tag'] and c['kind'] in ('pipe', 'air')]
    cout = [c for c in conns if c['from_tag'] == cv['tag'] and c['kind'] in ('pipe', 'air')]
    if not (side(ins, cin, 'up') and side(outs, cout, 'down')):
        res['isolation'].append(cv['tag'])

# 3 instruments not linked to a machine
in_loop = {t for l in loops for t in loop_tags(l)}
for i in inline:
    if i['kind'] != 'instrument':
        continue
    if i['watches_tag'] in asset:
        continue
    if tag_role(i['tag']) in ('controller', 'logic') and i['tag'] in in_loop:
        continue
    res['unlinked'].append(i['tag'])
for a in assets:
    if a['chapter'] == '10.1' and a['parent_tag'] not in asset:
        res['unlinked'].append(a['tag'])

# 4 safety loops without a final element
for l in loops:
    t = (l['type'] or '').lower()
    if re.search(r'safe|sis|sif|esd|trip', t) and not any(is_final(x) for x in loop_tags(l)):
        res['sis_final'].append(l['loop_id'])

# 5 lines without number or direction
for n, l in enumerate(lines):
    if not l['line_no'] or l['flow_direction'] not in ('forward', 'reverse', 'both'):
        res['line_id'].append(l['line_no'] or 'line %d' % (n + 1))

res = {k: sorted(v) for k, v in res.items()}
print('Python P&ID checks:', {k: len(v) for k, v in res.items()}, 'total', sum(len(v) for v in res.values()))
for k, v in res.items():
    print(' ', k, v)
js_path = os.path.join(HERE, 'js_pid.json')
if not os.path.exists(js_path):
    sys.exit('js_pid.json missing: run node run_pid_tests.js first')
js = json.load(open(js_path, encoding='utf-8'))
if js == res:
    print('JS and Python agree on every P&ID check (same findings, same tags).')
else:
    print('MISMATCH:', {k: (js.get(k), res.get(k)) for k in set(js) | set(res) if js.get(k) != res.get(k)})
    sys.exit(1)
