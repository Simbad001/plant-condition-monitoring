"""Machine 7.1 - Belt conveyor (example base: troughed belt conveyor, 500 m long, 10 m lift, 1000 t/h at 3 m/s,
steel-cord belt, rubber-lagged drive pulley with 200 deg wrap, gravity take-up; drive motor and gearbox see 2.1 / 3.3).

Feature-level simulation with noise (idler monitoring, belt scanners, drive data):
  idler   hottest idler roll temperature above the others (K) - thermal camera, fibre or wireless idler sensors
  track   belt edge offset from centre (mm) - edge sensors / camera
  slip    drive pulley surface speed minus belt speed (% of speed)
  take    gravity take-up position change (mm) - belt stretch, tension loss
  scan    steel-cord scanner / rip-loop anomaly vs baseline (dB) - cord damage, splice failure, rip
  power   drive power per tonne conveyed vs baseline (%) - running resistance
Faults: idler bearing failure, mistracking, lagging wear (slip with take-up normal), tension loss (take-up travels,
slip follows), belt damage (cord, splice, rip), high running resistance (seized idlers, skirt drag, misaligned idlers).
Conveyor types (VALVES): troughed (base), pipe, inclined / overland, underground mining, light flat belt.
Fault keys avoid the word "valve" (the re-check harness reserves it).  All values are *example* values.
Safety-related alerts (not raised to hide scatter; near-alert retest note added): idler bearing failure, high running resistance (belt fire risk), mistracking (spillage)
Simbad has bearing rules for the drive (3.1); idler rolls are judged by temperature here. Power formula per DIN 22101 / ISO 5048.

Run:  python -I m7_1_belt_conveyor.py
"""
import numpy as np

FAULTS = ["healthy", "idler_bearing", "mistracking", "lagging_wear", "tension_loss", "belt_damage", "high_resistance"]
BASE_FAULTS = FAULTS[1:]
TAKE_HINT = 0.0      # 27 Dec wide sweep: take-up hint 30 mm made wrong 64 -> 309, 40 mm 64 -> 59 but +10 in one block - no clear gain, off
VALVES = {
    "troughed":          dict(extra=None, drop=[]),
    "pipe":              dict(extra="pipe_twist", drop=["mistracking"]),    # enclosed belt: overlap rotates instead of running off
    "inclined_overland": dict(extra="holdback", drop=[]),                   # runback on stop must be held
    "underground":       dict(extra="belt_fire", drop=[]),                  # CO at the belt road (idler or drum fire)
    "light_flat":        dict(extra=None, drop=["belt_damage"]),            # unit handling, fabric belt, visual checks only
}
EXTRA = {
    "pipe_twist": dict(feat="twist", mode="add", alert=10.0, step=40.0, name="pipe belt twist",
                       text="pipe belt twist (overlap rotated {:+.0f} deg): check idler panel alignment and loading - belt may open"),
    "holdback":   dict(feat="runback", mode="pct", alert=20.0, step=80.0, name="holdback or brake fault",
                       text="holdback or brake fault (runback on stop {:+.0f} % over normal): test holdback and brake now - loaded belt can run back"),
    "belt_fire":  dict(feat="co", mode="add", alert=5.0, step=30.0, name="belt road CO rising",
                       text="belt road CO rising ({:+.0f} ppm): hot idler or drum - stop, find the source (fire risk)"),
}


def simulate(fault="healthy", sev=1.0, seed=0, kind="troughed"):
    rng = np.random.default_rng(seed)
    V = VALVES[kind]
    is_ = lambda f: fault == f
    idler = abs(rng.normal(0, 2.5)) + (40 * sev if is_("idler_bearing") else 0)
    track = rng.normal(0, 4.0) + (60 * sev if is_("mistracking") else 0)
    slip = 0.3 + rng.normal(0, 0.12) + (3 * sev if is_("lagging_wear") else 1.5 * sev if is_("tension_loss") else 0)
    take = rng.normal(0, 12) + (200 * sev if is_("tension_loss") else 0)
    scan = rng.normal(0, 1.5) + (18 * sev if is_("belt_damage") else 0)
    power = rng.normal(0, 1.2) + (20 * sev if is_("high_resistance") else 2 * sev if is_("idler_bearing") else
                                  1 * sev if is_("mistracking") else 0)
    sig = dict(idler=idler, track=track, slip=slip, take=take, scan=scan, power=power)
    if V["extra"]:                                                 # drawn last: base results unchanged
        E = EXTRA[V["extra"]]
        sig[E["feat"]] = rng.normal(0, E["alert"] / 4) + (E["step"] * sev if is_(V["extra"]) else 0)
    return sig


