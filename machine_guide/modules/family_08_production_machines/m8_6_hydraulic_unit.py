"""Machine 8.6 - Hydraulic power unit (example base: open-circuit industrial unit, 45 kW motor, axial piston pump 63 cm3/rev
at 1480 rpm, 250 bar, 200 L reservoir, return filter, oil-water cooler, 20 L bladder accumulator; no specific make assumed).
Hydraulic motors on the consumer side: see 2.8.  Motor and coupling: see 2.1 and 3.6.

Feature-level simulation with noise (sensors on the unit, online particle counter, averaged per shift; example values):
  drain   pump case drain flow vs baseline (% points of rated flow) - internal leakage, pump wear
  dpf     return filter differential pressure vs baseline (bar)
  oilT    reservoir oil temperature rise (K)
  iso     oil cleanliness: ISO 4406 code rise (code steps; one step = about twice the particles)
  water   water in oil: relative saturation rise (% points)
  acc     pump on-load time per machine cycle vs baseline (%) - accumulator precharge loss
  vac     pump inlet vacuum rise (bar) - suction strainer clogged, cavitation
  relief  system pressure below setpoint at the relief test (bar) - relief valve leaking or set low
  lvl     reservoir level lost per day at the same machine state, corrected for temperature (% of tank) - external leakage
          (gap fix 27 Dec, audit item 16; drawn after the type sensor, so old results stay the same)
Faults: pump wear, filter clogging, cooler fouling, particle contamination, water ingress, accumulator precharge loss,
suction restriction (cavitation), relief valve fault.
Unit types (VALVES): open-circuit industrial (base), servo / proportional (high cleanliness), mobile closed-circuit,
press / injection unit with accumulators, lubrication oil unit (low pressure).
Fault keys avoid the word "valve" (the re-check harness reserves it); messages may say valve.  All values are *example* values.
Safety per ISO 4413 (verify); cleanliness per ISO 4406.  Simbad has no rules here.
Safety-related alerts (not raised to hide scatter; near-alert retest note where applicable): external leakage (oil spray fire, environment)

Run:  python -I m8_6_hydraulic_unit.py
"""
import numpy as np

FAULTS = ["healthy", "pump_wear", "filter_clog", "cooler_fouling", "contamination", "water_ingress", "precharge_loss",
          "suction_restriction", "relief_fault", "external_leak"]
LEVEL_ALERT = 2.0   # % of tank lost per day more than normal (example; scatter 0.5 %)
BASE_FAULTS = FAULTS[1:]
RANK_FILTER = 1     # filter dP vs particle code: the worse one names the fault; 27 Dec wide sweep (2 x 300, fresh + mild): wrong 387 -> 62
ISO_ALERT = 1.5     # ISO 4406 code rise alert (steps); 27 Dec wide sweep (with RANK_FILTER): 1.0 -> 1.5 cut wrong 62 -> 0 (1-step sample scatter is normal), cost ~1650 later mild finds
VALVES = {
    "open_circuit": dict(extra=None, drop=[]),
    "servo":        dict(extra="servo_null", drop=[]),                                   # servo / proportional valves, cleanliness 16/14/11
    "mobile":       dict(extra="charge_loss", drop=["precharge_loss"]),                   # closed-circuit hydrostatic drive, no accumulator
    "press_unit":   dict(extra="decompression", drop=[]),                                # large cylinders, accumulators, fast decompression
    "lube_unit":    dict(extra="oxidation", drop=["pump_wear", "precharge_loss"]),        # low-pressure gear/screw pump, no case drain
}
EXTRA = {
    "servo_null":    dict(feat="null", mode="add", alert=1.0, step=4.0, name="servo null shift",
                          text="servo null shift ({:+.1f} % null current): servo valve spool worn or silted - flush or exchange the valve, check cleanliness"),
    "charge_loss":   dict(feat="charge", mode="drop", alert=6.0, step=25.0, name="charge pressure loss",
                          text="charge pressure loss ({:.0f} % down): check charge pump, charge filter and loop leakage - the drive can lose braking"),
    "decompression": dict(feat="shock", mode="add", alert=15.0, step=60.0, name="decompression shock",
                          text="decompression shock (pressure peak {:+.0f} bar at decompression): check the decompression valve timing - shocks crack pipes and hoses"),
    "oxidation":     dict(feat="tan", mode="add", alert=0.1, step=0.4, name="oil oxidation",
                          text="oil oxidation (acid number {:+.2f} mg KOH/g): plan an oil change, check for hot spots and air entrainment"),
}


