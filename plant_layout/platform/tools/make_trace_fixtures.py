"""Synthetic P&ID drawings with KNOWN connections, for the line tracer tests (27 Dec 2026).

Run:  python -I tools\\make_trace_fixtures.py   (from the platform folder)
Needs numpy and Pillow. Writes tests/fixtures/trace/:
  synthetic.json      truth + the drawing as line segments (drawing units = mm, y up) + tag boxes
  synthetic.dxf       the same drawing as ASCII DXF (LINE, LWPOLYLINE with bulge, POLYLINE, ARC, CIRCLE, SOLID, TEXT, blocks + INSERT)
  synthetic.pdf       the same drawing as a PDF with vector paths (scaled with a cm matrix, one q/cm/Q per block)
  raster_1deg.png/.pgm and raster_2deg.png/.pgm   scans of the same drawing: 4 px per mm, turned 1 and 2 degrees, grey noise and salt-and-pepper specks

What the drawing contains (A3, 420 x 297 mm):
  - 11 process connections between equipment, some through inline valves (tagged and one untagged),
  - a T-junction with arrows (V-101 feeds P-102 and TK-102),
  - two crossings WITHOUT a junction dot (must not connect),
  - one crossing WITH a dot (connects 4 ends; arrows give 2 sources and 2 sinks),
  - filled arrowheads and one open-V arrowhead,
  - a line that runs THROUGH a valve symbol (FCV-102) and through an untagged valve,
  - a pipe bend drawn as an ARC, a tank with a bulged (rounded) top, blocks inserted rotated 180 deg and scaled 1.2,
  - an instrument on a tap (FT-101) and 2 dashed signal lines FT-101 -> FIC-101 -> FCV-101,
  - a battery-limit line (one open end), a sheet border and a title block with a tag-like drawing number (A-1001),
  - an underline under a tag label (must be ignored), two line numbers beside pipes.
"""
import json
import math
import os
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, '..', 'tests', 'fixtures', 'trace')
STEP = math.pi / 12  # arcs as chords of at most 15 degrees (same as the JS reader)
PAGE_W, PAGE_H = 420.0, 297.0
PX = 4.0  # raster pixels per mm


# ------------------------------------------------------------------ geometry helpers
def chords(cx, cy, r, a0, a1, closed):
    while a1 <= a0:
        a1 += 2 * math.pi
    n = max(2, math.ceil((a1 - a0) / STEP - 1e-9))
    pts = [(cx + r * math.cos(a0 + (a1 - a0) * k / n), cy + r * math.sin(a0 + (a1 - a0) * k / n)) for k in range(n + 1)]
    if closed:
        pts.pop()
    return pts


def bulge_pts(p1, p2, b):
    if not b:
        return [p1]
    th = 4 * math.atan(b)
    c = math.hypot(p2[0] - p1[0], p2[1] - p1[1])
    d = c / (2 * math.tan(th / 2))
    ux, uy = -(p2[1] - p1[1]) / c, (p2[0] - p1[0]) / c
    cx, cy = (p1[0] + p2[0]) / 2 + ux * d, (p1[1] + p2[1]) / 2 + uy * d
    rr = math.hypot(p1[0] - cx, p1[1] - cy)
    a0 = math.atan2(p1[1] - cy, p1[0] - cx)
    n = max(2, math.ceil(abs(th) / STEP - 1e-9))
    return [(cx + rr * math.cos(a0 + th * k / n), cy + rr * math.sin(a0 + th * k / n)) for k in range(n)]


def mat_mul(A, B):
    return [A[0] * B[0] + A[2] * B[1], A[1] * B[0] + A[3] * B[1], A[0] * B[2] + A[2] * B[3], A[1] * B[2] + A[3] * B[3],
            A[0] * B[4] + A[2] * B[5] + A[4], A[1] * B[4] + A[3] * B[5] + A[5]]


def apply(M, p):
    return (M[0] * p[0] + M[2] * p[1] + M[4], M[1] * p[0] + M[3] * p[1] + M[5])


