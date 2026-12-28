"""Machine 4.6 - Fired process heater (box type, 4 passes, natural draft, gas burners). Process oil 60 kg/s, cp 2.6
kJ/kgK, 250 -> 375 degC = 19.5 MW absorbed. Radiant tubes 9Cr-1Mo (example), design tube metal temperature 650 degC.

Feature-level simulation with noise (values at the same duty):
  tmt      average radiant tube metal temperature rise vs clean (K)        spread  hottest TMT minus its pass average (K)
  passdp   process pressure drop per pass / clean                          flowsp  largest pass flow deviation from mean (%)
  o2, co   flue gas O2 (%) and CO (ppm) at the arch                        draft   arch draft (Pa, normal about -25)
  stack    stack temperature rise vs clean (K)                             convdp  flue gas dp across convection / clean
Faults: coking, pass flow imbalance, flame impingement, excess air, incomplete combustion, loss of draft (positive
pressure), convection section fouling.  All values are *example* values.
Burner management (gap fix 27 Dec, audit item 12; drawn after the old signals so old results stay the same):
  flame   weakest burner flame scanner intensity (% of normal) - weak flame signal, flame failure risk
  purge   purge air (or steam) flow proven by the burner control before light-off (% of set point) - purge failure
  vps     pressure change between the two fuel shut-off valves in the valve proving / tightness test (mbar)
Merge checks (27 Dec, drawn last so old results stay the same):
  pair    disagreement between the two tube-skin thermocouples at the hottest spot (K) - thermocouple validity: a
          detached pad reads flue gas (false hot spot), a failing one reads low and can hide overheating
  dmp     stack damper actual position minus its command (%) - damper stuck or linkage broken
  The low pass-flow trip is proven only by its periodic trip test: catalogue row (inspection), not simulated.
Safety-related alerts (not raised to hide scatter; near-alert retest note where applicable): coking (tube rupture), pass flow imbalance, flame impingement, loss of draft, incomplete combustion, fuel shut-off tightness, purge flow, flame signal, tube-skin thermocouple validity, stack damper position
Simbad has no rules here; these follow API 560 / API 530 / API 573 practice.

Run:  python -I m4_6_fired_heater.py
"""
import numpy as np

FAULTS = ["healthy", "coking", "pass_imbalance", "impingement", "excess_air", "incomplete_combustion", "low_draft",
          "convection_fouling", "fuel_tightness", "purge_flow", "flame_signal", "tc_fault", "damper"]
BMS = dict(vps=2.0, purge=10.0, flame=15.0)   # alerts: mbar rise in the proving test, % purge flow down, % scanner down (example, 4 x scatter)
CHK = dict(pair=8.0, dmp=5.0)   # alerts: K between paired tube-skin thermocouples (scatter 2 K), % damper position vs command (scatter 1 %) - example


def simulate(fault="healthy", sev=1.0, seed=0):
    rng = np.random.default_rng(seed)
    is_ = lambda f: fault == f
    tmt = rng.normal(0, 3) + (40 * sev if is_("coking") else 0) + (10 * sev if is_("pass_imbalance") else 0) \
        + (5 * sev if is_("impingement") else 0)
    spread = 10 + abs(rng.normal(0, 2)) + (40 * sev if is_("impingement") else 0) + (15 * sev if is_("pass_imbalance") else 0) \
        + (5 * sev if is_("coking") else 0) + (30 * sev if is_("tc_fault") else 0)
    passdp = (1 + rng.normal(0, 0.03)) * (1 + 0.5 * sev if is_("coking") else 1)
    flowsp = 2 + abs(rng.normal(0, 0.8)) + (15 * sev if is_("pass_imbalance") else 0)
    o2 = 3.0 + rng.normal(0, 0.15) + (3 * sev if is_("excess_air") else 0) - (1.5 * sev if is_("incomplete_combustion") else 0)
    co = 20 + abs(rng.normal(0, 5)) + (300 * sev if is_("incomplete_combustion") else 0)
    draft = -25 + rng.normal(0, 2) + (30 * sev if is_("low_draft") else 0) + (15 * sev if is_("damper") else 0)
    stack = rng.normal(0, 2) + (40 * sev if is_("convection_fouling") else 0) + (5 * sev if is_("excess_air") else 0)
    convdp = (1 + rng.normal(0, 0.03)) * (1 + 0.5 * sev if is_("convection_fouling") else 1)
    # burner management signals, drawn last so the old signals keep their random numbers
    vps = abs(rng.normal(0, 0.5)) + (15 * sev if is_("fuel_tightness") else 0)          # mbar in the test time
    purge = 100 + rng.normal(0, 2.5) - (30 * sev if is_("purge_flow") else 0)           # % of purge set point
    flame = 100 + rng.normal(0, 3.75) - (50 * sev if is_("flame_signal") else 0)        # % weakest scanner
    # merge checks (27 Dec), drawn after everything else so the old signals keep their random numbers
    pair = abs(rng.normal(0, 2)) + (30 * sev if is_("tc_fault") else 0)                  # K, paired tube-skin thermocouples
    dmp = abs(rng.normal(0, 1)) + (40 * sev if is_("damper") else 0)                     # % damper position vs command
    return dict(tmt=tmt, spread=spread, passdp=passdp, flowsp=flowsp, o2=o2, co=co, draft=draft, stack=stack, convdp=convdp,
                vps=vps, purge=purge, flame=flame, pair=pair, dmp=dmp)


