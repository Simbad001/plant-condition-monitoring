"""Independent re-implementation of the line tracer's vector graph step (modules/pid-trace.js, traceVector), 27 Dec 2026.

Run AFTER node tests/run_trace_tests.js:
    python -I tests\\trace_check.py
It reads tests/trace_inputs.json (the exact segments, tags, dots and arrows each JS graph step received)
and tests/js_trace.json (the JS results), runs its own implementation and compares.
Written separately from the JS: plain all-pairs loops instead of spatial grids, no shared code.
Same rules, same tolerances (fractions of the drawing diagonal). Writes tests/py_trace.json. Exit code 1 if anything differs.
No packages needed (standard library only).
"""
import heapq
import json
import math
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SNAP, ARROW, DOT, LABEL, PART, BORDER, TITLE, FRAME_SHAPES, FRAME_TAGS = 0.003, 0.025, 0.008, 0.04, 0.03, 0.9, 0.4, 2, 3
INST_MAX = 0.055  # a symbol bigger than this (x D) with a valve/instrument tag is equipment
L_SMALL, L_BIG, L_CURVE, L_SHARE, L_SHARED = 0.04, 0.25, 0.006, 0.3, 0.2  # symbols drawn as loose lines
IGNORE = re.compile(r'(title|border|frame|defpoints|^dim)', re.I)


def jround(v, nd):  # JavaScript Math.round(v * 10^nd) / 10^nd
    f = 10 ** nd
    return math.floor(v * f + 0.5) / f


def seg_point(s, px, py):
    dx, dy = s['x2'] - s['x1'], s['y2'] - s['y1']
    L2 = dx * dx + dy * dy
    t = ((px - s['x1']) * dx + (py - s['y1']) * dy) / L2 if L2 > 0 else 0.0
    tc = min(1.0, max(0.0, t))
    return math.hypot(s['x1'] + tc * dx - px, s['y1'] + tc * dy - py), t


def seg_cross(a, b):
    rx, ry, sx, sy = a['x2'] - a['x1'], a['y2'] - a['y1'], b['x2'] - b['x1'], b['y2'] - b['y1']
    den = rx * sy - ry * sx
    if abs(den) <= 1e-12 * ((math.hypot(rx, ry) * math.hypot(sx, sy)) or 1):
        return None
    qx, qy = b['x1'] - a['x1'], b['y1'] - a['y1']
    t = (qx * sy - qy * sx) / den
    u = (qx * ry - qy * rx) / den
    return t, u, a['x1'] + t * rx, a['y1'] + t * ry


def gap(a, b):
    dx = max(a['minX'] - b['maxX'], 0, b['minX'] - a['maxX'])
    dy = max(a['minY'] - b['maxY'], 0, b['minY'] - a['maxY'])
    return math.hypot(dx, dy)


def in_box(b, x, y, pad):
    return b['minX'] - pad <= x <= b['maxX'] + pad and b['minY'] - pad <= y <= b['maxY'] + pad


def clip(p, b):
    t0, t1 = 0.0, 1.0
    dx, dy = p['x2'] - p['x1'], p['y2'] - p['y1']
    for P, Q in ((-dx, p['x1'] - b['minX']), (dx, b['maxX'] - p['x1']), (-dy, p['y1'] - b['minY']), (dy, b['maxY'] - p['y1'])):
        if P == 0:
            if Q < 0:
                return None
            continue
        r = Q / P
        if P < 0:
            if r > t1:
                return None
            t0 = max(t0, r)
        else:
            if r < t0:
                return None
            t1 = min(t1, r)
    return t0, t1


class UF:
    def __init__(self, n):
        self.p = list(range(n))

    def f(self, a):
        while self.p[a] != a:
            self.p[a] = self.p[self.p[a]]
            a = self.p[a]
        return a

    def u(self, a, b):
        a, b = self.f(a), self.f(b)
        if a != b:
            if a < b:
                self.p[b] = a
            else:
                self.p[a] = b