def features(sig):
    return dict(sig)


def detect(sig, base, kind="troughed"):
    V = VALVES[kind]
    ch = lambda k: sig[k] - base[k]
    h = {"idler": 1 - 0.3 * ch("idler") / 10, "track": 1 - 0.3 * abs(ch("track")) / 15, "slip": 1 - 0.3 * ch("slip") / 0.5,
         "take": 1 - 0.3 * abs(ch("take")) / 50, "scan": 1 - 0.3 * ch("scan") / 6, "power": 1 - 0.3 * ch("power") / 5}
    off = {"mistracking": "track", "belt_damage": "scan"}
    for f in V["drop"]:
        h.pop(off[f], None)
    if V["extra"]:
        E = EXTRA[V["extra"]]
        h[E["feat"]] = 1 - 0.3 * ch(E["feat"]) / E["alert"]
    h = {k: float(np.clip(v, 0, 1)) for k, v in h.items()}
    health = min(h.values())
    fault = "none"
    if health < 0.7:
        if V["extra"] and h[EXTRA[V["extra"]]["feat"]] < 0.7:
            E = EXTRA[V["extra"]]
            fault = E["text"].format(ch(E["feat"]))
        elif h.get("scan", 1) < 0.7:
            fault = f"belt damage (scanner anomaly {ch('scan'):+.0f} dB): cord damage, splice or rip - inspect the marked length before restart"
        elif h["idler"] < 0.7:
            fault = f"idler bearing failure (roll {ch('idler'):+.0f} K hotter than its neighbours): change the roll - fire and belt damage risk"
            if ch("idler") < 1.5 * 10:                             # safety (fire): alert = 10 K
                fault += " (near the alert: repeat the thermal scan of the roll at once to confirm)"
        elif h.get("track", 1) < 0.7:
            fault = f"mistracking (belt edge {ch('track'):+.0f} mm off centre): check loading point, training idlers, pulley alignment"
            if abs(ch("track")) < 1.5 * 15:                        # safety (spillage): alert = 15 mm
                fault += " (near the alert: repeat the edge position reading at once to confirm)"
        elif h["take"] < 0.7:
            fault = f"tension loss (take-up moved {ch('take'):+.0f} mm, slip {sig['slip']:.1f} %): belt stretch or take-up stuck - check take-up and splices"
        elif h["slip"] < 0.7 and TAKE_HINT and ch("take") > TAKE_HINT:
            fault = f"tension loss starting (slip {sig['slip']:.1f} %, take-up already {ch('take'):+.0f} mm): check take-up and splices"
        elif h["slip"] < 0.7:
            fault = f"lagging wear (drive slip {sig['slip']:.1f} %, take-up normal): worn or wet lagging - inspect pulley lagging"
        elif h["power"] < 0.7:
            fault = f"high running resistance (power per tonne {ch('power'):+.0f} %): seized idlers, skirt drag or idler misalignment - walk the belt"
            if ch("power") < 1.5 * 5:                              # safety (belt fire): alert = 5 % power per tonne
                fault += " (near the alert: repeat the power reading at once to confirm)"
        else:
            fault = "unclear: analyst review"
    return dict(health=round(health, 2), fault=fault, worst=min(h, key=h.get))


def baseline(n=5, kind="troughed"):
    runs = [features(simulate("healthy", seed=s, kind=kind)) for s in range(n)]
    return {k: float(np.mean([x[k] for x in runs])) for k in runs[0]}


WANT = {"healthy": "none", "idler_bearing": "idler bearing", "mistracking": "mistracking", "lagging_wear": "lagging wear",
        "tension_loss": "tension loss", "belt_damage": "belt damage", "high_resistance": "high running resistance"}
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
