"""Rolling bearings: record, fault frequencies, ISO 281 life, duty conversion.

Ported from the Simbad bearing code (bearing-universal.ts, bearing-db.ts, diagnostics.bearingFrequencies,
rul.l10Hours, duty-life.ts) so that both give the same numbers. The shared cases in
docs/shared-cases/bearings.json are checked by this module's tests and by PlantPulse.

Units: lengths in mm, loads in kN (any unit works as long as C and P use the same), speed in rpm,
viscosity in mm^2/s (cSt), frequencies as shaft orders (multiples of shaft speed) or Hz.
"""
import math
import re

# ---------------------------------------------------------------- example bearings (public data only)
# Each value is written out with its source. Catalogue banks are not part of this repository.
EXAMPLE_BEARINGS = [
    dict(designation="6205-2RS JEM SKF", base="6205", type="Deep groove ball", d=25.0, D=52.0, B=15.0,
         z=9, dw=7.94, dm=39.04, alpha=0.0, C=14.8, C0=7.8, Cu=0.335, quality="published",
         source="Geometry: Case Western Reserve University bearing data centre, drive-end bearing page "
                "(0.3126 in ball, 1.537 in pitch). C, C0, Pu: SKF catalogue 6205 (VERIFY)."),
    dict(designation="6203-2RS JEM SKF", base="6203", type="Deep groove ball", d=17.0, D=40.0, B=12.0,
         z=8, dw=6.746, dm=28.50, alpha=0.0, C=9.95, C0=4.75, Cu=0.2, quality="published",
         source="Geometry: CWRU fan-end bearing page (0.2656 in ball, 1.122 in pitch, factors give 8 balls). "
                "C, C0, Pu: SKF catalogue 6203 (VERIFY)."),
    dict(designation="Rexnord ZA-2115", base="ZA-2115", type="Double row spherical roller", d=None, D=None, B=None,
         z=16, dw=8.407, dm=71.50, alpha=15.17, C=None, C0=None, Cu=None, quality="published",
         source="NASA IMS bearing data readme (Qiu et al. 2006): 16 rollers per row, 0.331 in roller, "
                "2.815 in pitch, 15.17 deg. Ratings not given."),
]

QUALITY = ("published", "cross-referenced", "estimated", "not available")
# Simbad's geometry_kind -> data quality tag used here
KIND_TO_QUALITY = {"published": "published", "published_factors": "published", "cross_ref": "cross-referenced",
                   "estimated": "estimated", "not_available": "not available"}
KIND_RANK = {"published": 0, "published_factors": 1, "cross_ref": 2, "estimated": 3, "not_available": 4}


def _num(v):
    return v if isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) else None


# ---------------------------------------------------------------- designation matching (Simbad normalizeDesignation)
_TYPE_WORDS = re.compile(r"\b(rillenkugellager|schr(ä|ae)gkugellager|zylinderrollenlager|kegelrollenlager|pendelrollenlager|"
                         r"pendelkugellager|spindellager|vierpunktlager|axial-?\w*lager|nadellager|nadelhülse|nadelhuelse|"
                         r"deep groove ball bearing|bearing)\b", re.I)
_SAFE = re.compile(r"^(2RSH|2RS1|2RS|RS1|RSH|RS|2RZ|RZ|2ZRNR|ZNR|2ZR|2Z|ZZ|Z|NR|N|C[2-5]|P[56]|VV|DDU|DU)$")
_GLUED = re.compile(r"(2RSH|2RS1|2RS|2RZ|2ZRNR|2ZR|ZZ|DDU|VV|NR|C[2-5])$")


def normalize_designation(name):
    """'Rillenkugellager 6205.2RS C3' -> '6205'. Only seal/shield and clearance/tolerance suffixes are removed;
    geometry suffixes (E, AC, B ...) stay: '7205 BE' -> '7205BE'. The slash bore code stays: '60/22'."""
    s = _TYPE_WORDS.sub(" ", name.upper())
    s = re.sub(r'"[^"]*"|\([^)]*\)', " ", s)
    s = re.sub(r"(\d)/(\d)", "\\1§\\2", s).strip()
    tokens = [t.replace("§", "/") for t in re.split(r"[\s\-./]+", s) if t]
    i, prefix = 0, ""
    while i < len(tokens) and not re.search(r"\d", tokens[i]):
        if re.fullmatch(r"[A-Z]{1,4}", tokens[i]):
            prefix += tokens[i]
        i += 1
    if i >= len(tokens):
        return re.sub(r"[\s\-./]+", "", s)
    m = re.fullmatch(r"([A-Z]*\d+(?:/\d+)?)([A-Z0-9]*)", tokens[i])
    if not m:
        return re.sub(r"[\s\-./]+", "", prefix + "".join(tokens[i:]))
    rest = [t for t in [m.group(2)] + tokens[i + 1:] if t]
    keep = []
    for t in rest:
        if _SAFE.match(t):
            continue
        g = _GLUED.search(t)
        if g and len(t) > len(g.group(0)):
            t = t[: g.start()]
        if t:
            keep.append(t)
    return prefix + m.group(1) + "".join(keep)


