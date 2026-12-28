"""Machine 7.5a - Industrial robot arm (example base: typical 6-axis jointed (articulated) arm, 20 kg payload, 1.65 m reach,
cycloidal (RV) reducers on axes 1-3, strain-wave reducers on the wrist, servo motors with brakes; no specific make assumed).

Feature-level simulation with noise (robot controller data on a fixed reference move, run once per shift, plus a brake test):
  torq    joint motor torque (current) on the reference move vs baseline (%) - friction rises with wear or old grease
  backl   joint backlash from a reversal test (arcmin above baseline)
  vib     joint vibration on the reference move (dB) - controller encoder ripple or a strap-on sensor
  temp    joint motor / reducer temperature rise above baseline (K)
  pos     tool-point repeatability error vs baseline (mm) - touch-off on a reference pin
  brake   brake holding-torque loss at the brake test (%)
  cable   encoder / bus communication errors per day (count) - cable package wear
  coll    collision-detection stops per day (count)
Faults: reducer wear, grease degradation, bearing damage, brake wear, cable wear, calibration drift, collisions (tooling).
Robot types (VALVES): articulated 6-axis (base), SCARA, delta, collaborative (cobot), palletiser.
Fault keys avoid the word "valve" (the re-check harness reserves it).  All values are *example* values.
Safety-related alerts (not raised to hide scatter; near-alert retest note added): brake wear (axis can drop on power loss), collisions
Simbad has no robot rules; brake test per ISO 10218-1 practice, repeatability per ISO 9283 (verify).

Run:  python -I m7_5_robot_arm.py
"""
import numpy as np

FAULTS = ["healthy", "reducer_wear", "grease_aged", "bearing_damage", "brake_wear", "cable_wear", "calib_drift", "collisions"]
BASE_FAULTS = FAULTS[1:]
VALVES = {
    "articulated": dict(extra=None, drop=[]),
    "scara":       dict(extra="ball_screw", drop=[]),                  # Z-axis ball-screw spline
    "delta":       dict(extra="ball_joint", drop=["brake_wear"]),      # parallel arms on ball joints, often no axis brakes
    "cobot":       dict(extra="torque_sensor", drop=[]),               # joint torque sensors for force limiting
    "palletiser":  dict(extra="balancer", drop=[]),                    # 4-axis, gas/spring balancer on axis 2
}
EXTRA = {
    "ball_screw":    dict(feat="zplay", mode="add", alert=0.02, step=0.08, name="ball-screw spline wear",
                          text="ball-screw spline wear (Z play {:+.3f} mm): regrease or replace the ball-screw spline"),
    "ball_joint":    dict(feat="jplay", mode="add", alert=0.05, step=0.2, name="ball joint wear",
                          text="ball joint wear (parallel arm play {:+.2f} mm): replace ball cups and check the springs"),
    "torque_sensor": dict(feat="tsoff", mode="add", alert=1.0, step=4.0, name="joint torque sensor drift",
                          text="joint torque sensor drift (zero offset {:+.1f} Nm): recalibrate - force limits for people depend on it"),
    "balancer":      dict(feat="bal", mode="drop", alert=5.0, step=20.0, name="balancer pressure loss",
                          text="balancer pressure loss ({:.0f} % down): refill or replace the axis-2 balancer, axis 2 motor is overloaded"),
}