def loose_shapes(S, tol, D):
    """Symbols drawn as loose lines: open solid lines on a small closed loop (box <= L_SMALL x D) are an outline;
    bigger loops (<= L_BIG x D) only if >= L_SHARE of their length is curve pieces and <= L_SHARED runs along loops
    found before. Lines >= 80 % on loops join the outline; short strokes fully inside an outline box join it too.
    Written from the rule description with plain loops (no grids)."""
    idx = [i for i, s in enumerate(S) if (s['shape'] is None or s['openCurve']) and not s['dead'] and not s['dashed']
           and math.hypot(s['x2'] - s['x1'], s['y2'] - s['y1']) > 1e-9 * D]
    if len(idx) < 3 or len(idx) > 60000:
        return 0
    cuts = {}
    for j in idx:
        s = S[j]
        for ex, ey in ((s['x1'], s['y1']), (s['x2'], s['y2'])):
            for i in idx:
                if i == j:
                    continue
                h = S[i]
                L = math.hypot(h['x2'] - h['x1'], h['y2'] - h['y1'])
                d, t = seg_point(h, ex, ey)
                if d <= tol and t * L > tol and (1 - t) * L > tol:
                    cuts.setdefault(i, []).append(t)
    pcs = []
    for i in idx:
        s = S[i]
        ts = [0] + sorted(cuts.get(i, [])) + [1]
        for k in range(len(ts) - 1):
            if ts[k + 1] - ts[k] > 1e-9:
                dx, dy = s['x2'] - s['x1'], s['y2'] - s['y1']
                pcs.append((s['x1'] + ts[k] * dx, s['y1'] + ts[k] * dy, s['x1'] + ts[k + 1] * dx, s['y1'] + ts[k + 1] * dy, i))
    q = max(tol, 1e-12)
    nodes = []

    def node(x, y):
        best, bd = -1, math.inf
        for n, (nx, ny) in enumerate(nodes):
            d = math.hypot(nx - x, ny - y)
            if d <= q and d < bd:
                best, bd = n, d
        if best >= 0:
            return best
        nodes.append((x, y))
        return len(nodes) - 1
    edges = []
    for x1, y1, x2, y2, i in pcs:
        a, b = node(x1, y1), node(x2, y2)
        if a != b:
            edges.append({'a': a, 'b': b, 'len': math.hypot(x2 - x1, y2 - y1), 'src': i, 'on': False})
    adj = [[] for _ in nodes]
    for k, e in enumerate(edges):
        adj[e['a']].append(k)
        adj[e['b']].append(k)
    small, big, cp = L_SMALL * D, L_BIG * D, L_CURVE * D
    for e in edges:
        e['curve'] = e['len'] <= cp or S[e['src']]['openCurve']
    for nd, ks in enumerate(adj):
        if len(ks) != 2:
            continue
        v = []
        for k in ks:
            e = edges[k]
            o = e['b'] if e['a'] == nd else e['a']
            v.append(((nodes[o][0] - nodes[nd][0]) / e['len'], (nodes[o][1] - nodes[nd][1]) / e['len']))
        turn = 180 - math.acos(max(-1, min(1, v[0][0] * v[1][0] + v[0][1] * v[1][1]))) * 180 / math.pi
        if 3 <= turn <= 35 and edges[ks[0]]['len'] <= 4 * cp and edges[ks[1]]['len'] <= 4 * cp:
            edges[ks[0]]['curve'] = edges[ks[1]]['curve'] = True

    def loop_of(k, lim):
        e = edges[k]
        ax, ay = nodes[e['a']]
        box = {'minX': ax - lim, 'maxX': ax + lim, 'minY': ay - lim, 'maxY': ay + lim}
        dist, prev, h = {e['b']: 0}, {}, [(0, e['b'])]
        while h:
            d, u = heapq.heappop(h)
            if d > dist[u]:
                continue
            if u == e['a']:
                break
            if d > 4 * lim:
                return None
            for ek in adj[u]:
                if ek == k:
                    continue
                f = edges[ek]
                v = f['b'] if f['a'] == u else f['a']
                if not in_box(box, nodes[v][0], nodes[v][1], 0):
                    continue
                nd = d + f['len']
                if v not in dist or nd < dist[v]:
                    dist[v] = nd; prev[v] = ek; heapq.heappush(h, (nd, v))
        if e['a'] not in dist:
            return None
        loop, v = [k], e['a']
        while v != e['b']:
            ek = prev[v]; loop.append(ek); f = edges[ek]
            v = f['b'] if f['a'] == v else f['a']
        pts = [nodes[n] for ek in loop for n in (edges[ek]['a'], edges[ek]['b'])]
        tot = sum(edges[ek]['len'] for ek in loop)
        cur = sum(edges[ek]['len'] for ek in loop if edges[ek]['curve'])
        sh = sum(edges[ek]['len'] for ek in loop if edges[ek]['on'])
        side = max(max(p[0] for p in pts) - min(p[0] for p in pts), max(p[1] for p in pts) - min(p[1] for p in pts))
        return loop, side, (cur / tot if tot else 0), (sh / tot if tot else 0)
    found = False
    for k, e in enumerate(edges):
        if e['on'] or e['len'] > small:
            continue
        r = loop_of(k, small)
        if r and r[1] <= small:
            for ek in r[0]:
                edges[ek]['on'] = True
            found = True
    for k, e in enumerate(edges):
        if e['on'] or not e['curve']:
            continue
        r = loop_of(k, big)
        if r and r[1] <= big and r[2] >= L_SHARE and r[3] <= L_SHARED:
            for ek in r[0]:
                edges[ek]['on'] = True
            found = True
    if not found:
        return 0
    uf = UF(len(nodes))
    for e in edges:
        if e['on']:
            uf.u(e['a'], e['b'])
    onlen = {}
    for e in edges:
        if e['on']:
            onlen[e['src']] = onlen.get(e['src'], 0) + e['len']
    root = {}
    for e in edges:
        if e['on'] and e['src'] not in root:
            s = S[e['src']]
            if onlen[e['src']] >= 0.8 * math.hypot(s['x2'] - s['x1'], s['y2'] - s['y1']):
                root[e['src']] = uf.f(e['a'])
    boxes = {}
    for i, r in root.items():
        s = S[i]
        b = boxes.setdefault(r, {'minX': math.inf, 'minY': math.inf, 'maxX': -math.inf, 'maxY': -math.inf})
        b['minX'] = min(b['minX'], s['x1'], s['x2']); b['maxX'] = max(b['maxX'], s['x1'], s['x2'])
        b['minY'] = min(b['minY'], s['y1'], s['y2']); b['maxY'] = max(b['maxY'], s['y1'], s['y2'])
    n = 0
    for i, r in root.items():
        S[i]['shape'] = 'L%d' % r
        n += 1
    roots = sorted(r for r, b in boxes.items() if max(b['maxX'] - b['minX'], b['maxY'] - b['minY']) <= big)
    for i in idx:
        s = S[i]
        if s['shape'] is not None and not (s['openCurve'] and not str(s['shape']).startswith('L')):
            continue
        best, ba = -1, math.inf
        for r in roots:
            b = boxes[r]
            m = min(tol, 0.1 * min(b['maxX'] - b['minX'], b['maxY'] - b['minY']))
            bb = {'minX': b['minX'] + m, 'minY': b['minY'] + m, 'maxX': b['maxX'] - m, 'maxY': b['maxY'] - m}
            if in_box(bb, s['x1'], s['y1'], 0) and in_box(bb, s['x2'], s['y2'], 0):
                a = (b['maxX'] - b['minX']) * (b['maxY'] - b['minY'])
                if a < ba:
                    ba, best = a, r
        if best >= 0:
            s['shape'] = 'L%d' % best
            n += 1
    return n


