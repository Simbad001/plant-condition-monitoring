# Independent count of the DEXPI sample files with Python's ElementTree (a second parser and a second method),
# for run_dexpi_tests.js to compare with the JavaScript importer. Written 27 Dec 2026.
# Run:  python -I dexpi_check.py <file.xml> [<file.xml> ...]  -> JSON on stdout
# The files are only parsed as XML. ElementTree does not fetch external entities; files with a DTD are refused here too.
import json
import re
import sys
import xml.etree.ElementTree as ET

VALVE_RE = re.compile(r'Valve|Cock|Strainer|Filter|RuptureDisc|BurstingDisc|Breather')


def local(tag):
    return tag.split('}', 1)[-1]


def ga(el, name):
    """Value of a DEXPI generic attribute directly on el (not in sub-elements), English first."""
    vals = []
    for g in el:
        if local(g.tag) != 'GenericAttributes' or g.get('Set') == 'PlantCMAttributes':
            continue
        for a in g:
            if local(a.tag) == 'GenericAttribute' and a.get('Name') == name:
                vals.append((a.get('Language') or '', (a.get('Value') or '').strip()))
    for lang, v in vals:
        if lang.lower().startswith('en'):
            return v
    for lang, v in vals:
        if not lang:
            return v
    return vals[0][1] if vals else ''


def clean(t):
    t = re.sub(r'[\s,;>]+', '-', t.strip())
    return re.sub(r'-+', '-', t).strip('-')


