"""Independent Python version of 15 of the P&ID design rules in modules/pid-rules.js (27 Dec).
Written again from the rule texts in docs/pid-rules.md, not translated line by line, so that a wrong JS rule shows up as
a difference. It reads the example CSV files (../../example) and the fixture projects (fixtures/pid-rules/*.json),
and compares the finding tags per rule with rules_results.json written by run_rules_tests.js.
Run:  python -I rules_check.py     (from this folder; standard library only)
EXAMPLE RULES, VERIFY.
"""
import csv, json, os, re, sys

HERE = os.path.dirname(os.path.abspath(__file__))
EXDIR = os.path.join(HERE, '..', '..', 'example')
FIX = os.path.join(HERE, 'fixtures', 'pid-rules')
RULES = ['OP-01', 'OP-02', 'OP-03', 'OP-07', 'IS-02', 'IS-04', 'CL-01', 'CL-04', 'SI-01', 'SI-04', 'SI-05',
         'PC-01', 'PC-05', 'PC-06', 'TK-02']


def s(v):
    return '' if v is None else str(v).strip()


# ---------- loading and normalising ----------
def norm(p):
    q = {k: [dict(r) for r in p.get(k, []) or []] for k in ('assets', 'lines', 'inline', 'loops', 'sensors', 'connections')}
    for a in q['assets']:
        a['tag'] = s(a.get('tag')); a['chapter'] = s(a.get('chapter')); a['parent_tag'] = s(a.get('parent_tag'))
    for l in q['lines']:
        d = s(l.get('flow_direction')).lower()
        l['flow_direction'] = {'fwd': 'forward', 'rev': 'reverse', 'bi': 'both'}.get(d, d)
        for k in ('line_no', 'from_tag', 'to_tag', 'medium', 'insulation'):
            l[k] = s(l.get(k))
    for i in q['inline']:
        for k in ('tag', 'kind', 'line_no', 'watches_tag', 'name'):
            i[k] = s(i.get(k))
        i['location'] = s(i.get('location')).lower() or ('field' if i['kind'] == 'instrument' else '')
        i['normal_position'] = s(i.get('normal_position')).lower()
        try:
            i['pos'] = float(i.get('position'))
        except (TypeError, ValueError):
            i['pos'] = 0.5
    for l in q['loops']:
        l['members'] = [t for t in re.split(r'\s*(?:->|>|;|,|\s)\s*', s(l.get('tags'))) if t]
        t = s(l.get('type')).lower()
        l['type'] = 'safety' if re.search(r'safe|sis|sif|esd|trip', t) else 'control'
        l['loop_id'] = s(l.get('loop_id')); l['chapter'] = s(l.get('chapter'))
    return q


def read_csv(name):
    with open(os.path.join(EXDIR, name + '.csv'), encoding='utf-8', newline='') as f:
        return list(csv.DictReader(f))


# ---------- ISA tag reading (own version) ----------
FIRST = set('ABCDEFGHIJKLMNOPQRSTUVWXYZ')
FUNC = set('ABCEGHIKLMNOPRSTUVWXYZ')
EQUIP = {'P', 'PU', 'K', 'CP', 'COMP', 'B', 'BL', 'FAN', 'AG', 'MX', 'E', 'HX', 'HE', 'AC', 'CT', 'H', 'V', 'D', 'R', 'T', 'TK', 'F', 'FL',
         'M', 'MOT', 'GB', 'TR', 'VFD', 'SWG', 'PLC', 'AF', 'FS', 'TCV', 'XV', 'PSV', 'AIR', 'C'}


def letters(tag):
    m = re.match(r'^([A-Z]{1,6})[-_ ]?(\d{1,5})([A-Z]{0,2})$', s(tag).upper())
    return m.group(1) if m else ''