def trace(case):
    o = case['opts']
    ign = IGNORE if 'ignoreLayers' not in o else None
    S = []
    for s in case['segments']:
        if ign and s.get('layer') and ign.search(s['layer']):
            continue
        S.append({'x1': s['x1'], 'y1': s['y1'], 'x2': s['x2'], 'y2': s['y2'], 'shape': s.get('shape'), 'filled': bool(s.get('filled')),
                  'stroked': (not s.get('filled')) if 'stroked' not in s else bool(s['stroked']), 'dashed': bool(s.get('dashed')), 'circle': s.get('circle'), 'openCurve': bool(s.get('openCurve')), 'dead': False})
    dots = [{'x': d['x'], 'y': d['y'], 'r': abs(d.get('r') or 0)} for d in o.get('dots', [])]
    xs = [v for s in S for v in (s['x1'], s['x2'])] + [d['x'] for d in dots]
    ys = [v for s in S for v in (s['y1'], s['y2'])] + [d['y'] for d in dots]
    if not S:
        return {'lines': [], 'unconnected': [], 'stats': {'t_junctions': 0, 'crossings_joined': 0, 'crossings_ignored': 0, 'arrows': 0, 'arrows_used': 0, 'dots': 0, 'symbols': 0}}
    minX, maxX, minY, maxY = min(xs), max(xs), min(ys), max(ys)
    W, H = maxX - minX, maxY - minY
    D = math.hypot(W, H) or 1
    tol = o['snapTol'] if isinstance(o.get('snapTol'), (int, float)) else SNAP * D
    sig = max(tol, o['signalTol'] if isinstance(o.get('signalTol'), (int, float)) else tol)
    amax, dmax, ldist, plen = ARROW * D, DOT * D, LABEL * D, PART * D
    cscale = o['confScale'] if isinstance(o.get('confScale'), (int, float)) else 1
    loose_shapes(S, tol, D)
    T = []
    for i, t in enumerate(case['tags']):
        w, h = abs(t.get('w') or 0), abs(t.get('h') or 0)
        T.append({'i': i, 'tag': t['tag'].strip().upper(), 'type': t['type'], 'cls': t['cls'], 'x': t['x'], 'y': t['y'], 'w': w, 'h': h,
                  'alt': t.get('alt') or t['cls'], 'box': {'minX': t['x'] - w / 2, 'maxX': t['x'] + w / 2, 'minY': t['y'] - h / 2, 'maxY': t['y'] + h / 2}, 'ignored': False})
    st = {'t_junctions': 0, 'crossings_joined': 0, 'crossings_ignored': 0, 'arrows_used': 0}

    # shapes
    shapes, smap = [], {}
    for i, s in enumerate(S):
        if s['shape'] is None:
            continue
        sh = smap.get(s['shape'])
        if sh is None:
            sh = {'segs': [], 'minX': math.inf, 'minY': math.inf, 'maxX': -math.inf, 'maxY': -math.inf, 'filled': False, 'stroked': False, 'circleOnly': True, 'circle': None, 'kind': 'symbol'}
            smap[s['shape']] = sh
            shapes.append(sh)
        sh['segs'].append(i)
        sh['minX'] = min(sh['minX'], s['x1'], s['x2']); sh['maxX'] = max(sh['maxX'], s['x1'], s['x2'])
        sh['minY'] = min(sh['minY'], s['y1'], s['y2']); sh['maxY'] = max(sh['maxY'], s['y1'], s['y2'])
        sh['filled'] |= s['filled']; sh['stroked'] |= s['stroked']
        if s['circle']:
            sh['circle'] = s['circle']
        else:
            sh['circleOnly'] = False
    q = tol * 0.1
    for sh in shapes:
        keys = {}
        for i in sh['segs']:
            s = S[i]
            for p in ((s['x1'], s['y1']), (s['x2'], s['y2'])):
                k = (math.floor(p[0] / q + 0.5), math.floor(p[1] / q + 0.5))
                keys.setdefault(k, p)
        sh['verts'] = list(keys.values())
        sh['w'], sh['h'] = sh['maxX'] - sh['minX'], sh['maxY'] - sh['minY']
    for sh in shapes:
        big, small = max(sh['w'], sh['h']), min(sh['w'], sh['h'])
        if (sh['circleOnly'] and sh['circle'] and 2 * abs(sh['circle'][2]) <= dmax) or (sh['filled'] and big <= dmax and len(sh['verts']) >= 5 and big <= 1.6 * max(small, 1e-12)):
            sh['kind'] = 'dot'
            dots.append({'x': (sh['minX'] + sh['maxX']) / 2, 'y': (sh['minY'] + sh['maxY']) / 2, 'r': big / 2})
    arrows = []
    tri = [sh for sh in shapes if sh['kind'] == 'symbol' and len(sh['verts']) == 3]
    for sh in tri:
        if max(sh['w'], sh['h']) > amax or not sh['filled']:
            continue
        v = sh['verts']
        L = [math.hypot(v[1][0] - v[2][0], v[1][1] - v[2][1]), math.hypot(v[0][0] - v[2][0], v[0][1] - v[2][1]), math.hypot(v[0][0] - v[1][0], v[0][1] - v[1][1])]
        order = sorted(range(3), key=lambda k: (L[k], k))
        if L[order[0]] > 0.92 * L[order[1]]:
            continue
        tip, b1, b2 = v[order[0]], v[(order[0] + 1) % 3], v[(order[0] + 2) % 3]
        if any(o2 is not sh and any(math.hypot(p[0] - tip[0], p[1] - tip[1]) <= tol for p in o2['verts']) for o2 in tri):
            continue
        bx, by = (b1[0] + b2[0]) / 2, (b1[1] + b2[1]) / 2
        ln = math.hypot(tip[0] - bx, tip[1] - by) or 1
        sh['kind'] = 'arrow'
        arrows.append({'x': (v[0][0] + v[1][0] + v[2][0]) / 3, 'y': (v[0][1] + v[1][1] + v[2][1]) / 3, 'dx': (tip[0] - bx) / ln, 'dy': (tip[1] - by) / ln, 'size': max(sh['w'], sh['h'])})
    for a in o.get('arrows', []):
        ln = math.hypot(a['dx'], a['dy']) or 1
        arrows.append({'x': a['x'], 'y': a['y'], 'dx': a['dx'] / ln, 'dy': a['dy'] / ln, 'size': a.get('size') or amax / 2})
    for sh in shapes:
        if sh['kind'] == 'symbol' and sh['filled'] and not sh['stroked'] and max(sh['w'], sh['h']) > 0.1 * D:
            sh['kind'] = 'fill'

    def live():
        return [sh for sh in shapes if sh['kind'] == 'symbol']
    border = None
    cand = None
    for sh in live():
        if sh['w'] >= BORDER * W and sh['h'] >= BORDER * H and (cand is None or sh['w'] * sh['h'] > cand['w'] * cand['h']):
            cand = sh
    if cand:
        cand['kind'] = 'border'
        border = {k: cand[k] for k in ('minX', 'minY', 'maxX', 'maxY')}
    else:
        side = {'B': 0, 'T': 0, 'L': 0, 'R': 0}
        on = []
        for i, s in enumerate(S):
            if s['shape'] is not None:
                continue
            ln = math.hypot(s['x2'] - s['x1'], s['y2'] - s['y1'])
            if abs(s['y2'] - s['y1']) <= tol:
                if abs(s['y1'] - minY) <= tol and abs(s['y2'] - minY) <= tol:
                    side['B'] += ln; on.append(i)
                elif abs(s['y1'] - maxY) <= tol and abs(s['y2'] - maxY) <= tol:
                    side['T'] += ln; on.append(i)
            elif abs(s['x2'] - s['x1']) <= tol:
                if abs(s['x1'] - minX) <= tol and abs(s['x2'] - minX) <= tol:
                    side['L'] += ln; on.append(i)
                elif abs(s['x1'] - maxX) <= tol and abs(s['x2'] - maxX) <= tol:
                    side['R'] += ln; on.append(i)
        cov = (side['B'] >= 0.5 * W) + (side['T'] >= 0.5 * W) + (side['L'] >= 0.5 * H) + (side['R'] >= 0.5 * H)
        if cov >= 3 and W > 0 and H > 0:
            border = {'minX': minX, 'minY': minY, 'maxX': maxX, 'maxY': maxY}
            for i in on:
                S[i]['dead'] = True
    regions = []
    if border:
        m = max(2 * tol, 0.01 * D)
        barea = (border['maxX'] - border['minX']) * (border['maxY'] - border['minY'])
        Ls, used = live(), []
        for seed in Ls:
            if any(seed is u for u in used):
                continue
            if not (abs(seed['minX'] - border['minX']) <= m or abs(seed['maxX'] - border['maxX']) <= m or abs(seed['minY'] - border['minY']) <= m or abs(seed['maxY'] - border['maxY']) <= m):
                continue
            group = [seed]; used.append(seed)
            k = 0
            while k < len(group):
                for o2 in Ls:
                    if not any(o2 is u for u in used) and gap(o2, group[k]) <= tol:
                        used.append(o2); group.append(o2)
                k += 1
            reg = {'minX': min(g['minX'] for g in group), 'minY': min(g['minY'] for g in group), 'maxX': max(g['maxX'] for g in group), 'maxY': max(g['maxY'] for g in group)}
            if (reg['maxX'] - reg['minX']) * (reg['maxY'] - reg['minY']) <= TITLE * barea:
                regions.append(reg)
                for g in group:
                    g['kind'] = 'title'
        if regions:
            def inside(x, y):
                return any(in_box(r, x, y, tol) for r in regions)
            for sh in shapes:
                if sh['kind'] in ('symbol', 'dot', 'arrow') and inside(sh['minX'], sh['minY']) and inside(sh['maxX'], sh['maxY']):
                    sh['kind'] = 'title'
            for s in S:
                if s['shape'] is None and inside(s['x1'], s['y1']) and inside(s['x2'], s['y2']):
                    s['dead'] = True
            dots = [d for d in dots if not inside(d['x'], d['y'])]
            arrows = [a for a in arrows if not inside(a['x'], a['y'])]
            for t in T:
                if inside(t['x'], t['y']):
                    t['ignored'] = True
    Ls = live()
    for a in Ls:
        n_in = sum(1 for b in Ls if b is not a and b['w'] * b['h'] < a['w'] * a['h'] and b['minX'] >= a['minX'] - tol and b['maxX'] <= a['maxX'] + tol and b['minY'] >= a['minY'] - tol and b['maxY'] <= a['maxY'] + tol)
        t_in = sum(1 for t in T if not t['ignored'] and t['type'] == 'tag' and a['minX'] < t['x'] < a['maxX'] and a['minY'] < t['y'] < a['maxY'])
        a['frame'] = n_in >= FRAME_SHAPES or t_in >= FRAME_TAGS
    for a in Ls:
        if a['frame']:
            a['kind'] = 'frame'
    Ls = live()
    uf = UF(len(Ls))
    for k in range(len(Ls)):
        for j in range(k + 1, len(Ls)):
            if gap(Ls[k], Ls[j]) <= tol:
                uf.u(k, j)
    syms, byroot = [], {}
    for k, sh in enumerate(Ls):
        r = uf.f(k)
        if r not in byroot:
            byroot[r] = {'id': len(syms), 'minX': math.inf, 'minY': math.inf, 'maxX': -math.inf, 'maxY': -math.inf, 'tags': [], 'tag': '', 'how': '', 'cls': 'untagged', 'virtual': False}
            syms.append(byroot[r])
        sy = byroot[r]
        sy['minX'] = min(sy['minX'], sh['minX']); sy['minY'] = min(sy['minY'], sh['minY']); sy['maxX'] = max(sy['maxX'], sh['maxX']); sy['maxY'] = max(sy['maxY'], sh['maxY'])
    for sy in syms:
        sy['area'] = (sy['maxX'] - sy['minX']) * (sy['maxY'] - sy['minY'])
    for t in T:
        if t['ignored'] or t['type'] != 'tag':
            continue
        best, how, bd = -1, '', math.inf
        for sy in syms:
            if sy['virtual']:
                continue
            if sy['minX'] <= t['x'] <= sy['maxX'] and sy['minY'] <= t['y'] <= sy['maxY'] and (best < 0 or how != 'inside' or sy['area'] < syms[best]['area']):
                best, how, bd = sy['id'], 'inside', 0
        if best < 0:
            for sy in syms:
                if sy['virtual']:
                    continue
                d = gap(t['box'], sy)
                if d <= ldist and (d < bd or (d == bd and sy['area'] < syms[best]['area'])):
                    best, bd, how = sy['id'], d, 'near'
        if best < 0:
            pad = 0.5 * (t['h'] or tol)
            sy = {'id': len(syms), 'minX': t['box']['minX'] - pad, 'minY': t['box']['minY'] - pad, 'maxX': t['box']['maxX'] + pad, 'maxY': t['box']['maxY'] + pad, 'tags': [], 'tag': '', 'how': '', 'cls': 'untagged', 'virtual': True}
            sy['area'] = (sy['maxX'] - sy['minX']) * (sy['maxY'] - sy['minY'])
            syms.append(sy)
            best, how, bd = sy['id'], 'text only', 0
        syms[best]['tags'].append({'tag': t['tag'], 'how': how, 'd': bd, 'cls': t['cls'], 'alt': t['alt'], 'i': t['i']})
    rank = {'inside': 0, 'near': 1}
    for sy in syms:
        if sy['tags']:
            p = sorted(sy['tags'], key=lambda a: (rank.get(a['how'], 2), a['d'], a['i']))[0]
            sy['tag'], sy['how'], sy['cls'], sy['dist'] = p['tag'], p['how'], p['cls'], p['d']
            size = max(sy['maxX'] - sy['minX'], sy['maxY'] - sy['minY'])
            if not sy['virtual'] and sy['cls'] != 'equipment' and size > INST_MAX * D:  # big drawn symbol: equipment
                sy['cls'] = 'equipment'
            elif sy['cls'] == 'equipment' and p['alt'] not in (None, '', 'equipment') and size <= INST_MAX * D:  # small: inline item
                sy['cls'] = p['alt']

    # pipes
    tboxes = [(t['box'], max(0.25 * t['h'], tol)) for t in T] + [({'minX': b['x'] - b['w'] / 2, 'maxX': b['x'] + b['w'] / 2, 'minY': b['y'] - b['h'] / 2, 'maxY': b['y'] + b['h'] / 2}, max(0.25 * b['h'], tol)) for b in o.get('textBoxes', [])]
    pipes = []
    for i, s in enumerate(S):
        if s['dead'] or s['shape'] is not None:
            continue
        ln = math.hypot(s['x2'] - s['x1'], s['y2'] - s['y1'])
        if ln <= 1e-9 * D:
            continue
        if any(in_box(b, s['x1'], s['y1'], pd) and in_box(b, s['x2'], s['y2'], pd) for b, pd in tboxes):
            continue
        pipes.append({'x1': s['x1'], 'y1': s['y1'], 'x2': s['x2'], 'y2': s['y2'], 'len': ln, 'layer': 'signal' if s['dashed'] else 'process', 'leg': False})
    legmax = 0.8 * amax
    for ia, a in enumerate(pipes):
        if a['leg'] or a['len'] > legmax:
            continue
        for tip_end in (0, 1):
            if a['leg']:
                break
            P = (a['x2'], a['y2']) if tip_end else (a['x1'], a['y1'])
            Fa = (a['x1'], a['y1']) if tip_end else (a['x2'], a['y2'])
            for ib, b in enumerate(pipes):
                if ib == ia or b['leg'] or b['len'] > legmax or b['layer'] != a['layer']:
                    continue
                if seg_point(b, P[0], P[1])[0] > tol:
                    continue
                if math.hypot(b['x1'] - P[0], b['y1'] - P[1]) <= tol:
                    Fb = (b['x2'], b['y2'])
                elif math.hypot(b['x2'] - P[0], b['y2'] - P[1]) <= tol:
                    Fb = (b['x1'], b['y1'])
                else:
                    continue
                ua, ub = (Fa[0] - P[0], Fa[1] - P[1]), (Fb[0] - P[0], Fb[1] - P[1])
                la, lb = math.hypot(*ua), math.hypot(*ub)
                if la == 0 or lb == 0:
                    continue
                ang = math.degrees(math.acos(max(-1, min(1, (ua[0] * ub[0] + ua[1] * ub[1]) / (la * lb)))))
                if ang < 20 or ang > 120:
                    continue
                bx, by = ua[0] / la + ub[0] / lb, ua[1] / la + ub[1] / lb
                bl = math.hypot(bx, by)
                if bl <= 1e-12:
                    continue
                host = None
                for k, h in enumerate(pipes):
                    if k in (ia, ib) or h['leg'] or h['len'] <= max(la, lb) or h['layer'] != a['layer'] or seg_point(h, P[0], P[1])[0] > tol:
                        continue
                    if abs(((h['x2'] - h['x1']) * bx + (h['y2'] - h['y1']) * by) / (h['len'] * bl)) >= 0.9:
                        host = k
                        break
                if host is None:
                    continue
                if any(k not in (ia, ib) and seg_point(pipes[k], F[0], F[1])[0] <= tol for F in (Fa, Fb) for k in range(len(pipes))):
                    continue
                h = pipes[host]
                nx, ny = -(h['y2'] - h['y1']) / h['len'], (h['x2'] - h['x1']) / h['len']
                sa = (Fa[0] - P[0]) * nx + (Fa[1] - P[1]) * ny
                sb = (Fb[0] - P[0]) * nx + (Fb[1] - P[1]) * ny
                if sa * sb >= 0 or abs(abs(sa) - abs(sb)) > 0.35 * max(la, lb):
                    continue
                a['leg'] = b['leg'] = True
                arrows.append({'x': P[0], 'y': P[1], 'dx': -bx / bl, 'dy': -by / bl, 'size': max(la, lb)})
                break
    pipes = [p for p in pipes if not p['leg']]
    real = [sy for sy in syms if not sy['virtual']]
    out = []
    for p in pipes:
        iv = []
        for sy in real:
            sh = min(tol, 0.25 * min(sy['maxX'] - sy['minX'], sy['maxY'] - sy['minY']))
            c = clip(p, {'minX': sy['minX'] + sh, 'minY': sy['minY'] + sh, 'maxX': sy['maxX'] - sh, 'maxY': sy['maxY'] - sh})
            if c and (c[1] - c[0]) * p['len'] > tol:
                iv.append(c)
        if not iv:
            out.append(p)
            continue
        iv.sort()
        keep, t = [], 0.0
        for c in iv:
            if c[0] > t:
                keep.append((t, c[0]))
            t = max(t, c[1])
        if t < 1:
            keep.append((t, 1.0))
        for a0, b0 in keep:
            if (b0 - a0) * p['len'] <= 0.5 * tol:
                continue
            dx, dy = p['x2'] - p['x1'], p['y2'] - p['y1']
            out.append({'x1': p['x1'] + a0 * dx, 'y1': p['y1'] + a0 * dy, 'x2': p['x1'] + b0 * dx, 'y2': p['y1'] + b0 * dy, 'len': (b0 - a0) * p['len'], 'layer': p['layer']})
    pipes = out
    splits = [[] for _ in pipes]
    for j, p in enumerate(pipes):
        for E in ((p['x1'], p['y1']), (p['x2'], p['y2'])):
            for i, h in enumerate(pipes):
                if i == j or h['layer'] != p['layer']:
                    continue
                d, t = seg_point(h, E[0], E[1])
                if d <= tol and t * h['len'] > tol and (1 - t) * h['len'] > tol:
                    splits[i].append(t); st['t_junctions'] += 1
    for i, a in enumerate(pipes):
        for j in range(i + 1, len(pipes)):
            b = pipes[j]
            if b['layer'] != a['layer']:
                continue
            c = seg_cross(a, b)
            if not c:
                continue
            t, u, cx, cy = c
            if not (t * a['len'] > tol and (1 - t) * a['len'] > tol and u * b['len'] > tol and (1 - u) * b['len'] > tol):
                continue
            if any(math.hypot(d['x'] - cx, d['y'] - cy) <= d['r'] + tol for d in dots):
                splits[i].append(t); splits[j].append(u); st['crossings_joined'] += 1
            else:
                st['crossings_ignored'] += 1
    pieces = []
    for i, p in enumerate(pipes):
        ts = [0.0] + sorted(splits[i]) + [1.0]
        dx, dy = p['x2'] - p['x1'], p['y2'] - p['y1']
        for k in range(len(ts) - 1):
            if (ts[k + 1] - ts[k]) * p['len'] <= 1e-9 * D:
                continue
            pieces.append({'x1': p['x1'] + ts[k] * dx, 'y1': p['y1'] + ts[k] * dy, 'x2': p['x1'] + ts[k + 1] * dx, 'y2': p['y1'] + ts[k + 1] * dy, 'len': (ts[k + 1] - ts[k]) * p['len'], 'layer': p['layer']})
    pts = []
    for p in pieces:
        pts.append((p['x1'], p['y1'], p['layer'])); pts.append((p['x2'], p['y2'], p['layer']))
    ufp = UF(len(pts))
    for k in range(len(pts)):
        for j in range(k + 1, len(pts)):
            if pts[j][2] == pts[k][2] and math.hypot(pts[j][0] - pts[k][0], pts[j][1] - pts[k][1]) <= tol:
                ufp.u(k, j)
    node_of, nodes, rn = [0] * len(pts), [], {}
    for k, p in enumerate(pts):
        r = ufp.f(k)
        if r not in rn:
            rn[r] = len(nodes)
            nodes.append({'id': len(nodes), 'sx': 0.0, 'sy': 0.0, 'c': 0, 'layer': p[2], 'edges': [], 'sym': -1})
        n = nodes[rn[r]]
        node_of[k] = n['id']; n['sx'] += p[0]; n['sy'] += p[1]; n['c'] += 1
    for n in nodes:
        n['x'], n['y'] = n['sx'] / n['c'], n['sy'] / n['c']
    edges = []
    for k, p in enumerate(pieces):
        a, b = node_of[2 * k], node_of[2 * k + 1]
        if a == b:
            continue
        e = {'id': len(edges), 'a': a, 'b': b, 'len': p['len'], 'dx': (p['x2'] - p['x1']) / p['len'], 'dy': (p['y2'] - p['y1']) / p['len'], 'layer': p['layer'], 'votes': [], 'dead': False,
             'x1': p['x1'], 'y1': p['y1'], 'x2': p['x2'], 'y2': p['y2']}
        edges.append(e); nodes[a]['edges'].append(e['id']); nodes[b]['edges'].append(e['id'])
    for n in nodes:
        lt = sig if n['layer'] == 'signal' else tol
        best = -1
        for sy in syms:
            if in_box(sy, n['x'], n['y'], lt) and (best < 0 or sy['area'] < syms[best]['area']):
                best = sy['id']
        n['sym'] = best
    for ar in arrows:
        rad = max(tol, 0.6 * ar['size'])
        best, bd = None, math.inf
        for e in edges:
            d = seg_point(e, ar['x'], ar['y'])[0]
            if d <= rad and abs(e['dx'] * ar['dx'] + e['dy'] * ar['dy']) >= 0.85 and d < bd:
                bd, best = d, e
        if best:
            best['votes'].append(1 if best['dx'] * ar['dx'] + best['dy'] * ar['dy'] > 0 else -1); st['arrows_used'] += 1
    # parts
    ufe = UF(len(nodes))
    for e in edges:
        ufe.u(e['a'], e['b'])
    comps = {}
    for n in nodes:
        if n['edges']:
            comps.setdefault(ufe.f(n['id']), {'nodes': [], 'len': 0.0, 'layer': n['layer']})['nodes'].append(n['id'])
    for e in edges:
        comps[ufe.f(e['a'])]['len'] += e['len']
    acount = {}
    for n in nodes:
        if n['sym'] >= 0 and n['edges'] and n['layer'] == 'process':
            acount[n['sym']] = acount.get(n['sym'], 0) + 1
    for c in comps.values():
        if c['layer'] != 'process' or c['len'] > plen:
            continue
        ss = []
        for nid in c['nodes']:
            s0 = nodes[nid]['sym']
            if s0 >= 0 and s0 not in ss:
                ss.append(s0)
        if len(ss) != 2:
            continue
        u = next((s0 for s0 in ss if syms[s0]['cls'] == 'untagged' and acount.get(s0) == sum(1 for nid in c['nodes'] if nodes[nid]['sym'] == s0)), None)
        if u is None:
            continue
        for nid in c['nodes']:
            for eid in nodes[nid]['edges']:
                edges[eid]['dead'] = True
        syms[u]['partOf'] = next(s0 for s0 in ss if s0 != u)
    for n in nodes:
        n['edges'] = [eid for eid in n['edges'] if not edges[eid]['dead']]
        k = 0
        while n['sym'] >= 0 and 'partOf' in syms[n['sym']] and k < 10:
            n['sym'] = syms[n['sym']]['partOf']; k += 1
    attach = {'process': {}, 'signal': {}}
    for n in nodes:
        if n['sym'] >= 0 and n['edges']:
            attach[n['layer']].setdefault(n['sym'], []).append(n['id'])

    def role(layer, s0):
        if layer == 'signal':
            return 'T'
        cnt = len(attach['process'].get(s0, []))
        c = syms[s0]['cls']
        if c == 'equipment':
            return 'T'
        if c == 'untagged':
            return 'P' if cnt >= 2 else 'T'
        return 'P' if cnt >= 2 else 'B'

    def name(s0):
        return syms[s0]['tag'] or '(untagged symbol)'
    run_of = [-1] * len(nodes)
    runs = []
    for n0 in nodes:
        if run_of[n0['id']] >= 0 or not n0['edges']:
            continue
        run = {'id': len(runs), 'layer': n0['layer'], 'nodes': [], 'terms': [], 'tn': {}, 'branches': [], 'bn': {}, 'open': []}
        queue = [n0['id']]; run_of[n0['id']] = run['id']
        qi = 0
        while qi < len(queue):
            nid = queue[qi]; qi += 1
            n = nodes[nid]
            run['nodes'].append(nid)
            if n['sym'] >= 0:
                r = role(run['layer'], n['sym'])
                if r == 'T':
                    if n['sym'] not in run['tn']:
                        run['tn'][n['sym']] = []; run['terms'].append(n['sym'])
                    run['tn'][n['sym']].append(nid)
                elif r == 'B':
                    if n['sym'] not in run['branches']:
                        run['branches'].append(n['sym']); run['bn'][n['sym']] = nid
                else:
                    for m2 in attach[run['layer']].get(n['sym'], []):
                        if run_of[m2] < 0:
                            run_of[m2] = run['id']; queue.append(m2)
            elif len(n['edges']) == 1:
                run['open'].append(nid)
            for eid in n['edges']:
                e = edges[eid]
                m2 = e['b'] if e['a'] == nid else e['a']
                if run_of[m2] < 0:
                    run_of[m2] = run['id']; queue.append(m2)
        runs.append(run)

    def dijkstra(run, sources):
        dist, prev, h = {}, {}, []
        for s0 in sources:
            dist[s0] = 0.0; prev[s0] = None; heapq.heappush(h, (0.0, s0))
        while h:
            d, u = heapq.heappop(h)
            if d > dist[u]:
                continue
            n = nodes[u]
            steps = [(edges[eid]['b'] if edges[eid]['a'] == u else edges[eid]['a'], d + edges[eid]['len'], (u, eid, -1)) for eid in n['edges']]
            if n['sym'] >= 0 and role(run['layer'], n['sym']) == 'P':
                steps += [(v, d, (u, -1, n['sym'])) for v in attach[run['layer']].get(n['sym'], []) if v != u]
            for v, nd, stp in steps:
                if run_of[v] != run['id']:
                    continue
                if v not in dist or nd < dist[v]:
                    dist[v] = nd; prev[v] = stp; heapq.heappush(h, (nd, v))
        return dist, prev

    def path_to(prev, target):
        steps, v = [], target
        while prev.get(v):
            u, eid, via = prev[v]
            steps.append((u, eid, via, v)); v = u
        steps.reverse()
        return v, steps

    def describe(start, steps):
        via, on, eon, fwd, back = [], [start], set(), 0, 0
        for u, eid, vs, v in steps:
            on.append(v)
            if vs >= 0:
                if vs not in via:
                    via.append(vs)
                continue
            e = edges[eid]
            sg = 1 if e['a'] == u else -1
            eon.add(eid)
            for vote in e['votes']:
                if vote * sg > 0:
                    fwd += 1
                else:
                    back += 1
        return via, on, eon, fwd, back

    def pen(s0):
        sy = syms[s0]
        if not sy['tag']:
            return 0.2
        return 0 if sy['how'] == 'inside' else 0.1 if sy['how'] == 'near' else 0.15
    lines, uncon = [], []
    for run in runs:
        props = []
        terms = sorted(run['terms'], key=lambda s0: (0 if syms[s0]['tag'] else 1, syms[s0]['tag'], s0))
        run_arrows = sum(len(edges[eid]['votes']) for nid in run['nodes'] for eid in nodes[nid]['edges'] if edges[eid]['a'] == nid)
        if len(terms) >= 2:
            for i in range(len(terms)):
                for j in range(i + 1, len(terms)):
                    A, B = terms[i], terms[j]
                    if not syms[A]['tag'] and not syms[B]['tag']:
                        continue
                    dist, prev = dijkstra(run, run['tn'][A])
                    tg = sorted([v for v in run['tn'][B] if v in dist], key=lambda v: (dist[v], v))
                    if not tg:
                        continue
                    start, steps = path_to(prev, tg[0])
                    via, on, eon, fwd, back = describe(start, steps)
                    fr, to, flow = A, B, 'unknown'
                    conf = 0.9 - pen(A) - pen(B)
                    if fwd and back:
                        if len(terms) >= 3:
                            continue
                        conf -= 0.1
                    elif back:
                        fr, to, flow, via = B, A, 'forward', via[::-1]
                    elif fwd:
                        flow = 'forward'
                    if len(terms) >= 3 and not fwd and not back:
                        conf -= 0.15
                    if flow == 'unknown' and syms[fr]['tag'] and syms[to]['tag'] and syms[to]['tag'] < syms[fr]['tag']:
                        fr, to, via = to, fr, via[::-1]
                    props.append({'from': fr, 'to': to, 'via': via, 'flow': flow, 'conf': conf, 'on': on, 'eon': eon})
        elif len(terms) == 1 and run['open']:
            A = terms[0]
            dist, prev = dijkstra(run, run['tn'][A])
            ends = sorted([v for v in run['open'] if v in dist], key=lambda v: (-dist[v], v))
            if ends:
                start, steps = path_to(prev, ends[0])
                via, on, eon, fwd, back = describe(start, steps)
                fr, to, flow = A, -1, 'unknown'
                if back and not fwd:
                    fr, to, flow, via = -1, A, 'forward', via[::-1]
                elif fwd and not back:
                    flow = 'forward'
                props.append({'from': fr, 'to': to, 'via': via, 'flow': flow, 'conf': 0.6 - pen(A), 'on': on, 'eon': eon})
        brs = [[] for _ in props]
        for b in run['branches']:
            if not props:
                continue
            dist, _ = dijkstra(run, [run['bn'][b]])
            dd = [min([dist.get(v, math.inf) for v in p['on']]) for p in props]
            m = min(dd)
            for k, d in enumerate(dd):
                if d <= m + tol:
                    brs[k].append(b)
        for k, p in enumerate(props):
            lines.append({'from': syms[p['from']]['tag'] if p['from'] >= 0 else '', 'to': syms[p['to']]['tag'] if p['to'] >= 0 else '', 'via': [name(v) for v in p['via']],
                          'branches': [name(b) for b in brs[k]], 'flow': p['flow'], 'layer': run['layer'], 'line_no': '',
                          'confidence': jround(max(0.05, min(0.99, p['conf'] * cscale)), 2), '_run': run['id'], '_e': p['eon']})
        frame = False
        if border and not terms:
            m = max(2 * tol, 0.01 * D)
            frame = any(abs(nodes[nid]['x'] - border['minX']) <= m or abs(nodes[nid]['x'] - border['maxX']) <= m or abs(nodes[nid]['y'] - border['minY']) <= m or abs(nodes[nid]['y'] - border['maxY']) <= m for nid in run['nodes'])
        if not frame:
            for nid in run['open']:
                uncon.append([jround(jround(nodes[nid]['x'], 4), 3), jround(jround(nodes[nid]['y'], 4), 3), run['layer']])
    for t in T:
        if t['type'] != 'line' or t['ignored']:
            continue
        best, bd = None, math.inf
        for e in edges:
            if e['dead'] or e['layer'] != 'process':
                continue
            d = seg_point(e, t['x'], t['y'])[0]
            if d < bd:
                bd, best = d, e
        if best is None or bd > ldist + t['h']:
            continue
        rid = run_of[best['a']]
        target = [l for l in lines if l['_run'] == rid and best['id'] in l['_e']]
        if not target:
            inrun = [l for l in lines if l['_run'] == rid]
            if len(inrun) == 1:
                target = inrun
        for l in target:
            l['line_no'] = l['line_no'] + ' / ' + t['tag'] if l['line_no'] else t['tag']
    for l in lines:
        del l['_run'], l['_e']
    st.update({'arrows': len(arrows), 'dots': len(dots), 'symbols': sum(1 for s0 in syms if not s0['virtual'])})
    return {'lines': lines, 'unconnected': uncon, 'stats': st}