# ---------------------------------------------------------------- geometry from published fault factors
def geometry_from_factors(bpfo, bpfi, bsf=None, bore=None, od=None):
    """Equivalent geometry that reproduces published fault factors (orders).
    N = BPFO + BPFI; r = (BPFI - BPFO)/N; with BSF: k = dw/dm = (1 - r^2)/(2 BSF), alpha = acos(r/k);
    without BSF: alpha = 0, dw/dm = r. Returns None when the factors are unusable."""
    if not (bpfo and bpfi and bpfo > 0 and bpfi > bpfo):
        return None
    s = bpfo + bpfi
    r = (bpfi - bpfo) / s
    z = round(s) if abs(s - round(s)) < 0.02 else s
    dm = (bore + od) / 2 if bore and od else 100.0
    if bsf and bsf > 0:
        k = (1 - r * r) / (2 * bsf)
        c = r / k
        if 0 < k < 1 and c <= 1:
            return dict(z=z, dm=dm, dw=k * dm, alpha=math.degrees(math.acos(min(1.0, c))), bsf_verified=True)
    return dict(z=z, dm=dm, dw=r * dm, alpha=0.0, bsf_verified=False)


# ---------------------------------------------------------------- rough estimates from dimensions (Simbad bearing-db)
def contact_angle_from_designation(name):
    """Angular-contact suffix -> contact angle (estimate): C 15, E/AC 25, A 30, B 40 deg. None when not angular."""
    m = re.search(r"(?:^|[^0-9])(?:HC|HS|XC|B)?(7(?:0|2|3|18|19)\d{2})\s*[-./]?\s*([A-Z]{1,3})?", name.upper())
    if not m:
        return 15.0 if re.search("spindellager", name, re.I) else None
    suf = m.group(2) or ""
    if suf.startswith("AC"):
        return 25.0
    for p, a in (("B", 40.0), ("C", 15.0), ("E", 25.0), ("A", 30.0)):
        if suf.startswith(p):
            return a
    if re.search("spindellager", name, re.I):
        return 15.0
    return 40.0 if re.match(r"7[23]", m.group(1)) else 15.0


def estimate_geometry(d, D, width=None, btype="", alpha=None, designation=""):
    """Rough internal geometry from bore d and outside diameter D. Always tagged 'estimated'.
    dm = (d + D)/2, dw = 0.3 (D - d), z = round(pi dm / (1.3 dw)), at least 3."""
    t = btype or ""
    dm = (d + D) / 2
    thrust = re.match("thrust", t, re.I) is not None
    needle_thrust = bool(re.search("thrust needle", t, re.I) and width and width > 0)
    dw = width if needle_thrust else 0.3 * (D - d)
    z = max(3, _round_half_up(math.pi * dm / (dw * (1.25 if needle_thrust else 1.3))))
    if alpha is None:
        if thrust:
            alpha = 90.0
        elif re.search(r"angular|schräg|7\d{3}", t, re.I):
            a = contact_angle_from_designation(designation)
            alpha = 40.0 if a is None else a
        elif re.search("taper|kegel", t, re.I):
            alpha = 15.0
        else:
            alpha = 0.0
    return dict(dm=_round2(dm), dw=_round2(dw), z=z, alpha=alpha, quality="estimated")


def _round_half_up(x):
    return int(math.floor(x + 0.5))


def _round2(x):
    """Two decimals the way JavaScript's Math.round(x * 100) / 100 does it (same result in PlantPulse)."""
    return math.floor(x * 100 + 0.5) / 100


def is_roller(btype):
    """Simbad rul.isRoller: roller/needle/taper/cylindrical/spherical roller types use p = 10/3."""
    return bool(btype) and re.search(r"roller|rollen|nadel|needle|taper|kegel|cylindr|zylind|spherical roller|pendelrollen",
                                     btype, re.I) is not None