def insert_matrix(x, y, rot_deg, scale):
    c, s = math.cos(math.radians(rot_deg)), math.sin(math.radians(rot_deg))
    return mat_mul([1, 0, 0, 1, x, y], mat_mul([c, s, -s, c, 0, 0], [scale, 0, 0, scale, 0, 0]))


# ------------------------------------------------------------------ the drawing (primitives)
# poly: {'t':'poly','pts':[(x,y,bulge)...],'closed':bool,'dashed':bool,'old':bool(POLYLINE instead of LWPOLYLINE),'line':bool(single LINE)}
# circle, arc, arrow (filled triangle), dot (small filled circle), insert, text
P = []


def line(a, b, dashed=False):
    P.append({'t': 'poly', 'pts': [(a[0], a[1], 0), (b[0], b[1], 0)], 'closed': False, 'dashed': dashed, 'line': True})


def pline(pts, closed=False, dashed=False, old=False):
    P.append({'t': 'poly', 'pts': [(p[0], p[1], p[2] if len(p) > 2 else 0) for p in pts], 'closed': closed, 'dashed': dashed, 'old': old})


def rect(x0, y0, x1, y1):
    pline([(x0, y0), (x1, y0), (x1, y1), (x0, y1)], closed=True)


def circle(cx, cy, r):
    P.append({'t': 'circle', 'c': (cx, cy), 'r': r})


def arc(cx, cy, r, a0, a1):
    P.append({'t': 'arc', 'c': (cx, cy), 'r': r, 'a0': a0, 'a1': a1})


def arrow(x, y, dx, dy, length=4.0, half=1.5):
    tip = (x + dx * length / 2, y + dy * length / 2)
    bx, by = x - dx * length / 2, y - dy * length / 2
    nx, ny = -dy, dx
    P.append({'t': 'arrow', 'pts': [tip, (bx + nx * half, by + ny * half), (bx - nx * half, by - ny * half)]})


def dot(x, y, r=1.2):
    P.append({'t': 'dot', 'c': (x, y), 'r': r})


def insert(name, x, y, rot=0, scale=1.0):
    P.append({'t': 'insert', 'name': name, 'x': x, 'y': y, 'rot': rot, 'scale': scale})


def text(s, x, y, h, align='center'):
    P.append({'t': 'text', 's': s, 'x': x, 'y': y, 'h': h, 'align': align})


BOWTIE = [(-5, -4), (5, 4), (5, -4), (-5, 4)]
BLOCKS = {
    # check valve: bow-tie plus a bar
    'NRV': [{'t': 'poly', 'pts': [(p[0], p[1], 0) for p in BOWTIE], 'closed': True, 'dashed': False},
            {'t': 'poly', 'pts': [(5, -5, 0), (5, 5, 0)], 'closed': False, 'dashed': False, 'line': True}],
    # control valve: bow-tie, stem, diaphragm actuator (half circle as ARC + base line)
    'CV': [{'t': 'poly', 'pts': [(p[0], p[1], 0) for p in BOWTIE], 'closed': True, 'dashed': False},
           {'t': 'poly', 'pts': [(0, 0, 0), (0, 8, 0)], 'closed': False, 'dashed': False, 'line': True},
           {'t': 'arc', 'c': (0, 8), 'r': 4, 'a0': 0, 'a1': 180},
           {'t': 'poly', 'pts': [(-4, 8, 0), (4, 8, 0)], 'closed': False, 'dashed': False, 'line': True}],
}


