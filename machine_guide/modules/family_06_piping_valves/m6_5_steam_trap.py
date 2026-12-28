"""Machine 6.5 - Steam trap (example base: thermodynamic disc trap DN15 on a 10 barg steam main drip leg, condensate
to a return line at 1 barg; wireless trap monitor with ultrasound and inlet temperature).

Feature-level simulation with noise (wireless acoustic/temperature trap monitors or survey data):
  floor   ultrasound level between discharges vs baseline (dB) - live steam passing
  duty    fraction of time the trap is discharging (-) - continuous = failed open or overloaded
  sub     inlet temperature below saturation (K) - condensate backing up (cold trap)
  bp      return line back pressure (% of inlet pressure)
Faults: blow-through (failed open), leaking (seat wear, partial), blocked (failed closed, dirt, strainer), back pressure
(return line high), undersized / overloaded (continuous discharge, condensate backs up).
Trap types (VALVES): thermodynamic (base), inverted bucket, float and thermostatic, thermostatic, fixed orifice,
pump-trap.  Fault keys avoid the word "valve" (the re-check harness reserves it).  All values are *example* values.
Safety-related alerts (not raised to hide scatter; near-alert retest note added): blocked trap (water hammer)
Simbad has no rules here; these follow steam trap survey practice (ISO 6552 terms, ISO 7841 steam loss test - verify).

Run:  python -I m6_5_steam_trap.py
"""
import numpy as np

FAULTS = ["healthy", "blow_through", "leaking", "blocked", "back_pressure", "undersized"]
BASE_FAULTS = FAULTS[1:]
SPLIT, DUTY_UNCLEAR = 1.5, True     # 27 Dec check: blocked/undersized split and duty-alone -> unclear
CLEAN_UNDERSIZED = True             # duty-alone still named undersized when no hiss, no back pressure and the inlet cools
VALVES = {
    "thermodynamic":      dict(extra=None, drop=[]),
    "inverted_bucket":    dict(extra=None, drop=[]),
    "float_thermostatic": dict(extra="air_vent", drop=[]),                  # thermostatic air vent can fail
    "thermostatic":       dict(extra=None, drop=[]),                        # holds condensate back by design (own baseline)
    "orifice":            dict(extra=None, drop=["leaking"]),               # no seat: steam passing = blow-through
    "pump_trap":          dict(extra="pump_cycle", drop=["back_pressure"]), # lifts against back pressure by design
}
EXTRA = {
    "air_vent":   dict(feat="heatup", mode="pct", alert=20.0, step=80.0, name="air vent failure",
                       text="air vent failure (start-up heat-up time {:+.0f} %): air binding - replace thermostatic air vent element"),
    "pump_cycle": dict(feat="pcyc", mode="drop", alert=20.0, step=80.0, name="pump-trap not cycling",
                       text="pump-trap not cycling ({:.0f} % fewer strokes): check motive steam, exhaust and check valves"),
}


def simulate(fault="healthy", sev=1.0, seed=0, kind="thermodynamic"):
    rng = np.random.default_rng(seed)
    V = VALVES[kind]
    is_ = lambda f: fault == f
    floor = rng.normal(0, 1.5) + (25 * sev if is_("blow_through") else 10 * sev if is_("leaking") else
                                  -8 * sev if is_("blocked") else 3 * sev if is_("undersized") else 0)
    duty = 0.3 + rng.normal(0, 0.04) + (0.7 * sev if is_("blow_through") or is_("undersized") else
                                        -0.3 * sev if is_("blocked") else 0.4 * sev if is_("back_pressure") else 0)
    sub = 3 + abs(rng.normal(0, 1.5)) + (40 * sev if is_("blocked") else 20 * sev if is_("undersized") else
                                         10 * sev if is_("back_pressure") else 0)
    bp = 10 + rng.normal(0, 2.0) + (30 * sev if is_("back_pressure") else 0)
    sig = dict(floor=floor, duty=min(duty, 1.0), sub=sub, bp=bp)
    if V["extra"]:                                                 # drawn last: base results unchanged
        E = EXTRA[V["extra"]]
        sgn = -1 if E["mode"] == "drop" else 1
        sig[E["feat"]] = rng.normal(0, E["alert"] / 4) + (sgn * E["step"] * sev if is_(V["extra"]) else 0)
    return sig


