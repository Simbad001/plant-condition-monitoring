"""Machine 4.6 - Fired process heater (box type, 4 passes, natural draft, gas burners). Process oil 60 kg/s, cp 2.6
kJ/kgK, 250 -> 375 degC = 19.5 MW absorbed. Radiant tubes 9Cr-1Mo (example), design tube metal temperature 650 degC.

Feature-level simulation with noise (values at the same duty):
  tmt      average radiant tube metal temperature rise vs clean (K)        spread  hottest TMT minus its pass average (K)
  passdp   process pressure drop per pass / clean                          flowsp  largest pass flow deviation from mean (%)
  o2, co   flue gas O2 (%) and CO (ppm) at the arch                        draft   arch draft (Pa, normal about -25)
  stack    stack temperature rise vs clean (K)                             convdp  flue gas dp across convection / clean
Faults: coking, pass flow imbalance, flame impingement, excess air, incomplete combustion, loss of draft (positive
pressure), convection section fouling.  All values are *example* values. Simbad has no rules here; these follow
Safety-related alerts (not raised to hide scatter; near-alert retest note where applicable): coking (tube rupture), pass flow imbalance, flame impingement, loss of draft, incomplete combustion
API 560 / API 530 / API 573 practice.

Run:  python -I m4_6_fired_heater.py
"""
import numpy as np

FAULTS = ["healthy", "coking", "pass_imbalance", "impingement", "excess_air", "incomplete_combustion", "low_draft",
          "convection_fouling"]


def simulate(fault="healthy", sev=1.0, seed=0):
    rng = np.random.default_rng(seed)
    is_ = lambda f: fault == f
    tmt = rng.normal(0, 3) + (40 * sev if is_("coking") else 0) + (10 * sev if is_("pass_imbalance") else 0) \
        + (5 * sev if is_("impingement") else 0)
    spread = 10 + abs(rng.normal(0, 2)) + (40 * sev if is_("impingement") else 0) + (15 * sev if is_("pass_imbalance") else 0) \
        + (5 * sev if is_("coking") else 0)
    passdp = (1 + rng.normal(0, 0.03)) * (1 + 0.5 * sev if is_("coking") else 1)
    flowsp = 2 + abs(rng.normal(0, 0.8)) + (15 * sev if is_("pass_imbalance") else 0)
    o2 = 3.0 + rng.normal(0, 0.15) + (3 * sev if is_("excess_air") else 0) - (1.5 * sev if is_("incomplete_combustion") else 0)
    co = 20 + abs(rng.normal(0, 5)) + (300 * sev if is_("incomplete_combustion") else 0)
    draft = -25 + rng.normal(0, 2) + (30 * sev if is_("low_draft") else 0)
    stack = rng.normal(0, 2) + (40 * sev if is_("convection_fouling") else 0) + (5 * sev if is_("excess_air") else 0)
    convdp = (1 + rng.normal(0, 0.03)) * (1 + 0.5 * sev if is_("convection_fouling") else 1)
    return dict(tmt=tmt, spread=spread, passdp=passdp, flowsp=flowsp, o2=o2, co=co, draft=draft, stack=stack, convdp=convdp)


def features(sig):
    return dict(sig)


def detect(sig, base):
    r = lambda k: (sig[k] / base[k] - 1) * 100
    h = {"CO": 1 - 0.3 * (sig["co"] - base["co"]) / 30, "draft": 1 - 0.3 * (sig["draft"] - base["draft"]) / 12,
         "pass_flow": 1 - 0.3 * (sig["flowsp"] - base["flowsp"]) / 5, "hot_spot": 1 - 0.3 * (sig["spread"] - base["spread"]) / 15,
         "O2": 1 - 0.3 * abs(sig["o2"] - base["o2"]) / 1.0, "TMT": 1 - 0.3 * (sig["tmt"] - base["tmt"]) / 15,
         "pass_dp": 1 - 0.3 * r("passdp") / 25, "stack": 1 - 0.3 * (sig["stack"] - base["stack"]) / 20,
         "conv_dp": 1 - 0.3 * r("convdp") / 25}
    h = {k: float(np.clip(v, 0, 1)) for k, v in h.items()}
    health = min(h.values())
    fault = "none"
    if health < 0.7:
        if h["CO"] < 0.7:
            fault = f"incomplete combustion (CO {sig['co']:.0f} ppm, O2 {sig['o2']:.1f} %): add air, check burners - afterburning risk"
        elif h["draft"] < 0.7:
            fault = f"loss of draft (arch {sig['draft']:+.0f} Pa): open stack damper, check casing leaks and air registers - flue gas leaks out"
        elif h["pass_flow"] < 0.7:
            fault = f"pass flow imbalance (pass flow off by {sig['flowsp']:.0f} %): balance pass control valves, check that pass for coking"
        elif h["hot_spot"] < 0.7:
            fault = f"flame impingement (hot spot {sig['spread']:.0f} K above its pass): adjust or clean that burner, check flame length"
        elif h["O2"] < 0.7:
            fault = f"excess air drift (O2 {sig['o2']:.1f} %): reduce air, close registers - efficiency loss"
        elif h["TMT"] < 0.7 or h["pass_dp"] < 0.7:
            fault = f"coking (TMT {sig['tmt'] - base['tmt']:+.0f} K, pass dp {r('passdp'):+.0f} %): plan decoking, check creep life"
        elif h["stack"] < 0.7 or h["conv_dp"] < 0.7:
            fault = f"convection section fouling (stack {sig['stack'] - base['stack']:+.0f} K, convection dp {r('convdp'):+.0f} %): soot blow or wash"
        else:
            fault = "unclear: analyst review"
    return dict(health=round(health, 2), fault=fault, worst=min(h, key=h.get))


def baseline(n=5):
    runs = [features(simulate("healthy", seed=s)) for s in range(n)]
    return {k: float(np.mean([x[k] for x in runs])) for k in runs[0]}


WANT = {"healthy": "none", "coking": "coking", "pass_imbalance": "pass flow imbalance", "impingement": "flame impingement",
        "excess_air": "excess air", "incomplete_combustion": "incomplete combustion", "low_draft": "loss of draft",
        "convection_fouling": "convection section fouling"}

if __name__ == "__main__":
    base = baseline()
    cases = [("healthy", 1)] + [(f, s) for f in FAULTS[1:] for s in (0.3, 1.0)]
    ok = 0
    print(f"{'true condition':<22}{'sev':>4}  {'health':>6}  {'worst':<9} detected")
    for f, s in cases:
        res = detect(features(simulate(f, s, seed=99)), base)
        print(f"{f:<22}{s:>4}  {res['health']:>6}  {res['worst']:<9} {res['fault']}")
        ok += WANT[f] in res["fault"] or (s < 0.5 and res["fault"] == "none")
    print(f"\n{ok}/{len(cases)} cases named correctly (a mild fault still rated healthy counts as correct)")
