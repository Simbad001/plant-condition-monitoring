"""Machine 7.2 - Screw conveyor (example base: horizontal U-trough screw, 15 m long, screw diameter 400 mm, shaft
100 mm, pitch 400 mm, 60 rpm, 30 % fill, cement-like powder 0.8 t/m3; intermediate hanger bearings; drive see 2.1 / 3.3).

Feature-level simulation with noise (drive data, scale or level, hanger sensors, dust monitor):
  thru    throughput per revolution vs baseline (%) - from a scale or bin level change
  torque  drive torque / power vs baseline at the same throughput (%)
  plug    torque spikes or discharge high-level switch trips per hour (count)
  hang    hottest hanger bearing temperature above the trough (K)
  vib     once-per-turn (1x) vibration at the drive end vs baseline (dB)
  dust    dust at the end seals vs baseline (dB)
Faults: flight wear (less conveyed per turn, torque not up), build-up (less conveyed and torque up), plugging / choke,
hanger bearing wear, bent shaft, end seal leak.
Screw types (VALVES): U-trough (base), shaftless spiral, screw feeder, thermal (heated/cooled) screw, vertical screw.
Fault keys avoid the word "valve" (the re-check harness reserves it).  All values are *example* values.
Safety-related alerts (not raised to hide scatter; near-alert retest note added): plugging / choke (overload, dust release), end seal leak (dust)
Simbad has no rules here; capacity and power per DIN 15262 / CEMA 350 practice.

Run:  python -I m7_2_screw_conveyor.py
"""
import numpy as np

FAULTS = ["healthy", "flight_wear", "buildup", "plugging", "hanger_wear", "shaft_bent", "seal_leak"]
BASE_FAULTS = FAULTS[1:]
PLUG_HINT = 0.7      # plug trips/h below the alarm that point to plugging when torque alarms; 27 Dec wide sweep (2 x 300, fresh + mild): mild wrong 148 -> 53 and 124 -> 59, fresh unchanged
SEAL_FIRST = True    # 28 Dec: end seal leak is safety-related (module header), so it is checked with plugging, before the process signs
COMBINED = False     # 27 Dec check: combined torque+throughput split tested (old 9 vs new 8 wrong over 3 samples) - no clear gain, old split kept
VALVES = {
    "u_trough":   dict(extra=None, drop=[]),
    "shaftless":  dict(extra="liner_wear", drop=["hanger_wear", "shaft_bent"]),   # spiral runs on a trough liner
    "feeder":     dict(extra="metering", drop=[]),                                # metering screw under a bin
    "thermal":    dict(extra="jacket_u", drop=[]),                                # hollow-flight heated/cooled screw
    "vertical":   dict(extra="thrust_bearing", drop=["hanger_wear"]),             # bottom thrust bearing carries the load
}
EXTRA = {
    "liner_wear":     dict(feat="liner", mode="drop", alert=2.0, step=8.0, name="trough liner wear",
                           text="trough liner wear ({:.1f} mm thinner): replace liner before the spiral cuts the trough"),
    "metering":       dict(feat="meter", mode="add", alert=3.0, step=12.0, name="metering error",
                           text="metering error (feed {:+.1f} % off setpoint at same speed): flooding or bridging in the bin - check agitator and fill"),
    "jacket_u":       dict(feat="ujac", mode="drop", alert=15.0, step=60.0, name="jacket fouling",
                           text="jacket fouling (heat transfer {:.0f} % down): clean jacket / hollow flights, check steam trap (6.5)"),
    "thrust_bearing": dict(feat="thrT", mode="add", alert=8.0, step=30.0, name="thrust bearing wear",
                           text="thrust bearing wear (bottom bearing {:+.0f} K): regrease or replace - it carries the column load"),
}


