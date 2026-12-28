"""Machine 8.3 - Injection moulding machine (example base: hydraulic toggle-clamp machine, 1500 kN clamp, 35 mm reciprocating
screw with check ring, 5 barrel heater zones, hot-runner mould with temperature controller, mould temperature control units;
no specific make assumed).

Feature-level simulation with noise (machine controller process data per shot, averaged per shift; example values):
  shot    shot weight loss / cushion drift vs baseline (% of shot) - melt leaks back past a worn check ring
  heat    worst barrel zone temperature deviation from setpoint (K) - heater band or thermocouple
  oilT    hydraulic oil temperature rise (K) - cooler fouling or internal pump/cylinder leakage
  tie     tie-bar strain imbalance (% points) - toggle pin/bush wear, platen parallelism
  mouldT  mould surface temperature rise above setpoint (K) - cooling channel scale or temperature unit fault
  hrun    worst hot-runner zone deviation (K) - heater or thermocouple in the hot runner
  drool   nozzle leak / drool events per shift (count)
  eject   ejector force rise (%) - parts sticking, ejector pin wear
Faults: check ring wear, heater band failure, oil overheating, toggle wear, mould cooling problem, hot-runner zone fault,
nozzle leak, ejector sticking.
Machine types (VALVES): hydraulic toggle (base), all-electric, two-platen (large), multi-component, vertical (insert moulding).
Fault keys avoid the word "valve" (the re-check harness reserves it).  All values are *example* values.
Safety-related alerts (not raised to hide scatter; near-alert retest note added): oil overheating (hydraulic oil fire), nozzle leak (hot melt spray)
Safety per EN ISO 20430 (verify); Simbad has no rules here.

Run:  python -I m8_3_injection_moulding.py
"""
import numpy as np

FAULTS = ["healthy", "check_ring", "heater_band", "oil_overheat", "toggle_wear", "mould_cooling", "hotrunner_zone",
          "nozzle_leak", "ejector_stick"]
BASE_FAULTS = FAULTS[1:]
HEAT_ALERT = 5.0     # barrel zone deviation alert (K); 27 Dec wide sweep (2 x 300, fresh + mild): 4 -> 5 K cut wrong 67 -> 0 (one healthy scatter seed), cost ~580 later mild heater finds
VALVES = {
    "hydraulic":       dict(extra=None, drop=[]),
    "electric":        dict(extra="inj_drive", drop=["oil_overheat"]),          # servo motors + ball screws, no hydraulic oil
    "two_platen":      dict(extra="lock_nut", drop=["toggle_wear"]),            # clamp by cylinders on the tie bars, no toggle
    "multi_component": dict(extra="rotary_platen", drop=[]),                    # two or more injection units, rotating platen
    "vertical":        dict(extra="shuttle_table", drop=[]),                    # insert moulding, shuttle or rotary table
}
EXTRA = {
    "inj_drive":     dict(feat="drv", mode="add", alert=5.0, step=20.0, name="injection drive wear",
                          text="injection drive wear (drive torque ripple {:+.0f} %): check injection ball screw, belt and bearings"),
    "lock_nut":      dict(feat="lock", mode="add", alert=40.0, step=150.0, name="tie-bar lock fault",
                          text="tie-bar lock fault (locking {:+.0f} ms slower): check the split nuts and tie-bar thread engagement"),
    "rotary_platen": dict(feat="index", mode="add", alert=0.05, step=0.2, name="rotary platen indexing error",
                          text="rotary platen indexing error ({:+.2f} mm at the stop): check the index drive and locating pins"),
    "shuttle_table": dict(feat="shut", mode="add", alert=0.1, step=0.4, name="shuttle table position error",
                          text="shuttle table position error ({:+.2f} mm): check table guides and locating pins - inserts can be crushed"),
}


