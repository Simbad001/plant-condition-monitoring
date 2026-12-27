"""Second, independent computation of the example CM plan numbers (Python),
compared with the page's JavaScript results (js_plan.json from run_tests.js).

Inputs are read from the files on disk, not from the page:
  plant_layout/example/assets.csv, connections.csv, example-project.json (settings)
  machine_guide/machine-catalogue.csv, platform/tools/sensor_rules.json

Run (after node run_tests.js):
  python -I plan_check.py
"""
import csv
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
PLATFORM = os.path.normpath(os.path.join(HERE, '..'))
LAYOUT = os.path.normpath(os.path.join(PLATFORM, '..'))
ROOT = os.path.normpath(os.path.join(LAYOUT, '..'))
EX = os.path.join(LAYOUT, 'example')


def load_csv(p):
    with open(p, encoding='utf-8') as f:
        return list(csv.DictReader(f))


assets = load_csv(os.path.join(EX, 'assets.csv'))
conns = load_csv(os.path.join(EX, 'connections.csv'))
settings = json.load(open(os.path.join(EX, 'example-project.json'), encoding='utf-8'))['settings']
catalogue = load_csv(os.path.join(ROOT, 'machine_guide', 'machine-catalogue.csv'))
rules = json.load(open(os.path.join(PLATFORM, 'tools', 'sensor_rules.json'), encoding='utf-8'))['rules']
for a in assets:
    for k in ('x_m', 'y_m', 'z_m', 'consequence'):
        a[k] = float(a[k] or 0)

# --- sensor types per machine -------------------------------------------
regex = {r['code']: re.compile(r['pattern'], re.I) for r in rules}
how = {r['code']: r['how'] for r in rules}
order = [r['code'] for r in rules]


def types_of(text):
    hits = [c for c in order if c != 'OTH' and regex[c].search(text)]
    return hits if hits else ['OTH']


chapter_types = {}
for row in catalogue:
    chapter_types.setdefault(row['chapter'], set()).update(types_of(row['sensor']))
needs = {a['tag']: [c for c in order if c in chapter_types.get(a['chapter'], set())] for a in assets}
counts = {}
for t, codes in needs.items():
    for c in codes:
        counts[c] = counts.get(c, 0) + 1

# --- cables ---------------------------------------------------------------
cab = next(a for a in assets if a['tag'] == settings['cabinet_tag'])
cables = {}
for a in assets:
    d = abs(a['x_m'] - cab['x_m']) + abs(a['y_m'] - cab['y_m']) + abs(a['z_m'] - cab['z_m'])
    n_online = sum(1 for c in needs[a['tag']] if how[c] == 'online')
    cables[a['tag']] = d * settings['slack'] * n_online
cable_total = sum(cables.values())

# --- walk (nearest neighbour; ties -> smaller tag) -----------------------
pos = {a['tag']: (a['x_m'], a['y_m']) for a in assets}
left = set(pos)
cur = (float(settings['start_x']), float(settings['start_y']))
walk, total = [], 0.0
while left:
    nxt = min(left, key=lambda t: (abs(pos[t][0] - cur[0]) + abs(pos[t][1] - cur[1]), t))
    total += abs(pos[nxt][0] - cur[0]) + abs(pos[nxt][1] - cur[1])
    walk.append(nxt)
    cur = pos[nxt]
    left.remove(nxt)
back = abs(cur[0] - settings['start_x']) + abs(cur[1] - settings['start_y'])
minutes = (total + back) / settings['walk_speed_m_s'] / 60 + len(walk) * settings['read_time_min']

# --- criticality (failure propagation, written as a work-list) -----------
chap = {a['tag']: a['chapter'] for a in assets}
cons = {a['tag']: a['consequence'] for a in assets}
duty = {a['tag']: a['duty'] for a in assets}
feeds = {}  # to -> {(kind, chapter of from): set(from)}
for c in conns:
    if c['kind'] == 'signal' or c['from_tag'] == c['to_tag']:
        continue
    feeds.setdefault(c['to_tag'], {}).setdefault((c['kind'], chap[c['from_tag']]), set()).add(c['from_tag'])
children = {}
for to, groups in feeds.items():
    for members in groups.values():
        for m in members:
            children.setdefault(m, set()).add(to)


def stops_with(tag):
    down = {tag}
    work = [tag]
    while work:
        x = work.pop()
        for ch in children.get(x, ()):
            if ch in down:
                continue
            if any(members <= down for members in feeds[ch].values()):
                down.add(ch)
                work.append(ch)
    # a machine may become stopped later once a second feed of its group stops: repeat until stable
    changed = True
    while changed:
        changed = False
        for ch, groups in feeds.items():
            if ch not in down and any(members <= down for members in groups.values()):
                down.add(ch)
                changed = True
    down.discard(tag)
    return down


crit = []
for a in assets:
    deps = stops_with(a['tag'])
    f = 0.5 if duty[a['tag']] == 'standby' else 1.0
    crit.append((a['tag'], f * (cons[a['tag']] + sum(cons[d] for d in deps)), sorted(deps)))
crit.sort(key=lambda r: (-r[1], r[0]))

py = {'needs': needs, 'counts': counts, 'cables': cables, 'cable_total_m': cable_total, 'walk_order': walk,
      'walk_total_m': total, 'walk_back_m': back, 'walk_minutes': minutes, 'crit': crit}
json.dump(py, open(os.path.join(HERE, 'py_plan.json'), 'w'), indent=1)

# --- compare ----------------------------------------------------------------
js = json.load(open(os.path.join(HERE, 'js_plan.json')))
problems = []


def close(a, b):
    return abs(a - b) < 1e-6


if js['needs'] != py['needs']:
    problems.append('sensor types per machine differ')
if js['counts'] != py['counts']:
    problems.append('sensor counts differ: %s vs %s' % (js['counts'], py['counts']))
if set(js['cables']) != set(py['cables']) or not all(close(js['cables'][t], py['cables'][t]) for t in py['cables']):
    problems.append('cable lengths differ')
if not close(js['cable_total_m'], py['cable_total_m']):
    problems.append('cable total differs')
if js['walk_order'] != py['walk_order']:
    problems.append('walk order differs')
for k in ('walk_total_m', 'walk_back_m', 'walk_minutes'):
    if not close(js[k], py[k]):
        problems.append(k + ' differs')
jc = [(t, s, d) for t, s, d in js['crit']]
if [r[0] for r in jc] != [r[0] for r in crit] or not all(close(a[1], b[1]) and a[2] == b[2] for a, b in zip(jc, crit)):
    problems.append('criticality ranking differs')

print('Python: %d sensor points (%d online), cable %.1f m, walk %.1f m + back %.1f m = %.1f min'
      % (sum(v for c, v in counts.items() if how[c] != 'data'), sum(v for c, v in counts.items() if how[c] == 'online'),
         cable_total, total, back, minutes))
print('Python top 6:', ', '.join('%s %g (%d)' % (t, s, len(d)) for t, s, d in crit[:6]))
print('Walk order:', ' '.join(walk))
if problems:
    print('MISMATCH:', '; '.join(problems))
    sys.exit(1)
print('JS and Python agree on every number (sensor types, counts, 31 cable lengths, walk order and length, all 31 criticality scores and dependent lists).')