def simulate(fault="healthy", sev=1.0, seed=0, kind="open_circuit"):
    rng = np.random.default_rng(seed)
    V = VALVES[kind]
    is_ = lambda f: fault == f
    drain = rng.normal(0, 0.3) + (4 * sev if is_("pump_wear") else 0)
    dpf = rng.normal(0, 0.1) + (2.0 * sev if is_("filter_clog") else 0.3 * sev if is_("contamination") else 0)
    oilT = rng.normal(0, 1.0) + (15 * sev if is_("cooler_fouling") else 2 * sev if is_("pump_wear") else 3 * sev if is_("relief_fault") else 0)
    iso = rng.normal(0, 0.3) + (3 * sev if is_("contamination") else 0.5 * sev if is_("filter_clog") else 0)
    water = rng.normal(0, 3.0) + (50 * sev if is_("water_ingress") else 0)
    acc = rng.normal(0, 2.0) + (30 * sev if is_("precharge_loss") else 0)
    vac = abs(rng.normal(0, 0.02)) + (0.3 * sev if is_("suction_restriction") else 0)
    relief = rng.normal(0, 2.0) + (25 * sev if is_("relief_fault") else 0)
    sig = dict(drain=drain, dpf=dpf, oilT=oilT, iso=iso, water=water, acc=acc, vac=vac, relief=relief)
    if V["extra"]:                                                 # drawn last: base results unchanged
        E = EXTRA[V["extra"]]
        sgn = -1 if E["mode"] == "drop" else 1
        sig[E["feat"]] = rng.normal(0, E["alert"] / 4) + (sgn * E["step"] * sev if is_(V["extra"]) else 0)
    sig["lvl"] = rng.normal(0, 0.5) + (8 * sev if is_("external_leak") else 0)    # drawn after everything: old results unchanged
    return sig


def features(sig):
    return dict(sig)


def detect(sig, base, kind="open_circuit"):
    V = VALVES[kind]
    ch = lambda k: sig[k] - base[k]
    h = {"drain": 1 - 0.3 * ch("drain") / 1.0, "dpf": 1 - 0.3 * ch("dpf") / 0.5, "oilT": 1 - 0.3 * ch("oilT") / 4,
         "iso": 1 - 0.3 * ch("iso") / ISO_ALERT, "water": 1 - 0.3 * ch("water") / 12, "acc": 1 - 0.3 * ch("acc") / 8,
         "vac": 1 - 0.3 * ch("vac") / 0.08, "relief": 1 - 0.3 * ch("relief") / 8, "lvl": 1 - 0.3 * ch("lvl") / LEVEL_ALERT}
    off = {"pump_wear": "drain", "precharge_loss": "acc"}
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
        if h["lvl"] < 0.7:
            fault = (f"external leakage (reservoir level {ch('lvl'):.1f} % of tank lost per day): walk the lines, check hoses, fittings "
                     f"and cylinder rod seals - oil spray is a fire risk, catch the oil (environment)"
                     + (" (near the alert: compare the level again at the same temperature at once to confirm)" if ch("lvl") < 1.5 * LEVEL_ALERT else ""))
        elif V["extra"] and h[EXTRA[V["extra"]]["feat"]] < 0.7:
            E = EXTRA[V["extra"]]
            c = ch(E["feat"])
            fault = E["text"].format(-c if E["mode"] == "drop" else c)
        elif h["relief"] < 0.7:
            fault = f"relief valve fault (system {ch('relief'):.0f} bar below setpoint at the relief test): check the relief valve seat and setting - retest after repair"
        elif h["vac"] < 0.7:
            fault = f"suction restriction (inlet vacuum {ch('vac'):+.2f} bar): clean the suction strainer, check oil level and viscosity - the pump cavitates"
        elif h.get("drain", 1) < 0.7:
            fault = f"pump wear (case drain {ch('drain'):+.1f} % points of rated flow): plan pump exchange, check oil cleanliness"
        elif h["water"] < 0.7:
            fault = f"water ingress (saturation {ch('water'):+.0f} % points): check cooler for leaks and reservoir breather, dry or change oil"
        elif h["iso"] < 0.7 and not (RANK_FILTER and h["dpf"] < h["iso"]):
            fault = f"particle contamination (ISO 4406 code {ch('iso'):+.1f} steps): find the source, filter the oil, check filter bypass"
        elif h["dpf"] < 0.7:
            fault = f"filter clogging (filter differential pressure {ch('dpf'):+.1f} bar): change the filter element before it bypasses"
        elif h.get("acc", 1) < 0.7:
            fault = f"accumulator precharge loss (pump on-load time {ch('acc'):+.0f} % per cycle): check and refill the gas precharge (nitrogen only)"
        elif h["oilT"] < 0.7:
            fault = f"cooler fouling (oil {ch('oilT'):+.0f} K, case drain normal): clean the cooler, check cooling water flow and temperature"
        else:
            fault = "unclear: analyst review"
    return dict(health=round(health, 2), fault=fault, worst=min(h, key=h.get))


def baseline(n=5, kind="open_circuit"):
    runs = [features(simulate("healthy", seed=s, kind=kind)) for s in range(n)]
    return {k: float(np.mean([x[k] for x in runs])) for k in runs[0]}


WANT = {"healthy": "none", "pump_wear": "pump wear", "filter_clog": "filter clogging", "cooler_fouling": "cooler fouling",
        "contamination": "particle contamination", "water_ingress": "water ingress", "precharge_loss": "accumulator precharge loss",
        "suction_restriction": "suction restriction", "relief_fault": "relief valve fault", "external_leak": "external leakage"}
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
