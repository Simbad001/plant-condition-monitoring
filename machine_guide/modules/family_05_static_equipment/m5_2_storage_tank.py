"""Machine 5.2 - Atmospheric storage tank (vertical, carbon steel, diameter 20 m, liquid height 14 m, gasoline
G = 0.75, fixed roof with internal floating roof, pressure/vacuum vents, radar level gauge + independent high-level
switch).  Shell course 1: nominal 10 mm, now 9.2 mm, required minimum 6.29 mm (API 653 formula, example values).

Feature-level simulation with noise (online sensors + inspection data):
  ae      acoustic emission activity of the floor in a quiet hold / baseline (floor corrosion; EN 15856 practice)
  cr      shell wall loss rate from installed UT sensors (mm/year)
  loss    unaccounted volume loss in a temperature-compensated static hold (L/h) - statistical leak detection
  gdiff   disagreement between the primary level gauge and the independent level reference (mm)
  settle  change of out-of-plane shell settlement from the last survey (mm)
  pfill   peak tank pressure during filling / vent set pressure (-)
  vap     hydrocarbon reading at the fixed-roof vents above the floating roof (ppm) - rim seal condition
Faults: floor corrosion, shell corrosion, bottom leak, level gauge drift, settlement, vent blocked, rim seal damage.
A drifting gauge also shows up as an apparent loss: gauges are checked before a leak is named.
All values are *example* values. Simbad has no rules here; these follow tank inspection practice (API 653, EN 15856,
Safety-related alerts (not raised to hide scatter; near-alert retest note added): bottom leak, floor and shell corrosion, vent blocked (over/under-pressure), level gauge drift (overfill), rim seal damage (fire)
API 2350, ISO 28300).

Run:  python -I m5_2_storage_tank.py
"""
import numpy as np

FAULTS = ["healthy", "floor_corrosion", "shell_corrosion", "bottom_leak", "gauge_drift", "settlement", "vent_blocked",
          "seal_damage"]
T_NOW, T_MIN = 9.2, 6.29           # mm: shell course 1 now and required minimum (example)


def simulate(fault="healthy", sev=1.0, seed=0):
    rng = np.random.default_rng(seed)
    is_ = lambda f: fault == f
    g = lambda s: np.exp(rng.normal(0, s))
    ae = g(0.1) * (1 + 3 * sev if is_("floor_corrosion") else 1 + 0.3 * sev if is_("bottom_leak") else 1)
    cr = 0.04 + rng.normal(0, 0.005) + (0.15 * sev if is_("shell_corrosion") else 0)
    loss = rng.normal(0, 10) + (150 * sev if is_("bottom_leak") else 0) + (80 * sev if is_("gauge_drift") else 0)
    gdiff = 2 + abs(rng.normal(0, 1)) + (30 * sev if is_("gauge_drift") else 0)
    settle = rng.normal(0, 2) + (40 * sev if is_("settlement") else 0)
    pfill = 0.8 + rng.normal(0, 0.04) + (0.5 * sev if is_("vent_blocked") else 0)
    vap = 50 + abs(rng.normal(0, 20)) + (1000 * sev if is_("seal_damage") else 0)
    return dict(ae=ae, cr=cr, loss=loss, gdiff=gdiff, settle=settle, pfill=pfill, vap=vap)


def features(sig):
    return dict(sig)


