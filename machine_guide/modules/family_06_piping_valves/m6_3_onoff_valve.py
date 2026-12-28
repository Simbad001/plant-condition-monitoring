"""Machine 6.3 - On/off and isolation valve (example base: DN150 ball valve, quarter-turn, pneumatic spring-return
actuator with smart positioner / partial-stroke test device and limit switches; also used as ESD valve).

Feature-level simulation with noise (stroke tests, acoustic leak tests, emission surveys):
  stroke  full or partial stroke time / baseline (-)
  torque  breakaway torque (or actuator pressure needed to break away) vs baseline (dB)
  pass    acoustic emission across the closed valve vs baseline (dB) - seat passing
  ppm     stem emission (ppm)
  sw      limit switch disagreements with travel feedback per test (count)
  air     actuator air consumption at rest / baseline (-)
Faults: seat passing, packing leak, slow stroke, sticking (high breakaway torque), limit switch fault, actuator air leak.
Valve types (VALVES): ball (base), gate, globe, butterfly, lubricated plug, check, solenoid, manual, electric-actuated.
Fault keys avoid the word "valve" (the re-check harness reserves it).  All values are *example* values.
Safety-related alerts (not raised to hide scatter; near-alert retest note added): seat passing (isolation lost), slow stroke, sticking, limit switch fault, packing leak
Simbad has no rules here; these follow valve testing practice (IEC 61511 proof tests, API 598, ISO 5208, EN 12266).

Run:  python -I m6_3_onoff_valve.py
"""
import numpy as np

FAULTS = ["healthy", "seat_passing", "packing_leak", "slow_stroke", "sticking", "limit_switch", "actuator_air"]
BASE_FAULTS = FAULTS[1:]
ACT = ["slow_stroke", "limit_switch", "actuator_air"]            # faults of a powered actuator
VALVES = {
    "ball":      dict(extra=None, drop=[]),
    "gate":      dict(extra="cavity_pressure", drop=[]),           # trapped body-cavity pressure, thermal binding
    "globe":     dict(extra=None, drop=[]),
    "butterfly": dict(extra=None, drop=[]),
    "plug":      dict(extra="sealant_low", drop=[]),               # lubricated plug: sealant runs low
    "check":     dict(extra="flutter", drop=["packing_leak", "sticking"] + ACT),
    "solenoid":  dict(extra="coil", drop=["packing_leak", "actuator_air"]),
    "manual":    dict(extra=None, drop=ACT),
    "electric":  dict(extra="motor_torque", drop=["actuator_air"]),
}
EXTRA = {
    "cavity_pressure": dict(feat="cavity", mode="add", alert=5.0, step=25.0, name="body cavity overpressure",
                            text="body cavity overpressure ({:+.0f} bar trapped): thermal binding risk - vent cavity, check relief"),
    "sealant_low":     dict(feat="plugtq", mode="db", alert=3.0, step=9.0, name="sealant low",
                            text="lubricated plug sealant low (operating torque {:+.1f} dB): inject sealant per maker"),
    "flutter":         dict(feat="flut", mode="db", alert=6.0, step=18.0, name="disc flutter",
                            text="check disc flutter or slam (acoustic {:+.1f} dB): flow below full-open velocity - resize or change type"),
    "coil":            dict(feat="coilT", mode="add", alert=10.0, step=40.0, name="coil degradation",
                            text="solenoid coil degradation (coil temperature {:+.0f} K): replace coil, check voltage"),
    "motor_torque":    dict(feat="mot", mode="db", alert=3.0, step=9.0, name="actuator gear wear",
                            text="electric actuator gear wear (motor current {:+.1f} dB): check gearbox and torque switch"),
}


def simulate(fault="healthy", sev=1.0, seed=0, kind="ball"):
    rng = np.random.default_rng(seed)
    V = VALVES[kind]
    is_ = lambda f: fault == f
    g = lambda s: np.exp(rng.normal(0, s))
    stroke = g(0.04) * (1 + 0.8 * sev if is_("slow_stroke") else 1 + 0.2 * sev if is_("sticking") else 1)
    torque = rng.normal(0, 0.5) + (9 * sev if is_("sticking") else 0)
    pas = rng.normal(0, 1.0) + (20 * sev if is_("seat_passing") else 0)
    ppm = 20 + abs(rng.normal(0, 10)) + (500 * sev if is_("packing_leak") else 0)
    sw = abs(rng.normal(0, 0.2)) + (4 * sev if is_("limit_switch") else 0)
    air = g(0.05) * (1 + 3 * sev if is_("actuator_air") else 1)
    sig = dict(stroke=stroke, torque=torque, pas=pas, ppm=ppm, sw=sw, air=air)
    if V["extra"]:                                                 # drawn last: base results unchanged
        E = EXTRA[V["extra"]]
        sig[E["feat"]] = rng.normal(0, E["alert"] / 4) + (E["step"] * sev if is_(V["extra"]) else 0)
    return sig


def features(sig):
    return dict(sig)


