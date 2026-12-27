"""Machine 4.5 - Steam boiler (gas-fired 3-pass fire-tube shell boiler, 10 t/h saturated steam at 12 bar(g),
feedwater 105 degC, about 6.5 MW steam output).

Feature-level simulation with noise (values at the same load, from the boiler controls and the water lab):
  stack   flue gas temperature at the boiler outlet, corrected to the reference load (degC)
  o2      flue gas oxygen (% dry)                        co    flue gas CO (ppm)
  gasdp   flue-gas-side pressure drop through the boiler / clean (soot raises it, water-side scale does not)
  wb      make-up water minus (steam not returned + blowdown) in % - a tube leak loses water
  cond    boiler water conductivity vs set point (%) - blowdown control
  hard    feedwater hardness (mmol/L) - softener breakthrough
Faults: fire-side fouling (soot), water-side scale, excess air drift, incomplete combustion, tube leak, blowdown
failure, softener breakthrough.  All values are *example* values. Simbad has no combustion rules; these follow the
Safety-related alerts (not raised to hide scatter; near-alert retest note where applicable): tube leak, water-side scale (tube overheating), incomplete combustion (CO, explosion risk), blowdown failure
Siegert stack-loss method (1. BImSchV), EN 12953 water quality and boiler practice.

Run:  python -I m4_5_boiler.py
"""
import numpy as np

FAULTS = ["healthy", "soot", "scale", "excess_air", "incomplete_combustion", "tube_leak", "blowdown_failure", "softener"]


def simulate(fault="healthy", sev=1.0, seed=0):
    rng = np.random.default_rng(seed)
    is_ = lambda f: fault == f
    stack = 180 + rng.normal(0, 1.5) + (30 * sev if is_("soot") else 0) + (25 * sev if is_("scale") else 0) \
        + (8 * sev if is_("excess_air") else 0)
    o2 = 3.0 + rng.normal(0, 0.15) + (3 * sev if is_("excess_air") else 0) - (1.5 * sev if is_("incomplete_combustion") else 0)
    co = 20 + abs(rng.normal(0, 5)) + (300 * sev if is_("incomplete_combustion") else 0)
    gasdp = (1 + rng.normal(0, 0.03)) * (1 + 0.5 * sev if is_("soot") else 1)
    wb = rng.normal(0, 2) + (15 * sev if is_("tube_leak") else 0)
    cond = rng.normal(0, 3) + (30 * sev if is_("blowdown_failure") else 0)
    hard = 0.005 + abs(rng.normal(0, 0.002)) + (0.1 * sev if is_("softener") else 0)
    return dict(stack=stack, o2=o2, co=co, gasdp=gasdp, wb=wb, cond=cond, hard=hard)


def siegert(stack, o2, t_air=20.0, a2=0.66, b=0.009):
    """Stack loss in % (1. BImSchV Siegert formula, natural gas A2 = 0.66, B = 0.009)."""
    return (stack - t_air) * (a2 / (21 - o2) + b)


def features(sig):
    return dict(sig)


def detect(sig, base):
    rdp = (sig["gasdp"] / base["gasdp"] - 1) * 100
    # CO alert at +30 ppm: before the 44. BImSchV gas limit 80 mg/m3 (about 64 ppm)
    h = {"CO": 1 - 0.3 * (sig["co"] - base["co"]) / 30, "hardness": 1 - 0.3 * (sig["hard"] - base["hard"]) / 0.02,
         "cond": 1 - 0.3 * (sig["cond"] - base["cond"]) / 10, "water": 1 - 0.3 * (sig["wb"] - base["wb"]) / 7.5,
         "O2": 1 - 0.3 * abs(sig["o2"] - base["o2"]) / 1.0, "stack": 1 - 0.3 * (sig["stack"] - base["stack"]) / 15,
         "gas_dp": 1 - 0.3 * rdp / 25}
    h = {k: float(np.clip(v, 0, 1)) for k, v in h.items()}
    health = min(h.values())
    loss = siegert(sig["stack"], sig["o2"]) - siegert(base["stack"], base["o2"])
    fault = "none"
    if health < 0.7:
        if h["CO"] < 0.7:
            fault = f"incomplete combustion (CO {sig['co']:.0f} ppm, O2 {sig['o2']:.1f} %): burner service - air/fuel ratio, flame, nozzle"
        elif h["hardness"] < 0.7:
            fault = f"softener breakthrough (feed hardness {sig['hard']:.3f} mmol/L): regenerate softener, check salt - scale risk"
        elif h["cond"] < 0.7:
            fault = f"blowdown failure (conductivity {sig['cond']:+.0f} % over set point): check blowdown valve and controller - foaming and carry-over risk"
        elif h["water"] < 0.7:
            fault = f"tube leak (make-up {sig['wb']:+.0f} % above the water balance): check for wet flue gas or steam in the furnace, plan shutdown"
        elif h["O2"] < 0.7:
            fault = f"excess air drift (O2 {sig['o2']:.1f} %, stack loss {loss:+.1f} points): re-tune burner air/fuel curve"
        elif rdp > 10:
            fault = f"fire-side fouling (stack {sig['stack'] - base['stack']:+.0f} K, flue gas dp {rdp:+.0f} %, stack loss {loss:+.1f} points): clean fire tubes"
        else:
            fault = f"water-side scale (stack {sig['stack'] - base['stack']:+.0f} K with normal flue gas dp): inspect water side, descale, check softener history"
    return dict(health=round(health, 2), fault=fault, loss=round(loss, 2), worst=min(h, key=h.get))


def baseline(n=5):
    runs = [features(simulate("healthy", seed=s)) for s in range(n)]
    return {k: float(np.mean([x[k] for x in runs])) for k in runs[0]}


WANT = {"healthy": "none", "soot": "fire-side fouling", "scale": "water-side scale", "excess_air": "excess air",
        "incomplete_combustion": "incomplete combustion", "tube_leak": "tube leak", "blowdown_failure": "blowdown failure",
        "softener": "softener breakthrough"}

if __name__ == "__main__":
    base = baseline()
    cases = [("healthy", 1)] + [(f, s) for f in FAULTS[1:] for s in (0.3, 1.0)]
    ok = 0
    print(f"{'true condition':<22}{'sev':>4}  {'health':>6} {'loss pts':>8}  {'worst':<9} detected")
    for f, s in cases:
        r = detect(features(simulate(f, s, seed=99)), base)
        print(f"{f:<22}{s:>4}  {r['health']:>6} {r['loss']:>8}  {r['worst']:<9} {r['fault']}")
        ok += WANT[f] in r["fault"] or (s < 0.5 and r["fault"] == "none")
    print(f"\n{ok}/{len(cases)} cases named correctly (a mild fault still rated healthy counts as correct)")
