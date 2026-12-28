"""Machine 7.5b - Inspection robot (example base: wheeled mobile robot that patrols the plant and checks machines with a
visual camera, thermal camera, microphone and gas sensor; returns to a charging dock; no specific model assumed).

The robot is a monitoring tool, but it is also a machine that fails.  If its sensors drift, every reading it brings back is
wrong, so its own health is checked first.  Feature-level simulation with noise (robot logs, self-checks at the dock):
  batt    usable battery capacity loss vs new (%)
  drive   wheel-drive current on the reference route vs baseline (%)
  loc     localisation error at the dock / landmark check (cm)
  img     camera sharpness score drop on the dock test chart (%)
  irT     thermal camera offset against the reference black body at the dock (K)
  gas     gas sensor error at the automatic bump test (% of reading)
  dock    failed docking attempts per day (count)
Faults: battery fade, drive (wheel/gear) wear, localisation drift, dirty or failed camera, thermal camera drift, gas sensor
drift, docking fault.
Robot types (VALVES): indoor wheeled (base), outdoor wheeled, rail-guided, ATEX (explosion-protected).
Fault keys avoid the word "valve" (the re-check harness reserves it).  All values are *example* values.
Safety-related alerts (not raised to hide scatter; near-alert retest note added): gas sensor drift (missed gas leak), thermal camera drift (missed hot spot)
Simbad has no rules here; thermal camera check per ISO 18434-1, gas bump test per EN 60079-29-2 practice (verify).

Run:  python -I m7_5b_inspection_robot.py
"""
import numpy as np

FAULTS = ["healthy", "battery_fade", "drive_wear", "loc_drift", "camera_dirty", "thermal_drift", "gas_drift", "docking_fault"]
BASE_FAULTS = FAULTS[1:]
DRIVE_ALERT = 9.0    # wheel-drive current alert (%); 27 Dec wide sweep (2 x 300, fresh + mild): 8 -> 9 % cut wrong 34 -> 0 (one healthy scatter seed), cost ~470 later mild drive-wear finds
VALVES = {
    "indoor":  dict(extra=None, drop=[]),
    "outdoor": dict(extra="ingress", drop=[]),                          # rain, dust, low temperature
    "rail":    dict(extra="trolley_wear", drop=["loc_drift"]),          # runs on a ceiling or side rail: position from the rail
    "atex":    dict(extra="purge_loss", drop=[]),                       # pressurised (Ex p) or flameproof housing
}
EXTRA = {
    "ingress":      dict(feat="hum", mode="add", alert=8.0, step=30.0, name="enclosure water ingress",
                         text="enclosure water ingress (inside humidity {:+.0f} % rH): check seals and breather, dry the electronics"),
    "trolley_wear": dict(feat="troll", mode="add", alert=8.0, step=30.0, name="rail trolley wear",
                         text="rail trolley wear (trolley drive current {:+.0f} %): check trolley wheels and the rail joints"),
    "purge_loss":   dict(feat="purge", mode="drop", alert=10.0, step=40.0, name="enclosure purge loss",
                         text="enclosure purge loss (overpressure {:.0f} % down): stop patrols in the Ex zone, check the purge gas and seals"),
}


def simulate(fault="healthy", sev=1.0, seed=0, kind="indoor"):
    rng = np.random.default_rng(seed)
    V = VALVES[kind]
    is_ = lambda f: fault == f
    batt = rng.normal(0, 1.0) + (15 * sev if is_("battery_fade") else 0)
    drive = rng.normal(0, 2.0) + (20 * sev if is_("drive_wear") else 0)
    loc = abs(rng.normal(0, 0.8)) + (10 * sev if is_("loc_drift") else 0)
    img = rng.normal(0, 2.0) + (25 * sev if is_("camera_dirty") else 0)
    irT = rng.normal(0, 0.3) + (4 * sev if is_("thermal_drift") else 0)
    gas = rng.normal(0, 2.0) + (20 * sev if is_("gas_drift") else 0)
    dock = abs(rng.normal(0, 0.3)) + (5 * sev if is_("docking_fault") else 1.0 * sev if is_("loc_drift") else 0)
    sig = dict(batt=batt, drive=drive, loc=loc, img=img, irT=irT, gas=gas, dock=dock)
    if V["extra"]:                                                 # drawn last: base results unchanged
        E = EXTRA[V["extra"]]
        sgn = -1 if E["mode"] == "drop" else 1
        sig[E["feat"]] = rng.normal(0, E["alert"] / 4) + (sgn * E["step"] * sev if is_(V["extra"]) else 0)
    return sig


def features(sig):
    return dict(sig)


def detect(sig, base, kind="indoor"):
    V = VALVES[kind]
    ch = lambda k: sig[k] - base[k]
    h = {"batt": 1 - 0.3 * ch("batt") / 5, "drive": 1 - 0.3 * ch("drive") / DRIVE_ALERT, "loc": 1 - 0.3 * ch("loc") / 3,
         "img": 1 - 0.3 * ch("img") / 8, "irT": 1 - 0.3 * abs(ch("irT")) / 1.2, "gas": 1 - 0.3 * abs(ch("gas")) / 8,
         "dock": 1 - 0.3 * ch("dock") / 1.5}
    off = {"loc_drift": "loc"}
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
        elif h["irT"] < 0.7:
            fault = f"thermal camera drift ({ch('irT'):+.1f} K at the black body): recalibrate - mark this robot's temperature readings since the last good check"
            if abs(ch("irT")) < 1.5 * 1.2:                         # safety (missed hot spot): alert = 1.2 K
                fault += " (near the alert: repeat the black-body check at once to confirm)"
        elif h["gas"] < 0.7:
            fault = f"gas sensor drift ({ch('gas'):+.0f} % at the bump test): calibrate or replace the cell - gas alarms are not reliable"
            if abs(ch("gas")) < 1.5 * 8:                           # safety (missed gas leak): alert = 8 %
                fault += " (near the alert: repeat the bump test at once to confirm)"
        elif h["img"] < 0.7:
            fault = f"dirty or failed camera (sharpness {ch('img'):.0f} % down on the test chart): clean the window, check focus"
        elif h.get("loc", 1) < 0.7:
            fault = f"localisation drift ({ch('loc'):+.0f} cm at the landmark): clean the lidar, update the map if the plant layout changed"
        elif h["dock"] < 0.7:
            fault = f"docking fault ({sig['dock']:.0f} failed dockings per day, position normal): clean charge contacts, check the dock alignment"
        elif h["batt"] < 0.7:
            fault = f"battery fade (capacity {ch('batt'):+.0f} % vs new): shorten patrols or replace the battery pack"
        elif h["drive"] < 0.7:
            fault = f"drive wear (wheel-drive current {ch('drive'):+.0f} % on the reference route): check wheels, tyres and gearmotors"
        else:
            fault = "unclear: analyst review"
    return dict(health=round(health, 2), fault=fault, worst=min(h, key=h.get))


def baseline(n=5, kind="indoor"):
    runs = [features(simulate("healthy", seed=s, kind=kind)) for s in range(n)]
    return {k: float(np.mean([x[k] for x in runs])) for k in runs[0]}


WANT = {"healthy": "none", "battery_fade": "battery fade", "drive_wear": "drive wear", "loc_drift": "localisation drift",
        "camera_dirty": "dirty or failed camera", "thermal_drift": "thermal camera drift", "gas_drift": "gas sensor drift",
        "docking_fault": "docking fault"}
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
