"""Machine 5.3 - Column and reactor (example unit: a 1.5 m sieve-tray distillation column with steam reboiler, and a
cooled fixed-bed catalytic reactor, 300 degC inlet, heat release 500 kW, coolant UA 30 kW/K).

Feature-level simulation with noise (process historian data):
  dpn     column pressure drop normalised to vapour load squared / baseline
  dpsd    pressure-drop fluctuation (standard deviation) / baseline - flooding makes dp unstable
  imp     top-product impurity / baseline (separation)
  ureb    reboiler heat-transfer coefficient U / baseline
  tneed   reactor inlet temperature needed for target conversion minus baseline (K) - catalyst activity
  bedp    reactor bed pressure drop normalised to flow squared / baseline
  radial  largest temperature spread across bed thermocouples at one height (K) - maldistribution
  ua      coolant heat-removal UA / baseline; runaway margin = UA / (dQgen/dT) (Semenov)
  tcpair  largest disagreement between the two thermocouples of a redundant pair at the same bed point (K) - a drifting
          or failed thermocouple can hide a hot spot (gap fix 27 Dec, audit item 16; drawn last, old results unchanged;
          the wiring / signal checks of 10.1 apply to every bed thermocouple)
Faults: tray flooding, tray fouling, tray damage, reboiler fouling, catalyst deactivation, bed plugging,
maldistribution, cooling loss.  All values are *example* values. Simbad has no rules here; these follow process
Safety-related alerts (not raised to hide scatter; near-alert retest note where applicable): cooling loss (reactor runaway), bed plugging (pressure rise), thermocouple disagreement (hot spot missed)
monitoring practice (Kister for columns, Semenov / Arrhenius for reactors).

Run:  python -I m5_3_column_reactor.py
"""
import numpy as np

FAULTS = ["healthy", "tray_flooding", "tray_fouling", "tray_damage", "reboiler_fouling", "catalyst_deactivation",
          "bed_plugging", "maldistribution", "cooling_loss", "tc_fault"]
TC_ALERT = 5.0                                                   # K between redundant thermocouples (example; scatter 0.6 K + offset)
EA, R, T_IN, Q_GEN, UA0 = 80e3, 8.314, 573.15, 500.0, 30.0      # J/mol, J/mol/K, K, kW, kW/K (example)
DQDT = Q_GEN * EA / (R * T_IN ** 2)                              # kW/K, slope of heat generation


def simulate(fault="healthy", sev=1.0, seed=0):
    rng = np.random.default_rng(seed)
    is_ = lambda f: fault == f
    g = lambda s: np.exp(rng.normal(0, s))
    dpn = g(0.03) * (1 + 0.3 * sev if is_("tray_flooding") else 1 + 0.6 * sev if is_("tray_fouling")
                     else 1 - 0.4 * sev if is_("tray_damage") else 1)
    dpsd = g(0.1) * (1 + 2 * sev if is_("tray_flooding") else 1 + 0.2 * sev if is_("tray_fouling") else 1)
    imp = g(0.1) * (1 + 1.5 * sev if is_("tray_flooding") else 1 + 3 * sev if is_("tray_damage") else 1)
    ureb = (1 + rng.normal(0, 0.02)) * (1 - 0.4 * sev if is_("reboiler_fouling") else 1)
    tneed = rng.normal(0, 1) + (20 * sev if is_("catalyst_deactivation") else 3 * sev if is_("bed_plugging")
                                else 4 * sev if is_("maldistribution") else 0)
    bedp = g(0.03) * (1 + 1.0 * sev if is_("bed_plugging") else 1)
    radial = 3 + abs(rng.normal(0, 1.5)) + (25 * sev if is_("maldistribution") else 0)
    ua = (1 + rng.normal(0, 0.02)) * (1 - 0.5 * sev if is_("cooling_loss") else 1)
    tcpair = 1.0 + abs(rng.normal(0, 1.0)) + (20 * sev if is_("tc_fault") else 0)      # K, drawn last
    return dict(dpn=dpn, dpsd=dpsd, imp=imp, ureb=ureb, tneed=tneed, bedp=bedp, radial=radial, ua=ua, tcpair=tcpair)


def features(sig):
    return dict(sig)


