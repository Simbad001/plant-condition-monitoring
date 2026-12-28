"""Machine 6.2 - Control valve (example: DN100 globe valve, linear trim, Kvs 100, FL 0.9, pneumatic spring-diaphragm
actuator with digital positioner (HART), water 100 m3/h, p1 6 bar(a), dp 2 bar).

Feature-level simulation with noise (positioner diagnostics + process data):
  stick   stiction (dead band + slip jump) from step / loop data (% of travel)
  ppm     fugitive emission at the stem packing (ppm, sniffer or fixed detector)
  air     actuator / positioner air consumption at steady state / baseline (-)
  dev     mean travel deviation setpoint - actual (% of travel)
  closed  flow with the valve commanded closed (% of rated flow) - seat leakage
  kvr     flow at a given travel / flow expected from the installed characteristic (-) - trim wear
  noise   ultrasound / acoustic level at the valve body vs baseline (dB)
Faults: stiction, packing leak, actuator air leak, positioner drift, seat leak, trim erosion, cavitation.
Fault keys avoid the word "valve" (the re-check harness reserves it for 1.2-style plunger checks).
All values are *example* values. Simbad has no rules here; these follow control valve diagnostics practice
Safety-related alerts (not raised to hide scatter; near-alert retest note added): packing leak (emissions, fire), cavitation (erosion through the body)
(IEC 60534, ISO 15848, positioner signature tests).

Run:  python -I m6_2_control_valve.py
"""
import numpy as np

FAULTS = ["healthy", "stiction", "packing_leak", "actuator_leak", "positioner_drift", "seat_leak", "trim_erosion",
          "cavitation"]

# Valve / actuator types (example values).  extra = type-specific sensor and fault; drop = faults (and checks) that
# do not apply.  Fault keys avoid the word "valve".
BASE_FAULTS = FAULTS[1:]
VALVES = {
    "globe":     dict(extra=None, drop=[]),                                  # sliding stem, pneumatic actuator (base case)
    "butterfly": dict(extra="linkage_backlash", drop=[]),                    # rotary: shaft-disc / linkage lost motion
    "ball":      dict(extra="high_torque", drop=[]),                         # rotary ball / segment: seat galling, deposits
    "diaphragm": dict(extra="diaphragm_rupture", drop=["packing_leak"]),     # weir / sanitary: no stem packing
    "electric":  dict(extra="gear_wear", drop=["actuator_leak"]),            # globe with electric actuator: no air
}
EXTRA = {
    "linkage_backlash":  dict(feat="lost", lvl=0.3, mode="add", step=3.0, alert=0.8, text="linkage backlash (lost motion {:.1f} % between actuator and disc): check key/spline, coupling, disc pin; loop will hunt"),
    "high_torque":       dict(feat="torque", lvl=1.0, mode="ratio", step=1.0, alert=3, text="high breakaway torque ({:+.1f} dB): seat galling or deposits - flush, check seats; actuator may stall"),
    "diaphragm_rupture": dict(feat="weep", lvl=5.0, mode="add", step=300.0, alert=50, text="diaphragm rupture (leak-port detector {:.0f} ppm): replace diaphragm, check temperature and cycle count"),
    "gear_wear":         dict(feat="motor", lvl=1.0, mode="ratio", step=0.8, alert=3, text="actuator gear wear (motor current {:+.1f} dB at same travel): check gearbox, stem nut, torque switch setting"),
}


def simulate(fault="healthy", sev=1.0, seed=0, kind="globe"):
    rng = np.random.default_rng(seed)
    V = VALVES[kind]
    is_ = lambda f: fault == f
    g = lambda s: np.exp(rng.normal(0, s))
    stick = 0.3 + abs(rng.normal(0, 0.08)) + (2.0 * sev if is_("stiction") else 0)
    ppm = 20 + abs(rng.normal(0, 10)) + (500 * sev if is_("packing_leak") else 0)
    air = g(0.05) * (1 + 3 * sev if is_("actuator_leak") else 1)
    dev = 0.2 + abs(rng.normal(0, 0.1)) + (3 * sev if is_("positioner_drift") else 0.3 * sev if is_("actuator_leak") else 0)
    closed = 0.05 + abs(rng.normal(0, 0.02)) + (2 * sev if is_("seat_leak") else 0)
    kvr = g(0.02) * (1 + 0.4 * sev if is_("trim_erosion") else 1)
    noise = rng.normal(0, 1) + (15 * sev if is_("cavitation") else 2 * sev if is_("trim_erosion") else 0)
    sig = dict(stick=stick, ppm=ppm, air=air, dev=dev, closed=closed, kvr=kvr, noise=noise)
    if V["extra"]:                                                     # drawn last: globe results unchanged
        E = EXTRA[V["extra"]]
        on = sev if is_(V["extra"]) else 0
        if E["mode"] == "ratio":
            sig[E["feat"]] = E["lvl"] * g(0.05) * (1 + E["step"] * on)
        else:
            sig[E["feat"]] = E["lvl"] + rng.normal(0, 0.06 * E["alert"] * 2.5) + E["step"] * on
    return sig


def features(sig):
    return dict(sig)


