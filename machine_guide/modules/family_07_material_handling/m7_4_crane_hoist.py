"""Machine 7.4 - Overhead crane and hoist (example base: 10 t double-girder overhead travelling (EOT) crane, 20 m span, wire-rope
hoist group M5 (FEM 2m), 4 falls, 14 mm rope, hoist 8 m/min, load cell and crane data logger; motors see 2.1, gearbox see 3.3).

Feature-level simulation with noise (crane data logger, load cell, inspection measurements, drive data):
  rope    rope metallic-area loss from a magnetic rope test (LMA, %) or broken-wire count trend
  stop    hoist brake stopping distance at rated load (mm above baseline)
  hook    hook throat opening growth (%) - measured at the yearly inspection
  gbx     hoist gearbox vibration vs baseline (dB)
  skew    current difference between the two long-travel end-carriage drives (%) - crabbing / rail misalignment
  over    load-cell overload events per shift (count)
  limit   upper hoist limit switch response time at the daily test (s above baseline)
Faults: rope wear, brake wear, hook deformation, hoist gear wear, skewing (crabbing), overload use, limit switch fault.
Crane types (VALVES): EOT bridge (base), gantry, jib crane, chain hoist, ATEX hoist.
Fault keys avoid the word "valve" (the re-check harness reserves it).  All values are *example* values.
Safety-related alerts (not raised to hide scatter; near-alert retest note where applicable): brake wear (stopping distance),
rope wear, hook deformation, overload use, limit switch fault, hot surface (ATEX type), storm anchor (gantry type).
Simbad has no rules here; rope per ISO 4308 / ISO 4309, safe working period per FEM 9.755 / ISO 12482 (verify).

Run:  python -I m7_4_crane_hoist.py
"""
import numpy as np

FAULTS = ["healthy", "rope_wear", "brake_wear", "hook_deform", "gear_wear", "skewing", "overload", "limit_fault"]
BASE_FAULTS = FAULTS[1:]
STOP_ALERT = 10.0    # brake stopping-distance alert (mm); SAFETY: kept at 10 mm (audit 27 Dec). A sweep had raised it to 13 mm (wrong 106 -> 0); reverted - false alarms are the price of a safe brake, near-alert readings get a retest note
VALVES = {
    "eot_bridge":  dict(extra=None, drop=[]),
    "gantry":      dict(extra="storm_anchor", drop=[]),                          # outdoor: rail clamps / storm brakes
    "jib":         dict(extra="slew_bearing", drop=["skewing"]),                 # slews instead of travelling on two rails
    "chain_hoist": dict(extra="chain_wear", drop=["rope_wear", "skewing"]),      # load chain, monorail trolley
    "atex_hoist":  dict(extra="hot_surface", drop=[]),                           # explosion-protected hoist
}
EXTRA = {
    "storm_anchor": dict(feat="clamp", mode="drop", alert=8.0, step=30.0, name="storm anchor fault",
                         text="storm anchor fault (rail clamp holding force {:.0f} % down): service clamps before the next wind warning"),
    "slew_bearing": dict(feat="tilt", mode="add", alert=0.5, step=2.0, name="slewing bearing wear",
                         text="slewing bearing wear (tilt clearance {:+.1f} mm): check bolts and bearing play against the maker limit"),
    "chain_wear":   dict(feat="pitch", mode="add", alert=0.8, step=3.0, name="load chain wear",
                         text="load chain wear ({:+.1f} % over 11 links): replace chain and chain wheel at the maker limit (often 2-3 %)"),
    "hot_surface":  dict(feat="surfT", mode="add", alert=8.0, step=35.0, name="hot surface",
                         text="hot surface ({:+.0f} K on brake/motor housing): check brake drag - stay below the temperature class (ATEX)"),
}