def check(path):
    raw = open(path, 'rb').read()
    if b'<!ENTITY' in raw or b'<!entity' in raw:
        return {'file': path, 'error': 'DTD entity declarations refused'}
    root = ET.fromstring(raw)
    total = sum(1 for _ in root.iter())
    parent = {}
    for p in root.iter():
        for c in p:
            parent[c] = p

    def inside(el, name):
        p = parent.get(el)
        while p is not None:
            if local(p.tag) == name:
                return True
            p = parent.get(p)
        return False

    plant = [e for e in root.iter() if not inside(e, 'ShapeCatalogue') and local(e.tag) != 'ShapeCatalogue']
    by_id = {}
    for e in plant:
        if e.get('ID') and e.get('ID') not in by_id:
            by_id[e.get('ID')] = e
    main_eq = [e for e in plant if local(e.tag) == 'Equipment' and not inside(e, 'Equipment')]
    owner = {}  # any ID inside a main machine -> its tag
    tags = []
    for e in main_eq:
        tag = e.get('TagName') or ga(e, 'TagNameAssignmentClass') or (ga(e, 'TagNamePrefixAssignmentClass') + ga(e, 'TagNameSequenceNumberAssignmentClass') + ga(e, 'TagNameSuffixAssignmentClass'))
        tag = clean(tag)
        if not tag:  # same naming rule as the importer: EQ-1, EQ-2, ... in file order
            tag = 'EQ-' + str(sum(1 for x in tags if x.startswith('EQ-')) + 1)
        tags.append(tag)
        for x in e.iter():
            if x.get('ID'):
                owner[x.get('ID')] = tag
    systems = [e for e in plant if local(e.tag) == 'PipingNetworkSystem']
    comps = [e for e in plant if local(e.tag) == 'PipingComponent']
    valves = [c for c in comps if VALVE_RE.search(c.get('ComponentClass', '')) and 'FlameArrester' not in c.get('ComponentClass', '')]
    pifs = [e for e in plant if local(e.tag) == 'ProcessInstrumentationFunction']
    ilfs = [e for e in plant if local(e.tag) == 'InstrumentationLoopFunction']

    # per system: number of real line ends (machine, off-page, open, or an item of another system) and the simple from/to
    comp_sys = {}
    for si, s in enumerate(systems):
        for seg in s:
            if local(seg.tag) != 'PipingNetworkSegment':
                continue
            for c in seg:
                if c.get('ID') and (local(c.tag) in ('PipingComponent', 'PipeOffPageConnector', 'PipeConnectorSymbol', 'PropertyBreak', 'InlinePrimaryElement') or any(local(x.tag) == 'ConnectionPoints' for x in c)):
                    comp_sys[c.get('ID')] = si
    line_count = 0
    simple = []
    for si, s in enumerate(systems):
        segs = [x for x in s if local(x.tag) == 'PipingNetworkSegment']
        out_edges, firsts, lasts = {}, [], []
        for seg in segs:
            conn = next((x for x in seg if local(x.tag) == 'Connection'), None)
            f = conn.get('FromID') if conn is not None else None
            t = conn.get('ToID') if conn is not None else None
            items = [c.get('ID') for c in seg if c.get('ID') in comp_sys and c.get('ID') not in (f, t)]
            chain = [f or ('#os' + seg.get('ID'))] + items + [t or ('#oe' + seg.get('ID'))]
            for a, b in zip(chain, chain[1:]):
                out_edges.setdefault(a, set()).add(b)
            firsts.append(chain[0])
            lasts.append(chain[-1])
        ends = [x for x in dict.fromkeys(lasts) if x not in out_edges]
        real = [x for x in ends if not (x in comp_sys and comp_sys[x] == si and local(by_id[x].tag) in ('PipingComponent', 'InlinePrimaryElement'))]
        line_count += max(1, len(real)) if segs else 1
        if len(segs) == 1:
            conn = next((x for x in segs[0] if local(x.tag) == 'Connection'), None)
            if conn is not None:
                simple.append({'system': s.get('ID'), 'line_no': clean(ga(s, 'LineNumberAssignmentClass') or ga(segs[0], 'LineNumberAssignmentClass')),
                               'from': owner.get(conn.get('FromID') or '', ''), 'to': owner.get(conn.get('ToID') or '', ''),
                               'size': ga(s, 'NominalDiameterNumericalValueRepresentationAssignmentClass') or ga(segs[0], 'NominalDiameterNumericalValueRepresentationAssignmentClass')})

    # loops: one per loop element, plus one per instrument outside every loop that drives an actuating system
    in_loop = set()
    for l in ilfs:
        for a in l:
            if local(a.tag) == 'Association' and a.get('Type') == 'is a collection including':
                in_loop.add(a.get('ItemID'))
    for p in pifs:
        for a in p:
            if local(a.tag) == 'Association' and a.get('Type') == 'is a part of':
                in_loop.add(p.get('ID'))
    fulfilled = set()
    for s in plant:
        if local(s.tag) == 'ActuatingSystem':
            refs = [a for a in s.iter() if local(a.tag) == 'Association' and 'refers to' in (a.get('Type') or '')]
            if refs:
                for a in s:
                    if local(a.tag) == 'Association' and a.get('Type') == 'fulfills':
                        fulfilled.add(a.get('ItemID'))
    extra_loops = 0
    for p in pifs:
        if p.get('ID') in in_loop:
            continue
        afs = [a.get('ID') for a in p if local(a.tag) == 'ActuatingFunction']
        for fl in plant:
            if local(fl.tag) == 'InformationFlow':
                st = [a.get('ItemID') for a in fl if local(a.tag) == 'Association' and a.get('Type') == 'has logical start']
                en = [a.get('ItemID') for a in fl if local(a.tag) == 'Association' and a.get('Type') == 'has logical end']
                if p.get('ID') in st:
                    afs += [e for e in en if e in by_id and local(by_id[e].tag) == 'ActuatingFunction']
        if any(af in fulfilled for af in afs):
            extra_loops += 1
    return {'file': path, 'elements_total': total, 'equipment': len(main_eq), 'equipment_tags': tags, 'systems': len(systems), 'lines': line_count,
            'piping_components': len(comps), 'valves': len(valves), 'instruments': len(pifs), 'loops': len(ilfs), 'loops_from_signal_lines': extra_loops, 'simple_lines': simple}


if __name__ == '__main__':
    out = []
    for f in sys.argv[1:]:
        try:
            out.append(check(f))
        except ET.ParseError as e:
            out.append({'file': f, 'error': 'not well-formed: ' + str(e)})
    print(json.dumps(out, indent=1, ensure_ascii=False))