def features(sig):
    return dict(sig)


def detect(sig, base, kind="thermodynamic"):
    V = VALVES[kind]
    dduty = sig["duty"] - base["duty"]
    dfloor = sig["floor"] - base["floor"]
    h = {"floor": 1 - 0.3 * dfloor / 6, "duty": 1 - 0.3 * abs(dduty) / 0.15, "sub": 1 - 0.3 * (sig["sub"] - base["sub"]) / 6,
         "bp": 1 - 0.3 * (sig["bp"] - base["bp"]) / 10}
    if "back_pressure" in V["drop"]:
        h.pop("bp")
    if V["extra"]:
        E = EXTRA[V["extra"]]
        ch = sig[E["feat"]] - base[E["feat"]]
        h[E["feat"]] = 1 - 0.3 * (-ch if E["mode"] == "drop" else ch) / E["alert"]
    h = {k: float(np.clip(v, 0, 1)) for k, v in h.items()}
    health = min(h.values())
    fault = "none"
    if health < 0.7:
        if V["extra"] and h[EXTRA[V["extra"]]["feat"]] < 0.7:
            E = EXTRA[V["extra"]]
            ch = sig[E["feat"]] - base[E["feat"]]
            fault = E["text"].format(-ch if E["mode"] == "drop" else ch)
        elif h.get("bp", 1) < 0.7:
            fault = f"back pressure high (return line {sig['bp']:.0f} % of inlet): trap backs up - check return line, flash vessel, check valves"
        elif h["sub"] < 0.7:
            if dduty / 0.04 + dfloor / 1.5 < SPLIT:                    # quieter and discharging less: nothing gets through
                fault = f"blocked (inlet {sig['sub']:.0f} K below saturation, trap quiet): failed closed or strainer blocked - water hammer risk; clean or replace"
                if sig["sub"] - base["sub"] < 1.5 * 6:             # safety (water hammer): alert = 6 K subcooling rise
                    fault += " (near the alert: repeat the inlet temperature reading at once to confirm)"
            else:
                fault = f"undersized or overloaded (inlet {sig['sub']:.0f} K below saturation, discharging continuously): check load and trap capacity"
        elif h["floor"] < 0.7:
            if dduty > 0.15 or "leaking" in V["drop"]:
                fault = f"blow-through (steam passing {dfloor:+.0f} dB, discharging {sig['duty']:.0%} of the time): failed open - replace, steam is lost"
            else:
                fault = f"leaking (steam between discharges {dfloor:+.0f} dB): seat wear - plan repair at next survey"
        elif h["duty"] < 0.7:
            clean = dfloor < 3 and sig["bp"] - base["bp"] < 5 and sig["sub"] - base["sub"] > 2   # no hiss, no back pressure, inlet cooling
            if dduty > 0 and DUTY_UNCLEAR and not (CLEAN_UNDERSIZED and clean):
                fault = f"unclear: trap discharging more than normal ({sig['duty']:.0%} of the time) - survey with ultrasound and temperature: blow-through, overload or back pressure"
            elif dduty > 0:
                fault = f"undersized or overloaded (discharging {sig['duty']:.0%} of the time): trap near capacity - check load"
            else:
                fault = f"blocked (discharging only {sig['duty']:.0%} of the time): partly blocked - clean strainer"
                if -dduty < 1.5 * 0.15:                            # safety (water hammer): alert = 0.15 duty drop
                    fault += " (near the alert: repeat the ultrasound survey at once to confirm)"
        else:
            fault = "unclear: analyst review"
    return dict(health=round(health, 2), fault=fault, worst=min(h, key=h.get))


def baseline(n=5, kind="thermodynamic"):
    runs = [features(simulate("healthy", seed=s, kind=kind)) for s in range(n)]
    return {k: float(np.mean([x[k] for x in runs])) for k in runs[0]}


WANT = {"healthy": "none", "blow_through": "blow-through", "leaking": "leaking", "blocked": "blocked",
        "back_pressure": "back pressure", "undersized": "undersized"}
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
