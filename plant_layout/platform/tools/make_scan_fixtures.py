"""Make synthetic P&ID test sheets with known tags, plus degraded copies, for the OCR scan test.

Run:  python -I tools/make_scan_fixtures.py
Writes tests/samples/scans/synthetic/*.png|jpg and truth.json (tag, kind, x_frac, y_frac per image).

What it draws (a 240 mm x 160 mm part of a sheet, so OCR runs stay short):
  tank, 2 pumps, exchanger, vessel, compressor, pipes with line numbers, valves,
  instrument bubbles (letters on top, number below = a tag split over 2 text lines),
  a tag written with a space (PT 2001), and text that is NOT a tag (DN200, notes, title block).
Sheet A uses DejaVu Sans (free licence, ships with matplotlib).
Sheet B uses Architects Daughter (SIL Open Font License, tools/fonts/), a hand-lettering style.

Degradation levels (all made from a clean render at the given dpi):
  clean300, clean200, clean150     resolution only
  blur200       Gaussian blur, radius 1.2 px
  noise200      grey noise (sigma 22) + 0.15 % black/white specks
  skew1_200     turned 1 degree;  skew3_200: turned 3 degrees
  faded200      faded photocopy: ink lightened to about grey 150, uneven grey background, toner specks
  jpeg200       saved as JPEG quality 20 (block artefacts)
  copy150       everything at once at 150 dpi: turned -2 deg, blur, faded, noise, JPEG quality 35
All random parts use fixed seeds, so the files are the same on every run.
"""
import json, math, os, sys
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter
import matplotlib

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, '..', 'tests', 'samples', 'scans', 'synthetic')
FONT_A = os.path.join(os.path.dirname(matplotlib.__file__), 'mpl-data', 'fonts', 'ttf', 'DejaVuSans.ttf')
FONT_B = os.path.join(HERE, 'fonts', 'ArchitectsDaughter-Regular.ttf')
SHEET_W, SHEET_H = 240.0, 160.0      # mm
TAG_CAP = 2.0                        # cap height of tag text, mm (typical on a reduced drawing)
LINE_CAP = 1.8                       # cap height of line numbers and notes, mm
PEN = 0.35                           # line width, mm

# tag sets: sheet B uses other numbers so the two sheets are not the same text
TAGS = {
    'A': dict(T='T-101', PA='P-101A', PB='P-101B', E='E-201', V='V-301', K='K-401',
              FIC=('FIC', '101A'), FT=('FT', '102'), TT=('TT', '201'), PDT=('PDT', '202'), TI=('TI', '203'),
              LT=('LT', '301'), LIC=('LIC', '301'), ZSO=('ZSO', '104'), PI=('PI', '105'), PT='PT 2001',
              FV='FV-102', PSV='PSV-301', L1='100-CW-110-A1', L2='150-P-101-B2', L3='80-IA-205-A1', L4='50-ST-301-C1', L5='200-HC-102-A1'),
    'B': dict(T='T-501', PA='P-502A', PB='P-502B', E='E-603', V='V-704', K='K-805',
              FIC=('FIC', '508B'), FT=('FT', '509'), TT=('TT', '610'), PDT=('PDT', '611'), TI=('TI', '612'),
              LT=('LT', '713'), LIC=('LIC', '713'), ZSO=('ZSC', '514'), PI=('PI', '515'), PT='PT 6016',
              FV='FV-509', PSV='PSV-717', L1='80-CW-518-A1', L2='100-P-519-B1', L3='25-IA-620-A2', L4='40-ST-721-C2', L5='150-HC-522-A1'),
}