def instr_role(tag):
    L = letters(tag)
    if not L or len(L) < 2 or L in EQUIP or L[0] not in FIRST:
        return ''
    if re.match(r'^(NRV|CHV|CKV|NR|PSV|PRV|TSV|SRV|RV|PSE|TRV|XV|SDV|ESDV|BDV|UV|HV|BV|GV|STR|STN|FLT|YS)$', L) or re.match(r'^[ADFLPTSWH]D?C?V$', L):
        return ''
    rest = L[1:]
    if len(L) > 2 and L[1] in 'DFQSKJ' and not (L[1] == 'S' and re.match(r'^[HL]+$', L[2:])):
        rest = L[2:]
    if not rest or any(c not in FUNC for c in rest):
        return ''
    if 'C' in rest: return 'controller'
    if rest[0] == 'S': return 'switch'
    if 'T' in rest or 'E' in rest: return 'sensor'
    if 'Y' in rest: return 'logic'
    if 'Z' in rest: return 'final'
    return 'indicator'


class P:
    def __init__(self, q):
        self.q = q
        self.A = {a['tag']: a for a in q['assets']}
        self.I = {i['tag']: i for i in q['inline']}

    def ch(self, t):
        return self.A[t]['chapter'] if t in self.A else ''

    def up(self, l):
        return l['to_tag'] if l['flow_direction'] == 'reverse' else l['from_tag']

    def outs(self, t):
        return [l for l in self.q['lines'] if self.up(l) == t or (l['flow_direction'] == 'both' and t in (l['from_tag'], l['to_tag']))]

    def ins(self, t):
        return [l for l in self.q['lines'] if (l['from_tag'] if l['flow_direction'] == 'reverse' else l['to_tag']) == t
                or (l['flow_direction'] == 'both' and t in (l['from_tag'], l['to_tag']))]

    def touch(self, t):
        return [l for l in self.q['lines'] if t in (l['from_tag'], l['to_tag'])]

    def other(self, l, t):
        return l['to_tag'] if l['from_tag'] == t else l['from_tag']

    def on(self, l):
        return [i for i in self.q['inline'] if l['line_no'] and i['line_no'] == l['line_no']]

    def d(self, l, i, t):  # distance from machine t
        return i['pos'] if l['from_tag'] == t else 1 - i['pos']

    def role(self, t):
        if t in self.I:
            k = self.I[t]['kind']
            if k in ('control_valve', 'onoff_valve', 'relief_valve', 'check_valve', 'manual_valve'): return 'final'
            if k == 'instrument': return instr_role(t) or 'indicator'
            return 'equipment'
        c = self.ch(t)
        if c == '10.1': return 'sensor'
        if c in ('10.2', '10.3'): return 'logic'
        if c in ('6.2', '6.3', '6.4', '9.2', '9.3') or c.split('.')[0] == '2': return 'final'
        return 'equipment' if t in self.A else ''

    def final(self, t):
        if t in self.I:
            k = self.I[t]['kind']
            return k in ('control_valve', 'onoff_valve', 'relief_valve') or (k == 'instrument' and instr_role(t) == 'final')
        c = self.ch(t)
        return t in self.A and (c in ('6.2', '6.3', '6.4', '9.2', '9.3') or c.split('.')[0] == '2')

    def field_sensor(self, t):
        r = self.role(t)
        if r == 'sensor': return True
        if r != 'switch': return False
        return not (t in self.I and re.search(r'plc|sis|panel|dcs|shared', self.I[t]['location']))

    def instruments_of(self, t):
        return [i['tag'] for i in self.q['inline'] if i['kind'] == 'instrument' and i['watches_tag'] == t] + \
               [a['tag'] for a in self.q['assets'] if a['chapter'] == '10.1' and a['parent_tag'] == t]


BLOCK = ('manual_valve', 'onoff_valve', 'control_valve')
ISO = ('manual_valve', 'onoff_valve')
LOCKED = re.compile(r'locked[ -]?open|\bLO\b|car[ -]?seal(ed)?[ -]?open|\bCSO\b', re.I)
GAS = re.compile(r'\b(air|gas|steam|vapou?r|nitrogen|n2|oxygen|o2|hydrogen|h2|ia|pa|flue|co2|argon)\b', re.I)


