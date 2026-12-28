"""Machine 8.1 - CNC machine tool (example base: 3-axis vertical machining centre, 12 000 rpm motor spindle with HSK-A63 tool
holders, ball screws and linear guides on X/Y/Z, automatic tool changer, flood coolant; no specific make assumed).
Spindle bearings in detail: see 3.9.  Tool holders: runout / balance as in the Simbad holder work (read-only reference).

A machine tool changes load with every cut, so it is watched two ways (example values):
  on a fixed reference test cycle run every shift with no part:
    spvib    spindle vibration at the reference speed (dB vs baseline)
    runout   runout of the reference tool in the spindle (um above baseline)
    backl    axis reversal error from the test cycle (um above baseline)
    follow   axis following error / drive current on the reference traverse (% above baseline)
    thermal  tool-point drift after the warm-up cycle (um above baseline)
    tc       tool change time (s above baseline)
  during cutting, against earlier runs of the same program:
    power    spindle power on the same cut (% above earlier runs)
    spike    sudden power drop or spike events per shift (count) - tool breakage
Faults: spindle bearing damage, holder / taper runout, ball-screw wear, guide lubrication loss, thermal drift, tool changer
fault, tool wear, tool breakage.
Machine types (VALVES): machining centre (base), CNC lathe, grinding machine, 5-axis and 7-axis machining centres (a 6-axis
machine is the same check with 3 rotary axes), mill-turn centre (6-9 axes, sub-spindle), EDM (spark erosion).
Fault keys avoid the word "valve" (the re-check harness reserves it).  All values are *example* values.
Safety-related alerts (not raised to hide scatter; near-alert retest note added): tool breakage (fragments - the enclosure must hold)
Acceptance and checks per ISO 230 / ISO 10791 (verify); holder balance per ISO 21940-11.

Run:  python -I m8_1_cnc_machine.py
"""
import numpy as np

FAULTS = ["healthy", "spindle_bearing", "holder_runout", "screw_wear", "guide_lube", "thermal_drift", "changer_fault",
          "tool_wear", "tool_break"]
BASE_FAULTS = FAULTS[1:]
POWER_ALERT = 7.0    # cutting power alert (%); 27 Dec wide sweep (2 x 300, fresh + mild): 6 -> 7 % cut wrong 16 -> 0 (healthy power scatter), cost ~400 later mild tool-wear finds
RUNOUT_HINT = 0.0    # runout rise (um) below the alert pointing to the holder when power alarms; 27 Dec sweep: 1.5 um wrong 0 -> 36, 2.0 um 0 -> 16 - worse, off
VALVES = {
    "machining_centre": dict(extra=None, drop=[]),
    "lathe":            dict(extra="chuck_force", drop=[]),                                  # turret instead of a changer
    "grinder":          dict(extra="wheel_balance", drop=["tool_break", "changer_fault"]),
    "five_axis":        dict(extra="rotary_axis", drop=[], nrot=2),                          # 3 linear + 2 rotary axes
    "seven_axis":       dict(extra="rotary_axis", drop=[], nrot=4),                          # 7 axes: 3 linear + 4 rotary/tilt (6-axis = nrot 3)
    "mill_turn":        dict(extra="sub_spindle", drop=[]),                                  # multi-tasking lathe, B-axis head + sub-spindle, 6-9 axes
    "edm":              dict(extra="dielectric", drop=["spindle_bearing", "holder_runout", "tool_wear", "tool_break"]),
}
EXTRA = {
    "chuck_force":   dict(feat="chuck", mode="drop", alert=5.0, step=20.0, name="chuck clamping force loss",
                          text="chuck clamping force loss ({:.0f} % down at the force gauge): grease the chuck jaws, check the clamping cylinder - parts can fly out"),
    "wheel_balance": dict(feat="wheel", mode="add", alert=3.0, step=12.0, name="grinding wheel unbalance",
                          text="grinding wheel unbalance (wheel vibration {:+.0f} dB): rebalance the wheel, check coolant soaked into one side"),
    "rotary_axis":   dict(feat="rot", mode="add", alert=4.0, step=15.0, name="rotary axis backlash",
                          text="rotary axis backlash (worst rotary axis {:+.0f} arcsec at reversal): check that axis' drive and clamping"),
    "sub_spindle":   dict(feat="sync", mode="add", alert=5.0, step=20.0, name="sub-spindle alignment error",
                          text="sub-spindle alignment error ({:+.0f} um main-to-sub at part transfer): realign the sub-spindle, check the guides"),
    "dielectric":    dict(feat="diel", mode="add", alert=5.0, step=20.0, name="dielectric fluid degraded",
                          text="dielectric fluid degraded (conductivity {:+.0f} % above setpoint): change the resin / filter"),
}


def simulate(fault="healthy", sev=1.0, seed=0, kind="machining_centre"):
    rng = np.random.default_rng(seed)
    V = VALVES[kind]
    is_ = lambda f: fault == f
    spvib = rng.normal(0, 1.0) + (12 * sev if is_("spindle_bearing") else 1.5 * sev if is_("holder_runout") else 0)
    runout = abs(rng.normal(0, 0.8)) + (12 * sev if is_("holder_runout") else 0)
    backl = abs(rng.normal(0, 1.2)) + (20 * sev if is_("screw_wear") else 0)
    follow = rng.normal(0, 2.0) + (20 * sev if is_("guide_lube") else 3 * sev if is_("screw_wear") else 0)
    thermal = rng.normal(0, 2.0) + (25 * sev if is_("thermal_drift") else 0)
    tc = abs(rng.normal(0, 0.05)) + (0.8 * sev if is_("changer_fault") else 0)
    power = rng.normal(0, 2.0) + (20 * sev if is_("tool_wear") else 3 * sev if is_("holder_runout") else 0)
    spike = abs(rng.normal(0, 0.3)) + (5 * sev if is_("tool_break") else 0)
    sig = dict(spvib=spvib, runout=runout, backl=backl, follow=follow, thermal=thermal, tc=tc, power=power, spike=spike)
    if V["extra"]:                                                 # drawn last: base results unchanged
        E = EXTRA[V["extra"]]
        sgn = -1 if E["mode"] == "drop" else 1
        n = V.get("nrot", 1)                                       # several rotary axes: the worst one is reported
        noise = rng.normal(0, E["alert"] / 4) if n == 1 else float(np.max(rng.normal(0, E["alert"] / 4, n)))
        sig[E["feat"]] = noise + (sgn * E["step"] * sev if is_(V["extra"]) else 0)
    return sig


