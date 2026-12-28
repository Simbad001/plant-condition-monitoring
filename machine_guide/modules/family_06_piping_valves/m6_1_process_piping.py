"""Machine 6.1 - Process piping (example: carbon steel DN150 line, OD 168.3 mm, Sch 40 (7.11 mm), design 40 bar /
200 degC, pumped water-based process liquid, 100 m3/h, 600 m long, insulated in parts, small-bore branches, spring
hangers).  Required pressure thickness 2.41 mm (ASME B31.3 formula, example stress).

Feature-level simulation with noise (online sensors + inspection data):
  cr      wall loss rate at straight-pipe thickness monitoring locations (installed UT, mm/year)
  elb     wall loss rate at bends and tees / straight rate (-) - erosion or flow-accelerated corrosion
  vib     pipe vibration velocity at small-bore connections (mm/s rms)
  surge   largest pressure transient / design pressure (-) - water hammer
  hanger  change of spring hanger travel from the cold/hot survey reference (mm)
  cui     wet-insulation indicator from thermography (K)
  leak    acoustic / gas leak sensor reading along the line (ppm equivalent)
  ejmov   expansion joint (bellows) movement as % of its rated movement, from a displacement transducer or tie-rod gap
          (gap fix 27 Dec, audit item 16; drawn after the type sensor, so old results stay the same)
Faults: general corrosion, erosion, vibration fatigue, water hammer, support failure, corrosion under insulation, leak.
All values are *example* values. Simbad has no rules here; these follow piping integrity practice (API 570, ASME B31.3,
Safety-related alerts (not raised to hide scatter; near-alert retest note where applicable): general corrosion, erosion, vibration fatigue, water hammer, support failure, corrosion under insulation, leak, expansion joint movement
EN 13480, Energy Institute vibration guideline).

Run:  python -I m6_1_process_piping.py
"""
import numpy as np

FAULTS = ["healthy", "general_corrosion", "erosion", "vibration_fatigue", "water_hammer", "support_failure", "cui", "leak",
          "bellows"]
EJ_ALERT = 12.0                    # % of rated movement more than normal (example; scatter 3 %)
T_NOW, T_MIN = 5.2, 2.41           # mm: thinnest measured (elbow) and required pressure thickness (example)

# Pipe types (example values).  cr0 = straight-pipe wall loss rate (mm/year), elb0 = bend/straight rate ratio,
# surge0 = normal largest transient / design pressure, extra = type-specific sensor and fault, drop = faults that
# do not apply (and checks that are switched off) for that type.
BASE_FAULTS = FAULTS[1:]
PIPES = {
    "carbon_steel": dict(cr0=0.05, elb0=1.2, surge0=0.7, extra=None, drop=[]),
    "stainless":    dict(cr0=0.005, elb0=1.2, surge0=0.7, extra="scc", drop=[]),           # chloride stress corrosion cracking
    "buried":       dict(cr0=0.03, elb0=1.2, surge0=0.7, extra="cp_loss", drop=["cui", "support_failure", "vibration_fatigue", "bellows"]),
    "plastic":      dict(cr0=0.0, elb0=1.0, surge0=0.6, extra="creep", drop=["general_corrosion", "cui", "bellows"]),  # PE / PVC / GRP
    "lined":        dict(cr0=0.0, elb0=1.0, surge0=0.7, extra="liner_breach", drop=["general_corrosion", "erosion"]),  # PTFE/PP-lined steel
    "sour":         dict(cr0=0.08, elb0=1.2, surge0=0.7, extra="hic", drop=[]),            # wet H2S: hydrogen cracking
    "steam":        dict(cr0=0.04, elb0=1.5, surge0=0.6, extra=None, drop=[]),             # FAC in condensate, condensate hammer
    "slurry":       dict(cr0=0.05, elb0=2.0, surge0=0.7, extra=None, drop=["cui"]),        # erosion-dominated
}
# extra sensor per type: feature, healthy level, change at sev 1, alert change, how it is read
EXTRA = {
    "scc":          dict(feat="crack", lvl=1.0, mode="ratio", step=4.0, alert=6, text="stress corrosion cracking (AE/PAUT crack index {:+.0f} dB): chloride SCC - check insulation chlorides and temperature, PAUT/eddy current, replace spool"),
    "cp_loss":      dict(feat="cp", lvl=-950.0, mode="add", step=200.0, alert=50, text="cathodic protection loss (off-potential {:.0f} mV CSE, criterion -850 mV): check rectifier, anodes, coating defects (DCVG survey)"),
    "creep":        dict(feat="strain", lvl=0.5, mode="add", step=0.5, alert=0.1, text="creep / overtemperature (hoop strain {:.2f} %): check temperature and pressure rating of the plastic pipe, UV damage"),
    "liner_breach": dict(feat="vent", lvl=5.0, mode="add", step=300.0, alert=50, text="liner breach (vent-hole detector {:.0f} ppm): permeation or liner crack - replace spool before the steel shell corrodes"),
    "hic":          dict(feat="h2", lvl=1.0, mode="ratio", step=4.0, alert=6, text="hydrogen-induced cracking risk (hydrogen permeation {:+.0f} dB): wet H2S - check inhibitor, AUT/PAUT for HIC/SOHIC"),
}


