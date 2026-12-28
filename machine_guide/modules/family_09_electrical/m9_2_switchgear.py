"""Machine 9.2 - Switchgear and circuit breaker (example base: 12 kV air-insulated medium-voltage panel, 1250 A busbar,
withdrawable circuit breaker with spring-operated mechanism, 25 kA; no specific make assumed).
Transformer feeding the board: see 9.1.  Cables and busbars outside the panel: see 9.4.  Protection relays: see 10.2/10.3.

Feature-level simulation with noise (online sensors in the panel plus breaker timing at each operation; example values):
  wear    contact erosion: accumulated interrupted current I2t vs expected, % of contact life above plan
  res     main contact resistance rise vs baseline (micro-ohm, DC 100 A test or online estimate)
  temp    hot-spot temperature rise vs similar phases (K) - wireless sensors or IR window on joints and terminations
  trip    opening (trip) time rise vs baseline (ms)
  coil    trip coil current signature deviation (%) - shape of the coil current curve
  charge  spring charging time rise (s) - charging motor and gear
  pd      partial discharge level rise (dB) - TEV / UHF sensors
  ir      insulation resistance drop vs baseline (%) - moisture, dirt, surface tracking
Faults: contact wear (erosion), high contact resistance, joint hot spot (busbar joint or cable termination), slow
operating mechanism, trip coil fault, spring charging motor fault, partial discharge, moisture / tracking.
Switchgear types (VALVES): MV air-insulated panel (base), SF6 gas-insulated (GIS), vacuum breaker with interrupter
check, old oil circuit breaker, LV switchboard / motor control centre, outdoor HV breaker with hydraulic mechanism.
Fault keys avoid the word "valve" (the re-check harness reserves it).  All values are *example* values.
Trip time and SF6 density are safety-related: their alerts are not raised to hide scatter (retest note instead).
Safety per DGUV V3 / EN 50110-1 and IEC 62271 (verify).  Simbad has no rules here.

Run:  python -I m9_2_switchgear.py
"""
import numpy as np

FAULTS = ["healthy", "contact_wear", "res_high", "joint_hotspot", "mech_slow", "coil_fault", "spring_motor",
          "partial_discharge", "moisture_tracking"]
BASE_FAULTS = FAULTS[1:]
RANK_IR = 1       # pd vs insulation resistance: the worse one names the fault (tracking also makes surface discharge); 27 Dec wide sweep (2 x 300, fresh + mild): wrong 105 -> 0 per fresh block; 5 mild moisture cases still read as PD - PD alert not raised (safety)
TRIP_ALERT = 3.0    # opening time rise alert (ms); safety-related: not raised for scatter
VALVES = {
    "mv_air":     dict(extra=None, drop=[]),
    "gis_sf6":    dict(extra="sf6_leak", drop=[]),                                       # gas-insulated, sealed compartments
    "vacuum_cb":  dict(extra="vacuum_loss", drop=[]),                                    # vacuum interrupters, integrity test
    "oil_cb":     dict(extra="oil_aged", drop=[]),                                       # old bulk / minimum oil breaker
    "lv_mcc":     dict(extra="contactor_wear", drop=["partial_discharge", "spring_motor"]),  # LV, no PD, mostly no spring motor
    "outdoor_hv": dict(extra="hyd_mech", drop=["spring_motor"]),                         # hydraulic operating mechanism
}
EXTRA = {
    "sf6_leak":       dict(feat="dens", mode="drop", alert=3.0, step=12.0, name="SF6 gas leak",
                           text="SF6 gas leak (gas density {:.1f} % below fill, temperature-corrected): find the leak with a gas camera or sniffer, top up - lockout stage blocks switching"),
    "vacuum_loss":    dict(feat="vac", mode="add", alert=0.5, step=2.5, name="vacuum interrupter leak",
                           text="vacuum interrupter leak (internal pressure {:+.1f} decades up): withdraw the breaker, do the vacuum integrity test, replace the interrupter"),
    "oil_aged":       dict(feat="bdv", mode="drop", alert=10.0, step=45.0, name="breaker oil aged",
                           text="breaker oil aged (breakdown voltage {:.0f} % down): filter or change the oil, check the arc chamber"),
    "contactor_wear": dict(feat="pick", mode="add", alert=3.0, step=12.0, name="contactor wear",
                           text="contactor wear (pick-up time {:+.1f} ms): check contacts and coil, plan contactor exchange"),
    "hyd_mech":       dict(feat="pumps", mode="add", alert=2.0, step=10.0, name="hydraulic mechanism leak",
                           text="hydraulic mechanism leak ({:+.1f} pump starts per day): check seals and the accumulator of the operating mechanism"),
}


def simulate(fault="healthy", sev=1.0, seed=0, kind="mv_air"):
    rng = np.random.default_rng(seed)
    V = VALVES[kind]
    is_ = lambda f: fault == f
    wear = rng.normal(0, 3.0) + (60 * sev if is_("contact_wear") else 0)
    res = rng.normal(0, 2.0) + (60 * sev if is_("res_high") else 5 * sev if is_("contact_wear") else 0)
    temp = rng.normal(0, 1.5) + (40 * sev if is_("joint_hotspot") else 15 * sev if is_("res_high") else 0)
    trip = rng.normal(0, 0.6) + (12 * sev if is_("mech_slow") else 1.5 * sev if is_("coil_fault") else 0)
    coil = rng.normal(0, 2.0) + (35 * sev if is_("coil_fault") else 3 * sev if is_("mech_slow") else 0)
    charge = rng.normal(0, 0.3) + (6 * sev if is_("spring_motor") else 0)
    pd = rng.normal(0, 1.5) + (25 * sev if is_("partial_discharge") else 4 * sev if is_("moisture_tracking") else 0)
    ir = rng.normal(0, 6.0) + (90 * sev if is_("moisture_tracking") else 0)
    sig = dict(wear=wear, res=res, temp=temp, trip=trip, coil=coil, charge=charge, pd=pd, ir=ir)
    if V["extra"]:                                                 # drawn last: base results unchanged
        E = EXTRA[V["extra"]]
        sgn = -1 if E["mode"] == "drop" else 1
        sig[E["feat"]] = rng.normal(0, E["alert"] / 4) + (sgn * E["step"] * sev if is_(V["extra"]) else 0)
    return sig