def simulate(fault="healthy", sev=1.0, seed=0, kind="u_trough"):
    rng = np.random.default_rng(seed)
    V = VALVES[kind]
    is_ = lambda f: fault == f
    thru = rng.normal(0, 1.5) + (-25 * sev if is_("flight_wear") else -10 * sev if is_("buildup") else 0)
    torque = rng.normal(0, 2.0) + (20 * sev if is_("buildup") else 25 * sev if is_("plugging") else -3 * sev if is_("flight_wear")
                                   else 5 * sev if is_("hanger_wear") else 0)
    plug = abs(rng.normal(0, 0.3)) + (6 * sev if is_("plugging") else 0)
    hang = abs(rng.normal(0, 2.0)) + (30 * sev if is_("hanger_wear") else 0)
    vib = rng.normal(0, 1.0) + (12 * sev if is_("shaft_bent") else 0)
    dust = rng.normal(0, 1.5) + (15 * sev if is_("seal_leak") else 0)
    sig = dict(thru=thru, torque=torque, plug=plug, hang=hang, vib=vib, dust=dust)
    if V["extra"]:                                                 # drawn last: base results unchanged
        E = EXTRA[V["extra"]]
        sgn = -1 if E["mode"] == "drop" else 1
        sig[E["feat"]] = rng.normal(0, E["alert"] / 4) + (sgn * E["step"] * sev if is_(V["extra"]) else 0)
    return sig


def features(sig):
    return dict(sig)


def detect(sig, base, kind="u_trough"):
    V = VALVES[kind]
    ch = lambda k: sig[k] - base[k]
    h = {"thru": 1 - 0.3 * (-ch("thru")) / 5, "torque": 1 - 0.3 * ch("torque") / 8, "plug": 1 - 0.3 * ch("plug") / 1.5,
         "hang": 1 - 0.3 * ch("hang") / 8, "vib": 1 - 0.3 * ch("vib") / 4, "dust": 1 - 0.3 * ch("dust") / 6}
    off = {"hanger_wear": "hang", "shaft_bent": "vib"}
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
        elif h["plug"] < 0.7:
            fault = f"plugging or choke ({sig['plug']:.0f} torque spikes / high-level trips per hour): clear discharge, check feed rate - chokes twist shafts"
            if ch("plug") < 1.5 * 1.5:                             # safety (overload, dust release): alert = 1.5 trips per hour
                fault += " (near the alert: repeat the trip count over the next hour at once to confirm)"
        elif SEAL_FIRST and h["dust"] < 0.7:
            fault = f"end seal leak (dust {ch('dust'):+.0f} dB at the seal): repack or replace end seal"
            if ch("dust") < 1.5 * 6:                               # safety (dust): alert = 6 dB
                fault += " (near the alert: repeat the dust reading at once to confirm)"
        elif h.get("hang", 1) < 0.7:
            fault = f"hanger bearing wear (hanger {ch('hang'):+.0f} K above trough): replace hanger bushing before the flight hits the trough"
        elif h.get("vib", 1) < 0.7:
            fault = f"bent shaft (1x vibration {ch('vib'):+.0f} dB): check runout and section coupling bolts"
        elif h["thru"] < 0.7:
            if (ch("torque") + 0.9 * ch("thru") > 0) if COMBINED else ch("torque") > 4:   # build-up: torque up ~2x the throughput loss
                fault = f"build-up on the flights (throughput {ch('thru'):+.0f} %, torque {ch('torque'):+.0f} %): clean flights, check moisture"
            else:
                fault = f"flight wear (throughput {ch('thru'):+.0f} % per turn, torque not up): measure flight diameter, hard-face or replace"
        elif h["torque"] < 0.7 and PLUG_HINT and ch("plug") > PLUG_HINT:
            fault = f"plugging starting (torque {ch('torque'):+.0f} %, plug trips rising {ch('plug'):+.1f} per hour): check discharge and feed rate"
        elif h["torque"] < 0.7:
            fault = f"build-up on the flights (torque {ch('torque'):+.0f} % at same throughput): clean flights, check moisture"
        elif h["dust"] < 0.7 and not SEAL_FIRST:
            fault = f"end seal leak (dust {ch('dust'):+.0f} dB at the seal): repack or replace end seal"
            if ch("dust") < 1.5 * 6:                               # safety (dust): alert = 6 dB
                fault += " (near the alert: repeat the dust reading at once to confirm)"
        else:
            fault = "unclear: analyst review"
    return dict(health=round(health, 2), fault=fault, worst=min(h, key=h.get))


def baseline(n=5, kind="u_trough"):
    runs = [features(simulate("healthy", seed=s, kind=kind)) for s in range(n)]
    return {k: float(np.mean([x[k] for x in runs])) for k in runs[0]}


WANT = {"healthy": "none", "flight_wear": "flight wear", "buildup": "build-up", "plugging": "plugging",
        "hanger_wear": "hanger bearing wear", "shaft_bent": "bent shaft", "seal_leak": "end seal leak"}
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
