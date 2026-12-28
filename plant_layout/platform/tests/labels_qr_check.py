r"""Independent check of the QR codes made by modules/labels.js (28 Dec).

Run:  python -I labels_qr_check.py labels_qr.json      (labels_qr.json is written by run_labels_tests.js)

No QR decoding library is installed offline (no zbar, OpenCV or zxing), and headless Chrome on Windows has no
BarcodeDetector. So this file is its own small decoder, written from the QR standard (ISO/IEC 18004) and separate from
the JavaScript encoder. For every SVG it:
  1. reads the dark modules back from the SVG path (the exact printed picture, not the encoder's matrix);
  2. checks the finder, timing and dark-module patterns;
  3. reads both copies of the 15 format bits and checks them against its own BCH(15,5) table (exact match, no repair);
     for version 7 and up it reads both copies of the 18 version bits and checks the BCH(18,6) code;
  4. removes the data mask, reads the codewords in the zigzag order, splits the interleaved blocks (own table for
     level M, versions 1-10) and checks every block with Reed-Solomon syndromes over GF(256) (all must be 0, no repair);
  5. reads the byte-mode segment and compares the text with the payload the JavaScript side meant to encode.
Second, optional method: if the Python package segno (an independent QR encoder, BSD licence) is installed, it encodes
the same text with the same version, level and mask. Our decoder must read segno's code too (so the decoder is tested on
codes it was not written alongside), and the message bits (mode, length, bytes, terminator) must equal those of the
JavaScript code. Whole grids can differ only in the padding: segno 1.6.6 puts one extra 0x00 byte before the pad bytes.
Prints one summary line per method and writes labels_qr_result.json next to the input.
"""
import json
import os
import re
import sys

# ---------- tables written from the standard ----------
ALIGN = {1: [], 2: [6, 18], 3: [6, 22], 4: [6, 26], 5: [6, 30], 6: [6, 34], 7: [6, 22, 38], 8: [6, 24, 42], 9: [6, 26, 46], 10: [6, 28, 50]}
# level M: (EC codewords per block, [(number of blocks, data codewords per block), ...])
BLOCKS_M = {1: (10, [(1, 16)]), 2: (16, [(1, 28)]), 3: (26, [(1, 44)]), 4: (18, [(2, 32)]), 5: (24, [(2, 43)]), 6: (16, [(4, 27)]),
            7: (18, [(4, 31)]), 8: (22, [(2, 38), (2, 39)]), 9: (22, [(3, 36), (2, 37)]), 10: (26, [(4, 43), (1, 44)])}
EC_BITS = {'L': 1, 'M': 0, 'Q': 3, 'H': 2}


def bch_rem(value, gen, gen_deg):
    """Remainder of value * x^gen_deg divided by the generator polynomial (bits)."""
    v = value << gen_deg
    for i in range(v.bit_length() - 1, gen_deg - 1, -1):
        if v >> i & 1:
            v ^= gen << (i - gen_deg)
    return v


FORMAT_TABLE = {}
for ec in 'LMQH':
    for mask in range(8):
        d = EC_BITS[ec] << 3 | mask
        FORMAT_TABLE[((d << 10) | bch_rem(d, 0b10100110111, 10)) ^ 0b101010000010010] = (ec, mask)


def version_word(v):
    return (v << 12) | bch_rem(v, 0b1111100100101, 12)


# GF(256) with x^8 + x^4 + x^3 + x^2 + 1 (0x11D), generator alpha = 2
EXP = [0] * 512
LOG = [0] * 256
x = 1
for i in range(255):
    EXP[i] = x
    LOG[x] = i
    x <<= 1
    if x & 0x100:
        x ^= 0x11D
for i in range(255, 512):
    EXP[i] = EXP[i - 255]


def gmul(a, b):
    return 0 if a == 0 or b == 0 else EXP[LOG[a] + LOG[b]]


def syndromes(block, nec):
    """S_k = block(alpha^k), k = 0..nec-1; block[0] is the highest power. All zero = a valid codeword."""
    out = []
    for k in range(nec):
        s = 0
        for c in block:
            s = gmul(s, EXP[k]) ^ c
        out.append(s)
    return out


# ---------- reading the SVG ----------
def svg_to_matrix(svg):
    vb = re.search(r'viewBox="0 0 (\d+) (\d+)"', svg)
    W = int(vb.group(1))
    q = 4
    n = W - 2 * q
    m = [[0] * n for _ in range(n)]
    d = re.search(r'<path fill="#000" d="([^"]*)"', svg).group(1)
    pos = 0
    for mt in re.finditer(r'M(\d+) (\d+)h(\d+)v1h-(\d+)z', d):
        if mt.start() != pos:
            raise ValueError('unexpected path text at %d' % pos)
        pos = mt.end()
        c, r, ln, ln2 = (int(g) for g in mt.groups())
        if ln != ln2:
            raise ValueError('run does not close')
        for k in range(ln):
            m[r - q][c - q + k] = 1
    if pos != len(d):
        raise ValueError('path not fully read')
    return m