def simulate(fault="healthy", sev=1.0, seed=0, kind="hydraulic"):
    rng = np.random.default_rng(seed)
    V = VALVES[kind]
    is_ = lambda f: fault == f
    shot = rng.normal(0, 0.3) + (4 * sev if is_("check_ring") else 0)
    heat = rng.normal(0, 1.0) + (15 * sev if is_("heater_band") else 0)
    oilT = rng.normal(0, 1.0) + (15 * sev if is_("oil_overheat") else 0)
    tie = rng.normal(0, 1.0) + (12 * sev if is_("toggle_wear") else 0)
    mouldT = rng.normal(0, 0.6) + (8 * sev if is_("mould_cooling") else 0)
    hrun = rng.normal(0, 1.2) + (20 * sev if is_("hotrunner_zone") else 0)
    drool = abs(rng.normal(0, 0.3)) + (5 * sev if is_("nozzle_leak") else 0)
    eject = rng.normal(0, 2.0) + (25 * sev if is_("ejector_stick") else 3 * sev if is_("mould_cooling") else 0)
    sig = dict(shot=shot, heat=heat, oilT=oilT, tie=tie, mouldT=mouldT, hrun=hrun, drool=drool, eject=eject)
    if V["extra"]:                                                 # drawn last: base results unchanged
        E = EXTRA[V["extra"]]
        sgn = -1 if E["mode"] == "drop" else 1
        sig[E["feat"]] = rng.normal(0, E["alert"] / 4) + (sgn * E["step"] * sev if is_(V["extra"]) else 0)
    return sig


def features(sig):
    return dict(sig)


def detect(sig, base, kind="hydraulic"):
    V = VALVES[kind]
    ch = lambda k: sig[k] - base[k]
    h = {"shot": 1 - 0.3 * ch("shot") / 1.0, "heat": 1 - 0.3 * abs(ch("heat")) / HEAT_ALERT, "oilT": 1 - 0.3 * ch("oilT") / 4,
         "tie": 1 - 0.3 * abs(ch("tie")) / 4, "mouldT": 1 - 0.3 * ch("mouldT") / 2.5, "hrun": 1 - 0.3 * abs(ch("hrun")) / 5,
         "drool": 1 - 0.3 * ch("drool") / 1.5, "eject": 1 - 0.3 * ch("eject") / 8}
    off = {"oil_overheat": "oilT", "toggle_wear": "tie"}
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
        elif h["drool"] < 0.7:
            fault = f"nozzle leak ({sig['drool']:.0f} drool / leak events per shift): check nozzle seat, nozzle contact force and nozzle temperature"
            if ch("drool") < 1.5 * 1.5:                            # safety (hot melt spray): alert = 1.5 events per shift
                fault += " (near the alert: repeat the event count over the next shift at once to confirm)"
        elif h["heat"] < 0.7:
            fault = f"heater band failure (barrel zone {ch('heat'):+.0f} K off setpoint): check heater band current and thermocouple"
        elif h["hrun"] < 0.7:
            fault = f"hot-runner zone fault (zone {ch('hrun'):+.0f} K off setpoint): check the zone heater and thermocouple"
        elif h.get("oilT", 1) < 0.7:
            fault = f"oil overheating (hydraulic oil {ch('oilT'):+.0f} K): check the oil cooler water and pump internal leakage"
            if ch("oilT") < 1.5 * 4:                               # safety (oil fire): alert = 4 K
                fault += " (near the alert: repeat the oil temperature reading at once to confirm)"
        elif h.get("tie", 1) < 0.7:
            fault = f"toggle wear (tie-bar strain {ch('tie'):+.0f} % points apart): check toggle pins and bushes, platen parallelism"
        elif h["shot"] < 0.7:
            fault = f"check ring wear (shot weight {ch('shot'):+.1f} % lower, cushion drifting): replace check ring, check screw tip and barrel"
        elif h["mouldT"] < 0.7:
            fault = f"mould cooling problem (mould {ch('mouldT'):+.1f} K above setpoint): check temperature unit, flow and scale in the channels"
        elif h["eject"] < 0.7:
            fault = f"ejector sticking (ejector force {ch('eject'):+.0f} %): check ejector pins, draft and release agent"
        else:
            fault = "unclear: analyst review"
    return dict(health=round(health, 2), fault=fault, worst=min(h, key=h.get))


def baseline(n=5, kind="hydraulic"):
    runs = [features(simulate("healthy", seed=s, kind=kind)) for s in range(n)]
    return {k: float(np.mean([x[k] for x in runs])) for k in runs[0]}


WANT = {"healthy": "none", "check_ring": "check ring wear", "heater_band": "heater band failure", "oil_overheat": "oil overheating",
        "toggle_wear": "toggle wear", "mould_cooling": "mould cooling problem", "hotrunner_zone": "hot-runner zone fault",
        "nozzle_leak": "nozzle leak", "ejector_stick": "ejector sticking"}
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
