"""Machine 8.2 - Press (example base: mechanical crank (eccentric) press, 1000 kN, flywheel 300 rpm, pneumatic clutch-brake,
tonnage monitor with strain gauges on both frame sides, light curtain guarding; no specific make assumed).

Feature-level simulation with noise (tonnage monitor, safety controller, drive data):
  tonn    peak tonnage on the same die vs baseline (%)
  stop    stopping time at the safety stop test (ms above baseline)
  imbal   left/right tonnage difference (% points above baseline) - slide tilt
  brg     crank / main bearing temperature rise (K)
  slow    flywheel slowdown per stroke vs baseline (% points)
  spike   tonnage spikes per shift (count) - misfeeds, double blanks, slugs
Faults: die wear (dull cutting edges), brake wear (stopping time up), gib wear (slide tilts), main bearing wear, drive belt slip,
misfeeds.
Press types (VALVES): mechanical crank (base), hydraulic, servo, press brake, transfer press.
Fault keys avoid the word "valve" (the re-check harness reserves it).  All values are *example* values.
Safety-related alerts (not raised to hide scatter; near-alert retest note where applicable): brake wear (stopping time and safety distance)
Safety per EN ISO 16092 (presses) and EN ISO 13855 (safety distance) - verify.

Run:  python -I m8_2_press.py
"""
import numpy as np

FAULTS = ["healthy", "die_wear", "brake_wear", "gib_wear", "bearing_wear", "belt_slip", "misfeed"]
BASE_FAULTS = FAULTS[1:]
VALVES = {
    "mechanical":  dict(extra=None, drop=[]),
    "hydraulic":   dict(extra="seal_leak", drop=["belt_slip"]),               # no flywheel: stopping by hydraulic stop circuit
    "servo":       dict(extra="servo_hot", drop=["belt_slip"]),               # servo motor drives the crank directly
    "press_brake": dict(extra="crowning", drop=["belt_slip"]),                # long narrow hydraulic press for bending
    "transfer":    dict(extra="transfer_err", drop=[]),                       # several dies, parts moved by a transfer system
}
EXTRA = {
    "seal_leak":    dict(feat="drift", mode="add", alert=2.0, step=8.0, name="cylinder seal leak",
                         text="cylinder seal leak (slide drifts {:+.1f} mm per minute at top): repair the main cylinder seals / check the holding circuit"),
    "servo_hot":    dict(feat="servoT", mode="add", alert=6.0, step=25.0, name="servo drive overload",
                         text="servo drive overload (motor {:+.0f} K above normal): check the motion profile and the cooling"),
    "crowning":     dict(feat="angle", mode="add", alert=0.3, step=1.2, name="crowning error",
                         text="crowning error (bend angle {:+.1f} deg off between middle and ends): check crowning setting and ram deflection"),
    "transfer_err": dict(feat="tpos", mode="add", alert=0.5, step=2.0, name="transfer system error",
                         text="transfer system error (finger position {:+.1f} mm off): check transfer bars, fingers and cam timing"),
}


def simulate(fault="healthy", sev=1.0, seed=0, kind="mechanical"):
    rng = np.random.default_rng(seed)
    V = VALVES[kind]
    is_ = lambda f: fault == f
    tonn = rng.normal(0, 1.5) + (15 * sev if is_("die_wear") else 0)
    stop = rng.normal(0, 3.0) + (40 * sev if is_("brake_wear") else 0)
    imbal = rng.normal(0, 1.0) + (10 * sev if is_("gib_wear") else 0)
    brg = abs(rng.normal(0, 2.0)) + (30 * sev if is_("bearing_wear") else 0)
    slow = rng.normal(0, 0.3) + (4 * sev if is_("belt_slip") else 0.5 * sev if is_("bearing_wear") else 0)
    spike = abs(rng.normal(0, 0.3)) + (5 * sev if is_("misfeed") else 0)
    sig = dict(tonn=tonn, stop=stop, imbal=imbal, brg=brg, slow=slow, spike=spike)
    if V["extra"]:                                                 # drawn last: base results unchanged
        E = EXTRA[V["extra"]]
        sgn = -1 if E["mode"] == "drop" else 1
        sig[E["feat"]] = rng.normal(0, E["alert"] / 4) + (sgn * E["step"] * sev if is_(V["extra"]) else 0)
    return sig


def features(sig):
    return dict(sig)


def detect(sig, base, kind="mechanical"):
    V = VALVES[kind]
    ch = lambda k: sig[k] - base[k]
    h = {"tonn": 1 - 0.3 * ch("tonn") / 5, "stop": 1 - 0.3 * ch("stop") / 12, "imbal": 1 - 0.3 * abs(ch("imbal")) / 4,
         "brg": 1 - 0.3 * ch("brg") / 8, "slow": 1 - 0.3 * ch("slow") / 1.2, "spike": 1 - 0.3 * ch("spike") / 1.5}
    off = {"belt_slip": "slow"}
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
        elif h["spike"] < 0.7:
            fault = f"misfeeds ({sig['spike']:.0f} tonnage spikes per shift): check strip feed, pilots and slug removal - double blanks overload the press"
        elif h["stop"] < 0.7:
            fault = f"brake wear (stopping time {ch('stop'):+.0f} ms; hydraulic presses: stop circuit): repair now - the light-curtain safety distance no longer fits"
            if ch("stop") < 18:                                    # near the alert: test scatter about 3 ms - alert kept low on purpose (safety)
                fault += " (near the alert: repeat the stop test at once to confirm)"
        elif h["brg"] < 0.7:
            fault = f"main bearing wear (crank bearing {ch('brg'):+.0f} K): check lubrication and bearing clearance"
        elif h["imbal"] < 0.7:
            fault = f"gib wear (left/right tonnage {ch('imbal'):+.0f} % points apart): adjust gibs, check die is centred"
        elif h.get("slow", 1) < 0.7:
            fault = f"drive belt slip (flywheel slows {ch('slow'):+.1f} % points more per stroke): tension or replace the belts"
        elif h["tonn"] < 0.7:
            fault = f"die wear (tonnage {ch('tonn'):+.0f} % on the same die): sharpen the cutting edges, check die clearance"
        else:
            fault = "unclear: analyst review"
    return dict(health=round(health, 2), fault=fault, worst=min(h, key=h.get))


def baseline(n=5, kind="mechanical"):
    runs = [features(simulate("healthy", seed=s, kind=kind)) for s in range(n)]
    return {k: float(np.mean([x[k] for x in runs])) for k in runs[0]}


WANT = {"healthy": "none", "die_wear": "die wear", "brake_wear": "brake wear", "gib_wear": "gib wear",
        "bearing_wear": "main bearing wear", "belt_slip": "drive belt slip", "misfeed": "misfeeds"}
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