_FM = {}


def function_mask(n, v):
    if v in _FM:
        return _FM[v]
    f = [[False] * n for _ in range(n)]

    def box(r0, c0, h, w):
        for r in range(max(r0, 0), min(r0 + h, n)):
            for c in range(max(c0, 0), min(c0 + w, n)):
                f[r][c] = True
    box(0, 0, 9, 9)
    box(0, n - 8, 9, 8)
    box(n - 8, 0, 8, 9)
    for i in range(n):
        f[6][i] = True
        f[i][6] = True
    a = ALIGN[v]
    for r in a:
        for c in a:
            if (r < 9 and c < 9) or (r < 9 and c > n - 10) or (r > n - 10 and c < 9):
                continue
            box(r - 2, c - 2, 5, 5)
    if v >= 7:
        box(0, n - 11, 6, 3)
        box(n - 11, 0, 3, 6)
    _FM[v] = f
    return f


def check_patterns(m, n, v):
    errs = []
    finder = [[1 if (max(abs(r - 3), abs(c - 3)) in (0, 1, 3)) else 0 for c in range(7)] for r in range(7)]
    for (r0, c0) in [(0, 0), (0, n - 7), (n - 7, 0)]:
        for r in range(7):
            for c in range(7):
                if m[r0 + r][c0 + c] != finder[r][c]:
                    errs.append('finder')
    for i in range(8, n - 8):
        if m[6][i] != (i + 1) % 2 or m[i][6] != (i + 1) % 2:
            errs.append('timing')
    if m[4 * v + 9][8] != 1:
        errs.append('dark module')
    for r in ALIGN[v]:
        for c in ALIGN[v]:
            if (r < 9 and c < 9) or (r < 9 and c > n - 10) or (r > n - 10 and c < 9):
                continue
            for dr in range(-2, 3):
                for dc in range(-2, 3):
                    want = 1 if max(abs(dr), abs(dc)) != 1 else 0
                    if m[r + dr][c + dc] != want:
                        errs.append('alignment')
    return sorted(set(errs))


def read_format(m, n):
    # copy 1, bit 14 first: row 8 cols 0-5, (8,7), (8,8), (7,8), then col 8 rows 5..0
    cells1 = [(8, c) for c in range(6)] + [(8, 7), (8, 8), (7, 8)] + [(r, 8) for r in range(5, -1, -1)]
    # copy 2: col 8 from the bottom row up 7 cells, then row 8 cols n-8..n-1
    cells2 = [(r, 8) for r in range(n - 1, n - 8, -1)] + [(8, c) for c in range(n - 8, n)]
    out = []
    for cells in (cells1, cells2):
        w = 0
        for (r, c) in cells:
            w = (w << 1) | m[r][c]
        out.append(w)
    return out


