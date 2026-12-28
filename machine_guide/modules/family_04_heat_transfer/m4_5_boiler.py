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
failure, softener breakthrough.  All values are *example* values.
Burner management (gap fix 27 Dec, audit item 12; drawn after the old signals so old results stay the same):
  flame   flame scanner intensity (% of normal) - weak flame signal, flame failure risk
  purge   pre-purge air flow proven by the burner control (% of the purge set point) - purge failure
  vps     pressure change in the space between the two fuel shut-off valves during the automatic valve proving test
          (mbar) - fuel shut-off tightness (a passing valve feeds gas into a cold furnace)
Safety-related alerts (not raised to hide scatter; near-alert retest note where applicable): tube leak, water-side scale (tube overheating), incomplete combustion (CO, explosion risk), blowdown failure, fuel shut-off tightness, purge air flow, flame signal
Simbad has no combustion rules; these follow the Siegert stack-loss method (1. BImSchV), EN 12953 water quality and boiler practice.

Run:  python -I m4_5_boiler.py
"""
import numpy as np

FAULTS = ["healthy", "soot", "scale", "excess_air", "incomplete_combustion", "tube_leak", "blowdown_failure", "softener",
          "fuel_tightness", "purge_flow", "flame_signal"]
BMS = dict(vps=2.0, purge=10.0, flame=15.0)   # alerts: mbar rise in the proving test, % purge flow down, % scanner down (example, 4 x scatter)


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
    # burner management signals, drawn last so the old signals keep their random numbers
    vps = abs(rng.normal(0, 0.5)) + (15 * sev if is_("fuel_tightness") else 0)          # mbar in the test time
    purge = 100 + rng.normal(0, 2.5) - (30 * sev if is_("purge_flow") else 0)           # % of purge set point
    flame = 100 + rng.normal(0, 3.75) - (50 * sev if is_("flame_signal") else 0)        # % scanner intensity
    return dict(stack=stack, o2=o2, co=co, gasdp=gasdp, wb=wb, cond=cond, hard=hard, vps=vps, purge=purge, flame=flame)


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
    c = dict(vps=sig["vps"] - base["vps"], purge=base["purge"] - sig["purge"], flame=base["flame"] - sig["flame"])
    h.update({k: 1 - 0.3 * c[k] / a for k, a in BMS.items()})
    rt = lambda k, what: f" (near the alert: repeat the {what} at once to confirm)" if c[k] < 1.5 * BMS[k] else ""
    h = {k: float(np.clip(v, 0, 1)) for k, v in h.items()}
    health = min(h.values())
    loss = siegert(sig["stack"], sig["o2"]) - siegert(base["stack"], base["o2"])
    fault = "none"
    if health < 0.7:
        if h["vps"] < 0.7:
            fault = (f"fuel shut-off tightness test failing (pressure change {c['vps']:+.1f} mbar between the shut-off valves): "
                     f"do not restart - service or replace the passing shut-off valve, then repeat the proving test{rt('vps', 'proving test')}")
        elif h["purge"] < 0.7:
            fault = (f"purge air flow low ({c['purge']:.0f} % below the purge set point): check fan, damper position and air flow "
                     f"switch - an incomplete purge can leave gas in the furnace{rt('purge', 'purge air flow check')}")
        elif h["flame"] < 0.7:
            fault = (f"flame signal weak (scanner intensity {c['flame']:.0f} % down): clean the scanner sight glass and cooling "
                     f"air, check ignition and burner head - flame failure lockouts will follow{rt('flame', 'scanner check')}")
        elif h["CO"] < 0.7:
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
        "softener": "softener breakthrough", "fuel_tightness": "fuel shut-off tightness", "purge_flow": "purge air flow",
        "flame_signal": "flame signal"}

if __name__ == "__main__":
    base = baseline()
    cases = [("healthy", 1)] + [(f, s) for f in FAULTS[1:] for s in (0.3, 1.0)]
    ok = miss = 0; hok = False   # named faults, mild faults missed, healthy case clean
    print(f"{'true condition':<22}{'sev':>4}  {'health':>6} {'loss pts':>8}  {'worst':<9} detected")
    for f, s in cases:
        r = detect(features(simulate(f, s, seed=99)), base)
        print(f"{f:<22}{s:>4}  {r['health']:>6} {r['loss']:>8}  {r['worst']:<9} {r['fault']}")
        good = bool(WANT[f] in r["fault"])
        if f == "healthy":
            hok = good
        else:
            ok += good; miss += (not good) and s < 0.5 and r["fault"] == "none"
    print(f"\nnamed {ok} of {len(cases) - 1} faults; {miss} mild faults still rated healthy; healthy case {'rated healthy' if hok else 'FALSE ALARM'}")