class Sheet:
    def __init__(self, dpi, font_path):
        self.dpi = dpi; self.k = dpi / 25.4
        self.W, self.H = int(round(SHEET_W * self.k)), int(round(SHEET_H * self.k))
        self.im = Image.new('L', (self.W, self.H), 255); self.d = ImageDraw.Draw(self.im)
        self.font_path = font_path; self.fonts = {}; self.truth = []
        self.pen = max(1, int(round(PEN * self.k)))

    def font(self, cap_mm):
        key = round(cap_mm, 3)
        if key not in self.fonts:
            probe = ImageFont.truetype(self.font_path, 100); b = probe.getbbox('H'); ratio = (b[3] - b[1]) / 100.0
            self.fonts[key] = ImageFont.truetype(self.font_path, max(6, int(round(cap_mm * self.k / ratio))))
        return self.fonts[key]

    def p(self, x, y): return (x * self.k, y * self.k)

    def line(self, pts, dash=None):
        P = [self.p(*q) for q in pts]
        if not dash: self.d.line(P, fill=0, width=self.pen); return
        on, off = dash[0] * self.k, dash[1] * self.k
        for (x0, y0), (x1, y1) in zip(P, P[1:]):
            L = math.hypot(x1 - x0, y1 - y0); t = 0.0
            while t < L:
                t2 = min(L, t + on); a, b = t / L, t2 / L
                self.d.line([(x0 + (x1 - x0) * a, y0 + (y1 - y0) * a), (x0 + (x1 - x0) * b, y0 + (y1 - y0) * b)], fill=0, width=max(1, self.pen - 1))
                t = t2 + off

    def circle(self, x, y, r, width=None):
        cx, cy = self.p(x, y); R = r * self.k
        self.d.ellipse([cx - R, cy - R, cx + R, cy + R], outline=0, width=width or self.pen)

    def rect(self, x0, y0, x1, y1): self.d.rectangle([*self.p(x0, y0), *self.p(x1, y1)], outline=0, width=self.pen)

    def text(self, x, y, s, cap=LINE_CAP, anchor='mm', truth=None):
        """Text centred (anchor mm) at x,y mm. truth=(tag, kind) records it as a known tag."""
        self.d.text(self.p(x, y), s, font=self.font(cap), fill=0, anchor=anchor)
        if truth:
            bb = self.d.textbbox(self.p(x, y), s, font=self.font(cap), anchor=anchor)
            self.truth.append({'tag': truth[0], 'kind': truth[1], 'x': (bb[0] + bb[2]) / 2, 'y': (bb[1] + bb[3]) / 2})

    def bubble(self, x, y, letters, number, style='field'):
        r = 5.2
        if style == 'dcs': self.rect(x - r, y - r, x + r, y + r)
        self.circle(x, y, r)
        if style in ('panel', 'dcs'): self.line([(x - r, y), (x + r, y)])
        self.d.text(self.p(x, y - 2.0), letters, font=self.font(TAG_CAP), fill=0, anchor='mm')
        self.d.text(self.p(x, y + 2.2), number, font=self.font(TAG_CAP), fill=0, anchor='mm')
        cx, cy = self.p(x, y)
        self.truth.append({'tag': letters + '-' + number, 'kind': 'instrument (2 lines in a bubble)', 'x': cx, 'y': cy})

    def bowtie(self, x, y, vertical=False):
        s = 2.2
        if vertical: pts = [(x - s * 0.7, y - s), (x + s * 0.7, y - s), (x - s * 0.7, y + s), (x + s * 0.7, y + s), (x - s * 0.7, y - s)]
        else: pts = [(x - s, y - s * 0.7), (x + s, y + s * 0.7), (x + s, y - s * 0.7), (x - s, y + s * 0.7), (x - s, y - s * 0.7)]
        self.d.polygon([self.p(*q) for q in pts], outline=0, fill=255); self.line(pts)