def locked(i):
    return bool(LOCKED.search(i['normal_position'] + ' ' + i['name']))


def closes(i):
    return i['kind'] in BLOCK or i['kind'] == 'check_valve'


def relief_ok(p, t):
    """A relief that stays connected to t with every valve around t closed."""
    if any(i['kind'] == 'relief_valve' and i['watches_tag'] == t and not i['line_no'] for i in p.q['inline']):
        return True
    for l in p.touch(t):
        items = p.on(l)
        for r in [i for i in items if i['kind'] == 'relief_valve']:
            if not [i for i in items if i is not r and closes(i) and p.d(l, i, t) < p.d(l, r, t) and not locked(i)]:
                return True
        if p.ch(p.other(l, t)) == '6.4' and not [i for i in items if closes(i) and not locked(i)]:
            return True
    linked = lambda b: any({l['from_tag'], l['to_tag']} == {t, b} for l in p.q['lines'])
    return any(a['chapter'] == '6.4' and a['parent_tag'] == t and not linked(a['tag']) for a in p.q['assets'])


def iso_asset(p, t):
    return p.ch(t) == '6.3'


def pd_relief(p, chapters):
    bad_tags = []
    for m in [a for a in p.q['assets'] if a['chapter'] in chapters]:
        outs = p.outs(m['tag'])
        if not outs:
            continue
        if any(i['kind'] == 'relief_valve' and i['watches_tag'] == m['tag'] and not i['line_no'] for i in p.q['inline']):
            continue
        if any(a['chapter'] == '6.4' and a['parent_tag'] == m['tag'] and not any(p.other(l, m['tag']) == a['tag'] and any(i['kind'] in BLOCK for i in p.on(l)) for l in p.touch(m['tag'])) for a in p.q['assets']):
            continue
        bad = False
        for l in outs:
            items = p.on(l); far = p.other(l, m['tag'])
            blocks = [p.d(l, i, m['tag']) for i in items if i['kind'] in BLOCK]
            first = min(blocks) if blocks else (1 if iso_asset(p, far) else float('inf'))
            if any(i['kind'] == 'relief_valve' and p.d(l, i, m['tag']) < first for i in items): continue
            if p.ch(far) == '6.4': continue
            if first == float('inf') and not any(i['kind'] == 'check_valve' for i in items) and far and relief_ok(p, far): continue
            bad = True
        if bad:
            bad_tags.append(m['tag'])
    return bad_tags


def parallel(p):
    groups = {}
    for m in [a for a in p.q['assets'] if a['chapter'] in ('1.1', '1.2', '1.5', '1.6', '1.7', '1.8')]:
        for l in p.outs(m['tag']):
            far = p.other(l, m['tag'])
            if far:
                groups.setdefault((m['chapter'], far), set()).add(m['tag'])
    out = set()
    for g in groups.values():
        if len(g) > 1:
            out |= g
    return out