def simulate(fault="healthy", sev=1.0, seed=0, pipe="carbon_steel"):
    rng = np.random.default_rng(seed)
    P = PIPES[pipe]
    is_ = lambda f: fault == f
    g = lambda s: np.exp(rng.normal(0, s))
    cr = P["cr0"] + rng.normal(0, 0.008) + (0.2 * sev if is_("general_corrosion") else 0.02 * sev if is_("erosion") else 0)
    elb = P["elb0"] * g(0.05) * (1 + 2 * sev if is_("erosion") else 1)
    vib = 3 * g(0.1) * (1 + 3 * sev if is_("vibration_fatigue") else 1)
    surge = P["surge0"] + rng.normal(0, 0.02) + (0.5 * sev if is_("water_hammer") else 0)
    hanger = rng.normal(0, 2) + (30 * sev if is_("support_failure") else 0)
    cui = 0.5 + abs(rng.normal(0, 0.3)) + (5 * sev if is_("cui") else 0)
    leak = 10 + abs(rng.normal(0, 5)) + (500 * sev if is_("leak") else 0)
    sig = dict(cr=cr, elb=elb, vib=vib, surge=surge, hanger=hanger, cui=cui, leak=leak)
    if P["extra"]:                                                     # drawn last: carbon steel results unchanged
        E = EXTRA[P["extra"]]
        on = sev if is_(P["extra"]) else 0
        if E["mode"] == "ratio":
            sig[E["feat"]] = E["lvl"] * g(0.1) * (1 + E["step"] * on)
        else:
            sig[E["feat"]] = E["lvl"] + rng.normal(0, 0.06 * E["alert"] * 2.5) + E["step"] * on
    if "bellows" not in P["drop"]:                                     # drawn after everything: old results unchanged
        sig["ejmov"] = 60 + rng.normal(0, 3) + (50 * sev if is_("bellows") else 0)
    return sig


def features(sig):
    return dict(sig)