def build():
    # sheet border and title block
    rect(10, 10, 410, 287)
    rect(290, 10, 410, 50)
    line((290, 30), (410, 30))
    line((350, 10), (350, 30))
    text('DWG A-1001', 293, 40, 3, 'left')
    text('PLANT DEMO', 293, 20, 3, 'left')
    text('REV 0', 355, 20, 3, 'left')
    # equipment
    rect(30, 170, 70, 250); text('TK-101', 50, 210, 3.5)
    circle(120, 140, 10); text('P-101', 120, 122, 3)
    line((116, 120.0), (124, 120.0))  # underline under the P-101 label: must be ignored
    circle(220, 140, 12); text('E-101', 220, 157, 3)
    rect(300, 190, 330, 250); text('V-101', 315, 220, 3.5)
    circle(315, 100, 10); text('P-102', 297, 100, 3)
    rect(360, 80, 390, 140); text('TK-102', 375, 110, 3)
    circle(150, 215, 10); text('K-101', 150, 199, 3)
    pline([(255, 258), (285, 258), (285, 270, 0.5), (255, 270)], closed=True); text('C-101', 270, 265, 3)  # rounded (bulged) top
    circle(90, 85, 10); text('E-102', 72, 85, 3)
    circle(90, 28, 8); text('P-103', 108, 28, 3)
    circle(35, 55, 8); text('P-104', 35, 68, 3)
    rect(170, 40, 200, 70); text('TK-103', 185, 55, 3)
    # L1 TK-101 -> HV-101 -> P-101
    line((70, 190), (85, 190))
    pline([(85, 186), (95, 194), (95, 186), (85, 194)], closed=True); text('HV-101', 90, 197, 2.5)
    pline([(95, 190), (120, 190), (120, 150)])
    arrow(120, 170, 0, -1)
    text('50-PW-201', 124, 172, 2, 'left')
    # L2 P-101 -> NRV-101 -> E-101, FT-101 on a tap
    line((130, 140), (145, 140))
    insert('NRV', 150, 140); text('NRV-101', 150, 149, 2.5)
    line((155, 140), (208, 140))
    arrow(190, 140, 1, 0)
    text('80-CW-101-A1', 190, 134, 2)
    circle(175, 165, 6); text('FT-101', 175, 165, 2.0)
    line((175, 159), (175, 140))
    # L3 E-101 -> FCV-101 -> V-101
    pline([(232, 140), (250, 140), (250, 230), (255, 230)])
    insert('CV', 260, 230); text('FCV-101', 244, 236, 2.5)
    line((265, 230), (300, 230))
    arrow(282, 230, 1, 0)
    # signals (dashed): FT-101 -> FIC-101 -> FCV-101 actuator
    circle(205, 250, 6); text('FIC-101', 205, 250, 2.0)
    pline([(175, 171), (175, 250), (199, 250)], dashed=True)
    pline([(211, 250), (260, 250), (260, 242)], dashed=True)
    # T-junction: V-101 -> P-102 and V-101 -> TK-102
    line((315, 190), (315, 110))
    pline([(315, 160), (375, 160), (375, 140)], old=True)
    arrow(315, 177, 0, -1); arrow(315, 128, 0, -1); arrow(345, 160, 1, 0)
    # L5 P-102 -> TK-102 with an open-V arrowhead
    line((325, 100), (360, 100))
    pline([(343, 102.5), (347, 100), (343, 97.5)])
    # battery limit from TK-102 (one open end)
    line((390, 110), (402, 110))
    arrow(397, 110, 1, 0)
    text('TO UNIT 200', 391, 114, 2, 'left')
    # L7 K-101 -> FCV-102 (line drawn through it) -> arc bend -> untagged valve (line through it) -> C-101; crosses L3 twice without a dot
    line((160, 215), (265, 215))
    insert('CV', 200, 215, rot=180, scale=1.2); text('FCV-102', 200, 224, 2.5)
    arc(265, 220, 5, 270, 360)
    line((270, 220), (270, 258))
    pline([(266, 252), (274, 252), (266, 244), (274, 244)], closed=True)  # untagged valve (hourglass), no tag
    arrow(235, 215, 1, 0)
    arrow(270, 255, 0, 1, length=3.0, half=1.2)
    # crossing WITH a junction dot: E-102 -> P-103 and P-104 -> TK-103 meet at (90, 55)
    line((90, 75), (90, 36))
    line((43, 55), (170, 55))
    dot(90, 55)
    arrow(90, 66, 0, -1); arrow(90, 45, 0, -1); arrow(65, 55, 1, 0); arrow(130, 55, 1, 0)