def canon_lines(lines):
    return sorted(json.dumps([l['from'], l['to'], l['via'], l['branches'], l['flow'], l['layer'], l['line_no'], l['confidence']]) for l in lines)


def main():
    inp = json.load(open(os.path.join(HERE, 'trace_inputs.json')))
    js = json.load(open(os.path.join(HERE, 'js_trace.json')))
    out, bad = {}, 0
    print('%-24s %6s %6s %6s  %s' % ('case', 'lines', 'ends', 'stats', 'JS and Python agree?'))
    for case in inp['cases']:
        py = trace(case)
        out[case['name']] = py
        jr = js['cases'][case['name']]['result']
        same_lines = canon_lines(py['lines']) == canon_lines(jr['lines'])
        raster = case['name'].startswith('raster')
        if raster:  # JS reports raster ends turned back to picture pixels; compare the count per layer
            same_ends = sorted(u[2] for u in py['unconnected']) == sorted(u[2] for u in jr['unconnected'])
        else:
            norm = lambda us: sorted((float(u[0]), float(u[1]), u[2]) for u in us)
            same_ends = norm(py['unconnected']) == norm(jr['unconnected'])
        keys = ('t_junctions', 'crossings_joined', 'crossings_ignored', 'arrows', 'arrows_used', 'dots', 'symbols')
        same_stats = all(py['stats'][k] == jr['stats'][k] for k in keys)
        ok = same_lines and same_ends and same_stats
        bad += 0 if ok else 1
        print('%-24s %6d %6d %6s  %s' % (case['name'], len(py['lines']), len(py['unconnected']), 'same' if same_stats else 'DIFF', 'yes' if ok else 'NO'))
        if not ok:
            if not same_lines:
                print('   JS only:', sorted(set(canon_lines(jr['lines'])) - set(canon_lines(py['lines']))))
                print('   PY only:', sorted(set(canon_lines(py['lines'])) - set(canon_lines(jr['lines']))))
            if not same_stats:
                print('   stats JS', {k: jr['stats'][k] for k in keys}, 'PY', {k: py['stats'][k] for k in keys})
            if not same_ends:
                print('   ends JS', jr['unconnected'], 'PY', py['unconnected'])
    json.dump(out, open(os.path.join(HERE, 'py_trace.json'), 'w'), indent=1, sort_keys=True)
    print('\n%d of %d cases agree' % (len(inp['cases']) - bad, len(inp['cases'])))
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main())