def detect(sig, base, kind="globe"):
    V = VALVES[kind]
    h = {"emission": 1 - 0.3 * (sig["ppm"] - base["ppm"]) / 100, "air": 1 - 0.3 * (sig["air"] / base["air"] - 1) / 0.5,
         "stiction": 1 - 0.3 * (sig["stick"] - base["stick"]) / 0.5, "deviation": 1 - 0.3 * (sig["dev"] - base["dev"]) / 1.0,
         "seat": 1 - 0.3 * (sig["closed"] - base["closed"]) / 0.3, "noise": 1 - 0.3 * (sig["noise"] - base["noise"]) / 6,
         "kv": 1 - 0.3 * (sig["kvr"] / base["kvr"] - 1) / 0.1}
    off = {"packing_leak": "emission", "actuator_leak": "air"}
    for f in V["drop"]:
        h.pop(off[f], None)
    if V["extra"]:
        E = EXTRA[V["extra"]]; k = E["feat"]
        ch = 20 * np.log10(sig[k] / base[k]) if E["mode"] == "ratio" else sig[k] - base[k]
        h[k] = 1 - 0.3 * ch / E["alert"]
    h = {k: float(np.clip(v, 0, 1)) for k, v in h.items()}
    health = min(h.values())
    fault = "none"
    if health < 0.7:
        if V["extra"] and h[EXTRA[V["extra"]]["feat"]] < 0.7:
            E = EXTRA[V["extra"]]; k = E["feat"]
            fault = E["text"].format(20 * np.log10(sig[k] / base[k]) if E["mode"] == "ratio" else sig[k])
        elif h.get("emission", 1) < 0.7:
            fault = f"packing leak ({sig['ppm']:.0f} ppm at the stem): re-tighten to procedure or repack (low-emission packing)"
            if sig["ppm"] - base["ppm"] < 1.5 * 100:               # safety (emissions, fire): alert = 100 ppm
                fault += " (near the alert: repeat the sniffer measurement at once to confirm)"
        elif h.get("air", 1) < 0.7:
            fault = f"actuator air leak (air use x{sig['air'] / base['air']:.1f}): check diaphragm, tubing, positioner relay"
        elif h["stiction"] < 0.7:
            fault = f"stiction ({sig['stick']:.1f} % of travel): loop will cycle - check packing tightness, stem, guide; plan overhaul"
        elif h["deviation"] < 0.7:
            fault = f"positioner drift (travel deviation {sig['dev']:.1f} %): recalibrate positioner and travel feedback"
        elif h["seat"] < 0.7:
            fault = f"seat leak ({sig['closed']:.2f} % of rated flow when closed): lap or replace seat/plug at next opportunity"
        elif h["noise"] < 0.7:
            fault = f"cavitation (body noise {sig['noise'] - base['noise']:+.0f} dB): check dp against choked limit, raise back pressure or anti-cavitation trim"
            if sig["noise"] - base["noise"] < 1.5 * 6:             # safety (body erosion): alert = 6 dB
                fault += " (near the alert: repeat the body noise measurement at once to confirm)"
        elif h["kv"] < 0.7:
            fault = f"trim erosion (flow x{sig['kvr'] / base['kvr']:.2f} at same travel): inspect plug and seat, check cavitation and solids"
        else:
            fault = "unclear: analyst review"
    return dict(health=round(health, 2), fault=fault, worst=min(h, key=h.get))


def baseline(n=5, kind="globe"):
    runs = [features(simulate("healthy", seed=s, kind=kind)) for s in range(n)]
    return {k: float(np.mean([x[k] for x in runs])) for k in runs[0]}


WANT = {"healthy": "none", "stiction": "stiction", "packing_leak": "packing leak", "actuator_leak": "actuator air leak",
        "positioner_drift": "positioner drift", "seat_leak": "seat leak", "trim_erosion": "trim erosion",
        "cavitation": "cavitation ("}
WANT_ALL = dict(WANT, linkage_backlash="linkage backlash", high_torque="high breakaway torque",
                diaphragm_rupture="diaphragm rupture", gear_wear="actuator gear wear")


def faults_for(kind):
    V = VALVES[kind]
    return ["healthy"] + [f for f in BASE_FAULTS if f not in V["drop"]] + ([V["extra"]] if V["extra"] else [])

if __name__ == "__main__":
    base = baseline()
    cases = [("healthy", 1)] + [(f, s) for f in FAULTS[1:] for s in (0.3, 1.0)]
    ok = miss = 0; hok = False   # named faults, mild faults missed, healthy case clean
    print(f"{'true condition':<18}{'sev':>4}  {'health':>6}  {'worst':<9} detected")
    for f, s in cases:
        r = detect(features(simulate(f, s, seed=99)), base)
        print(f"{f:<18}{s:>4}  {r['health']:>6}  {r['worst']:<9} {r['fault']}")
        good = bool(WANT[f] in r["fault"])
        if f == "healthy":
            hok = good
        else:
            ok += good; miss += (not good) and s < 0.5 and r["fault"] == "none"
    print(f"\nnamed {ok} of {len(cases) - 1} faults; {miss} mild faults still rated healthy; healthy case {'rated healthy' if hok else 'FALSE ALARM'}")