TRUTH = {
    'process': [
        {'from': 'TK-101', 'to': 'P-101', 'via': ['HV-101'], 'flow': 'forward', 'line_no': '50-PW-201'},
        {'from': 'P-101', 'to': 'E-101', 'via': ['NRV-101'], 'branches': ['FT-101'], 'flow': 'forward', 'line_no': '80-CW-101-A1'},
        {'from': 'E-101', 'to': 'V-101', 'via': ['FCV-101'], 'flow': 'forward'},
        {'from': 'V-101', 'to': 'P-102', 'via': [], 'flow': 'forward'},
        {'from': 'V-101', 'to': 'TK-102', 'via': [], 'flow': 'forward'},
        {'from': 'P-102', 'to': 'TK-102', 'via': [], 'flow': 'forward'},
        {'from': 'K-101', 'to': 'C-101', 'via': ['FCV-102', '(untagged symbol)'], 'flow': 'forward'},
        {'from': 'E-102', 'to': 'P-103', 'via': [], 'flow': 'forward'},
        {'from': 'E-102', 'to': 'TK-103', 'via': [], 'flow': 'forward'},
        {'from': 'P-104', 'to': 'P-103', 'via': [], 'flow': 'forward'},
        {'from': 'P-104', 'to': 'TK-103', 'via': [], 'flow': 'forward'},
    ],
    'battery': [{'from': 'TK-102', 'to': '', 'flow': 'forward'}],
    'signal': [{'from': 'FIC-101', 'to': 'FT-101'}, {'from': 'FCV-101', 'to': 'FIC-101'}],
    'open_ends_mm': [[402, 110]],
    'must_not_connect': [['K-101', 'E-101'], ['K-101', 'V-101'], ['C-101', 'E-101'], ['C-101', 'V-101'], ['P-101', 'P-101']],
    'ignored_tags': ['A-1001'],
}


# ------------------------------------------------------------------ JSON segments (the reference geometry)
def poly_points(pr):
    pts = pr['pts']
    out = []
    n = len(pts)
    for k, p in enumerate(pts):
        if k < n - 1 or pr['closed']:
            nx = pts[(k + 1) % n]
            out.extend(bulge_pts((p[0], p[1]), (nx[0], nx[1]), p[2]))
        else:
            out.append((p[0], p[1]))
    return out


def to_segments():
    segs, texts = [], []
    sid = [0]

    def new_id():
        sid[0] += 1
        return 'j%d' % sid[0]

    def emit(pts, closed, M, shape, filled=False, dashed=False, circ=None):
        W = [apply(M, p) for p in pts]
        n = len(W) if closed else len(W) - 1
        for k in range(n):
            a, b = W[k], W[(k + 1) % len(W)]
            s = {'x1': a[0], 'y1': a[1], 'x2': b[0], 'y2': b[1], 'shape': shape, 'filled': filled, 'dashed': dashed}
            if circ:
                s['circle'] = circ
            segs.append(s)

    def prim(pr, M, shape):
        t = pr['t']
        if t == 'poly':
            emit(poly_points(pr), pr['closed'], M, shape if shape else (new_id() if pr['closed'] else None), dashed=pr.get('dashed', False))
        elif t == 'circle':
            cx, cy = pr['c']
            emit(chords(cx, cy, pr['r'], 0, 2 * math.pi, True), True, M, shape or new_id(), circ=None if shape else [cx, cy, pr['r']])
        elif t == 'dot':
            cx, cy = pr['c']
            emit(chords(cx, cy, pr['r'], 0, 2 * math.pi, True), True, M, shape or new_id(), filled=True, circ=None if shape else [cx, cy, pr['r']])
        elif t == 'arc':
            cx, cy = pr['c']
            emit(chords(cx, cy, pr['r'], math.radians(pr['a0']), math.radians(pr['a1']), False), False, M, shape)
        elif t == 'arrow':
            emit(pr['pts'], True, M, shape or new_id(), filled=True)
        elif t == 'insert':
            Mi = mat_mul(M, insert_matrix(pr['x'], pr['y'], pr['rot'], pr['scale']))
            sh = shape or new_id()
            for c in BLOCKS[pr['name']]:
                prim(c, Mi, sh)
        elif t == 'text':
            w = 0.6 * pr['h'] * len(pr['s'])
            cx = pr['x'] if pr['align'] == 'center' else pr['x'] + w / 2
            texts.append({'str': pr['s'], 'x': cx, 'y': pr['y'], 'w': w, 'h': pr['h']})

    for pr in P:
        prim(pr, [1, 0, 0, 1, 0, 0], None)
    return segs, texts