def detect(sig, base):
    dB = lambda k: 20 * np.log10(sig[k] / base[k])
    h = {"gauges": 1 - 0.3 * (sig["gdiff"] - base["gdiff"]) / 10, "loss": 1 - 0.3 * (sig["loss"] - base["loss"]) / 40,
         "vent": 1 - 0.3 * (sig["pfill"] - base["pfill"]) / 0.15, "floor_AE": 1 - 0.3 * dB("ae") / 6,
         "seal": 1 - 0.3 * (sig["vap"] - base["vap"]) / 200, "settle": 1 - 0.3 * abs(sig["settle"] - base["settle"]) / 10,
         "shell_rate": 1 - 0.3 * (sig["cr"] - base["cr"]) / 0.04}
    h = {k: float(np.clip(v, 0, 1)) for k, v in h.items()}
    health = min(h.values())
    life = (T_NOW - T_MIN) / max(sig["cr"], 0.005)                     # years, shell course 1
    fault = "none"
    if health < 0.7:
        if h["gauges"] < 0.7 or (h["loss"] < 0.7 and sig["gdiff"] - base["gdiff"] > 5):   # a real leak never makes the gauges disagree; 5 mm = about 4 x gauge scatter
            fault = f"level gauge drift ({sig['gdiff']:.0f} mm between gauges): overfill risk - recalibrate before the next fill; apparent loss is not a leak"
            if sig["gdiff"] - base["gdiff"] < 1.5 * 10:            # safety (overfill): alert = 10 mm gauge difference
                fault += " (near the alert: repeat the gauge comparison at once to confirm)"
        elif h["loss"] < 0.7:
            fault = f"bottom leak ({sig['loss']:.0f} L/h unaccounted, gauges agree): isolate, confirm with a static hold, check leak detection / sump"
            if sig["loss"] - base["loss"] < 1.5 * 40:              # safety: alert = 40 L/h unaccounted loss
                fault += " (near the alert: repeat the inventory balance at once to confirm)"
        elif h["vent"] < 0.7:
            fault = f"vent blocked (fill pressure {sig['pfill']:.2f} x set): stop filling, inspect pressure/vacuum vent and flame arrester"
            if sig["pfill"] - base["pfill"] < 1.5 * 0.15:          # safety (over/under-pressure): alert = 0.15 x set
                fault += " (near the alert: repeat the fill pressure reading at once to confirm)"
        elif h["floor_AE"] < 0.7:
            fault = f"floor corrosion (floor acoustic emission {dB('ae'):+.0f} dB): plan internal inspection with floor scan (MFL)"
            if dB("ae") < 1.5 * 6:                                 # safety: alert = 6 dB acoustic emission rise
                fault += " (near the alert: repeat the acoustic emission test at once to confirm)"
        elif h["seal"] < 0.7:
            fault = f"rim seal damage ({sig['vap']:.0f} ppm at roof vents): inspect floating roof seal and fittings"
            if sig["vap"] - base["vap"] < 1.5 * 200:               # safety (fire): alert = 200 ppm vapour rise
                fault += " (near the alert: repeat the vapour reading at once to confirm)"
        elif h["settle"] < 0.7:
            fault = f"settlement ({sig['settle']:+.0f} mm out-of-plane change): survey and assess against API 653 Annex B"
        elif h["shell_rate"] < 0.7:
            fault = f"shell corrosion (rate {sig['cr']:.2f} mm/year, about {life:.0f} years left): UT map, check coating and product water"
            if sig["cr"] - base["cr"] < 1.5 * 0.04:                # safety: alert = 0.04 mm/year rate rise
                fault += " (near the alert: repeat the thickness reading at once to confirm)"
        else:
            fault = "unclear: analyst review"
    return dict(health=round(health, 2), fault=fault, life_years=round(life, 1), worst=min(h, key=h.get))


def baseline(n=5):
    runs = [features(simulate("healthy", seed=s)) for s in range(n)]
    return {k: float(np.mean([x[k] for x in runs])) for k in runs[0]}


WANT = {"healthy": "none", "floor_corrosion": "floor corrosion", "shell_corrosion": "shell corrosion",
        "bottom_leak": "bottom leak", "gauge_drift": "level gauge drift", "settlement": "settlement",
        "vent_blocked": "vent blocked", "seal_damage": "rim seal damage"}

if __name__ == "__main__":
    base = baseline()
    cases = [("healthy", 1)] + [(f, s) for f in FAULTS[1:] for s in (0.3, 1.0)]
    ok = miss = 0; hok = False   # named faults, mild faults missed, healthy case clean
    print(f"{'true condition':<18}{'sev':>4}  {'health':>6} {'life y':>6}  {'worst':<10} detected")
    for f, s in cases:
        r = detect(features(simulate(f, s, seed=99)), base)
        print(f"{f:<18}{s:>4}  {r['health']:>6} {r['life_years']:>6}  {r['worst']:<10} {r['fault']}")
        good = bool(WANT[f] in r["fault"])
        if f == "healthy":
            hok = good
        else:
            ok += good; miss += (not good) and s < 0.5 and r["fault"] == "none"
    print(f"\nnamed {ok} of {len(cases) - 1} faults; {miss} mild faults still rated healthy; healthy case {'rated healthy' if hok else 'FALSE ALARM'}")