def read_version(m, n):
    # 18 bits, bit i at (i // 3, n - 11 + i % 3) top right and transposed bottom left; bit 0 = least significant
    a = b = 0
    for i in range(18):
        a |= m[i // 3][n - 11 + i % 3] << i
        b |= m[n - 11 + i % 3][i // 3] << i
    return a, b


MASKS = [lambda i, j: (i + j) % 2 == 0, lambda i, j: i % 2 == 0, lambda i, j: j % 3 == 0, lambda i, j: (i + j) % 3 == 0,
         lambda i, j: (i // 2 + j // 3) % 2 == 0, lambda i, j: (i * j) % 2 + (i * j) % 3 == 0,
         lambda i, j: ((i * j) % 2 + (i * j) % 3) % 2 == 0, lambda i, j: ((i + j) % 2 + (i * j) % 3) % 2 == 0]
_MK = {}


def decode(m):
    n = len(m)
    if (n - 17) % 4 or not 21 <= n <= 57:
        raise ValueError('size %d is not version 1-10' % n)
    v = (n - 17) // 4
    pat = check_patterns(m, n, v)
    if pat:
        raise ValueError('pattern errors: ' + ', '.join(pat))
    f1, f2 = read_format(m, n)
    if f1 not in FORMAT_TABLE or f2 != f1:
        raise ValueError('format bits invalid (%s, %s)' % (bin(f1), bin(f2)))
    ec, mask = FORMAT_TABLE[f1]
    if ec != 'M':
        raise ValueError('level is %s, not M' % ec)
    if v >= 7:
        a, b = read_version(m, n)
        if a != version_word(v) or b != a:
            raise ValueError('version bits invalid')
    fm = function_mask(n, v)
    mk = _MK.get((n, mask))
    if mk is None:
        mk = _MK[(n, mask)] = [[1 if MASKS[mask](i, j) else 0 for j in range(n)] for i in range(n)]
    bits = []
    up = True
    j = n - 1
    while j > 0:
        if j == 6:
            j -= 1
        for cnt in range(n):
            i = n - 1 - cnt if up else cnt
            for col in (0, 1):
                jj = j - col
                if not fm[i][jj]:
                    bits.append(m[i][jj] ^ mk[i][jj])
        up = not up
        j -= 2
    nec, groups = BLOCKS_M[v]
    sizes = [d for (cnt, d) in groups for _ in range(cnt)]
    total = sum(sizes) + nec * len(sizes)
    cw = [int(''.join(str(b) for b in bits[k * 8:k * 8 + 8]), 2) for k in range(total)]
    blocks = [[] for _ in sizes]
    k = 0
    for i in range(max(sizes)):
        for b, s in enumerate(sizes):
            if i < s:
                blocks[b].append(cw[k])
                k += 1
    ecs = [[] for _ in sizes]
    for i in range(nec):
        for b in range(len(sizes)):
            ecs[b].append(cw[k])
            k += 1
    for b in range(len(sizes)):
        s = syndromes(blocks[b] + ecs[b], nec)
        if any(s):
            raise ValueError('Reed-Solomon check failed in block %d' % b)
    data = [c for blk in blocks for c in blk]
    bitstr = ''.join(format(c, '08b') for c in data)
    if bitstr[:4] != '0100':
        raise ValueError('not a byte-mode segment')
    cbits = 8 if v <= 9 else 16
    count = int(bitstr[4:4 + cbits], 2)
    p = 4 + cbits
    raw = bytes(int(bitstr[p + 8 * i:p + 8 * i + 8], 2) for i in range(count))
    p += 8 * count
    term = bitstr[p:p + 4]
    if term and set(term) != {'0'}:
        raise ValueError('no terminator after the segment')
    return {'text': raw.decode('utf-8'), 'version': v, 'mask': mask, 'message_bits': bitstr[:p + 4]}


def main():
    src = sys.argv[1]
    items = json.load(open(src, encoding='utf-8'))
    ok = bad = 0
    fails = []
    versions = {}
    seg = {'available': False, 'same': 0, 'differ': 0, 'identical_grid': 0}
    try:
        import segno  # noqa: F401
        seg['available'] = True
        seg['version'] = segno.__version__
    except ImportError:
        segno = None
    neg = {'total': 0, 'rejected': 0}
    for it in items:
        if it.get('expect') == 'fail':  # a deliberately damaged code: the decoder must refuse it (no repair is attempted)
            neg['total'] += 1
            try:
                r = decode(svg_to_matrix(it['svg']))
                if r['text'] != it['payload']:
                    neg['rejected'] += 1
            except Exception:  # noqa: BLE001
                neg['rejected'] += 1
            continue
        try:
            m = svg_to_matrix(it['svg'])
            r = decode(m)
            if r['text'] == it['payload']:
                ok += 1
                versions[r['version']] = versions.get(r['version'], 0) + 1
            else:
                bad += 1
                fails.append({'payload': it['payload'], 'got': r['text']})
            if segno:
                # segno encodes the same text at the same version, level and mask; our decoder must read it back too
                # (this tests the decoder against an encoder it was not written for), and the message bits (mode,
                # count, bytes, terminator) must be the same. The padding after them may differ: segno 1.6.6 adds one
                # extra 0x00 byte before the 0xEC/0x11 pad bytes, which the standard allows readers to ignore.
                q = segno.make_qr(it['payload'], error='m', mode='byte', version=r['version'], mask=r['mask'], boost_error=False)
                grid = [[1 if x else 0 for x in row] for row in q.matrix]
                rs = decode(grid)
                if rs['text'] == it['payload'] and rs['message_bits'] == r['message_bits']:
                    seg['same'] += 1
                else:
                    seg['differ'] += 1
                if grid == m:
                    seg['identical_grid'] += 1
        except Exception as e:  # noqa: BLE001
            bad += 1
            fails.append({'payload': it['payload'], 'error': str(e)})
    res = {'method': 'own Python decoder (ISO/IEC 18004: format BCH, version BCH, mask, zigzag, block split, Reed-Solomon syndromes, byte segment)',
           'decoded_equal': ok, 'failed': bad, 'versions': {str(k): versions[k] for k in sorted(versions)}, 'fails': fails[:10], 'segno': seg, 'damaged': neg}
    json.dump(res, open(os.path.join(os.path.dirname(os.path.abspath(src)), 'labels_qr_result.json'), 'w', encoding='utf-8'), indent=1)
    print('decoder: %d of %d QR codes decoded back to their payload; versions %s' % (ok, len(items) - neg['total'], res['versions']))
    print('damaged codes refused: %d of %d' % (neg['rejected'], neg['total']))
    if seg['available']:
        print('segno %s: our decoder reads its codes and finds the same message bits in %d, differs in %d (identical whole grids: %d; padding may differ)' % (seg['version'], seg['same'], seg['differ'], seg['identical_grid']))
    else:
        print('segno not installed: second method skipped')
    sys.exit(0 if bad == 0 and seg['differ'] == 0 and neg['rejected'] == neg['total'] else 1)


if __name__ == '__main__':
    main()