# ------------------------------------------------------------------ DXF
def to_dxf():
    L = []

    def g(code, val):
        L.append(str(code))
        L.append(str(val))

    def f(v):
        return repr(float(v))

    def ent(pr, layer='0'):
        t = pr['t']
        lay = 'SIGNAL' if pr.get('dashed') else layer
        if t == 'poly':
            if pr.get('line'):
                (a, b) = pr['pts']
                g(0, 'LINE'); g(8, lay); g(10, f(a[0])); g(20, f(a[1])); g(30, 0.0); g(11, f(b[0])); g(21, f(b[1])); g(31, 0.0)
            elif pr.get('old'):
                g(0, 'POLYLINE'); g(8, lay); g(66, 1); g(10, 0.0); g(20, 0.0); g(30, 0.0); g(70, 1 if pr['closed'] else 0)
                for p in pr['pts']:
                    g(0, 'VERTEX'); g(8, lay); g(10, f(p[0])); g(20, f(p[1])); g(30, 0.0)
                    if p[2]:
                        g(42, f(p[2]))
                g(0, 'SEQEND'); g(8, lay)
            else:
                g(0, 'LWPOLYLINE'); g(8, lay); g(90, len(pr['pts'])); g(70, 1 if pr['closed'] else 0)
                for p in pr['pts']:
                    g(10, f(p[0])); g(20, f(p[1]))
                    if p[2]:
                        g(42, f(p[2]))
        elif t in ('circle', 'dot'):
            g(0, 'CIRCLE'); g(8, lay); g(10, f(pr['c'][0])); g(20, f(pr['c'][1])); g(30, 0.0); g(40, f(pr['r']))
        elif t == 'arc':
            g(0, 'ARC'); g(8, lay); g(10, f(pr['c'][0])); g(20, f(pr['c'][1])); g(30, 0.0); g(40, f(pr['r'])); g(50, f(pr['a0'])); g(51, f(pr['a1']))
        elif t == 'arrow':
            a, b, c = pr['pts']
            g(0, 'SOLID'); g(8, lay)
            for code, p in ((10, a), (11, b), (12, c), (13, c)):
                g(code, f(p[0])); g(code + 10, f(p[1])); g(code + 20, 0.0)
        elif t == 'insert':
            g(0, 'INSERT'); g(8, lay); g(2, pr['name']); g(10, f(pr['x'])); g(20, f(pr['y'])); g(30, 0.0)
            if pr['scale'] != 1:
                g(41, f(pr['scale'])); g(42, f(pr['scale']))
            if pr['rot']:
                g(50, f(pr['rot']))
        elif t == 'text':
            w = 0.6 * pr['h'] * len(pr['s'])
            g(0, 'TEXT'); g(8, 'TEXT'); g(10, f(pr['x'] - (w / 2 if pr['align'] == 'center' else 0))); g(20, f(pr['y'] - 0.5 * pr['h'])); g(30, 0.0)
            g(40, f(pr['h'])); g(1, pr['s'])
            g(72, 1 if pr['align'] == 'center' else 0); g(11, f(pr['x'])); g(21, f(pr['y'])); g(31, 0.0); g(73, 2)

    g(0, 'SECTION'); g(2, 'HEADER'); g(9, '$ACADVER'); g(1, 'AC1015'); g(9, '$INSUNITS'); g(70, 4); g(0, 'ENDSEC')
    g(0, 'SECTION'); g(2, 'TABLES'); g(0, 'TABLE'); g(2, 'LAYER'); g(70, 3)
    for name, lt in (('0', 'CONTINUOUS'), ('SIGNAL', 'DASHED'), ('TEXT', 'CONTINUOUS')):
        g(0, 'LAYER'); g(2, name); g(70, 0); g(62, 7); g(6, lt)
    g(0, 'ENDTAB'); g(0, 'ENDSEC')
    g(0, 'SECTION'); g(2, 'BLOCKS')
    for name, kids in BLOCKS.items():
        g(0, 'BLOCK'); g(8, '0'); g(2, name); g(70, 0); g(10, 0.0); g(20, 0.0); g(30, 0.0); g(3, name)
        for k in kids:
            ent(k)
        g(0, 'ENDBLK'); g(8, '0')
    g(0, 'ENDSEC')
    g(0, 'SECTION'); g(2, 'ENTITIES')
    for pr in P:
        ent(pr)
    g(0, 'ENDSEC'); g(0, 'EOF')
    return '\n'.join(L) + '\n'


