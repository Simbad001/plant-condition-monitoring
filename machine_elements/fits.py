"""ISO 286 limits and fits, and the bearing clearance left after the fits and a temperature difference.

Sizes in mm, tolerances and deviations in micrometres (um).
"""
import math

# ---------------------------------------------------------------- size ranges (ISO 286-1, main steps up to 500 mm)
RANGES = [(0, 3), (3, 6), (6, 10), (10, 18), (18, 30), (30, 50), (50, 80), (80, 120), (120, 180), (180, 250),
          (250, 315), (315, 400), (400, 500)]

# ISO 286-1 table 1, standard tolerance grades IT5..IT11 in um (VERIFY). One row per range above.
IT_TABLE = {
    5: [4, 5, 6, 8, 9, 11, 13, 15, 18, 20, 23, 25, 27],
    6: [6, 8, 9, 11, 13, 16, 19, 22, 25, 29, 32, 36, 40],
    7: [10, 12, 15, 18, 21, 25, 30, 35, 40, 46, 52, 57, 63],
    8: [14, 18, 22, 27, 33, 39, 46, 54, 63, 72, 81, 89, 97],
    9: [25, 30, 36, 43, 52, 62, 74, 87, 100, 115, 130, 140, 155],
    10: [40, 48, 58, 70, 84, 100, 120, 140, 160, 185, 210, 230, 250],
    11: [60, 75, 90, 110, 130, 160, 190, 220, 250, 290, 320, 360, 400],
}
# multiples of the tolerance factor i for IT5..IT16 (ISO 286-1)
IT_MULT = {5: 7, 6: 10, 7: 16, 8: 25, 9: 40, 10: 64, 11: 100, 12: 160, 13: 250, 14: 400, 15: 640, 16: 1000}

# ISO 286-2 fundamental deviations for shafts in um, one value per range (VERIFY).
# d, e, f, g: upper deviation es (negative, magnitude listed); k (IT4..IT7), m, n, p: lower deviation ei.
FD_TABLE = {
    "d": [20, 30, 40, 50, 65, 80, 100, 120, 145, 170, 190, 210, 230],
    "e": [14, 20, 25, 32, 40, 50, 60, 72, 85, 100, 110, 125, 135],
    "f": [6, 10, 13, 16, 20, 25, 30, 36, 43, 50, 56, 62, 68],
    "g": [2, 4, 5, 6, 7, 9, 10, 12, 14, 15, 17, 18, 20],
    "k": [0, 1, 1, 1, 2, 2, 2, 3, 3, 4, 4, 4, 5],
    "m": [2, 4, 6, 7, 8, 9, 11, 13, 15, 17, 20, 21, 23],
    "n": [4, 8, 10, 12, 15, 17, 20, 23, 27, 31, 34, 37, 40],
    "p": [6, 12, 15, 18, 22, 26, 32, 37, 43, 50, 56, 62, 68],
}


def range_index(size):
    """Index of the ISO size range that holds size (a range includes its upper limit: 50 belongs to 30..50)."""
    if not (0 < size <= 500):
        raise ValueError("size must be above 0 and at most 500 mm")
    for k, (lo, hi) in enumerate(RANGES):
        if lo < size <= hi:
            return k
    raise ValueError("size out of range")


def geometric_mean(size):
    lo, hi = RANGES[range_index(size)]
    return math.sqrt(max(lo, 1) * hi)


def tolerance_factor(size):
    """i = 0.45 D^(1/3) + 0.001 D (um), D = geometric mean of the range limits in mm (first range: 1..3)."""
    D = geometric_mean(size)
    return 0.45 * D ** (1 / 3) + 0.001 * D


def it_formula(size, grade):
    """IT value straight from the formula, not rounded."""
    if grade not in IT_MULT:
        raise ValueError("grade must be IT5..IT16")
    return IT_MULT[grade] * tolerance_factor(size)


def it_value(size, grade):
    """Standard tolerance IT (um), returned as (value, 'table'). IT5..IT11 come from the ISO table. IT12..IT16 are ten
    times the grade five steps lower (ISO 286-1: from IT6 upwards the standard tolerances are multiplied by 10 at
    each fifth step), so they are table values too, not rounded formula values."""
    if grade in IT_TABLE:
        return float(IT_TABLE[grade][range_index(size)]), "table"
    if 12 <= grade <= 16:
        return float(10 * IT_TABLE[grade - 5][range_index(size)]), "table"
    raise ValueError("grade must be IT5..IT16")


