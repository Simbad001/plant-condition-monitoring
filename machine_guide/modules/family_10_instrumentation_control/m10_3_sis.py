"""Machine 10.3 - Safety instrumented system (example base: process SIS with a certified safety PLC, 2oo3 pressure
transmitters, 1oo2 shutdown valves with solenoids and partial stroke testing, SIL 2 target, low-demand mode;
no specific make assumed).
Transmitters: see 10.1.  PLC / DCS hardware: see 10.2.  Shutdown and on/off valves: see 6.3.  Relief valves: see 6.4.

Feature-level simulation with noise (SIS diagnostics, event log and maintenance system, averaged per month; example values):
  ptage   time since the last proof test above plan (%) - proof test overdue, PFD rising
  pst     partial stroke test stroke time rise (%) - final element sticking
  dev     largest deviation between redundant transmitters (% of span) - sensor drift, voting discrepancy
  sol     solenoid response / coil current deviation (%) - solenoid fault
  diag    logic solver diagnostic alarms per month
  spur    spurious trip rate rise (per year)
  byp     bypass / override hours per month above the allowed time
  dem     demand rate rise above the design assumption (per year)
  leak    tight shut-off (seat leak) test result rise (% of the allowed leak rate) - final element does not isolate
Faults: proof test overdue, final element sticking, sensor deviation, solenoid fault, logic solver fault, spurious trips,
bypass overuse, demand rate high, seat leakage (added 27 Dec, audit A7).
detect() also returns 'also': the other checks below their alert, so a second safety problem is not hidden by the first.
SIS types (VALVES): process SIS (base), burner management system (flame scanner), HIPPS (closing time),
machinery safety per EN ISO 13849 (safety relay feedback; no partial stroke), fire and gas system (gas detector drift;
no partial stroke).
Fault keys avoid the word "valve" (the re-check harness reserves it).  All values are *example* values.
EVERYTHING here is safety-related: no alert is raised to hide scatter; near an alert the message asks for a retest.
This monitoring SUPPORTS but NEVER REPLACES the proof tests and management of change required by IEC 61511 / IEC 61508
(EN ISO 13849 / IEC 62061 for machines).  Simbad has no rules here.
The SIL of a safety function comes from the WHOLE function (sensor + logic solver + final element PFD, plus hardware
fault tolerance and systematic capability) - never from one subsystem.  The machinery type is high/continuous demand:
it is rated by PL / PFHd (per hour), so its messages speak of PL / PFHd, not of a proof-test PFD.
Safety-related alerts (not raised to hide scatter; near-alert retest note where applicable): all of them.

Run:  python -I m10_3_sis.py
"""
import numpy as np

FAULTS = ["healthy", "proof_test_overdue", "final_element_sticking", "sensor_deviation", "solenoid_fault",
          "logic_solver_fault", "spurious_trips", "bypass_overuse", "demand_rate_high", "seat_leakage"]
BASE_FAULTS = FAULTS[1:]
VALVES = {
    "process_sis": dict(extra=None, drop=[]),
    "bms":         dict(extra="flame_scanner", drop=[]),                                  # burner management system
    "hipps":       dict(extra="hipps_closing", drop=[]),                                  # high-integrity pressure protection
    "machinery":   dict(extra="safety_relay", drop=["final_element_sticking", "seat_leakage"]),           # EN ISO 13849, e-stops, guards
    "fire_gas":    dict(extra="detector_drift", drop=["final_element_sticking", "seat_leakage"]),         # F&G detectors, alarms, deluge
}
EXTRA = {
    "flame_scanner":  dict(feat="flame", mode="drop", alert=10.0, step=50.0, name="flame scanner fault",
                           text="flame scanner fault (flame signal {:.0f} % down): clean the sight glass, check the scanner and cooling air - retest the flame-failure trip"),
    "hipps_closing":  dict(feat="close", mode="add", alert=5.0, step=30.0, name="HIPPS closing time rise",
                           text="HIPPS closing time rise ({:+.0f} % slower full stroke): the response time may exceed the process safety time - full stroke test at once"),
    "safety_relay":   dict(feat="relay", mode="add", alert=1.0, step=6.0, name="safety relay feedback fault",
                           text="safety relay feedback fault ({:+.1f} feedback discrepancies per month): check contactor feedback loops for welded contacts - replace before reset"),
    "detector_drift": dict(feat="drift", mode="add", alert=3.0, step=15.0, name="gas detector drift",
                           text="gas detector drift ({:+.1f} % LEL zero/span shift): bump test and recalibrate the detector"),
}
ALERT = dict(ptage=10.0, pst=10.0, dev=0.5, sol=10.0, diag=1.5, spur=0.6, byp=5.0, dem=0.5, leak=20.0)
RETEST = 1.5     # near-alert retest note below this many alerts (no alert is raised: all safety-related)