def draw_sheet(dpi, which):
    t = TAGS[which]; S = Sheet(dpi, FONT_A if which == 'A' else FONT_B)
    # frame
    S.rect(4, 4, SHEET_W - 4, SHEET_H - 4)
    # tank
    S.rect(15, 40, 39, 85); S.d.arc([*S.p(15, 34), *S.p(39, 46)], 180, 360, fill=0, width=S.pen)
    S.text(27, 92, t['T'], TAG_CAP, truth=(t['T'], 'equipment'))
    # pumps
    for (y, key) in ((105, 'PA'), (135, 'PB')):
        S.circle(66, y, 6.5); S.line([(66, y - 6.5), (75, y - 6.5)]); S.line([(61, y + 8), (71, y + 8)])
        S.text(66, y + 12.5, t[key], TAG_CAP, truth=(t[key], 'equipment'))
        S.line([(39, 80), (48, 80), (48, y), (59.5, y)])
        S.line([(75, y - 6.5), (88, y - 6.5), (88, 60)])
    S.text(54, 99, 'DN200', LINE_CAP)
    # plain text tag with a space beside pump A
    S.text(92, 118, t['PT'], TAG_CAP, truth=(t['PT'].replace(' ', '-'), 'instrument (written with a space)'))
    S.line([(82, 118), (75, 108)])
    # line 1: pump header up to exchanger
    S.line([(88, 60), (112, 60)])
    S.text(100, 56.5, t['L2'], LINE_CAP, truth=(t['L2'], 'line number'))
    # control valve on line to exchanger, with actuator
    S.bowtie(104, 60); S.line([(104, 60), (104, 54)])
    # exchanger
    S.circle(120, 60, 8); S.line([(112, 60), (115, 60), (117, 55), (120, 65), (123, 55), (125, 60), (128, 60)])
    S.text(120, 73, t['E'], TAG_CAP, truth=(t['E'], 'equipment'))
    S.line([(120, 52), (120, 30), (205, 30)]); S.text(150, 26.5, t['L1'], LINE_CAP, truth=(t['L1'], 'line number'))
    S.text(109, 44, t['FV'], TAG_CAP, truth=(t['FV'], 'valve'))
    # exchanger to vessel
    S.line([(128, 60), (166, 60)]); S.text(147, 56.5, t['L5'], LINE_CAP, truth=(t['L5'], 'line number'))
    S.bowtie(140, 60)
    # vessel
    S.d.rounded_rectangle([*S.p(166, 38), *S.p(184, 82)], radius=8 * S.k, outline=0, width=S.pen)
    S.text(175, 88, t['V'], TAG_CAP, truth=(t['V'], 'equipment'))
    # relief valve on top
    S.line([(175, 38), (175, 33)]); S.bowtie(175, 31, vertical=True)
    S.text(186, 22, t['PSV'], TAG_CAP, truth=(t['PSV'], 'valve'))
    # vessel to compressor
    S.line([(184, 70), (200, 70), (200, 98), (207, 98)]); S.text(205, 66, t['L4'], LINE_CAP, truth=(t['L4'], 'line number'))
    S.circle(215, 105, 8); S.line([(209, 99), (221, 102)]); S.line([(209, 111), (221, 108)])
    S.text(215, 118, t['K'], TAG_CAP, truth=(t['K'], 'equipment'))
    # instrument air line
    S.line([(140, 135), (205, 135)], dash=None); S.text(172, 131.5, t['L3'], LINE_CAP, truth=(t['L3'], 'line number'))
    # instrument bubbles
    S.bubble(98, 82, *t['FIC'], style='dcs'); S.line([(98, 76.8), (104, 54)], dash=(1.2, 0.8))
    S.bubble(80, 40, *t['FT'], style='field'); S.line([(85, 40), (92, 60)])
    S.bubble(140, 85, *t['TT'], style='field'); S.line([(140, 79.8), (140, 60)])
    S.bubble(127, 95, *t['PDT'], style='field'); S.line([(124, 90), (118, 68)])
    S.bubble(150, 100, *t['TI'], style='panel'); S.line([(145, 98), (142, 88)], dash=(1.2, 0.8))
    S.bubble(195, 50, *t['LT'], style='field'); S.line([(190, 50), (184, 50)])
    S.bubble(210, 80, *t['LIC'], style='panel'); S.line([(205, 77), (199, 53)], dash=(1.2, 0.8))
    S.bubble(58, 60, *t['ZSO'], style='field'); S.line([(63.2, 60), (70, 60)])
    S.bubble(100, 140, *t['PI'], style='field'); S.line([(95, 138), (72, 136)])
    # notes and title block: text that must NOT become a tag
    S.text(12, 120, 'NOTE 1: VENT TO SAFE LOCATION', LINE_CAP, anchor='lm')
    S.text(12, 126, 'NOTE 2: ALL VALVES PN16 UNLESS NOTED', LINE_CAP, anchor='lm')
    S.rect(150, 140, SHEET_W - 6, SHEET_H - 6)
    S.text(153, 144.5, 'PLANT CM DEMO P&ID', LINE_CAP, anchor='lm'); S.text(205, 144.5, 'SHEET 1 OF 1', LINE_CAP, anchor='lm')
    S.text(153, 150.5, 'REV 2   SCALE NTS', LINE_CAP, anchor='lm'); S.text(193, 150.5, 'DATE 2026-12-27', LINE_CAP, anchor='lm')
    return S