def features(sig):
    return dict(sig)


def detect(sig, base):
    r = lambda k: (sig[k] / base[k] - 1) * 100
    h = {"CO": 1 - 0.3 * (sig["co"] - base["co"]) / 30, "draft": 1 - 0.3 * (sig["draft"] - base["draft"]) / 12,
         "pass_flow": 1 - 0.3 * (sig["flowsp"] - base["flowsp"]) / 5, "hot_spot": 1 - 0.3 * (sig["spread"] - base["spread"]) / 15,
         "O2": 1 - 0.3 * abs(sig["o2"] - base["o2"]) / 1.0, "TMT": 1 - 0.3 * (sig["tmt"] - base["tmt"]) / 15,
         "pass_dp": 1 - 0.3 * r("passdp") / 25, "stack": 1 - 0.3 * (sig["stack"] - base["stack"]) / 20,
         "conv_dp": 1 - 0.3 * r("convdp") / 25}
    c = dict(vps=sig["vps"] - base["vps"], purge=base["purge"] - sig["purge"], flame=base["flame"] - sig["flame"])
    c.update(pair=sig["pair"] - base["pair"], dmp=sig["dmp"] - base["dmp"])
    A = {**BMS, **CHK}
    h.update({k: 1 - 0.3 * c[k] / a for k, a in A.items()})
    rt = lambda k, what: f" (near the alert: repeat the {what} at once to confirm)" if c[k] < 1.5 * A[k] else ""
    h = {k: float(np.clip(v, 0, 1)) for k, v in h.items()}
    health = min(h.values())
    fault = "none"
    if health < 0.7:
        if h["vps"] < 0.7:
            fault = (f"fuel shut-off tightness test failing (pressure change {c['vps']:+.1f} mbar between the shut-off valves): "
                     f"do not light off - service or replace the passing shut-off valve, then repeat the proving test{rt('vps', 'proving test')}")
        elif h["purge"] < 0.7:
            fault = (f"purge air flow low ({c['purge']:.0f} % below the purge set point): check fan or stack damper position and "
                     f"the flow proving - an incomplete purge can leave fuel gas in the firebox{rt('purge', 'purge flow check')}")
        elif h["flame"] < 0.7:
            fault = (f"flame signal weak (weakest scanner {c['flame']:.0f} % down): clean the scanner sight tube and purge air, "
                     f"check pilot and burner tip - burner trips and relight risk{rt('flame', 'scanner check')}")
        elif h["CO"] < 0.7:
            fault = f"incomplete combustion (CO {sig['co']:.0f} ppm, O2 {sig['o2']:.1f} %): add air, check burners - afterburning risk"
        elif h["dmp"] < 0.7:
            fault = (f"stack damper position fault (actual position {c['dmp']:.0f} % away from the command, arch draft {sig['draft']:+.0f} Pa): "
                     f"check actuator, linkage and position transmitter; free the damper or block it open - a damper stuck "
                     f"closed gives positive firebox pressure and a poor purge{rt('dmp', 'damper position check')}")
        elif h["draft"] < 0.7:
            fault = f"loss of draft (arch {sig['draft']:+.0f} Pa): open stack damper, check casing leaks and air registers - flue gas leaks out"
        elif h["pass_flow"] < 0.7:
            fault = f"pass flow imbalance (pass flow off by {sig['flowsp']:.0f} %): balance pass control valves, check that pass for coking"
        elif h["pair"] < 0.7:
            fault = (f"tube-skin thermocouple fault (paired thermocouples differ by {c['pair']:.0f} K, hot spot "
                     f"{sig['spread'] - base['spread']:+.0f} K seen by one only): check the thermocouple attachment - confirm the tube "
                     f"temperature with an IR pyrometer before acting; a failing thermocouple can also hide overheating"
                     f"{rt('pair', 'thermocouple reading with an IR pyrometer')}")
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
        "convection_fouling": "convection section fouling", "fuel_tightness": "fuel shut-off tightness",
        "purge_flow": "purge air flow", "flame_signal": "flame signal", "tc_fault": "tube-skin thermocouple fault",
        "damper": "stack damper position fault"}

if __name__ == "__main__":
    base = baseline()
    cases = [("healthy", 1)] + [(f, s) for f in FAULTS[1:] for s in (0.3, 1.0)]
    ok = miss = 0; hok = False   # named faults, mild faults missed, healthy case clean
    print(f"{'true condition':<22}{'sev':>4}  {'health':>6}  {'worst':<9} detected")
    for f, s in cases:
        res = detect(features(simulate(f, s, seed=99)), base)
        print(f"{f:<22}{s:>4}  {res['health']:>6}  {res['worst']:<9} {res['fault']}")
        good = bool(WANT[f] in res["fault"])
        if f == "healthy":
            hok = good
        else:
            ok += good; miss += (not good) and s < 0.5 and res["fault"] == "none"
    print(f"\nnamed {ok} of {len(cases) - 1} faults; {miss} mild faults still rated healthy; healthy case {'rated healthy' if hok else 'FALSE ALARM'}")