def fd_formula(letter, size, grade=7):
    """Fundamental deviation of a shaft from the ISO formulas (um, signed, not rounded).
    d: es = -16 D^0.44; e: es = -11 D^0.41; f: es = -5.5 D^0.41; g: es = -2.5 D^0.34; h: es = 0;
    k: ei = 0.6 D^(1/3) for IT4..IT7 (else 0); m: ei = IT7 - IT6; n: ei = 5 D^0.34; p: ei = IT7 + 0..5."""
    D = geometric_mean(size)
    if letter == "d":
        return -16 * D ** 0.44
    if letter == "e":
        return -11 * D ** 0.41
    if letter == "f":
        return -5.5 * D ** 0.41
    if letter == "g":
        return -2.5 * D ** 0.34
    if letter == "h":
        return 0.0
    if letter == "k":
        return 0.6 * D ** (1 / 3) if 4 <= grade <= 7 else 0.0
    if letter == "m":
        return it_formula(size, 7) - it_formula(size, 6)
    if letter == "n":
        return 5 * D ** 0.34
    if letter == "p":
        return it_formula(size, 7)    # plus 0..5 um in the standard; the table value is used for limits
    raise ValueError(f"no formula for '{letter}'")


SHAFT_LETTERS = ("d", "e", "f", "g", "h", "js", "k", "m", "n", "p")
HOLE_LETTERS = ("D", "E", "F", "G", "H", "JS", "K", "M", "N", "P")


def _shaft_fd(letter, size, grade):
    """Shaft fundamental deviation (um, signed) from the table."""
    k = range_index(size)
    if letter == "h":
        return 0.0
    if letter in ("d", "e", "f", "g"):
        return -float(FD_TABLE[letter][k])
    if letter == "k":
        return float(FD_TABLE["k"][k]) if 4 <= grade <= 7 else 0.0
    return float(FD_TABLE[letter][k])


def shaft_limits(letter, grade, size):
    """(es, ei) in um for a shaft tolerance such as g6 -> shaft_limits('g', 6, 50) = (-9, -25)."""
    if letter not in SHAFT_LETTERS:
        raise ValueError(f"shaft letter must be one of {SHAFT_LETTERS}")
    it, _ = it_value(size, grade)
    if letter == "js":
        return it / 2, -it / 2
    fd = _shaft_fd(letter, size, grade)
    if letter in ("d", "e", "f", "g", "h"):
        return fd, fd - it
    return fd + it, fd


def hole_limits(letter, grade, size):
    """(ES, EI) in um for a hole tolerance such as H7 -> hole_limits('H', 7, 50) = (25, 0).
    D..H: EI = -es of the shaft letter. JS: +-IT/2. K, M, N (up to IT8) and P (up to IT7):
    ES = -ei + delta, delta = IT(n) - IT(n-1) (no delta up to 3 mm). Above those grades: N: ES = 0 (over 3 mm),
    M, P: ES = -ei. ISO 286-1 Table 3 special cases: M6 from 250 to 315 mm has ES = -9 um (not -11); K above IT8
    is given only up to 3 mm and N above IT8 not up to 1 mm, so those raise an error."""
    if letter not in HOLE_LETTERS:
        raise ValueError(f"hole letter must be one of {HOLE_LETTERS}")
    it, _ = it_value(size, grade)
    if letter == "JS":
        return it / 2, -it / 2
    low = letter.lower()
    if letter in ("D", "E", "F", "G", "H"):
        EI = -_shaft_fd(low, size, grade) + 0.0     # + 0.0 turns -0.0 into 0.0
        return EI + it, EI
    ei = _shaft_fd(low, size, 7 if letter == "K" else grade)
    limit = 7 if letter == "P" else 8
    if letter == "K" and grade > 8 and size > 3:
        raise ValueError("K above IT8 is given by ISO 286-1 only up to 3 mm")
    if letter == "N" and grade > 8 and size <= 1:
        raise ValueError("N above IT8 is not used up to 1 mm (ISO 286-1)")
    if letter == "M" and grade == 6 and 250 < size <= 315:
        return -9.0, -9.0 - it
    if grade <= limit:
        delta = 0.0 if size <= 3 else it - it_value(size, grade - 1)[0]
        ES = -ei + delta
    elif letter in ("K", "N") and size > 3:
        ES = 0.0
    else:
        ES = -ei
    return ES, ES - it