def detect(sig, base, pipe="carbon_steel"):
    P = PIPES[pipe]
    h = {"leak": 1 - 0.3 * (sig["leak"] - base["leak"]) / 100, "surge": 1 - 0.3 * (sig["surge"] - base["surge"]) / 0.1,
         "vibration": 1 - 0.3 * 20 * np.log10(sig["vib"] / base["vib"]) / 6,
         "hanger": 1 - 0.3 * abs(sig["hanger"] - base["hanger"]) / 10, "bend_rate": 1 - 0.3 * (sig["elb"] - base["elb"]) / 0.5,
         "CUI": 1 - 0.3 * (sig["cui"] - base["cui"]) / 2, "corr_rate": 1 - 0.3 * (sig["cr"] - base["cr"]) / 0.05}
    off = {"cui": "CUI", "support_failure": "hanger", "vibration_fatigue": "vibration", "general_corrosion": "corr_rate", "erosion": "bend_rate",
           "bellows": "bellows"}
    if "ejmov" in sig:
        h["bellows"] = 1 - 0.3 * (sig["ejmov"] - base["ejmov"]) / EJ_ALERT
    for f in P["drop"]:
        h.pop(off[f], None)
    if P["extra"]:
        E = EXTRA[P["extra"]]; k = E["feat"]
        ch = 20 * np.log10(sig[k] / base[k]) if E["mode"] == "ratio" else sig[k] - base[k]
        h[k] = 1 - 0.3 * ch / E["alert"]
    h = {k: float(np.clip(v, 0, 1)) for k, v in h.items()}
    health = min(h.values())
    worst_rate = sig["cr"] * sig["elb"]                                # mm/year at the worst bend
    life = (T_NOW - T_MIN) / max(worst_rate, 0.01)
    fault = "none"
    if health < 0.7:
        if h["leak"] < 0.7:
            fault = f"leak ({sig['leak']:.0f} ppm along the line): locate, isolate, clamp or repair"
        elif P["extra"] and h[EXTRA[P["extra"]]["feat"]] < 0.7:
            E = EXTRA[P["extra"]]; k = E["feat"]
            fault = E["text"].format(20 * np.log10(sig[k] / base[k]) if E["mode"] == "ratio" else sig[k])
        elif h.get("bellows", 1) < 0.7:
            dm = sig["ejmov"] - base["ejmov"]
            fault = (f"expansion joint movement out of range ({sig['ejmov']:.0f} % of rated movement, {dm:+.0f} % vs normal): inspect "
                     f"the bellows for squirm and cracks, check anchors, guides and tie rods, count cycles against the rated life"
                     + (" (near the alert: read the movement again at once to confirm)" if dm < 1.5 * EJ_ALERT else ""))
        elif h["surge"] < 0.7:
            fault = f"water hammer (transient {sig['surge']:.2f} x design pressure): slow valve closing, check check-valves and pump trips"
        elif h.get("vibration", 1) < 0.7:
            fault = f"vibration fatigue risk ({sig['vib']:.1f} mm/s at small-bore connection): brace branch, find excitation (pump pulsation, flow)"
        elif h.get("hanger", 1) < 0.7:
            fault = f"support failure (hanger travel {sig['hanger']:+.0f} mm from reference): inspect spring hanger and guides, re-check stresses"
        elif h.get("bend_rate", 1) < 0.7:
            fault = f"erosion at bends (bend rate x{sig['elb']:.1f} of straight, about {life:.0f} years left): check velocity and solids, UT scan bends"
        elif h.get("CUI", 1) < 0.7:
            fault = f"corrosion under insulation (wet-insulation anomaly {sig['cui']:.1f} K): strip locally, UT, repair cladding"
        elif h.get("corr_rate", 1) < 0.7:
            fault = f"general corrosion (rate {sig['cr']:.2f} mm/year, about {life:.0f} years left at worst bend): check fluid chemistry, inhibitor"
        else:
            fault = "unclear: analyst review"
    return dict(health=round(health, 2), fault=fault, life_years=round(life, 1), worst=min(h, key=h.get))


def baseline(n=5, pipe="carbon_steel"):
    runs = [features(simulate("healthy", seed=s, pipe=pipe)) for s in range(n)]
    return {k: float(np.mean([x[k] for x in runs])) for k in runs[0]}


WANT = {"healthy": "none", "general_corrosion": "general corrosion", "erosion": "erosion",
        "vibration_fatigue": "vibration fatigue", "water_hammer": "water hammer", "support_failure": "support failure",
        "cui": "corrosion under insulation", "leak": "leak", "bellows": "expansion joint"}
WANT_ALL = dict(WANT, scc="stress corrosion cracking", cp_loss="cathodic protection loss", creep="creep",
                liner_breach="liner breach", hic="hydrogen-induced cracking")     # type-specific faults (variant check)


def faults_for(pipe):
    P = PIPES[pipe]
    return ["healthy"] + [f for f in BASE_FAULTS if f not in P["drop"]] + ([P["extra"]] if P["extra"] else [])

if __name__ == "__main__":
    base = baseline()
    cases = [("healthy", 1)] + [(f, s) for f in FAULTS[1:] for s in (0.3, 1.0)]
    ok = miss = 0; hok = False   # named faults, mild faults missed, healthy case clean
    print(f"{'true condition':<18}{'sev':>4}  {'health':>6} {'life y':>6}  {'worst':<9} detected")
    for f, s in cases:
        r = detect(features(simulate(f, s, seed=99)), base)
        print(f"{f:<18}{s:>4}  {r['health']:>6} {r['life_years']:>6}  {r['worst']:<9} {r['fault']}")
        good = bool(WANT[f] in r["fault"])
        if f == "healthy":
            hok = good
        else:
            ok += good; miss += (not good) and s < 0.5 and r["fault"] == "none"
    print(f"\nnamed {ok} of {len(cases) - 1} faults; {miss} mild faults still rated healthy; healthy case {'rated healthy' if hok else 'FALSE ALARM'}")
