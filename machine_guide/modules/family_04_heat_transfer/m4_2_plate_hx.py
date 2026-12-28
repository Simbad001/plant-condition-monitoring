"""Machine 4.2 - Gasketed plate heat exchanger (70 plates, 0.4 m2 each, 68 thermal plates = 27.2 m2, counterflow).
Hot side: process water 15 kg/s, 45 -> 30 degC. Cold side: cooling water 18 kg/s from 22 degC. Duty about 940 kW.

Feature-level simulation with noise (values a historian gives after the standard calculations):
  u        overall heat transfer coefficient / clean value
  dph, dpc hot- and cold-side pressure drop at design flow (dp / flow^2) / clean value
  cond     conductivity of the clean process loop (uS/cm) - rises when cooling water leaks in through a plate
  drip     external leakage (drip tray level sensor or loop make-up rate, L/h) - gasket leak
  mism     heat balance mismatch in % - wider scatter than a shell-and-tube unit because the temperature approach is close
Faults: hot-side fouling, cold-side fouling, internal leak (cracked or pinholed plate), external gasket leak,
debris blocking the cold-side inlet port, temperature sensor drift.
All values are *example* values. Simbad has no thermal rules; these follow standard practice (maker manuals, EN 1148).
Safety-related alerts (not raised to hide scatter; near-alert retest note added): internal leak (mixing of the two fluids), external gasket leak

Run:  python -I m4_2_plate_hx.py
"""
import numpy as np

FAULTS = ["healthy", "hot_fouling", "cold_fouling", "internal_leak", "gasket_leak", "debris", "sensor_drift"]


def simulate(fault="healthy", sev=1.0, seed=0):
    rng = np.random.default_rng(seed)
    is_ = lambda f: fault == f
    u = (1 + rng.normal(0, 0.015)) * (1 - 0.3 * sev if is_("hot_fouling") else 1) \
        * (1 - 0.3 * sev if is_("cold_fouling") else 1) * (1 - 0.08 * sev if is_("debris") else 1)
    dph = (1 + rng.normal(0, 0.02)) * (1 + 0.8 * sev if is_("hot_fouling") else 1)
    dpc = (1 + rng.normal(0, 0.02)) * (1 + 0.8 * sev if is_("cold_fouling") else 1) * (1 + 2.0 * sev if is_("debris") else 1)
    cond = 300 + rng.normal(0, 3) + (100 * sev if is_("internal_leak") else 0)
    drip = 0.1 + abs(rng.normal(0, 0.05)) + (5 * sev if is_("gasket_leak") else 0)
    mism = rng.normal(0, 1.5) + (12 * sev if is_("sensor_drift") else 0)
    return dict(u=u, dph=dph, dpc=dpc, cond=cond, drip=drip, mism=mism)


def features(sig):
    return dict(sig)


def detect(sig, base):
    du = (1 - sig["u"] / base["u"]) * 100
    rh = (sig["dph"] / base["dph"] - 1) * 100
    rc = (sig["dpc"] / base["dpc"] - 1) * 100
    h = {"balance": 1 - 0.3 * abs(sig["mism"] - base["mism"]) / 6, "cross": 1 - 0.3 * (sig["cond"] - base["cond"]) / 20,
         "drip": 1 - 0.3 * (sig["drip"] - base["drip"]) / 1.0, "U": 1 - 0.3 * du / 10,
         "dp_hot": 1 - 0.3 * rh / 40, "dp_cold": 1 - 0.3 * rc / 40}
    h = {k: float(np.clip(v, 0, 1)) for k, v in h.items()}
    health = min(h.values())
    fault = "none"
    if health < 0.7:
        if h["balance"] < 0.7:
            fault = f"temperature sensor drift (heat balance off by {sig['mism']:.0f} %): calibrate - close approach makes U very sensitive"
        elif h["cross"] < 0.7:
            fault = f"internal leak (process loop conductivity +{sig['cond'] - base['cond']:.0f} uS/cm): pressure or dye test, replace cracked plate"
            if sig["cond"] - base["cond"] < 1.5 * 20:              # safety (fluids mixing): alert = 20 uS/cm conductivity rise
                fault += " (near the alert: repeat the conductivity sample at once to confirm)"
        elif h["drip"] < 0.7:
            fault = f"external gasket leak ({sig['drip']:.1f} L/h): check tightening dimension, replace gasket"
            if sig["drip"] - base["drip"] < 1.5 * 1.0:             # safety: alert = 1.0 L/h drip rise
                fault += " (near the alert: repeat the drip measurement at once to confirm)"
        elif max(rh, rc) >= 40 and max(rh, rc) > 5 * max(du, 1):   # fouling gives dp% about 2.7 x U loss %, debris about 25 x
            side = "cold" if rc > rh else "hot"
            fault = f"debris in the {side}-side inlet port (dp {max(rh, rc):+.0f} %, small U loss): backflush, check strainer"
        elif rh > rc:
            fault = f"hot-side fouling (U {-du:+.0f} %, hot dp {rh:+.0f} %): clean in place or open and clean plates"
        else:
            fault = f"cold-side fouling (U {-du:+.0f} %, cold dp {rc:+.0f} %): check water treatment, clean in place"
    return dict(health=round(health, 2), fault=fault, U_loss=round(du, 1), dph=round(rh, 1), dpc=round(rc, 1),
                worst=min(h, key=h.get))


def baseline(n=5):
    runs = [features(simulate("healthy", seed=s)) for s in range(n)]
    return {k: float(np.mean([x[k] for x in runs])) for k in runs[0]}


WANT = {"healthy": "none", "hot_fouling": "hot-side fouling", "cold_fouling": "cold-side fouling",
        "internal_leak": "internal leak", "gasket_leak": "external gasket leak", "debris": "debris in the cold-side",
        "sensor_drift": "sensor drift"}

if __name__ == "__main__":
    base = baseline()
    cases = [("healthy", 1)] + [(f, s) for f in FAULTS[1:] for s in (0.3, 1.0)]
    ok = miss = 0; hok = False   # named faults, mild faults missed, healthy case clean
    print(f"{'true condition':<15}{'sev':>4}  {'health':>6} {'U loss%':>7} {'dph%':>6} {'dpc%':>6}  {'worst':<8} detected")
    for f, s in cases:
        r = detect(features(simulate(f, s, seed=99)), base)
        print(f"{f:<15}{s:>4}  {r['health']:>6} {r['U_loss']:>7} {r['dph']:>6} {r['dpc']:>6}  {r['worst']:<8} {r['fault']}")
        good = bool(WANT[f] in r["fault"])
        if f == "healthy":
            hok = good
        else:
            ok += good; miss += (not good) and s < 0.5 and r["fault"] == "none"
    print(f"\nnamed {ok} of {len(cases) - 1} faults; {miss} mild faults still rated healthy; healthy case {'rated healthy' if hok else 'FALSE ALARM'}")