def check(p):
    q = p.q; R = {k: [] for k in RULES}
    R['OP-01'] = pd_relief(p, ('1.2',))
    R['OP-02'] = pd_relief(p, ('1.6', '1.7'))
    R['OP-03'] = [a['tag'] for a in q['assets'] if a['chapter'] in ('5.1', '5.3') and p.touch(a['tag']) and not relief_ok(p, a['tag'])]
    for l in q['lines']:  # OP-07
        items = p.on(l); prot = p.up(l)
        for r in [i for i in items if i['kind'] == 'relief_valve' and letters(i['tag']) not in ('TSV', 'TRV') and 'thermal' not in i['name'].lower()]:
            if [i for i in items if i is not r and closes(i) and p.d(l, i, prot) < p.d(l, r, prot) and not locked(i)]:
                R['OP-07'].append(r['tag'])
        if p.ch(l['to_tag']) == '6.4' and [i for i in items if closes(i) and not locked(i)]:
            R['OP-07'].append(l['to_tag'])
    for t in parallel(p):  # IS-02 (JS reports in set insertion order; compare sorted)
        if [l for l in p.touch(t) if not any(i['kind'] in ISO for i in p.on(l)) and not iso_asset(p, p.other(l, t))]:
            R['IS-02'].append(t)
    drain = re.compile(r'drain|bleed|blow ?down|\bVD\b|\bDV\b|steam trap|auto[ -]?drain', re.I)
    txt = lambda o: ' '.join(s(o.get(k)) for k in ('name', 'type_variant', 'description', 'normal_position', 'tag'))
    for v in [a for a in q['assets'] if a['chapter'] in ('5.1', '5.2', '5.3', '5.4') and p.touch(a['tag'])]:
        nos = {l['line_no'] for l in p.touch(v['tag']) if l['line_no']}
        if s(v.get('drain')): continue
        if any(drain.search(txt(i)) and (i['watches_tag'] == v['tag'] or i['line_no'] in nos) for i in q['inline']): continue
        if any(b['parent_tag'] == v['tag'] and drain.search(txt(b)) for b in q['assets']): continue
        R['IS-04'].append(v['tag'])
    control = [l for l in q['loops'] if l['type'] != 'safety']; safety = [l for l in q['loops'] if l['type'] == 'safety']
    for l in control:  # CL-01
        rs = [p.role(t) for t in l['members']]
        if not any(r in ('sensor', 'switch') for r in rs) or not any(r in ('controller', 'logic') for r in rs) or not any(p.final(t) for t in l['members']):
            R['CL-01'].append(l['loop_id'])
    failpos = re.compile(r'fail[ -]?(open|closed?|last|safe|in place|as[ -]is|position)|\bF[OCL]\b|\bFAI\b|\bFLI\b', re.I)
    stated = lambda o: bool(s(o.get('fail_position'))) or bool(failpos.search(txt(o)))
    R['CL-04'] = [i['tag'] for i in q['inline'] if i['kind'] in ('control_valve', 'onoff_valve') and not stated(i)]
    for a in q['assets']:
        L = letters(a['tag'])
        kind = 'control_valve' if (a['chapter'] == '6.2') else ('onoff_valve' if a['chapter'] == '6.3' and re.match(r'^(XV|SDV|ESDV|BDV|UV)$', L) else '')
        if kind and not stated(a):
            R['CL-04'].append(a['tag'])
    vote = lambda l: bool(re.search(r'\b[1-3]oo[1-3]\b|vot(e|ing)|redundan', s(l.get('description')) + ' ' + s(l.get('voting')), re.I))
    in_control = {t for l in control for t in l['members']}
    for l in safety:  # SI-01
        if not vote(l):
            R['SI-01'] += [l['loop_id'] for t in l['members'] if p.field_sensor(t) and t in in_control]
    if safety:  # SI-04
        R['SI-04'] = [l['loop_id'] for l in safety if l['chapter'] and l['chapter'] != '10.3']
        if not any(a['chapter'] == '10.3' for a in q['assets']):
            R['SI-04'].append(safety[0]['loop_id'])
    for l in safety:  # SI-05
        n = [t for t in l['members'] if p.field_sensor(t)]
        if not n or (len(n) >= 2 and not vote(l)):
            R['SI-05'].append(l['loop_id'])
    minflow = re.compile(r'min(imum)?[ -]?flow|recirc|kick[ -]?back|spill[ -]?back|\bARC\b', re.I)
    for pm in [a for a in q['assets'] if a['chapter'] == '1.1' and p.touch(a['tag'])]:  # PC-01
        if s(pm.get('min_flow')): continue
        src = {p.other(l, pm['tag']) for l in p.ins(pm['tag'])} - {''}
        outs = p.outs(pm['tag'])
        if any(minflow.search(l['line_no'] + ' ' + l['medium'] + ' ' + s(l.get('service'))) or p.other(l, pm['tag']) in src for l in outs): continue
        if any(minflow.search(txt(i)) for l in outs for i in p.on(l)): continue
        R['PC-01'].append(pm['tag'])
    for c in [a for a in q['assets'] if a['chapter'] in ('1.5', '1.6', '1.7')]:  # PC-05, PC-06
        t = c['tag']
        if not s(c.get('temp_trip')):
            near = set(p.instruments_of(t)) | {i['tag'] for l in p.outs(t) for i in p.on(l) if i['kind'] == 'instrument'}
            tn = [x for x in near if letters(x)[:1] == 'T']
            if not any(p.role(x) == 'switch' for x in tn) and not any(x in l['members'] for l in safety for x in tn):
                R['PC-05'].append(t)
        if not s(c.get('coolant_protection')):
            wl = [l for l in p.touch(t) if l['medium'] and not GAS.search(l['medium'])]
            if wl and not any(i['kind'] == 'instrument' and letters(i['tag'])[:1] in ('F', 'T') for l in wl for i in p.on(l)):
                R['PC-06'].append(t)
    for tk in [a for a in q['assets'] if a['chapter'] == '5.2' and p.ins(a['tag'])]:  # TK-02
        lv = [x for x in p.instruments_of(tk['tag']) if letters(x)[:1] == 'L' and p.role(x) in ('sensor', 'switch', 'indicator')]
        sl = [l for l in safety if any(m in lv for m in l['members'])]
        hh = [m for m in lv if re.match(r'^L(S|A)HH?$', letters(m)) or any(m in l['members'] for l in sl)]
        if not hh:
            R['TK-02'].append(tk['tag']); continue
        if not [m for m in lv if m not in hh] and all(m in in_control for m in hh):
            R['TK-02'].append(tk['tag']); continue
        fill = set()
        for l in p.ins(tk['tag']):
            fill |= {i['tag'] for i in p.on(l)}
            u = p.other(l, tk['tag'])
            if u:
                fill.add(u); fill |= {b['tag'] for b in q['assets'] if b['parent_tag'] == u}
        if not any(p.final(m) and (m in fill or (p.A.get(m) or {}).get('parent_tag', '') in fill) for l in sl for m in l['members']):
            R['TK-02'].append(tk['tag'])
    return R


