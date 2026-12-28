"""Machine 7.6 - Forklift and AGV (example base: electric counterbalance forklift, 2.5 t at 500 mm load centre, 48 V 625 Ah
lead-acid traction battery, duplex mast 4.5 m, telematics unit with impact sensor; no specific make assumed).

Feature-level simulation with noise (telematics / battery management, daily pre-use check, periodic inspection):
  batt    usable traction battery capacity loss vs new (%) - from the battery management or discharge test
  chain   mast lift-chain elongation (%) - chain gauge at the inspection
  drift   mast lowering drift with rated load (mm per 10 min)
  fork    fork heel thickness loss (%) - calliper at the inspection
  brake   braking distance at the brake test vs baseline (%)
  tyre    drive tyre wear (mm below new)
  impact  impact-sensor events above threshold per shift (count)
Faults: battery fade, lift-chain wear, hydraulic drift (cylinder seal / lowering valve), fork wear, brake wear, tyre wear,
impacts (driving).
Vehicle types (VALVES): electric counterbalance (base), engine (diesel/LPG) counterbalance, reach truck, very narrow aisle
(wire-guided), AGV (laser-guided, driverless).
Fault keys avoid the word "valve" (the re-check harness reserves it).  All values are *example* values.
Safety-related alerts (not raised to hide scatter; near-alert retest note added): brake wear, lift-chain wear, hydraulic drift (load lowering), fork wear, impacts
Simbad has no rules here; inspection per DGUV Grundsatz 308-003 / ISO 5057 (forks), safety per ISO 3691 (verify).

Run:  python -I m7_6_forklift_agv.py
"""
import numpy as np

FAULTS = ["healthy", "battery_fade", "chain_wear", "hyd_drift", "fork_wear", "brake_wear", "tyre_wear", "impacts"]
BASE_FAULTS = FAULTS[1:]
VALVES = {
    "electric_cb": dict(extra=None, drop=[]),
    "engine_cb":   dict(extra="dpf_load", drop=["battery_fade"]),         # diesel/LPG: no traction battery
    "reach":       dict(extra="mast_roller", drop=[]),                    # mast moves forward on rollers
    "vna":         dict(extra="wire_guide", drop=[]),                     # very narrow aisle, wire in the floor
    "agv":         dict(extra="nav_error", drop=["impacts"]),             # driverless: no driver impacts, scanner stops instead
}
EXTRA = {
    "dpf_load":    dict(feat="dpf", mode="add", alert=10.0, step=40.0, name="particulate filter loading",
                        text="particulate filter loading (back pressure {:+.0f} % above clean): regenerate or clean the filter, check engine smoke"),
    "mast_roller": dict(feat="mplay", mode="add", alert=0.5, step=2.0, name="mast roller wear",
                        text="mast roller wear (reach carriage play {:+.1f} mm): adjust or replace rollers and shims"),
    "wire_guide":  dict(feat="wdev", mode="add", alert=5.0, step=20.0, name="wire guidance fault",
                        text="wire guidance fault (aisle tracking deviation {:+.0f} mm): check the guide wire signal and the antenna height"),
    "nav_error":   dict(feat="nav", mode="add", alert=1.0, step=4.0, name="navigation error",
                        text="navigation error ({:+.1f} cm at the reference stop): clean the laser scanner and reflectors, check the map"),
}


def simulate(fault="healthy", sev=1.0, seed=0, kind="electric_cb"):
    rng = np.random.default_rng(seed)
    V = VALVES[kind]
    is_ = lambda f: fault == f
    batt = rng.normal(0, 1.0) + (15 * sev if is_("battery_fade") else 0)
    chain = abs(rng.normal(0, 0.1)) + (2.5 * sev if is_("chain_wear") else 0)
    drift = abs(rng.normal(0, 3.0)) + (60 * sev if is_("hyd_drift") else 0)
    fork = abs(rng.normal(0, 0.5)) + (10 * sev if is_("fork_wear") else 1.0 * sev if is_("impacts") else 0)
    brake = rng.normal(0, 2.0) + (25 * sev if is_("brake_wear") else 0)
    tyre = abs(rng.normal(0, 0.5)) + (12 * sev if is_("tyre_wear") else 0)
    impact = abs(rng.normal(0, 0.3)) + (5 * sev if is_("impacts") else 0)
    sig = dict(batt=batt, chain=chain, drift=drift, fork=fork, brake=brake, tyre=tyre, impact=impact)
    if V["extra"]:                                                 # drawn last: base results unchanged
        E = EXTRA[V["extra"]]
        sgn = -1 if E["mode"] == "drop" else 1
        sig[E["feat"]] = rng.normal(0, E["alert"] / 4) + (sgn * E["step"] * sev if is_(V["extra"]) else 0)
    return sig


def features(sig):
    return dict(sig)