# ------------------------------------------------------------------ PDF (vector paths; 1 user unit = 1 mm through a cm matrix)
K = 72 / 25.4


def to_pdf():
    ops = ['%.6f 0 0 %.6f 0 0 cm' % (K, K), '0.4 w', '0 G', '0 g']

    def path_poly(pts, closed):
        s = ['%.4f %.4f m' % pts[0]] + ['%.4f %.4f l' % p for p in pts[1:]]
        if closed:
            s.append('h')
        return ' '.join(s)

    def circle_path(cx, cy, r):
        k = 0.5523 * r
        return ('%.4f %.4f m ' % (cx + r, cy) +
                '%.4f %.4f %.4f %.4f %.4f %.4f c ' % (cx + r, cy + k, cx + k, cy + r, cx, cy + r) +
                '%.4f %.4f %.4f %.4f %.4f %.4f c ' % (cx - k, cy + r, cx - r, cy + k, cx - r, cy) +
                '%.4f %.4f %.4f %.4f %.4f %.4f c ' % (cx - r, cy - k, cx - k, cy - r, cx, cy - r) +
                '%.4f %.4f %.4f %.4f %.4f %.4f c h' % (cx + k, cy - r, cx + r, cy - k, cx + r, cy))

    def prim(pr):
        t = pr['t']
        if t == 'poly':
            pts = poly_points(pr)
            if pr.get('dashed'):
                ops.append('[3 2] 0 d')
            ops.append(path_poly(pts, pr['closed']) + ' S')
            if pr.get('dashed'):
                ops.append('[] 0 d')
        elif t == 'circle':
            ops.append(circle_path(pr['c'][0], pr['c'][1], pr['r']) + ' S')
        elif t == 'dot':
            ops.append(circle_path(pr['c'][0], pr['c'][1], pr['r']) + ' f')
        elif t == 'arc':
            ops.append(path_poly(chords(pr['c'][0], pr['c'][1], pr['r'], math.radians(pr['a0']), math.radians(pr['a1']), False), False) + ' S')
        elif t == 'arrow':
            ops.append(path_poly(pr['pts'], True) + ' f')
        elif t == 'insert':
            M = insert_matrix(pr['x'], pr['y'], pr['rot'], pr['scale'])
            ops.append('q %.6f %.6f %.6f %.6f %.6f %.6f cm' % tuple(M))
            # one path per block so that the whole block is one symbol
            parts = []
            for c in BLOCKS[pr['name']]:
                if c['t'] == 'poly':
                    parts.append(path_poly(poly_points(c), c['closed']))
                elif c['t'] == 'arc':
                    parts.append(path_poly(chords(c['c'][0], c['c'][1], c['r'], math.radians(c['a0']), math.radians(c['a1']), False), False))
            ops.append(' '.join(parts) + ' S Q')
        elif t == 'text':
            w = 0.6 * pr['h'] * len(pr['s'])
            x0 = pr['x'] - (w / 2 if pr['align'] == 'center' else 0)
            y0 = pr['y'] - 0.35 * pr['h']
            s = pr['s'].replace('\\', '\\\\').replace('(', '\\(').replace(')', '\\)')
            ops.append('BT /F1 %.3f Tf 1 0 0 1 %.4f %.4f Tm (%s) Tj ET' % (pr['h'] / 0.72, x0, y0, s))

    for pr in P:
        prim(pr)
    content = '\n'.join(ops).encode('latin-1')
    objs = [b'<< /Type /Catalog /Pages 2 0 R >>',
            b'<< /Type /Pages /Kids [3 0 R] /Count 1 >>',
            ('<< /Type /Page /Parent 2 0 R /MediaBox [0 0 %.2f %.2f] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>' % (PAGE_W * K, PAGE_H * K)).encode(),
            b'<< /Length ' + str(len(content)).encode() + b' >>\nstream\n' + content + b'\nendstream',
            b'<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>']
    out = bytearray(b'%PDF-1.4\n')
    offs = []
    for i, o in enumerate(objs):
        offs.append(len(out))
        out += ('%d 0 obj\n' % (i + 1)).encode() + o + b'\nendobj\n'
    xref = len(out)
    out += ('xref\n0 %d\n0000000000 65535 f \n' % (len(objs) + 1)).encode()
    for o in offs:
        out += ('%010d 00000 n \n' % o).encode()
    out += ('trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n' % (len(objs) + 1, xref)).encode()
    return bytes(out)