def main():
    js = json.load(open(os.path.join(HERE, 'rules_results.json'), encoding='utf-8'))
    projects = {'example': norm({k: read_csv(k) for k in ('assets', 'connections', 'sensors', 'lines', 'inline', 'loops')})}
    for f in sorted(os.listdir(FIX)):
        if f.endswith('.json'):
            projects['fixture ' + f] = norm(json.load(open(os.path.join(FIX, f), encoding='utf-8')))
    diffs, counts, compared = [], {}, 0
    for name, q in projects.items():
        py = check(P(q))
        jr = js['example'] if name == 'example' else js['fixtures'][name[len('fixture '):]]
        for r in RULES:
            compared += 1
            a, b = sorted(py[r]), sorted(jr[r])
            if a != b:
                diffs.append('%s %s: python %s, js %s' % (name, r, a, b))
            if name == 'example':
                counts[r] = len(py[r])
    print('Python check of %d rules on the example and %d fixtures (%d rule/project pairs compared).' % (len(RULES), len(projects) - 1, compared))
    print('Example findings (python): ' + ', '.join('%s=%d' % (r, counts[r]) for r in RULES) + ' -> total %d' % sum(counts.values()))
    for d in diffs:
        print('DIFF ' + d)
    print('%s: %d differences' % ('OK' if not diffs else 'FAIL', len(diffs)))
    sys.exit(1 if diffs else 0)


if __name__ == '__main__':
    main()