def detect(sig, base, kind="electric_cb"):
    V = VALVES[kind]
    ch = lambda k: sig[k] - base[k]
    h = {"batt": 1 - 0.3 * ch("batt") / 5, "chain": 1 - 0.3 * ch("chain") / 0.6, "drift": 1 - 0.3 * ch("drift") / 15,
         "fork": 1 - 0.3 * ch("fork") / 2.5, "brake": 1 - 0.3 * ch("brake") / 8, "tyre": 1 - 0.3 * ch("tyre") / 3,
         "impact": 1 - 0.3 * ch("impact") / 1.5}
    off = {"battery_fade": "batt", "impacts": "impact"}
    for f in V["drop"]:
        h.pop(off[f], None)
    if V["extra"]:
        E = EXTRA[V["extra"]]
        c = ch(E["feat"])
        h[E["feat"]] = 1 - 0.3 * (-c if E["mode"] == "drop" else c) / E["alert"]
    h = {k: float(np.clip(v, 0, 1)) for k, v in h.items()}
    health = min(h.values())
    fault = "none"
    if health < 0.7:
        if V["extra"] and h[EXTRA[V["extra"]]["feat"]] < 0.7:
            E = EXTRA[V["extra"]]
            c = ch(E["feat"])
            fault = E["text"].format(-c if E["mode"] == "drop" else c)
        elif h.get("impact", 1) < 0.7:
            fault = f"impacts ({sig['impact']:.0f} hard impacts per shift): talk to the driver, check racking and forks for damage"
            if ch("impact") < 1.5 * 1.5:                           # safety: alert = 1.5 impacts per shift
                fault += " (near the alert: repeat the impact count over the next shift at once to confirm)"
        elif h["brake"] < 0.7:
            fault = f"brake wear (braking distance {ch('brake'):+.0f} %): adjust or reline brakes - take the truck out of use if over the limit"
            if ch("brake") < 1.5 * 8:                              # safety: alert = 8 % braking distance rise
                fault += " (near the alert: repeat the braking test at once to confirm)"
        elif h["drift"] < 0.7:
            fault = f"hydraulic drift (mast lowers {ch('drift'):+.0f} mm per 10 min with load): check lift cylinder seals and the lowering valve"
            if ch("drift") < 1.5 * 15:                             # safety (load lowering): alert = 15 mm per 10 min
                fault += " (near the alert: repeat the mast hold test at once to confirm)"
        elif h["chain"] < 0.7:
            fault = f"lift-chain wear (elongation {ch('chain'):+.1f} %): measure over a set length, replace chains at about 2-3 % (maker limit)"
            if ch("chain") < 1.5 * 0.6:                            # safety: alert = 0.6 % elongation
                fault += " (near the alert: repeat the elongation measurement at once to confirm)"
        elif h["fork"] < 0.7:
            fault = f"fork wear (heel {ch('fork'):.0f} % thinner): withdraw the fork pair at 10 % wear (ISO 5057)"
            if ch("fork") < 1.5 * 2.5:                             # safety: alert = 2.5 % heel thickness loss
                fault += " (near the alert: repeat the heel thickness measurement at once to confirm)"
        elif h["tyre"] < 0.7:
            fault = f"tyre wear ({ch('tyre'):.0f} mm worn): replace tyres in pairs - worn tyres lower stability and braking"
        elif h.get("batt", 1) < 0.7:
            fault = f"battery fade (capacity {ch('batt'):+.0f} % vs new): check cell voltages and water level, plan pack replacement"
        else:
            fault = "unclear: analyst review"
    return dict(health=round(health, 2), fault=fault, worst=min(h, key=h.get))


def baseline(n=5, kind="electric_cb"):
    runs = [features(simulate("healthy", seed=s, kind=kind)) for s in range(n)]
    return {k: float(np.mean([x[k] for x in runs])) for k in runs[0]}


WANT = {"healthy": "none", "battery_fade": "battery fade", "chain_wear": "lift-chain wear", "hyd_drift": "hydraulic drift",
        "fork_wear": "fork wear", "brake_wear": "brake wear", "tyre_wear": "tyre wear", "impacts": "impacts"}
WANT_ALL = dict(WANT, **{k: v["name"] for k, v in EXTRA.items()})


def faults_for(kind):
    V = VALVES[kind]
    return ["healthy"] + [f for f in BASE_FAULTS if f not in V["drop"]] + ([V["extra"]] if V["extra"] else [])


if __name__ == "__main__":
    base = baseline()
    cases = [("healthy", 1)] + [(f, s) for f in FAULTS[1:] for s in (0.3, 1.0)]
    ok = miss = 0; hok = False   # named faults, mild faults missed, healthy case clean
    print(f"{'true condition':<16}{'sev':>4}  {'health':>6}  {'worst':<6} detected")
    for f, s in cases:
        r = detect(features(simulate(f, s, seed=99)), base)
        print(f"{f:<16}{s:>4}  {r['health']:>6}  {r['worst']:<6} {r['fault']}")
        good = bool(WANT[f] in r["fault"])
        if f == "healthy":
            hok = good
        else:
            ok += good; miss += (not good) and s < 0.5 and r["fault"] == "none"
    print(f"\nnamed {ok} of {len(cases) - 1} faults; {miss} mild faults still rated healthy; healthy case {'rated healthy' if hok else 'FALSE ALARM'}")
    E = [k for k, v in EXTRA.items() if WANT_ALL[k] not in v["text"]]
    print("type names missing from their messages:", E or "none")