def simulate(fault="healthy", sev=1.0, seed=0, kind="process_sis"):
    rng = np.random.default_rng(seed)
    V = VALVES[kind]
    is_ = lambda f: fault == f
    ptage = rng.normal(0, 1.0) + (100 * sev if is_("proof_test_overdue") else 0)
    pst = rng.normal(0, 2.0) + (60 * sev if is_("final_element_sticking") else 5 * sev if is_("solenoid_fault") else 0)
    dev = abs(rng.normal(0, 0.1)) + (3 * sev if is_("sensor_deviation") else 0)
    sol = rng.normal(0, 2.0) + (40 * sev if is_("solenoid_fault") else 0)
    diag = abs(rng.normal(0, 0.3)) + (8 * sev if is_("logic_solver_fault") else 0)
    spur = abs(rng.normal(0, 0.15)) + (3 * sev if is_("spurious_trips") else 0)
    byp = abs(rng.normal(0, 1.0)) + (40 * sev if is_("bypass_overuse") else 0)
    dem = abs(rng.normal(0, 0.1)) + (3 * sev if is_("demand_rate_high") else 0)
    sig = dict(ptage=ptage, pst=pst, dev=dev, sol=sol, diag=diag, spur=spur, byp=byp, dem=dem)
    if V["extra"]:                                                 # drawn last: base results unchanged
        E = EXTRA[V["extra"]]
        sgn = -1 if E["mode"] == "drop" else 1
        sig[E["feat"]] = rng.normal(0, E["alert"] / 4) + (sgn * E["step"] * sev if is_(V["extra"]) else 0)
    sig["leak"] = abs(rng.normal(0, 4.0)) + (150 * sev if is_("seat_leakage") else 0)   # drawn after all others
    return sig


def features(sig):
    return dict(sig)