def estimate_ratings(z, dw, dm, d, D, alpha=0.0, btype="", designation="", width=None):
    """Rough C, C0 (kN) and grease speed limit from geometry (Simbad approximateRatings). An estimate only."""
    if not (z and dw and dm and d and D):
        return None
    t = f"{btype} {designation}"
    cos = math.cos(math.radians(alpha or 0.0))
    roller = re.search(r"roller|rolle|needle|nadel|taper|kegel|^\s*(hk|nk|rna|nu|nj|axk|nkx|nx|rax)", t, re.I) is not None
    thrust = re.search(r"axial|thrust|^\s*(axk|ax|rax)", t, re.I) is not None
    gamma = dw * cos / dm
    if roller:
        L = 0.7 * (width if width is not None else dw * 1.5)
        C = 88 * (L * cos) ** (7 / 9) * z ** 0.75 * dw ** (29 / 27)
        C0 = 44 * (1 - gamma) * z * L * dw * (1 if thrust else cos)
    else:
        C = 1.3 * 40 * cos ** 0.7 * z ** (2 / 3) * min(dw, 25.4) ** 1.8
        C0 = 12.3 * z * dw * dw * cos
    ndm = 150_000 if thrust else 300_000 if roller else 500_000
    dmm = (d + D) / 2
    return dict(C=_round2(C / 1000), C0=_round2(C0 / 1000), n_max=_round_half_up(ndm / dmm / 100) * 100)


# ---------------------------------------------------------------- bearing record
def bearing_record(row):
    """A catalogue-style row -> bearing record with geometry, ratings and a data-quality tag.
    row keys (Simbad bearings_data names): designation, base_designation, bearing_type, d_mm, D_mm, B_mm,
    C_kN, C0_kN, z, dw_mm, dm_mm, contact_angle_deg, geometry_kind, bpfo, bpfi, bsf, source.
    'published' and 'cross_ref' rows keep their geometry; factor-only rows get an equivalent geometry;
    'estimated' rows are tagged so the user knows the frequencies are rough."""
    kind = row.get("geometry_kind") or "not_available"
    z, dw, dm = _num(row.get("z")), _num(row.get("dw_mm")), _num(row.get("dm_mm"))
    rec = dict(designation=row.get("designation"), type=row.get("bearing_type"), d=_num(row.get("d_mm")),
               D=_num(row.get("D_mm")), B=_num(row.get("B_mm")) or _num(row.get("T_mm")), C=_num(row.get("C_kN")),
               C0=_num(row.get("C0_kN")), quality=KIND_TO_QUALITY.get(kind, "not available"),
               geometry=None, note="", source=row.get("source") or "?")
    if kind != "not_available" and z is not None and dw is not None and dm is not None:
        rec["geometry"] = dict(z=z, dw=dw, dm=dm, alpha=_num(row.get("contact_angle_deg")) or 0.0)
    elif kind != "not_available":
        eq = geometry_from_factors(_num(row.get("bpfo")), _num(row.get("bpfi")), _num(row.get("bsf")), rec["d"], rec["D"])
        if eq:
            rec["geometry"] = dict(z=eq["z"], dw=eq["dw"], dm=eq["dm"], alpha=eq["alpha"])
            rec["note"] = "equivalent geometry from published fault factors" + ("" if eq["bsf_verified"] else " (BSF not verified)")
    if kind == "published_factors" and not (rec["d"] and rec["D"]):
        rec["note"] = (rec["note"] + "; " if rec["note"] else "") + "secondary source without dimensions - verify"
    return rec


def best_match(name, rows, bore=None):
    """Most reliable row with the same normalised designation (or base designation); bore must agree within 0.6 mm."""
    n = normalize_designation(name)

    def rank(r):
        if r.get("geometry_kind") == "published_factors" and not (r.get("d_mm") and r.get("D_mm")):
            return 2.5
        return KIND_RANK.get(r.get("geometry_kind") or "", 9)

    hits = [r for r in rows if normalize_designation(r["designation"]) == n
            or (r.get("base_designation") and normalize_designation(r["base_designation"]) == n)]
    hits = [r for r in hits if not (bore and r.get("d_mm") and abs(r["d_mm"] - bore) > 0.6)]
    hits.sort(key=rank)
    return hits[0] if hits else None


# ---------------------------------------------------------------- fault frequencies
def fault_orders(z, dw, dm, alpha_deg=0.0):
    """Fault frequencies as multiples of shaft speed (outer ring fixed, inner ring turning).
    r = (dw/dm) cos(alpha)
    BPFO = z/2 (1 - r)   ball pass, outer race
    BPFI = z/2 (1 + r)   ball pass, inner race
    BSF  = dm/(2 dw) (1 - r^2)   ball spin (one contact per turn; some sources quote 2 x BSF)
    FTF  = 1/2 (1 - r)   cage"""
    if not (z > 0 and dw > 0 and dm > dw):
        raise ValueError("need z > 0, dw > 0 and dm > dw")
    r = dw / dm * math.cos(math.radians(alpha_deg))
    return dict(BPFO=z / 2 * (1 - r), BPFI=z / 2 * (1 + r), BSF=dm / (2 * dw) * (1 - r * r), FTF=0.5 * (1 - r))


