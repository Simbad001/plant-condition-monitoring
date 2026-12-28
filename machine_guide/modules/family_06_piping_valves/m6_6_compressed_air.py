"""Machine 6.6 - Compressed-air network (example base: plant network at 7 bar(g), 3 screw compressors (see 1.6) with
a master controller, refrigerant dryer (+3 degC pressure dew point), filters, zero-loss drains, ring main; average
demand 20 m3/min free air; flow meter, pressure at the far end, dew point and oil sensors, energy meter).

Feature-level simulation with noise (compressed-air energy monitoring):
  base    flow when production stops (nights, weekends) as % of average demand - leaks
  dp      pressure drop compressor room to far end at full load (bar) - filter / dryer / pipe restriction
  dew     pressure dew point after the dryer (degC above baseline)
  wet     liquid-water detector signal at low points / drains (-)
  spec    specific power, kW per m3/min of free air delivered
  phead   header pressure above the pressure the users need (bar) - set point too high
  oil     residual oil after the filters (mg/m3, ISO 8573-1)
Faults: leaks, restriction, dryer fault, drain failure, poor control (unloaded running, bad sequencing), pressure set
too high, oil carry-over.
Network types (VALVES): refrigerant dryer (base), desiccant dryer, breathing air, workshop without dryer.
Fault keys avoid the word "valve" (the re-check harness reserves it).  All values are *example* values.
Safety-related alerts (not raised to hide scatter; near-alert retest note added): oil carry-over (where air is breathed or near oxygen)
Simbad has no rules here; these follow compressed-air practice (ISO 11011 energy assessment, ISO 8573-1 air quality).

Run:  python -I m6_6_compressed_air.py
"""
import numpy as np

FAULTS = ["healthy", "leaks", "restriction", "dryer_fault", "drain_failure", "poor_control", "pressure_high", "oil_carryover"]
BASE_FAULTS = FAULTS[1:]
VALVES = {
    "refrigerant":  dict(extra=None, drop=[]),
    "desiccant":    dict(extra="purge_loss", drop=[]),                       # heatless desiccant dryer, -40 degC dew point
    "breathing":    dict(extra="co_in_air", drop=[]),                        # breathing air: CO and oil limits (EN 12021)
    "workshop":     dict(extra=None, drop=["dryer_fault", "oil_carryover"]), # piston compressor, no dryer, no oil spec
}
EXTRA = {
    "purge_loss": dict(feat="purge", mode="pct", alert=20.0, step=80.0, name="purge loss",
                       text="desiccant dryer purge loss ({:+.0f} % purge air): switching valve or purge control fault - check cycle and dew point control"),
    "co_in_air":  dict(feat="co", mode="add", alert=2.0, step=10.0, name="carbon monoxide in breathing air",
                       text="carbon monoxide in breathing air ({:+.1f} ppm): compressor intake or overheating - stop supply to masks, check intake and oil"),
}


def simulate(fault="healthy", sev=1.0, seed=0, kind="refrigerant"):
    rng = np.random.default_rng(seed)
    V = VALVES[kind]
    is_ = lambda f: fault == f
    base = 10 + rng.normal(0, 1.5) + (25 * sev if is_("leaks") else 0)
    dp = 0.4 + rng.normal(0, 0.05) + (0.8 * sev if is_("restriction") else 0)
    dew = rng.normal(0, 0.7) + (12 * sev if is_("dryer_fault") else 1 * sev if is_("drain_failure") else 0)
    wet = abs(rng.normal(0, 0.25)) + (4 * sev if is_("drain_failure") else 0)
    spec = 6.5 + rng.normal(0, 0.15) + (1.5 * sev if is_("poor_control") else 0)
    phead = 0.5 + rng.normal(0, 0.05) + (1.0 * sev if is_("pressure_high") else 0)
    oil = 0.02 * np.exp(rng.normal(0, 0.2)) + (0.5 * sev if is_("oil_carryover") else 0)
    sig = dict(base=base, dp=dp, dew=dew, wet=wet, spec=spec, phead=phead, oil=oil)
    if V["extra"]:                                                 # drawn last: base results unchanged
        E = EXTRA[V["extra"]]
        sig[E["feat"]] = rng.normal(0, E["alert"] / 4) + (E["step"] * sev if is_(V["extra"]) else 0)
    return sig


def features(sig):
    return dict(sig)


def detect(sig, base, kind="refrigerant"):
    V = VALVES[kind]
    ch = lambda k: sig[k] - base[k]
    h = {"base": 1 - 0.3 * ch("base") / 6, "dp": 1 - 0.3 * ch("dp") / 0.2, "dew": 1 - 0.3 * ch("dew") / 3,
         "wet": 1 - 0.3 * ch("wet") / 1.0, "spec": 1 - 0.3 * ch("spec") / 0.6, "phead": 1 - 0.3 * ch("phead") / 0.3,
         "oil": 1 - 0.3 * ch("oil") / 0.05}
    off = {"dryer_fault": "dew", "oil_carryover": "oil"}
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
        elif h.get("oil", 1) < 0.7:
            fault = f"oil carry-over ({sig['oil']:.2f} mg/m3 after filters): change coalescing filter, check compressor separator"
            if ch("oil") < 1.5 * 0.05:                             # safety (breathing air, oxygen): alert = 0.05 mg/m3
                fault += " (near the alert: repeat the oil content test at once to confirm)"
        elif h.get("dew", 1) < 0.7:
            fault = f"dryer fault (pressure dew point {ch('dew'):+.0f} K): check refrigerant circuit / desiccant, inlet temperature, bypass"
        elif h["wet"] < 0.7:
            fault = f"drain failure (liquid water at low points, signal {sig['wet']:.1f}): check zero-loss drains and their alarms"
        elif h["dp"] < 0.7:
            fault = f"restriction (pressure drop {sig['dp']:.2f} bar to the far end): change filter elements, check dryer and pipe size"
        elif h["phead"] < 0.7:
            fault = f"pressure set too high ({sig['phead']:.1f} bar above need): lower the set point - about 7 % energy per bar"
        elif h["base"] < 0.7:
            fault = f"leaks (flow at no production {sig['base']:.0f} % of demand): ultrasonic leak survey, tag and repair"
        elif h["spec"] < 0.7:
            fault = f"poor control (specific power {sig['spec']:.1f} kW per m3/min): unloaded running or bad sequencing - check master controller"
        else:
            fault = "unclear: analyst review"
    return dict(health=round(health, 2), fault=fault, worst=min(h, key=h.get))


def baseline(n=5, kind="refrigerant"):
    runs = [features(simulate("healthy", seed=s, kind=kind)) for s in range(n)]
    return {k: float(np.mean([x[k] for x in runs])) for k in runs[0]}


WANT = {"healthy": "none", "leaks": "leaks", "restriction": "restriction", "dryer_fault": "dryer fault",
        "drain_failure": "drain failure", "poor_control": "poor control", "pressure_high": "pressure set too high",
        "oil_carryover": "oil carry-over"}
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