def rotate_pts(truth, W, H, deg):
    a = math.radians(deg); cx, cy = W / 2, H / 2; out = []
    for t in truth:
        dx, dy = t['x'] - cx, t['y'] - cy
        # PIL rotate(deg) turns the picture counter-clockwise on screen (y axis points down)
        out.append(dict(t, x=cx + dx * math.cos(a) + dy * math.sin(a), y=cy - dx * math.sin(a) + dy * math.cos(a)))
    return out


def fade(a, rng, strength):
    H, W = a.shape
    ink = 255 - (255 - a) * strength                       # lighter ink
    yy, xx = np.mgrid[0:H, 0:W]
    bg = 18 * (xx / W) + 12 * np.sin(yy / H * 3.1) + 6     # uneven grey background (toner / paper)
    low = np.asarray(Image.fromarray((rng.random((H // 40 + 2, W // 40 + 2)) * 255).astype(np.uint8)).resize((W, H), Image.BILINEAR), float) / 255 * 14
    out = ink - bg - low
    specks = rng.random((H, W)) < 0.0008
    out[specks] = rng.uniform(90, 170, specks.sum())
    return out


def degrade(im, level, seed):
    rng = np.random.default_rng(seed)
    a = np.asarray(im, float)
    if level.startswith('blur'): return Image.fromarray(a.astype(np.uint8)).filter(ImageFilter.GaussianBlur(1.2)), 0
    if level.startswith('noise'):
        a = a + rng.normal(0, 22, a.shape); m = rng.random(a.shape); a[m < 0.00075] = 0; a[m > 1 - 0.00075] = 255
        return Image.fromarray(np.clip(a, 0, 255).astype(np.uint8)), 0
    if level.startswith('skew'):
        deg = 1.0 if level.startswith('skew1') else -3.0
        return im.rotate(deg, resample=Image.BICUBIC, fillcolor=255), deg
    if level.startswith('faded'):
        b = np.asarray(im.filter(ImageFilter.GaussianBlur(0.6)), float)
        return Image.fromarray(np.clip(fade(b, rng, 0.42), 0, 255).astype(np.uint8)), 0
    if level.startswith('copy'):
        r = im.rotate(-2.0, resample=Image.BICUBIC, fillcolor=255).filter(ImageFilter.GaussianBlur(0.8))
        b = fade(np.asarray(r, float), rng, 0.55) + rng.normal(0, 12, a.shape)
        return Image.fromarray(np.clip(b, 0, 255).astype(np.uint8)), -2.0
    return im, 0


LEVELS = [('clean300', 300), ('clean200', 200), ('clean150', 150), ('blur200', 200), ('noise200', 200),
          ('skew1_200', 200), ('skew3_200', 200), ('faded200', 200), ('jpeg200', 200), ('copy150', 150)]


def main():
    os.makedirs(OUT, exist_ok=True)
    if not os.path.exists(FONT_B): sys.exit('Hand-lettering font missing: ' + FONT_B)
    truth = {}
    for which in ('A', 'B'):
        for n, (level, dpi) in enumerate(LEVELS):
            S = draw_sheet(dpi, which)
            img, deg = degrade(S.im, level, seed=1000 + n * 7 + (0 if which == 'A' else 500))
            tr = rotate_pts(S.truth, S.W, S.H, deg) if deg else S.truth
            ext = 'jpg' if level.startswith(('jpeg', 'copy')) else 'png'
            name = 'sheet%s_%s.%s' % (which, level, ext)
            path = os.path.join(OUT, name)
            if ext == 'jpg': img.convert('L').save(path, quality=20 if level.startswith('jpeg') else 35)
            else: img.save(path, optimize=True)
            truth[name] = {'sheet': which, 'level': level, 'dpi': dpi, 'W': S.W, 'H': S.H, 'skew_deg': deg,
                           'font': 'DejaVu Sans' if which == 'A' else 'Architects Daughter (hand lettering)',
                           'tags': [{'tag': t['tag'], 'kind': t['kind'], 'x_frac': round(t['x'] / S.W, 4), 'y_frac': round(t['y'] / S.H, 4)} for t in tr]}
            print(name, S.W, 'x', S.H, len(tr), 'tags')
    with open(os.path.join(OUT, 'truth.json'), 'w', encoding='utf-8') as f:
        json.dump({'about': 'Known tags of the synthetic sheets (made by tools/make_scan_fixtures.py). x_frac, y_frac = centre of the tag as a fraction of the picture width/height from the top-left.', 'images': truth}, f, indent=1)


if __name__ == '__main__':
    main()