# ------------------------------------------------------------------ raster
def to_raster(skew_deg, seed):
    Wpx, Hpx = int(PAGE_W * PX), int(PAGE_H * PX)
    im = Image.new('L', (Wpx, Hpx), 255)
    dr = ImageDraw.Draw(im)
    lw = 3

    def tp(p):
        return (p[0] * PX, (PAGE_H - p[1]) * PX)

    def draw_poly(pts, closed, dashed):
        pts = [tp(p) for p in pts]
        if closed:
            pts = pts + [pts[0]]
        if not dashed:
            dr.line(pts, fill=0, width=lw, joint='curve')
            return
        on, off = 3 * PX, 2 * PX
        pos = 0.0
        for a, b in zip(pts[:-1], pts[1:]):
            L = math.hypot(b[0] - a[0], b[1] - a[1])
            t = 0.0
            while t < L:
                ph = pos % (on + off)
                if ph < on:
                    run = min(on - ph, L - t)
                    p0 = (a[0] + (b[0] - a[0]) * t / L, a[1] + (b[1] - a[1]) * t / L)
                    p1 = (a[0] + (b[0] - a[0]) * (t + run) / L, a[1] + (b[1] - a[1]) * (t + run) / L)
                    dr.line([p0, p1], fill=0, width=lw)
                else:
                    run = min(on + off - ph, L - t)
                t += run
                pos += run

    def prim(pr, M):
        t = pr['t']
        if t == 'poly':
            draw_poly([apply(M, p) for p in poly_points(pr)], pr['closed'], pr.get('dashed', False))
        elif t == 'circle':
            draw_poly([apply(M, p) for p in chords(pr['c'][0], pr['c'][1], pr['r'], 0, 2 * math.pi, True)], True, False)
        elif t == 'dot':
            c = tp(apply(M, pr['c']))
            r = pr['r'] * PX
            dr.ellipse([c[0] - r, c[1] - r, c[0] + r, c[1] + r], fill=0)
        elif t == 'arc':
            draw_poly([apply(M, p) for p in chords(pr['c'][0], pr['c'][1], pr['r'], math.radians(pr['a0']), math.radians(pr['a1']), False)], False, False)
        elif t == 'arrow':
            dr.polygon([tp(apply(M, p)) for p in pr['pts']], fill=0)
        elif t == 'insert':
            Mi = mat_mul(M, insert_matrix(pr['x'], pr['y'], pr['rot'], pr['scale']))
            for c in BLOCKS[pr['name']]:
                prim(c, Mi)

    boxes = []
    for pr in P:
        if pr['t'] == 'text':
            font = ImageFont.load_default(size=max(6, int(round(pr['h'] * PX / 0.72))))
            x, y = tp((pr['x'], pr['y']))
            anchor = 'mm' if pr['align'] == 'center' else 'lm'
            dr.text((x, y), pr['s'], fill=0, font=font, anchor=anchor)
            bb = dr.textbbox((x, y), pr['s'], font=font, anchor=anchor)
            boxes.append((pr['s'], bb))
        else:
            prim(pr, [1, 0, 0, 1, 0, 0])
    im = im.rotate(skew_deg, resample=Image.BILINEAR, fillcolor=255)
    a = np.asarray(im).astype(np.float64)
    rng = np.random.default_rng(seed)
    a = a + rng.normal(0, 25, a.shape)
    m = rng.random(a.shape)
    a[m < 0.003] = 0
    a[m > 0.997] = 255
    a = np.clip(a, 0, 255).astype(np.uint8)
    cx, cy = Wpx / 2, Hpx / 2
    th = math.radians(skew_deg)

    def rot(x, y):  # same turn as Image.rotate (counter-clockwise on screen)
        return (cx + (x - cx) * math.cos(th) + (y - cy) * math.sin(th), cy - (x - cx) * math.sin(th) + (y - cy) * math.cos(th))

    tags, words = [], []
    for s, bb in boxes:
        corners = [rot(bb[0], bb[1]), rot(bb[2], bb[1]), rot(bb[2], bb[3]), rot(bb[0], bb[3])]
        xs, ys = [c[0] for c in corners], [c[1] for c in corners]
        box = {'str': s, 'x': (min(xs) + max(xs)) / 2, 'y': (min(ys) + max(ys)) / 2, 'w': max(xs) - min(xs), 'h': max(ys) - min(ys)}
        words.append(box)
    ends = [list(rot(*tp(p))) for p in TRUTH['open_ends_mm']]
    return a, words, ends