def features(sig):
    return dict(sig)


def detect(sig, base, kind="machining_centre"):
    V = VALVES[kind]
    ch = lambda k: sig[k] - base[k]
    h = {"spvib": 1 - 0.3 * ch("spvib") / 4, "runout": 1 - 0.3 * ch("runout") / 3, "backl": 1 - 0.3 * ch("backl") / 5,
         "follow": 1 - 0.3 * ch("follow") / 8, "thermal": 1 - 0.3 * abs(ch("thermal")) / 7, "tc": 1 - 0.3 * ch("tc") / 0.2,
         "power": 1 - 0.3 * ch("power") / POWER_ALERT, "spike": 1 - 0.3 * ch("spike") / 1.5}
    off = {"spindle_bearing": "spvib", "holder_runout": "runout", "tool_wear": "power", "tool_break": "spike", "changer_fault": "tc"}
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
        elif h.get("spike", 1) < 0.7:
            fault = f"tool breakage ({sig['spike']:.0f} power spikes / drops per shift): stop, check the tool and the part, review feeds"
            if ch("spike") < 1.5 * 1.5:                            # safety (fragments): alert = 1.5 spikes per shift
                fault += " (near the alert: repeat the spike count over the next shift at once to confirm)"
        elif h.get("tc", 1) < 0.7:
            fault = f"tool changer fault (change {ch('tc'):+.2f} s slower): check gripper, magazine and air pressure"
        elif h.get("runout", 1) < 0.7:
            fault = f"holder / taper runout (reference tool {ch('runout'):+.0f} um): clean the spindle taper and holder, check holder balance and clamping force"
        elif h.get("spvib", 1) < 0.7:
            fault = f"spindle bearing damage (spindle vibration {ch('spvib'):+.0f} dB at the reference speed): see 3.9, plan spindle repair"
        elif h["backl"] < 0.7:
            fault = f"ball-screw wear (reversal error {ch('backl'):+.0f} um): check screw preload and nut, compensate only as a stopgap"
        elif h["follow"] < 0.7:
            fault = f"guide lubrication loss (following error / drive current {ch('follow'):+.0f} %, reversal normal): check central lubrication and guide wipers"
        elif h["thermal"] < 0.7:
            fault = f"thermal drift ({ch('thermal'):+.0f} um after warm-up): check spindle chiller and coolant temperature"
        elif h.get("power", 1) < 0.7 and RUNOUT_HINT and "runout" in h and ch("runout") > RUNOUT_HINT:
            fault = f"holder / taper runout starting (runout {ch('runout'):+.1f} um, cutting power {ch('power'):+.0f} %): clean taper and holder before changing the tool"
        elif h.get("power", 1) < 0.7:
            fault = f"tool wear (cutting power {ch('power'):+.0f} % above earlier runs of the program): change the tool, check tool-life setting"
        else:
            fault = "unclear: analyst review"
    return dict(health=round(health, 2), fault=fault, worst=min(h, key=h.get))


def baseline(n=5, kind="machining_centre"):
    runs = [features(simulate("healthy", seed=s, kind=kind)) for s in range(n)]
    return {k: float(np.mean([x[k] for x in runs])) for k in runs[0]}


WANT = {"healthy": "none", "spindle_bearing": "spindle bearing damage", "holder_runout": "holder / taper runout",
        "screw_wear": "ball-screw wear", "guide_lube": "guide lubrication loss", "thermal_drift": "thermal drift",
        "changer_fault": "tool changer fault", "tool_wear": "tool wear", "tool_break": "tool breakage"}
WANT_ALL = dict(WANT, **{k: v["name"] for k, v in EXTRA.items()})


def faults_for(kind):
    V = VALVES[kind]
    return ["healthy"] + [f for f in BASE_FAULTS if f not in V["drop"]] + ([V["extra"]] if V["extra"] else [])


if __name__ == "__main__":
    base = baseline()
    cases = [("healthy", 1)] + [(f, s) for f in FAULTS[1:] for s in (0.3, 1.0)]
    ok = miss = 0; hok = False   # named faults, mild faults missed, healthy case clean
    print(f"{'true condition':<16}{'sev':>4}  {'health':>6}  {'worst':<7} detected")
    for f, s in cases:
        r = detect(features(simulate(f, s, seed=99)), base)
        print(f"{f:<16}{s:>4}  {r['health']:>6}  {r['worst']:<7} {r['fault']}")
        good = bool(WANT[f] in r["fault"])
        if f == "healthy":
            hok = good
        else:
            ok += good; miss += (not good) and s < 0.5 and r["fault"] == "none"
    print(f"\nnamed {ok} of {len(cases) - 1} faults; {miss} mild faults still rated healthy; healthy case {'rated healthy' if hok else 'FALSE ALARM'}")
    E = [k for k, v in EXTRA.items() if WANT_ALL[k] not in v["text"]]
    print("type names missing from their messages:", E or "none")