def simulate(fault="healthy", sev=1.0, seed=0, kind="eot_bridge"):
    rng = np.random.default_rng(seed)
    V = VALVES[kind]
    is_ = lambda f: fault == f
    rope = abs(rng.normal(0, 0.4)) + (6 * sev if is_("rope_wear") else 0)
    stop = rng.normal(0, 3.0) + (40 * sev if is_("brake_wear") else 6 * sev if is_("overload") else 0)
    hook = abs(rng.normal(0, 0.3)) + (6 * sev if is_("hook_deform") else 1.0 * sev if is_("overload") else 0)
    gbx = rng.normal(0, 1.0) + (12 * sev if is_("gear_wear") else 0)
    skew = rng.normal(0, 2.0) + (25 * sev if is_("skewing") else 0)
    over = abs(rng.normal(0, 0.3)) + (5 * sev if is_("overload") else 0)
    limit = abs(rng.normal(0, 0.03)) + (0.5 * sev if is_("limit_fault") else 0)
    sig = dict(rope=rope, stop=stop, hook=hook, gbx=gbx, skew=skew, over=over, limit=limit)
    if V["extra"]:                                                 # drawn last: base results unchanged
        E = EXTRA[V["extra"]]
        sgn = -1 if E["mode"] == "drop" else 1
        sig[E["feat"]] = rng.normal(0, E["alert"] / 4) + (sgn * E["step"] * sev if is_(V["extra"]) else 0)
    return sig


def features(sig):
    return dict(sig)


def detect(sig, base, kind="eot_bridge"):
    V = VALVES[kind]
    ch = lambda k: sig[k] - base[k]
    h = {"rope": 1 - 0.3 * ch("rope") / 1.5, "stop": 1 - 0.3 * ch("stop") / STOP_ALERT, "hook": 1 - 0.3 * ch("hook") / 1.2,
         "gbx": 1 - 0.3 * ch("gbx") / 4, "skew": 1 - 0.3 * abs(ch("skew")) / 8, "over": 1 - 0.3 * ch("over") / 1.5,
         "limit": 1 - 0.3 * ch("limit") / 0.12}
    off = {"rope_wear": "rope", "skewing": "skew"}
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
        elif h["limit"] < 0.7:
            fault = f"limit switch fault (upper limit trips {ch('limit'):+.2f} s late at the daily test): do not use the hoist until repaired - risk of two-blocking"
        elif h["over"] < 0.7:
            fault = f"overload use ({sig['over']:.0f} overload events per shift): check load handling and overload cut-out; inspect hook, rope and brake"
        elif h["hook"] < 0.7:
            fault = f"hook deformation (throat opening {ch('hook'):+.1f} %): take the hook out of service, check for overload history"
        elif h.get("rope", 1) < 0.7:
            fault = f"rope wear (metallic area loss {ch('rope'):+.1f} %): count broken wires and measure diameter against ISO 4309 discard limits"
        elif h["stop"] < 0.7:
            note = " (near the alert: repeat the brake test at once to confirm)" if ch("stop") < 1.5 * STOP_ALERT else ""
            fault = f"brake wear (stopping distance {ch('stop'):+.0f} mm): adjust or reline the hoist brake, test with rated load{note}"
        elif h["gbx"] < 0.7:
            fault = f"hoist gear wear (gearbox vibration {ch('gbx'):+.0f} dB): oil analysis and gear inspection (3.3)"
        elif h.get("skew", 1) < 0.7:
            fault = f"skewing, crabbing (end-carriage current difference {ch('skew'):+.0f} %): check rail alignment, wheel flanges and drive sync"
        else:
            fault = "unclear: analyst review"
    return dict(health=round(health, 2), fault=fault, worst=min(h, key=h.get))


def baseline(n=5, kind="eot_bridge"):
    runs = [features(simulate("healthy", seed=s, kind=kind)) for s in range(n)]
    return {k: float(np.mean([x[k] for x in runs])) for k in runs[0]}


WANT = {"healthy": "none", "rope_wear": "rope wear", "brake_wear": "brake wear", "hook_deform": "hook deformation",
        "gear_wear": "hoist gear wear", "skewing": "skewing", "overload": "overload use", "limit_fault": "limit switch fault"}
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