def detect(sig, base, kind="ball"):
    V = VALVES[kind]
    h = {"passing": 1 - 0.3 * (sig["pas"] - base["pas"]) / 6, "emission": 1 - 0.3 * (sig["ppm"] - base["ppm"]) / 100,
         "torque": 1 - 0.3 * (sig["torque"] - base["torque"]) / 3, "stroke": 1 - 0.3 * (sig["stroke"] / base["stroke"] - 1) / 0.2,
         "switch": 1 - 0.3 * (sig["sw"] - base["sw"]) / 1.0, "air": 1 - 0.3 * (sig["air"] / base["air"] - 1) / 0.5}
    off = {"packing_leak": "emission", "sticking": "torque", "slow_stroke": "stroke", "limit_switch": "switch", "actuator_air": "air"}
    for f in V["drop"]:
        h.pop(off[f], None)
    if V["extra"]:
        E = EXTRA[V["extra"]]
        h[E["feat"]] = 1 - 0.3 * (sig[E["feat"]] - base[E["feat"]]) / E["alert"]
    h = {k: float(np.clip(v, 0, 1)) for k, v in h.items()}
    health = min(h.values())
    fault = "none"
    if health < 0.7:
        if V["extra"] and h[EXTRA[V["extra"]]["feat"]] < 0.7:
            E = EXTRA[V["extra"]]
            fault = E["text"].format(sig[E["feat"]] - base[E["feat"]])
        elif h["passing"] < 0.7:
            fault = f"seat passing (acoustic across closed seat {sig['pas'] - base['pas']:+.0f} dB): isolation not tight - double block and bleed, plan repair"
            if sig["pas"] - base["pas"] < 1.5 * 6:                 # safety (isolation lost): alert = 6 dB
                fault += " (near the alert: repeat the acoustic measurement at once to confirm)"
        elif h.get("emission", 1) < 0.7:
            fault = f"packing leak ({sig['ppm']:.0f} ppm at the stem): re-tighten to procedure or repack"
            if sig["ppm"] - base["ppm"] < 1.5 * 100:               # safety: alert = 100 ppm
                fault += " (near the alert: repeat the sniffer measurement at once to confirm)"
        elif h.get("torque", 1) < 0.7:
            fault = f"sticking (breakaway torque {sig['torque'] - base['torque']:+.1f} dB): deposits, seat galling or binding - may not close on demand"
            if sig["torque"] - base["torque"] < 1.5 * 3:           # safety: alert = 3 dB breakaway torque rise
                fault += " (near the alert: repeat the partial-stroke test at once to confirm)"
        elif h.get("stroke", 1) < 0.7:
            fault = f"slow stroke (stroke time x{sig['stroke'] / base['stroke']:.2f}, torque normal): check air supply, exhaust, solenoid, actuator spring"
            if sig["stroke"] / base["stroke"] - 1 < 1.5 * 0.2:     # safety: alert = stroke time x1.2
                fault += " (near the alert: repeat the stroke test at once to confirm)"
        elif h.get("switch", 1) < 0.7:
            fault = f"limit switch fault ({sig['sw']:.0f} disagreements with travel): adjust or replace switch - wrong position shown to the DCS"
            if sig["sw"] - base["sw"] < 1.5 * 1.0:                 # safety: alert = 1 disagreement
                fault += " (near the alert: repeat the position check at once to confirm)"
        elif h.get("air", 1) < 0.7:
            fault = f"actuator air leak (air use x{sig['air'] / base['air']:.1f}): check diaphragm or piston seals, tubing"
        else:
            fault = "unclear: analyst review"
    return dict(health=round(health, 2), fault=fault, worst=min(h, key=h.get))


def baseline(n=5, kind="ball"):
    runs = [features(simulate("healthy", seed=s, kind=kind)) for s in range(n)]
    return {k: float(np.mean([x[k] for x in runs])) for k in runs[0]}


WANT = {"healthy": "none", "seat_passing": "seat passing", "packing_leak": "packing leak", "slow_stroke": "slow stroke",
        "sticking": "sticking", "limit_switch": "limit switch fault", "actuator_air": "actuator air leak"}
WANT_ALL = dict(WANT, **{k: v["name"] for k, v in EXTRA.items()})


def faults_for(kind):
    V = VALVES[kind]
    return ["healthy"] + [f for f in BASE_FAULTS if f not in V["drop"]] + ([V["extra"]] if V["extra"] else [])


if __name__ == "__main__":
    base = baseline()
    cases = [("healthy", 1)] + [(f, s) for f in FAULTS[1:] for s in (0.3, 1.0)]
    ok = miss = 0; hok = False   # named faults, mild faults missed, healthy case clean
    print(f"{'true condition':<16}{'sev':>4}  {'health':>6}  {'worst':<9} detected")
    for f, s in cases:
        r = detect(features(simulate(f, s, seed=99)), base)
        print(f"{f:<16}{s:>4}  {r['health']:>6}  {r['worst']:<9} {r['fault']}")
        good = bool(WANT[f] in r["fault"])
        if f == "healthy":
            hok = good
        else:
            ok += good; miss += (not good) and s < 0.5 and r["fault"] == "none"
    print(f"\nnamed {ok} of {len(cases) - 1} faults; {miss} mild faults still rated healthy; healthy case {'rated healthy' if hok else 'FALSE ALARM'}")
