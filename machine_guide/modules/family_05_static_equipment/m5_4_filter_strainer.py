"""Machine 5.4 - Filter and strainer (example: duplex lube-oil filter, 10 um, 200 L/min, clean dp 0.3 bar at 40 degC,
bypass at 2.5 bar; and a self-cleaning (backwash) water strainer, DN200, 300 m3/h, clean dp 0.05 bar).

Feature-level simulation with noise:
  dpn     dp normalised to reference flow (and viscosity for oil) / clean baseline
  jump    largest dp step within one hour / clean dp (-) - sudden debris load
  iso     downstream particle count, ISO 4406 code for >= 4 um(c) (each code step = count x2)
  resid   dp right after a backwash / baseline - does cleaning still work
  dpsd    dp signal fluctuation / baseline - a plugged impulse line or stuck transmitter goes flat
Faults: element clogging, debris slug, element rupture, seal bypass, backwash failure, dp sensor stuck.
All values are *example* values. Simbad has no rules here; these follow filtration practice (ISO 4406, ISO 16889,
Safety-related alerts: none (production / reliability faults only)
ISO 2942, API 614).

Run:  python -I m5_4_filter_strainer.py
"""
import numpy as np

FAULTS = ["healthy", "element_clogging", "debris_slug", "element_rupture", "seal_bypass", "backwash_failure",
          "sensor_stuck"]


def simulate(fault="healthy", sev=1.0, seed=0):
    rng = np.random.default_rng(seed)
    is_ = lambda f: fault == f
    g = lambda s: np.exp(rng.normal(0, s))
    dpn = g(0.04) * (1 + 1.5 * sev if is_("element_clogging") else 1 + 0.8 * sev if is_("debris_slug")
                     else 1 - 0.6 * sev if is_("element_rupture") else 1 + 0.4 * sev if is_("backwash_failure") else 1)
    jump = 0.02 + abs(rng.normal(0, 0.01)) + (0.5 * sev if is_("debris_slug") else 0)
    iso = 16 + rng.normal(0, 0.3) + (6 * sev if is_("element_rupture") else 3 * sev if is_("seal_bypass") else 0)
    resid = g(0.04) * (1 + 0.8 * sev if is_("backwash_failure") else 1)
    dpsd = g(0.1) * (1 - 0.9 * sev if is_("sensor_stuck") else 1)
    return dict(dpn=dpn, jump=jump, iso=iso, resid=resid, dpsd=dpsd)


def features(sig):
    return dict(sig)


def detect(sig, base):
    r = lambda k: sig[k] / base[k]
    h = {"dp_signal": 1 - 0.3 * (-20 * np.log10(r("dpsd"))) / 6, "dp_low": 1 - 0.3 * (1 - r("dpn")) / 0.2,
         "particles": 1 - 0.3 * (sig["iso"] - base["iso"]) / 2, "jump": 1 - 0.3 * (sig["jump"] - base["jump"]) / 0.15,
         "backwash": 1 - 0.3 * (r("resid") - 1) / 0.2, "dp_high": 1 - 0.3 * (r("dpn") - 1) / 0.3}
    h = {k: float(np.clip(v, 0, 1)) for k, v in h.items()}
    health = min(h.values())
    fault = "none"
    if health < 0.7:
        if h["dp_signal"] < 0.7:
            fault = "dp sensor stuck (dp signal flat): blow down impulse lines, check transmitter before trusting dp"
        elif h["dp_low"] < 0.7 or (h["particles"] < 0.7 and r("dpn") < 0.9):   # a seal bypass leaves dp unchanged; -10 % = about 2.5 x dp scatter
            fault = f"element rupture (dp x{r('dpn'):.2f}, particles {sig['iso'] - base['iso']:+.1f} codes): change over, replace element, check bypass"
        elif h["particles"] < 0.7:
            fault = f"seal bypass (particles {sig['iso'] - base['iso']:+.1f} ISO codes, dp normal): check O-ring, element seating, changeover leak"
        elif h["jump"] < 0.7:
            fault = f"debris slug (dp step {sig['jump']:.0%} of clean in 1 h): clean basket, look for the debris source upstream"
        elif h["backwash"] < 0.7:
            fault = f"backwash failure (dp after backwash x{r('resid'):.2f}): check backwash drive, drain and timer"
        elif h["dp_high"] < 0.7:
            fault = f"element clogging (dp x{r('dpn'):.2f} at reference flow): plan changeover / element change"
        else:
            fault = "unclear: analyst review"
    return dict(health=round(health, 2), fault=fault, worst=min(h, key=h.get))


def baseline(n=5):
    runs = [features(simulate("healthy", seed=s)) for s in range(n)]
    return {k: float(np.mean([x[k] for x in runs])) for k in runs[0]}


WANT = {"healthy": "none", "element_clogging": "element clogging", "debris_slug": "debris slug",
        "element_rupture": "element rupture", "seal_bypass": "seal bypass", "backwash_failure": "backwash failure",
        "sensor_stuck": "dp sensor stuck"}

if __name__ == "__main__":
    base = baseline()
    cases = [("healthy", 1)] + [(f, s) for f in FAULTS[1:] for s in (0.3, 1.0)]
    ok = miss = 0; hok = False   # named faults, mild faults missed, healthy case clean
    print(f"{'true condition':<18}{'sev':>4}  {'health':>6}  {'worst':<10} detected")
    for f, s in cases:
        r = detect(features(simulate(f, s, seed=99)), base)
        print(f"{f:<18}{s:>4}  {r['health']:>6}  {r['worst']:<10} {r['fault']}")
        good = bool(WANT[f] in r["fault"])
        if f == "healthy":
            hok = good
        else:
            ok += good; miss += (not good) and s < 0.5 and r["fault"] == "none"
    print(f"\nnamed {ok} of {len(cases) - 1} faults; {miss} mild faults still rated healthy; healthy case {'rated healthy' if hok else 'FALSE ALARM'}")