def fault_frequencies(z, dw, dm, alpha_deg, rpm, band_pct=4.0):
    """Fault frequencies in Hz at shaft speed rpm, each with a search band +/- band_pct %
    (default 4 %, use 3 to 5 % for speed uncertainty and slip of the rolling elements)."""
    if not (0 < band_pct < 50):
        raise ValueError("band_pct must be between 0 and 50")
    fs = rpm / 60.0
    out = {}
    for k, o in fault_orders(z, dw, dm, alpha_deg).items():
        f = o * fs
        out[k] = dict(order=o, hz=f, lo=f * (1 - band_pct / 100), hi=f * (1 + band_pct / 100))
    return out


# ---------------------------------------------------------------- ISO 281 life
def life_exponent(roller):
    return 10 / 3 if roller else 3.0


def l10_revolutions(C, P, roller):
    """Basic rating life in millions of revolutions, L10 = (C/P)^p."""
    if not (C > 0 and P > 0):
        return None
    return (C / P) ** life_exponent(roller)


def l10_hours(C, P, rpm, roller):
    """Basic rating life in hours, L10h = 1e6/(60 n) (C/P)^p (same as Simbad rul.l10Hours)."""
    if not (C > 0 and P > 0 and rpm > 0):
        return None
    return 1e6 / (60 * rpm) * (C / P) ** life_exponent(roller)


# ISO 281:2007 table 12, life modification factor for reliability (VERIFY)
A1_TABLE = [(90, 1.0), (95, 0.64), (96, 0.55), (97, 0.47), (98, 0.37), (99, 0.25), (99.2, 0.22), (99.4, 0.19),
            (99.6, 0.16), (99.8, 0.12), (99.9, 0.093), (99.92, 0.087), (99.94, 0.08), (99.95, 0.077)]


def a1_factor(reliability_pct):
    """a1 from the ISO 281 table; only the tabulated reliabilities are accepted (no interpolation)."""
    for r, a in A1_TABLE:
        if abs(r - reliability_pct) < 1e-9:
            return a
    raise ValueError(f"reliability {reliability_pct} % is not in the ISO 281 table: {[r for r, _ in A1_TABLE]}")


def rated_viscosity(rpm, dm):
    """nu1, the viscosity needed for adequate lubrication (mm^2/s), ISO 281 / maker charts in formula form:
    n < 1000 rpm: nu1 = 45000 n^-0.83 dm^-0.5;  n >= 1000 rpm: nu1 = 4500 n^-0.5 dm^-0.5  (dm in mm). VERIFY"""
    if not (rpm > 0 and dm > 0):
        raise ValueError("need rpm > 0 and dm > 0")
    if rpm < 1000:
        return 45000 * rpm ** -0.83 * dm ** -0.5
    return 4500 * rpm ** -0.5 * dm ** -0.5


# ISO 281:2007 table 13, contamination factor eC ranges (VERIFY). (level, dm < 100 mm, dm >= 100 mm)
EC_TABLE = [
    ("extreme cleanliness (particles about the lubricant film size, lab)", (1.0, 1.0), (1.0, 1.0)),
    ("high cleanliness (oil through very fine filter; sealed greased bearings)", (0.6, 0.8), (0.8, 0.9)),
    ("normal cleanliness (oil through fine filter; shielded greased bearings)", (0.5, 0.6), (0.6, 0.8)),
    ("slight contamination", (0.3, 0.5), (0.4, 0.6)),
    ("typical contamination (no integral seals, coarse filter, wear particles)", (0.1, 0.3), (0.2, 0.4)),
    ("severe contamination (high ingress, poor sealing)", (0.0, 0.1), (0.0, 0.1)),
    ("very severe contamination", (0.0, 0.0), (0.0, 0.0)),
]