def parse_tolerance(code):
    """'g6' -> ('g', 6); 'H7' -> ('H', 7); 'js5' -> ('js', 5)."""
    code = code.strip()
    i = 0
    while i < len(code) and code[i].isalpha():
        i += 1
    letter, grade = code[:i], code[i:]
    if not letter or not grade.isdigit():
        raise ValueError(f"cannot read tolerance '{code}'")
    return letter, int(grade)


def fit(size, hole, shaft):
    """Fit between a hole and a shaft, e.g. fit(50, 'H7', 'g6'). Clearances in um: positive = play,
    negative = interference."""
    hl, hg = parse_tolerance(hole)
    sl, sg = parse_tolerance(shaft)
    ES, EI = hole_limits(hl, hg, size)
    es, ei = shaft_limits(sl, sg, size)
    cmax, cmin = ES - ei, EI - es
    kind = "clearance" if cmin >= 0 else "interference" if cmax <= 0 else "transition"
    return dict(hole=(ES, EI), shaft=(es, ei), max_clearance=cmax, min_clearance=cmin, kind=kind)


# ---------------------------------------------------------------- residual bearing clearance
STEEL_ALPHA = 12e-6     # 1/K, bearing and shaft steel


def raceway_diameters(d, D, ball=True):
    """Rough raceway diameters when the maker's values are unknown. Outer E = (4D + d)/5 for ball bearings and
    (3D + d)/4 for roller bearings (NSK technical catalogue E728, 4.5). Inner F = (3d + D)/4 (estimate, not from NSK)."""
    return (3 * d + D) / 4, ((4 * D + d) / 5 if ball else (d + 3 * D) / 4)


def residual_clearance(c0_um, d, D, shaft_interference_um=0.0, housing_interference_um=0.0, dT_inner_outer=0.0,
                       F=None, E=None, d_bore_shaft=0.0, D_housing_outer=None, alpha=STEEL_ALPHA, ball=True):
    """Radial internal clearance left in service (um).

    c0_um                  clearance of the unmounted bearing (radial internal clearance, um)
    shaft_interference_um  effective interference of the inner ring on the shaft (um, diameter, after smoothing)
    housing_interference_um effective interference of the outer ring in the housing (um, diameter)
    dT_inner_outer         inner ring warmer than outer ring by this many kelvin
    F, E                   inner and outer raceway diameters (mm); estimated from d, D when not given
    ball                   True for ball bearings, False for roller bearings (only used for the E estimate)
    d_bore_shaft           bore of a hollow shaft (mm), 0 for a solid shaft
    D_housing_outer        outside diameter of the housing around the ring (mm), None for a stiff, thick housing

    Formulas (thick-walled rings, same steel for ring, shaft and housing, elastic, no rotation):
    inner raceway grows    dF = I_shaft (d/F) (1 - (d0/d)^2) / (1 - (d0/F)^2)
    outer raceway shrinks  dE = I_housing (E/D) (1 - (D/DH)^2) / (1 - (E/DH)^2)
    temperature            dT_term = alpha dT dm, dm = (d + D)/2
    residual               c = c0 - dF - dE - dT_term
    Limits: not for light-alloy housings or very thin rings; rough raceway diameters give a few % error."""
    Fe, Ee = raceway_diameters(d, D, ball)
    F = F or Fe
    E = E or Ee
    d0 = d_bore_shaft or 0.0
    dF = shaft_interference_um * (d / F) * (1 - (d0 / d) ** 2) / (1 - (d0 / F) ** 2)
    if D_housing_outer:
        dE = housing_interference_um * (E / D) * (1 - (D / D_housing_outer) ** 2) / (1 - (E / D_housing_outer) ** 2)
    else:
        dE = housing_interference_um * (E / D)
    dTc = alpha * dT_inner_outer * (d + D) / 2 * 1000.0    # mm -> um
    c = c0_um - dF - dE - dTc
    return dict(residual=c, inner_fit=dF, outer_fit=dE, temperature=dTc, F=F, E=E,
                preloaded=c < 0)
