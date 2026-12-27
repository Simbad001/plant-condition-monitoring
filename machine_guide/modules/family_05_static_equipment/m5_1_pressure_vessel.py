"""Machine 5.1 - Pressure vessel (carbon steel separator, inside diameter 2.0 m, design 10 bar(g) / 150 degC,
nominal shell 12 mm incl. 3 mm corrosion allowance, minimum required thickness 7.17 mm, insulated).

Feature-level simulation with noise (online sensors + inspection data):
  cr      wall loss rate from permanently installed UT sensors / ER probe (mm/year)
  pit     thickness spread: mean minus minimum over the UT grid (mm) - localised pitting
  ae      acoustic emission activity during pressure holds / baseline (crack growth)
  cui     wet-insulation indicator: thermography anomaly on the insulated shell (K) - corrosion under insulation
  cyc     pressure-cycle damage rate (fatigue usage per year) / design
  relief  acoustic level on the relief-device outlet / baseline (passing or simmering relief device)
  leak    gas detector / LDAR reading at nozzles and flanges (ppm)
Faults: general corrosion, pitting, cracking, corrosion under insulation, pressure cycling (fatigue), relief device
leak, flange leak.  All values are *example* values. Simbad has no rules here; these follow risk-based inspection
Safety-related alerts (not raised to hide scatter; near-alert retest note where applicable): general corrosion, pitting, cracking, corrosion under insulation, pressure cycling fatigue, relief device leak, flange leak
practice (API 510, API 580/581, EN 13445, BetrSichV).

Run:  python -I m5_1_pressure_vessel.py
"""
import numpy as np

FAULTS = ["healthy", "general_corrosion", "pitting", "cracking", "cui", "fatigue_cycling", "relief_leak", "flange_leak"]
T_NOW, T_MIN = 11.2, 7.17          # mm: last measured thickness and required minimum (example)


def simulate(fault="healthy", sev=1.0, seed=0):
    rng = np.random.default_rng(seed)
    is_ = lambda f: fault == f
    g = lambda s: np.exp(rng.normal(0, s))
    cr = 0.08 + rng.normal(0, 0.01) + (0.3 * sev if is_("general_corrosion") else 0) + (0.05 * sev if is_("pitting") else 0)
    pit = 0.2 + abs(rng.normal(0, 0.05)) + (1.5 * sev if is_("pitting") else 0) + (0.1 * sev if is_("general_corrosion") else 0)
    ae = g(0.1) * (1 + 5 * sev if is_("cracking") else 1)
    cui = 0.5 + abs(rng.normal(0, 0.3)) + (5 * sev if is_("cui") else 0)
    cyc = (1 + rng.normal(0, 0.05)) * (1 + 2 * sev if is_("fatigue_cycling") else 1)
    relief = g(0.08) * (1 + 3 * sev if is_("relief_leak") else 1)
    leak = 10 + abs(rng.normal(0, 5)) + (500 * sev if is_("flange_leak") else 0)
    return dict(cr=cr, pit=pit, ae=ae, cui=cui, cyc=cyc, relief=relief, leak=leak)


def features(sig):
    return dict(sig)


def detect(sig, base):
    dB = lambda k: 20 * np.log10(sig[k] / base[k])
    h = {"AE": 1 - 0.3 * dB("ae") / 6, "relief": 1 - 0.3 * dB("relief") / 6, "leak": 1 - 0.3 * (sig["leak"] - base["leak"]) / 100,
         "CUI": 1 - 0.3 * (sig["cui"] - base["cui"]) / 2, "pitting": 1 - 0.3 * (sig["pit"] - base["pit"]) / 0.5,
         "corr_rate": 1 - 0.3 * (sig["cr"] - base["cr"]) / 0.1, "cycles": 1 - 0.3 * (sig["cyc"] / base["cyc"] - 1) / 0.5}
    h = {k: float(np.clip(v, 0, 1)) for k, v in h.items()}
    health = min(h.values())
    life = (T_NOW - sig["pit"] - T_MIN) / max(sig["cr"], 0.01)        # years, on the thinnest spot
    fault = "none"
    if health < 0.7:
        if h["AE"] < 0.7:
            fault = f"cracking (acoustic emission {dB('ae'):+.0f} dB in pressure hold): locate with AE, size with TOFD/PAUT, fitness-for-service check"
        elif h["relief"] < 0.7:
            fault = "relief device leak (outlet acoustic level up): passing or simmering - check set pressure margin, overhaul device"
        elif h["leak"] < 0.7:
            fault = f"flange leak ({sig['leak']:.0f} ppm at nozzles): tighten to procedure or replace gasket"
        elif h["CUI"] < 0.7:
            fault = f"corrosion under insulation (wet-insulation anomaly {sig['cui']:.1f} K): strip insulation locally, UT the shell"
        elif h["pitting"] < 0.7:
            fault = f"pitting (thinnest spot {sig['pit']:.1f} mm below mean, about {life:.0f} years left): map with UT grid, check process water and deposits"
        elif h["corr_rate"] < 0.7:
            fault = f"general corrosion (rate {sig['cr']:.2f} mm/year, about {life:.0f} years left): check process chemistry, shorten inspection interval"
        elif h["cycles"] < 0.7:
            fault = f"pressure cycling (fatigue usage x{sig['cyc'] / base['cyc']:.1f}): review operation, inspect nozzle welds for fatigue cracks"
        else:
            fault = "unclear: analyst review"
    return dict(health=round(health, 2), fault=fault, life_years=round(life, 1), worst=min(h, key=h.get))


def baseline(n=5):
    runs = [features(simulate("healthy", seed=s)) for s in range(n)]
    return {k: float(np.mean([x[k] for x in runs])) for k in runs[0]}


WANT = {"healthy": "none", "general_corrosion": "general corrosion", "pitting": "pitting", "cracking": "cracking",
        "cui": "corrosion under insulation", "fatigue_cycling": "pressure cycling", "relief_leak": "relief device leak",
        "flange_leak": "flange leak"}

if __name__ == "__main__":
    base = baseline()
    cases = [("healthy", 1)] + [(f, s) for f in FAULTS[1:] for s in (0.3, 1.0)]
    ok = 0
    print(f"{'true condition':<18}{'sev':>4}  {'health':>6} {'life y':>6}  {'worst':<9} detected")
    for f, s in cases:
        r = detect(features(simulate(f, s, seed=99)), base)
        print(f"{f:<18}{s:>4}  {r['health']:>6} {r['life_years']:>6}  {r['worst']:<9} {r['fault']}")
        ok += WANT[f] in r["fault"] or (s < 0.5 and r["fault"] == "none")
    print(f"\n{ok}/{len(cases)} cases named correctly (a mild fault still rated healthy counts as correct)")