# ISO 281:2007 equations for a_ISO (VERIFY): constants (c1, k-coefficients per kappa band, power on x, outer exponent)
_AISO = {
    "radial ball": (2.5671, (2.2649, 0.054381), (1.9987, 0.19087), (1.9987, 0.071739), 0.83, 1 / 3, -9.3, 1.0),
    "radial roller": (1.5859, (1.3993, 0.054381), (1.2348, 0.19087), (1.2348, 0.071739), 1.0, 0.4, -9.185, 1.0),
    "thrust ball": (2.5671, (2.2649, 0.054381), (1.9987, 0.19087), (1.9987, 0.071739), 0.83, 1 / 3, -9.3, 3.0),
    "thrust roller": (1.5859, (1.3993, 0.054381), (1.2348, 0.19087), (1.2348, 0.071739), 1.0, 0.4, -9.185, 2.5),
}
AISO_CAP = 50.0


def a_iso(kind, kappa, ec, cu, P):
    """Life modification factor a_ISO (ISO 281:2007 clause 9.3), capped at 50.
    x = eC Cu / P (thrust: eC Cu / (3 Pa) ball, / (2.5 Pa) roller).
    a_ISO = 0.1 [1 - (c1 - c2/kappa^e)^q x^w]^v, kappa limited to 4 (above 4 use 4). Below kappa 0.1 the ISO 281
    calculation is not valid, so no value is given (None). Returns (value or None, notes)."""
    if kind not in _AISO:
        raise ValueError(f"kind must be one of {list(_AISO)}")
    if not (kappa > 0 and P > 0 and cu >= 0 and 0 <= ec <= 1):
        raise ValueError("need kappa > 0, P > 0, Cu >= 0, 0 <= eC <= 1")
    c1, lo, mid, hi, q, w, v, div = _AISO[kind]
    notes = []
    k = kappa
    if k > 4:
        k = 4.0
        notes.append("kappa above 4: 4 used (ISO 281)")
    if k < 0.1:
        notes.append("kappa below 0.1: outside ISO 281, the calculation is not valid (no a_ISO); expect wear")
        return None, notes
    c2, e = lo if k < 0.4 else mid if k < 1 else hi
    x = ec * cu / (div * P)
    base = c1 - c2 / k ** e
    inner = 1 - (max(base, 0.0) ** q) * x ** w
    if inner <= 0:
        notes.append("formula outside its range: a_ISO set to the cap 50")
        return AISO_CAP, notes
    val = 0.1 * inner ** v
    if val > AISO_CAP:
        notes.append("a_ISO capped at 50")
        val = AISO_CAP
    return val, notes


def modified_life_hours(C, P, rpm, roller, reliability_pct=90, nu=None, dm=None, ec=None, cu=None, kind=None):
    """Lnm = a1 a_ISO L10 in hours. Without viscosity, dm, eC and Cu, a_ISO = 1 is used and stated."""
    l10 = l10_hours(C, P, rpm, roller)
    if l10 is None:
        return None
    a1 = a1_factor(reliability_pct)
    out = dict(L10h=l10, a1=a1, a_iso=1.0, kappa=None, nu1=None, notes=[])
    if None not in (nu, dm, ec, cu):
        nu1 = rated_viscosity(rpm, dm)
        kappa = nu / nu1
        kind = kind or ("radial roller" if roller else "radial ball")
        a, notes = a_iso(kind, kappa, ec, cu, P)
        out.update(a_iso=a, kappa=kappa, nu1=nu1, notes=notes)
    else:
        out["notes"].append("a_ISO = 1 (viscosity, dm, eC or Cu not given)")
    out["Lnmh"] = None if out["a_iso"] is None else a1 * out["a_iso"] * l10
    return out


# ---------------------------------------------------------------- duty conversion (Simbad duty-life.ts)
def acceleration_factor(rpm, load, rpm_ref, load_ref, p):
    """Hours at the reference duty that one hour at (rpm, load) is worth: (n/n0) (P/P0)^p."""
    return (rpm / rpm_ref) * (load / load_ref) ** p


def equivalent_reference_hours(blocks, rpm_ref, load_ref, p):
    """Sum of hours x acceleration factor over duty blocks [(hours, rpm, load), ...]."""
    return sum(h * acceleration_factor(n, P, rpm_ref, load_ref, p) for h, n, P in blocks)


def equivalent_load(blocks, p):
    """Equivalent constant load of a load spectrum (ISO 281): P = (sum(U_i P_i^p) / sum(U_i))^(1/p),
    U_i = revolutions in block i = hours x rpm. Also returns the mean speed (time-weighted)."""
    rev = [h * n for h, n, _ in blocks]
    tot = sum(rev)
    if not tot > 0:
        raise ValueError("no revolutions in the spectrum")
    P = (sum(u * L ** p for u, (_, _, L) in zip(rev, blocks)) / tot) ** (1 / p)
    hours = sum(h for h, _, _ in blocks)
    return dict(P=P, rpm_mean=tot / hours, revolutions=tot * 60)