def write_pgm(path, a):
    h, w = a.shape
    with open(path, 'wb') as f:
        f.write(b'P5\n%d %d\n255\n' % (w, h))
        f.write(a.tobytes())


def main():
    os.makedirs(OUT, exist_ok=True)
    build()
    segs, texts = to_segments()
    raster = []
    for name, skew, seed in (('raster_1deg', 1.0, 11), ('raster_2deg', 2.0, 22)):
        a, words, ends = to_raster(skew, seed)
        write_pgm(os.path.join(OUT, name + '.pgm'), a)
        Image.fromarray(a).save(os.path.join(OUT, name + '.png'), optimize=True)
        raster.append({'name': name, 'skew_deg': skew, 'px_per_mm': PX, 'width': a.shape[1], 'height': a.shape[0], 'words': words, 'open_ends_px': ends})
    with open(os.path.join(OUT, 'synthetic.dxf'), 'w', newline='\n') as f:
        f.write(to_dxf())
    with open(os.path.join(OUT, 'synthetic.pdf'), 'wb') as f:
        f.write(to_pdf())
    doc = {'about': 'Synthetic P&ID for the line tracer tests. Units mm, y up, A3 sheet. Made by tools/make_trace_fixtures.py.',
           'page_mm': [PAGE_W, PAGE_H], 'pdf_scale': K, 'segments': segs, 'texts': texts, 'truth': TRUTH, 'raster': raster}
    with open(os.path.join(OUT, 'synthetic.json'), 'w') as f:
        json.dump(doc, f, indent=1)
    print('segments %d, texts %d, raster %s' % (len(segs), len(texts), [r['name'] for r in raster]))


if __name__ == '__main__':
    sys.exit(main())