def simulate(fault="healthy", sev=1.0, seed=0, kind="articulated"):
    rng = np.random.default_rng(seed)
    V = VALVES[kind]
    is_ = lambda f: fault == f
    torq = rng.normal(0, 1.5) + (6 * sev if is_("reducer_wear") else 15 * sev if is_("grease_aged") else 0)
    backl = abs(rng.normal(0, 0.15)) + (2.0 * sev if is_("reducer_wear") else 0)
    vib = rng.normal(0, 1.0) + (12 * sev if is_("bearing_damage") else 1.5 * sev if is_("reducer_wear") else 0)
    temp = rng.normal(0, 1.0) + (12 * sev if is_("grease_aged") else 2 * sev if is_("bearing_damage") else 0)
    pos = abs(rng.normal(0, 0.005)) + (0.08 * sev if is_("calib_drift") else 0.02 * sev if is_("reducer_wear") else 0)
    brake = rng.normal(0, 2.0) + (30 * sev if is_("brake_wear") else 0)
    cable = abs(rng.normal(0, 0.3)) + (6 * sev if is_("cable_wear") else 0)
    coll = abs(rng.normal(0, 0.3)) + (5 * sev if is_("collisions") else 0)
    sig = dict(torq=torq, backl=backl, vib=vib, temp=temp, pos=pos, brake=brake, cable=cable, coll=coll)
    if V["extra"]:                                                 # drawn last: base results unchanged
        E = EXTRA[V["extra"]]
        sgn = -1 if E["mode"] == "drop" else 1
        sig[E["feat"]] = rng.normal(0, E["alert"] / 4) + (sgn * E["step"] * sev if is_(V["extra"]) else 0)
    return sig


def features(sig):
    return dict(sig)


def detect(sig, base, kind="articulated"):
    V = VALVES[kind]
    ch = lambda k: sig[k] - base[k]
    h = {"torq": 1 - 0.3 * ch("torq") / 5, "backl": 1 - 0.3 * ch("backl") / 0.6, "vib": 1 - 0.3 * ch("vib") / 4,
         "temp": 1 - 0.3 * ch("temp") / 4, "pos": 1 - 0.3 * ch("pos") / 0.025, "brake": 1 - 0.3 * ch("brake") / 8,
         "cable": 1 - 0.3 * ch("cable") / 1.5, "coll": 1 - 0.3 * ch("coll") / 1.5}
    off = {"brake_wear": "brake"}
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
        elif h["coll"] < 0.7:
            fault = f"collisions ({sig['coll']:.0f} collision stops per day): check tooling, part position and the cell layout"
            if ch("coll") < 1.5 * 1.5:                             # safety: alert = 1.5 stops per day
                fault += " (near the alert: repeat the stop count over the next shift at once to confirm)"
        elif h["cable"] < 0.7:
            fault = f"cable wear ({sig['cable']:.0f} encoder/bus errors per day): inspect the dress pack and axis 4-6 cables"
        elif h.get("brake", 1) < 0.7:
            fault = f"brake wear (holding torque {ch('brake'):.0f} % down at the brake test): replace the axis brake/motor - arm may drop when powered off"
            if ch("brake") < 1.5 * 8:                              # safety (axis drop): alert = 8 % holding torque loss
                fault += " (near the alert: repeat the brake test at once to confirm)"
        elif h["vib"] < 0.7:
            fault = f"bearing damage (joint vibration {ch('vib'):+.0f} dB on the reference move): plan reducer/bearing change"
        elif h["backl"] < 0.7:
            fault = f"reducer wear (backlash {ch('backl'):+.1f} arcmin, torque {ch('torq'):+.0f} %): plan reducer change, check grease for iron"
        elif h["pos"] < 0.7:
            fault = f"calibration drift (repeatability {ch('pos'):+.3f} mm, backlash normal): re-master the axes / check the tool frame"
        elif h["torq"] < 0.7 or h["temp"] < 0.7:
            fault = f"grease degradation (torque {ch('torq'):+.0f} %, joint {ch('temp'):+.0f} K, backlash normal): change reducer grease"
        else:
            fault = "unclear: analyst review"
    return dict(health=round(health, 2), fault=fault, worst=min(h, key=h.get))


def baseline(n=5, kind="articulated"):
    runs = [features(simulate("healthy", seed=s, kind=kind)) for s in range(n)]
    return {k: float(np.mean([x[k] for x in runs])) for k in runs[0]}


WANT = {"healthy": "none", "reducer_wear": "reducer wear", "grease_aged": "grease degradation", "bearing_damage": "bearing damage",
        "brake_wear": "brake wear", "cable_wear": "cable wear", "calib_drift": "calibration drift", "collisions": "collisions"}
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