def detect(sig, base):
    dB = lambda k: 20 * np.log10(sig[k] / base[k])
    r = lambda k: sig[k] / base[k]
    h = {"cooling": 1 - 0.3 * (1 - r("ua")) / 0.15, "dp_fluct": 1 - 0.3 * dB("dpsd") / 6,
         "radial": 1 - 0.3 * (sig["radial"] - base["radial"]) / 8, "bed_dp": 1 - 0.3 * (r("bedp") - 1) / 0.3,
         "activity": 1 - 0.3 * (sig["tneed"] - base["tneed"]) / 5, "dp_low": 1 - 0.3 * (1 - r("dpn")) / 0.2,
         "dp_high": 1 - 0.3 * (r("dpn") - 1) / 0.2, "reboiler": 1 - 0.3 * (1 - r("ureb")) / 0.15,
         "impurity": 1 - 0.3 * dB("imp") / 6, "tc_pair": 1 - 0.3 * (sig["tcpair"] - base["tcpair"]) / TC_ALERT}
    h = {k: float(np.clip(v, 0, 1)) for k, v in h.items()}
    health = min(h.values())
    margin = UA0 * r("ua") / DQDT                                    # > 1 stable (Semenov), design about 2
    fault = "none"
    if health < 0.7:
        if h["cooling"] < 0.7:
            fault = f"cooling loss (UA {r('ua'):.0%} of design, runaway margin {margin:.2f}): check coolant flow and fouling, reduce feed"
        elif h["tc_pair"] < 0.7:
            dt = sig["tcpair"] - base["tcpair"]
            fault = (f"thermocouple disagreement (redundant pair {sig['tcpair']:.0f} K apart, {dt:+.0f} K vs normal): one bed "
                     f"thermocouple drifting or failed - a hot spot can be missed; compare with neighbours, run the 10.1 checks, "
                     f"replace" + (" (near the alert: read both again at once to confirm)" if dt < 1.5 * TC_ALERT else ""))
        elif h["dp_fluct"] < 0.7:
            fault = f"tray flooding (dp fluctuation {dB('dpsd'):+.0f} dB, dp x{r('dpn'):.2f}): reduce vapour load or reflux"
        elif h["radial"] < 0.7:
            fault = f"maldistribution ({sig['radial']:.0f} K across the bed): check distributor, channelling, hot spots"
        elif h["bed_dp"] < 0.7:
            fault = f"bed plugging (bed dp x{r('bedp'):.2f} at same flow): skim or screen the top layer, check fines and coke"
        elif h["activity"] < 0.7:
            fault = f"catalyst deactivation (inlet {sig['tneed'] - base['tneed']:+.0f} K needed for the same conversion): plan regeneration or change-out"
        elif h["dp_low"] < 0.7:
            fault = f"tray damage (dp x{r('dpn'):.2f}, impurity x{r('imp'):.1f}): gamma scan, plan tray repair"
        elif h["dp_high"] < 0.7:
            fault = f"tray fouling (dp x{r('dpn'):.2f} at same load, dp steady): plan cleaning, check feed solids"
        elif h["reboiler"] < 0.7:
            fault = f"reboiler fouling (U {r('ureb'):.0%} of clean): clean reboiler, check steam trap and condensate"
        elif h["impurity"] < 0.7:
            fault = f"separation loss without dp rise: tray damage suspected (impurity x{r('imp'):.1f}) - gamma scan; rule out feed change"
        else:
            fault = "unclear: analyst review"
    return dict(health=round(health, 2), fault=fault, margin=round(margin, 2), worst=min(h, key=h.get))


def baseline(n=5):
    runs = [features(simulate("healthy", seed=s)) for s in range(n)]
    return {k: float(np.mean([x[k] for x in runs])) for k in runs[0]}


WANT = {"healthy": "none", "tray_flooding": "tray flooding", "tray_fouling": "tray fouling", "tray_damage": "tray damage",
        "reboiler_fouling": "reboiler fouling", "catalyst_deactivation": "catalyst deactivation",
        "bed_plugging": "bed plugging", "maldistribution": "maldistribution", "cooling_loss": "cooling loss",
        "tc_fault": "thermocouple disagreement"}

if __name__ == "__main__":
    base = baseline()
    cases = [("healthy", 1)] + [(f, s) for f in FAULTS[1:] for s in (0.3, 1.0)]
    ok = miss = 0; hok = False   # named faults, mild faults missed, healthy case clean
    print(f"{'true condition':<22}{'sev':>4}  {'health':>6} {'margin':>6}  {'worst':<9} detected")
    for f, s in cases:
        r = detect(features(simulate(f, s, seed=99)), base)
        print(f"{f:<22}{s:>4}  {r['health']:>6} {r['margin']:>6}  {r['worst']:<9} {r['fault']}")
        good = bool(WANT[f] in r["fault"])
        if f == "healthy":
            hok = good
        else:
            ok += good; miss += (not good) and s < 0.5 and r["fault"] == "none"
    print(f"\nnamed {ok} of {len(cases) - 1} faults; {miss} mild faults still rated healthy; healthy case {'rated healthy' if hok else 'FALSE ALARM'}")
