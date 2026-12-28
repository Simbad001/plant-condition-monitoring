"""Machine 4.1 - Shell-and-tube heat exchanger (oil cooler, 1 shell pass / 2 tube passes, 60 m2).
Shell side: oil 10 kg/s, cp 2.0 kJ/kgK, 80 -> 50 degC. Tube side: cooling water 14.3 kg/s, 25 -> 35 degC. Duty 600 kW.

Feature-level simulation with noise. Features are what a plant historian gives after the standard calculations:
  u        overall heat transfer coefficient / clean value (from duty and LMTD)
  dpt, dps tube- and shell-side pressure drop, normalised to design flow (dp / flow^2) / clean value
  oil      oil in the cooling water (ppm, oil-in-water monitor)
  mism     heat balance mismatch: (Q_hot - Q_cold) / Q in %  - it must close before U can be trusted
  noise    shell acoustic / vibration level change in dB (flow-induced tube vibration)
Faults: tube-side fouling (scale), shell-side fouling (oil sludge), tube leak, tube blockage (debris), shell bypass
(baffle damage), flow-induced tube vibration, temperature or flow sensor drift.
All values are *example* values. Simbad has no thermal rules; these follow standard practice (TEMA, HTRI/HTFS methods).
Safety-related alerts (not raised to hide scatter; near-alert retest note added): tube leak (mixing of the two fluids)

Run:  python -I m4_1_shell_tube_hx.py
"""
import numpy as np

FAULTS = ["healthy", "tube_fouling", "shell_fouling", "tube_leak", "blockage", "bypass", "tube_vibration", "sensor_drift"]


def simulate(fault="healthy", sev=1.0, seed=0):
    rng = np.random.default_rng(seed)
    is_ = lambda f: fault == f
    u = 1.0 * (1 + rng.normal(0, 0.015))
    u *= (1 - 0.3 * sev if is_("tube_fouling") else 1) * (1 - 0.3 * sev if is_("shell_fouling") else 1) \
        * (1 - 0.1 * sev if is_("blockage") else 1) * (1 - 0.25 * sev if is_("bypass") else 1)
    dpt = (1 + rng.normal(0, 0.02)) * (1 + 0.3 * sev if is_("tube_fouling") else 1) * (1 + 1.5 * sev if is_("blockage") else 1)
    dps = (1 + rng.normal(0, 0.02)) * (1 + 0.5 * sev if is_("shell_fouling") else 1) * (1 - 0.35 * sev if is_("bypass") else 1)
    oil = 2 + abs(rng.normal(0, 0.5)) + (50 * sev if is_("tube_leak") else 0)
    mism = rng.normal(0, 1.0) + (10 * sev if is_("sensor_drift") else 0)
    noise = rng.normal(0, 0.5) + (12 * sev if is_("tube_vibration") else 0)
    return dict(u=u, dpt=dpt, dps=dps, oil=oil, mism=mism, noise=noise)


def features(sig):
    return dict(sig)


def detect(sig, base):
    du = (1 - sig["u"] / base["u"]) * 100                     # % loss of U
    rt = (sig["dpt"] / base["dpt"] - 1) * 100                  # % rise of normalised dp, tube side
    rs = (sig["dps"] / base["dps"] - 1) * 100                  # shell side
    h = {"balance": 1 - 0.3 * abs(sig["mism"] - base["mism"]) / 5, "leak": 1 - 0.3 * (sig["oil"] - base["oil"]) / 10,
         "noise": 1 - 0.3 * (sig["noise"] - base["noise"]) / 6, "U": 1 - 0.3 * du / 10,
         "dp_tube": 1 - 0.3 * rt / 25, "dp_shell": 1 - 0.3 * abs(rs) / 20}
    h = {k: float(np.clip(v, 0, 1)) for k, v in h.items()}
    health = min(h.values())
    fault = "none"
    if health < 0.7:
        if h["balance"] < 0.7:
            fault = f"temperature or flow sensor drift (heat balance off by {sig['mism']:.0f} %): calibrate before trusting U"
        elif h["leak"] < 0.7:
            fault = f"tube leak (oil in cooling water {sig['oil']:.0f} ppm): isolate, pressure-test, plug the tube"
            if sig["oil"] - base["oil"] < 1.5 * 10:                 # safety (fluids mixing): alert = 10 ppm oil-in-water rise
                fault += " (near the alert: repeat the oil-in-water sample at once to confirm)"
        elif h["noise"] < 0.7:
            fault = "flow-induced tube vibration (shell noise up): check shell flow against design, inspect tubes at baffles"
        elif rs < -10:
            fault = f"shell bypass (U {-du:+.0f} %, shell dp {rs:+.0f} %): baffle or seal-strip damage - inspect bundle"
        elif rt >= 25 and rt > 2 * max(du, 1):
            fault = f"tube blockage (tube dp {rt:+.0f} % with small U loss): backflush, check strainer, clean tubes"
        elif rs > rt:
            fault = f"shell-side fouling (U {-du:+.0f} %, shell dp {rs:+.0f} %): plan bundle pull and clean"
        else:
            fault = f"tube-side fouling (U {-du:+.0f} %, tube dp {rt:+.0f} %): check water treatment, clean tubes"
    return dict(health=round(health, 2), fault=fault, U_loss=round(du, 1), dpt=round(rt, 1), dps=round(rs, 1),
                worst=min(h, key=h.get))


def baseline(n=5):
    runs = [features(simulate("healthy", seed=s)) for s in range(n)]
    return {k: float(np.mean([x[k] for x in runs])) for k in runs[0]}


WANT = {"healthy": "none", "tube_fouling": "tube-side fouling", "shell_fouling": "shell-side fouling",
        "tube_leak": "tube leak", "blockage": "tube blockage", "bypass": "shell bypass",
        "tube_vibration": "tube vibration", "sensor_drift": "sensor drift"}

if __name__ == "__main__":
    base = baseline()
    cases = [("healthy", 1)] + [(f, s) for f in FAULTS[1:] for s in (0.3, 1.0)]
    ok = miss = 0; hok = False   # named faults, mild faults missed, healthy case clean
    print(f"{'true condition':<15}{'sev':>4}  {'health':>6} {'U loss%':>7} {'dpt%':>6} {'dps%':>6}  {'worst':<9} detected")
    for f, s in cases:
        r = detect(features(simulate(f, s, seed=99)), base)
        print(f"{f:<15}{s:>4}  {r['health']:>6} {r['U_loss']:>7} {r['dpt']:>6} {r['dps']:>6}  {r['worst']:<9} {r['fault']}")
        good = bool(WANT[f] in r["fault"])
        if f == "healthy":
            hok = good
        else:
            ok += good; miss += (not good) and s < 0.5 and r["fault"] == "none"
    print(f"\nnamed {ok} of {len(cases) - 1} faults; {miss} mild faults still rated healthy; healthy case {'rated healthy' if hok else 'FALSE ALARM'}")