def features(sig):
    return dict(sig)


def detect(sig, base, kind="mv_air"):
    V = VALVES[kind]
    ch = lambda k: sig[k] - base[k]
    h = {"wear": 1 - 0.3 * ch("wear") / 10, "res": 1 - 0.3 * ch("res") / 10, "temp": 1 - 0.3 * ch("temp") / 5,
         "trip": 1 - 0.3 * ch("trip") / TRIP_ALERT, "coil": 1 - 0.3 * ch("coil") / 8, "charge": 1 - 0.3 * ch("charge") / 1.5,
         "pd": 1 - 0.3 * ch("pd") / 6, "ir": 1 - 0.3 * ch("ir") / 30}
    off = {"partial_discharge": "pd", "spring_motor": "charge"}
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
        elif h.get("pd", 1) < 0.7 and not (RANK_IR and h["ir"] < h["pd"]):
            rt = " (near the alert: repeat the PD measurement at once to confirm)" if ch('pd') < 1.5 * 6 else ""
            fault = f"partial discharge (level {ch('pd'):+.0f} dB): locate with TEV/UHF, plan an outage - insulation can fail with an arc flash{rt}"
        elif h["ir"] < 0.7:
            pdn = ", surface discharge also seen" if h.get("pd", 1) < 0.7 else ""
            fault = f"moisture / tracking (insulation resistance {ch('ir'):.0f} % lower{pdn}): check panel heater, humidity and seals, clean insulators"
        elif h["wear"] < 0.7 and h["wear"] <= h["res"]:
            fault = f"contact wear (erosion {ch('wear'):+.0f} % of contact life above plan): plan contact or interrupter exchange"
        elif h["res"] < 0.7:
            fault = f"high contact resistance (main contacts {ch('res'):+.0f} micro-ohm): clean and check contact pressure, measure again"
        elif h["temp"] < 0.7:
            fault = f"joint hot spot ({ch('temp'):+.0f} K above the other phases, breaker resistance normal): retighten or remake the joint / termination"
        elif h["coil"] < 0.7 and h["coil"] <= h["trip"]:
            fault = f"trip coil fault (coil current curve {ch('coil'):+.0f} % off): check coil, armature and auxiliary supply"
        elif h["trip"] < 0.7:
            note = " (near the alert: repeat the timing test at once to confirm)" if ch("trip") < 1.5 * TRIP_ALERT else ""
            fault = f"slow operating mechanism (opening time {ch('trip'):+.1f} ms): lubricate and check the linkage, retest timing{note}"
        elif h.get("charge", 1) < 0.7:
            fault = f"spring charging motor fault (charging time {ch('charge'):+.1f} s): check motor, brushes, gear and limit switch"
        else:
            fault = "unclear: analyst review"
    return dict(health=round(health, 2), fault=fault, worst=min(h, key=h.get))


def baseline(n=5, kind="mv_air"):
    runs = [features(simulate("healthy", seed=s, kind=kind)) for s in range(n)]
    return {k: float(np.mean([x[k] for x in runs])) for k in runs[0]}


WANT = {"healthy": "none", "contact_wear": "contact wear", "res_high": "high contact resistance", "joint_hotspot": "joint hot spot",
        "mech_slow": "slow operating mechanism", "coil_fault": "trip coil fault", "spring_motor": "spring charging motor fault",
        "partial_discharge": "partial discharge", "moisture_tracking": "moisture / tracking"}
WANT_ALL = dict(WANT, **{k: v["name"] for k, v in EXTRA.items()})


def faults_for(kind):
    V = VALVES[kind]
    return ["healthy"] + [f for f in BASE_FAULTS if f not in V["drop"]] + ([V["extra"]] if V["extra"] else [])


if __name__ == "__main__":
    base = baseline()
    cases = [("healthy", 1)] + [(f, s) for f in FAULTS[1:] for s in (0.3, 1.0)]
    ok = miss = 0; hok = False   # named faults, mild faults missed, healthy case clean
    print(f"{'true condition':<20}{'sev':>4}  {'health':>6}  {'worst':<6} detected")
    for f, s in cases:
        r = detect(features(simulate(f, s, seed=99)), base)
        print(f"{f:<20}{s:>4}  {r['health']:>6}  {r['worst']:<6} {r['fault']}")
        good = bool(WANT[f] in r["fault"])
        if f == "healthy":
            hok = good
        else:
            ok += good; miss += (not good) and s < 0.5 and r["fault"] == "none"
    print(f"\nnamed {ok} of {len(cases) - 1} faults; {miss} mild faults still rated healthy; healthy case {'rated healthy' if hok else 'FALSE ALARM'}")
    E = [k for k, v in EXTRA.items() if WANT_ALL[k] not in v["text"]]
    print("type names missing from their messages:", E or "none")