def detect(sig, base, kind="process_sis"):
    V = VALVES[kind]
    ch = lambda k: sig[k] - base[k]
    h = {k: 1 - 0.3 * ch(k) / a for k, a in ALERT.items()}
    off = {"proof_test_overdue": "ptage", "final_element_sticking": "pst", "sensor_deviation": "dev",
           "solenoid_fault": "sol", "logic_solver_fault": "diag", "spurious_trips": "spur", "bypass_overuse": "byp",
           "demand_rate_high": "dem", "seat_leakage": "leak"}
    for f in V["drop"]:
        h.pop(off[f], None)
    if V["extra"]:
        E = EXTRA[V["extra"]]
        c = ch(E["feat"])
        h[E["feat"]] = 1 - 0.3 * (-c if E["mode"] == "drop" else c) / E["alert"]
    h = {k: float(np.clip(v, 0, 1)) for k, v in h.items()}
    health = min(h.values())
    g = lambda k: h.get(k, 1.0)
    near = lambda k, a: " (near the alert: repeat the check at once to confirm)" if ch(k) < RETEST * a else ""
    mach = kind == "machinery"
    fault = "none"
    if health < 0.7:
        if V["extra"] and h[EXTRA[V["extra"]]["feat"]] < 0.7:
            E = EXTRA[V["extra"]]
            c = ch(E["feat"])
            v = -c if E["mode"] == "drop" else c
            fault = E["text"].format(v) + (" (near the alert: repeat the check at once to confirm)" if v < RETEST * E["alert"] else "")
        elif g("diag") < 0.7:
            fault = f"logic solver fault ({ch('diag'):+.1f} diagnostic alarms per month): read the safety PLC diagnostics, exchange the module per maker - check the safe state{near('diag', ALERT['diag'])}"
        elif g("sol") < 0.7:
            pstx = f", partial stroke {ch('pst'):+.0f} %" if "pst" in h else ""
            fault = f"solenoid fault (solenoid response {ch('sol'):+.0f} % off{pstx}): exchange the solenoid, then full stroke test{near('sol', ALERT['sol'])}"
        elif g("pst") < 0.7:
            fault = f"final element sticking (partial stroke {ch('pst'):+.0f} % slower): full stroke test, service the actuator and seat{near('pst', ALERT['pst'])}"
        elif g("leak") < 0.7:
            fault = f"seat leakage (tight shut-off test {ch('leak'):+.0f} % of the allowed leak rate): the final element may not isolate - repair or exchange the seat, repeat the tight shut-off test{near('leak', ALERT['leak'])}"
        elif g("dev") < 0.7:
            fault = f"sensor deviation (redundant transmitters {ch('dev'):+.1f} % of span apart): calibrate the odd one out (10.1) - voting is degraded{near('dev', ALERT['dev'])}"
        elif g("byp") < 0.7:
            fault = f"bypass overuse ({ch('byp'):+.0f} h per month above the allowed bypass time): remove the bypass or apply compensating measures and permit review{near('byp', ALERT['byp'])}"
        elif g("ptage") < 0.7:
            fault = f"proof test overdue ({ch('ptage'):+.0f} % past the planned interval): {'the PL / PFHd rating assumes this test interval - test the e-stops, guards and interlocks now' if mach else 'the PFD is above its design value - schedule the proof test now'}{near('ptage', ALERT['ptage'])}"
        elif g("dem") < 0.7:
            fault = f"demand rate high ({ch('dem'):+.1f} demands per year above design): {'check the PL / PFHd rating (high-demand mode) and why demands rose' if mach else 'the SIL calculation is no longer valid - review the hazard study and process control'}{near('dem', ALERT['dem'])}"
        elif g("spur") < 0.7:
            fault = f"spurious trips ({ch('spur'):+.1f} trips per year above normal): find the cause (sensor, solenoid, wiring) - spurious trips tempt people to bypass{near('spur', ALERT['spur'])}"
        else:
            fault = "unclear: analyst review"
    first = min(h, key=h.get)
    label = {v: WANT[k] for k, v in off.items()}
    if V["extra"]:
        label[EXTRA[V["extra"]]["feat"]] = EXTRA[V["extra"]]["name"]
    also = [label[k] for k in sorted(h, key=h.get) if h[k] < 0.7 and label[k] not in fault] if fault != "none" else []
    return dict(health=round(health, 2), fault=fault, worst=first, also=also)


def baseline(n=5, kind="process_sis"):
    runs = [features(simulate("healthy", seed=s, kind=kind)) for s in range(n)]
    return {k: float(np.mean([x[k] for x in runs])) for k in runs[0]}


WANT = {"healthy": "none", "proof_test_overdue": "proof test overdue", "final_element_sticking": "final element sticking",
        "sensor_deviation": "sensor deviation", "solenoid_fault": "solenoid fault", "logic_solver_fault": "logic solver fault",
        "spurious_trips": "spurious trips", "bypass_overuse": "bypass overuse", "demand_rate_high": "demand rate high", "seat_leakage": "seat leakage"}
WANT_ALL = dict(WANT, **{k: v["name"] for k, v in EXTRA.items()})


def faults_for(kind):
    V = VALVES[kind]
    return ["healthy"] + [f for f in BASE_FAULTS if f not in V["drop"]] + ([V["extra"]] if V["extra"] else [])


if __name__ == "__main__":
    base = baseline()
    cases = [("healthy", 1)] + [(f, s) for f in FAULTS[1:] for s in (0.3, 1.0)]
    ok = miss = 0; hok = False   # named faults, mild faults missed, healthy case clean
    print(f"{'true condition':<24}{'sev':>4}  {'health':>6}  {'worst':<6} detected")
    for f, s in cases:
        r = detect(features(simulate(f, s, seed=99)), base)
        print(f"{f:<24}{s:>4}  {r['health']:>6}  {r['worst']:<6} {r['fault']}")
        good = bool(WANT[f] in r["fault"])
        if f == "healthy":
            hok = good
        else:
            ok += good; miss += (not good) and s < 0.5 and r["fault"] == "none"
    print(f"\nnamed {ok} of {len(cases) - 1} faults; {miss} mild faults still rated healthy; healthy case {'rated healthy' if hok else 'FALSE ALARM'}")
    E = [k for k, v in EXTRA.items() if WANT_ALL[k] not in v["text"]]
    print("type names missing from their messages:", E or "none")
