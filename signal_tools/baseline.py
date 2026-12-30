"""Baseline capture, comparison of a new reading against it, and a trend CSV.

A summary (baseline or reading) holds the time-domain numbers and the RMS in each named band. Same rules as
PlantPulse src/monitoring/baseline.ts (shared cases in docs/shared-cases/signal.json).
"""
import math
from decimal import Decimal, ROUND_HALF_UP

import numpy as np

from spectrum import amplitude_spectrum, band_rms, _check
from evidence import es_number

DEFAULT_CHANGE_DB = 6.0     # 6 dB = the level has doubled (or halved)
STORE_DIGITS = 10           # ratio and dB are kept to 10 significant digits: Python's and JavaScript's log10 can differ
                            # in the last bit, and the evidence hash must not depend on which language built the file
DB_SLACK = 1e-9             # absorbs float rounding, so a band exactly on the line counts as changed in both languages


def summarize(x, fs, bands, label="", taken_at="", win="hann"):
    """bands: list of {name, lo, hi, integrate (optional), scale (optional)}.

    overall_rms = RMS of (x - mean); peak = largest |x - mean|; crest = peak / overall_rms;
    kurtosis = mean((x - mean)^4) / overall_rms^4 (3 for Gaussian noise, 1.5 for a sine, high for impacts).
    """
    x = _check(x, fs)
    names = [b["name"] for b in bands]
    if len(set(names)) != len(names):
        raise ValueError("band names must be different")
    d = x - x.mean()
    rms = float(np.sqrt(np.mean(d * d)))
    peak = float(np.max(np.abs(d)))
    spec = amplitude_spectrum(x, fs, win)
    out = dict(label=label, taken_at=taken_at, fs=float(fs), n=len(x), window=win,
               overall_rms=rms, peak=peak,
               crest=(peak / rms) if rms > 0 else None,
               kurtosis=float(np.mean(d ** 4) / rms ** 4) if rms > 0 else None,
               bands=[])
    for b in bands:
        out["bands"].append(dict(name=b["name"], lo=float(b["lo"]), hi=float(b["hi"]),
                                 integrate=bool(b.get("integrate", False)), scale=float(b.get("scale", 1.0)),
                                 rms=band_rms(spec, b["lo"], b["hi"], b.get("integrate", False), b.get("scale", 1.0))))
    return out


def compare(base, now, change_db=DEFAULT_CHANGE_DB):
    """Band by band: ratio = now / baseline, dB = 20 log10(ratio), changed when |dB| >= change_db.

    Bands are matched by name; a band missing on either side is an error, because a silent skip would hide a change.
    |dB| is compared with change_db - 1e-9 so that float rounding cannot move a band that sits exactly on the line.
    A baseline band of exactly 0 gives ratio and dB None and counts as changed if the new value is above 0.
    """
    bn = {b["name"]: b for b in base["bands"]}
    nn = {b["name"]: b for b in now["bands"]}
    if set(bn) != set(nn):
        raise ValueError(f"bands differ: baseline {sorted(bn)}, reading {sorted(nn)}")
    rows = []
    for b in base["bands"]:
        a, c = b["rms"], nn[b["name"]]["rms"]
        if a > 0:
            db = round_sig(20 * math.log10(c / a), STORE_DIGITS) if c > 0 else None
            r = round_sig(c / a, STORE_DIGITS)
            changed = db is None or abs(db) >= change_db - DB_SLACK
        else:
            r, db, changed = None, None, c > 0
        direction = "up" if (db is not None and db > 0) or (a == 0 and c > 0) else ("down" if db is None or db < 0 else "same")
        rows.append(dict(name=b["name"], baseline=a, now=c, ratio=r, db=db, changed=bool(changed), direction=direction))
    changed = [r["name"] for r in rows if r["changed"]]
    dbs = [r["db"] for r in rows if r["db"] is not None]
    worst = max(dbs, key=abs) if dbs else None
    if changed:
        summary = f"{len(changed)} of {len(rows)} bands changed by {es_number(change_db)} dB or more: " + ", ".join(
            f"{r['name']} {r['direction']}" for r in rows if r["changed"])
    else:
        summary = f"no band changed by {es_number(change_db)} dB or more"
    return dict(rows=rows, changed=changed, worst_db=worst, change_db=change_db, summary=summary)


def round_sig(v, digits=6):
    """v rounded to `digits` significant digits, a tie going away from zero, as JavaScript's toPrecision does
    (Python's own format would send 1234565 to 1234560, JavaScript to 1234570)."""
    d = Decimal(v)
    if d == 0:
        return 0.0
    return float(d.quantize(Decimal(1).scaleb(d.adjusted() - digits + 1), rounding=ROUND_HALF_UP))


def _fmt(v):
    """Numbers in the CSV: 6 significant digits, written the way JavaScript writes numbers (same text in both tools)."""
    if v is None:
        return ""
    return es_number(round_sig(v))


def _cell(s):
    s = str(s)
    if s[:1] in ("=", "+", "-", "@"):
        s = "'" + s                       # keep spreadsheets from reading a label as a formula
    if any(ch in s for ch in ',"\n\r'):
        s = '"' + s.replace('"', '""') + '"'
    return s


def trend_csv(summaries):
    """One row per summary: taken_at, label, overall_rms, crest, kurtosis, then one column per band (names from the
    first summary; every summary must have the same bands)."""
    if not summaries:
        return "taken_at,label,overall_rms,crest,kurtosis\n"
    names = [b["name"] for b in summaries[0]["bands"]]
    lines = [",".join(["taken_at", "label", "overall_rms", "crest", "kurtosis"] + [_cell(n) for n in names])]
    for s in summaries:
        got = {b["name"]: b["rms"] for b in s["bands"]}
        if sorted(got) != sorted(names):
            raise ValueError(f"summary '{s.get('label')}' has other bands than the first one")
        lines.append(",".join([_cell(s.get("taken_at", "")), _cell(s.get("label", "")), _fmt(s["overall_rms"]),
                               _fmt(s.get("crest")), _fmt(s.get("kurtosis"))] + [_fmt(got[n]) for n in names]))
    return "\n".join(lines) + "\n"
