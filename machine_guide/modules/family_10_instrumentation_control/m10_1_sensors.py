"""Machine 10.1 - Sensors and transmitters (example base: 4-20 mA HART pressure / differential pressure transmitter,
range 0-16 bar, with impulse lines, one of a redundant pair or checked against a process model; no specific make assumed).
PLC / DCS inputs: see 10.2.  Safety transmitters and 2oo3 voting: see 10.3.  Condition-monitoring sensors on machines:
type "vibration_sensor" below.

Feature-level simulation with noise (asset management system reading HART diagnostics plus signal statistics in the
DCS historian, averaged per day; example values):
  drift   deviation from the redundant sensor or process model (% of span) - calibration drift
  stuck   drop of normal signal variance (%) - frozen / stuck signal
  noise   noise level rise (% of span, rms) - grounding, shield or EMI problem
  loop    out-of-range events per day (below 3.8 mA or above 20.5 mA) - wiring open or short
  resp    response time rise (s) - plugged impulse line, damping set wrong
  hart    device diagnostic flags per day (HART / fieldbus status) - electronics fault
  temp    electronics housing temperature rise (K) - sun, heat tracing or process heat
  spikes  spikes per hour - intermittent contact (loose terminal, wet junction box)
Faults: calibration drift, stuck signal, noisy signal, wiring fault, impulse line plugging, electronics fault, housing
overtemperature, intermittent contact.
Sensor types (VALVES): pressure / DP transmitter (base), temperature RTD / thermocouple (sensor insulation), magnetic
flowmeter (electrode coating), radar level (antenna build-up), condition-monitoring vibration sensor (bias voltage;
no HART).  Impulse line checks are dropped where there are no impulse lines.
Fault keys avoid the word "valve" (the re-check harness reserves it).  All values are *example* values.
Transmitters that feed a safety function follow 10.3 (IEC 61511): there a sensor fault is a safety fault.  Simbad has
no rules here.

Run:  python -I m10_1_sensors.py
"""
import numpy as np

FAULTS = ["healthy", "calibration_drift", "stuck_signal", "noisy_signal", "wiring_fault", "impulse_plugging",
          "electronics_fault", "housing_overtemp", "intermittent_contact"]
BASE_FAULTS = FAULTS[1:]
VALVES = {
    "pressure_dp":      dict(extra=None, drop=[]),
    "temperature":      dict(extra="sensor_insulation", drop=["impulse_plugging"]),            # RTD / thermocouple in thermowell
    "flow_mag":         dict(extra="electrode_coating", drop=["impulse_plugging"]),            # magnetic flowmeter
    "radar_level":      dict(extra="antenna_buildup", drop=["impulse_plugging"]),              # non-contact radar
    "vibration_sensor": dict(extra="bias_shift", drop=["impulse_plugging", "electronics_fault"]),  # IEPE accelerometer, no HART
}
EXTRA = {
    "sensor_insulation": dict(feat="ins", mode="drop", alert=30.0, step=80.0, name="sensor insulation loss",
                              text="sensor insulation loss (insulation resistance {:.0f} % down): moisture in the RTD or thermocouple - reading is low, exchange the insert"),
    "electrode_coating": dict(feat="elec", mode="add", alert=15.0, step=60.0, name="electrode coating",
                              text="electrode coating (electrode impedance {:+.0f} %): clean the electrodes, check for deposits - flow reading becomes unstable"),
    "antenna_buildup":   dict(feat="echo", mode="drop", alert=3.0, step=15.0, name="antenna build-up",
                              text="antenna build-up (echo amplitude {:.0f} dB down): clean the antenna, check for condensation - level can lock onto a false echo"),
    "bias_shift":        dict(feat="bias", mode="add", alert=0.5, step=3.0, name="sensor bias shift",
                              text="sensor bias shift (bias voltage {:+.1f} V): check cable, connector and the sensor mounting - vibration readings are not valid"),
}
RANK_TEMP = 1      # drift vs housing temperature: the worse one names the fault (heat makes transmitters drift); 27 Dec wide sweep: off 5 wrong (strong overtemp read as drift), on 0
ALERT = dict(drift=0.5, stuck=50.0, noise=0.1, loop=2.0, resp=0.5, hart=1.0, temp=5.0, spikes=3.0)


def simulate(fault="healthy", sev=1.0, seed=0, kind="pressure_dp"):
    rng = np.random.default_rng(seed)
    V = VALVES[kind]
    is_ = lambda f: fault == f
    drift = rng.normal(0, 0.1) + (3 * sev if is_("calibration_drift") else 0.3 * sev if is_("housing_overtemp") else 0)
    stuck = rng.normal(0, 8.0) + (100 * sev if is_("stuck_signal") else 30 * sev if is_("impulse_plugging") else 0)
    noise = abs(rng.normal(0, 0.02)) + (0.5 * sev if is_("noisy_signal") else 0.03 * sev if is_("intermittent_contact") else 0)
    loop = abs(rng.normal(0, 0.3)) + (10 * sev if is_("wiring_fault") else 0)
    resp = rng.normal(0, 0.1) + (3 * sev if is_("impulse_plugging") else 0)
    hart = abs(rng.normal(0, 0.2)) + (6 * sev if is_("electronics_fault") else 0)
    temp = rng.normal(0, 1.0) + (20 * sev if is_("housing_overtemp") else 0)
    spikes = abs(rng.normal(0, 0.5)) + (20 * sev if is_("intermittent_contact") else 1 * sev if is_("wiring_fault") else 0)
    sig = dict(drift=drift, stuck=stuck, noise=noise, loop=loop, resp=resp, hart=hart, temp=temp, spikes=spikes)
    if V["extra"]:                                                 # drawn last: base results unchanged
        E = EXTRA[V["extra"]]
        sgn = -1 if E["mode"] == "drop" else 1
        sig[E["feat"]] = rng.normal(0, E["alert"] / 4) + (sgn * E["step"] * sev if is_(V["extra"]) else 0)
    return sig


def features(sig):
    return dict(sig)


def detect(sig, base, kind="pressure_dp"):
    V = VALVES[kind]
    ch = lambda k: sig[k] - base[k]
    h = {k: 1 - 0.3 * ch(k) / a for k, a in ALERT.items()}
    off = {"impulse_plugging": "resp", "electronics_fault": "hart"}
    for f in V["drop"]:
        h.pop(off[f], None)
    if V["extra"]:
        E = EXTRA[V["extra"]]
        c = ch(E["feat"])
        h[E["feat"]] = 1 - 0.3 * (-c if E["mode"] == "drop" else c) / E["alert"]
    h = {k: float(np.clip(v, 0, 1)) for k, v in h.items()}
    health = min(h.values())
    g = lambda k: h.get(k, 1.0)
    fault = "none"
    if health < 0.7:
        if V["extra"] and h[EXTRA[V["extra"]]["feat"]] < 0.7:
            E = EXTRA[V["extra"]]
            c = ch(E["feat"])
            fault = E["text"].format(-c if E["mode"] == "drop" else c)
        elif g("loop") < 0.7:
            fault = f"wiring fault ({ch('loop'):+.0f} out-of-range events per day): check loop wiring, terminals and the barrier for open or short circuit"
        elif g("hart") < 0.7:
            fault = f"electronics fault ({ch('hart'):+.0f} device diagnostic flags per day): read the device status, plan exchange of the transmitter electronics"
        elif g("spikes") < 0.7:
            fault = f"intermittent contact ({ch('spikes'):+.0f} spikes per hour): check terminals and junction boxes for looseness and water"
        elif g("resp") < 0.7:
            fault = f"impulse line plugging (response time {ch('resp'):+.1f} s slower): blow down the impulse lines, check heat tracing"
        elif g("stuck") < 0.7:
            fault = f"stuck signal (normal variation {ch('stuck'):.0f} % lower): the reading is frozen - check the sensor, the input card and any forced value"
        elif g("noise") < 0.7:
            fault = f"noisy signal (noise {ch('noise'):+.2f} % of span): check shield grounding at one end, cable routing near power cables"
        elif g("drift") < 0.7 and not (RANK_TEMP and g("temp") < g("drift")):
            fault = f"calibration drift ({ch('drift'):+.1f} % of span against the redundant sensor or model): calibrate - check which of the pair has drifted"
        elif g("temp") < 0.7:
            fault = f"housing overtemperature (electronics {ch('temp'):+.0f} K hotter): add a sun shield, check heat tracing and distance from hot process"
        else:
            fault = "unclear: analyst review"
    return dict(health=round(health, 2), fault=fault, worst=min(h, key=h.get))


def baseline(n=5, kind="pressure_dp"):
    runs = [features(simulate("healthy", seed=s, kind=kind)) for s in range(n)]
    return {k: float(np.mean([x[k] for x in runs])) for k in runs[0]}


WANT = {"healthy": "none", "calibration_drift": "calibration drift", "stuck_signal": "stuck signal",
        "noisy_signal": "noisy signal", "wiring_fault": "wiring fault", "impulse_plugging": "impulse line plugging",
        "electronics_fault": "electronics fault", "housing_overtemp": "housing overtemperature",
        "intermittent_contact": "intermittent contact"}
WANT_ALL = dict(WANT, **{k: v["name"] for k, v in EXTRA.items()})


def faults_for(kind):
    V = VALVES[kind]
    return ["healthy"] + [f for f in BASE_FAULTS if f not in V["drop"]] + ([V["extra"]] if V["extra"] else [])


if __name__ == "__main__":
    base = baseline()
    cases = [("healthy", 1)] + [(f, s) for f in FAULTS[1:] for s in (0.3, 1.0)]
    ok = 0
    print(f"{'true condition':<22}{'sev':>4}  {'health':>6}  {'worst':<6} detected")
    for f, s in cases:
        r = detect(features(simulate(f, s, seed=99)), base)
        print(f"{f:<22}{s:>4}  {r['health']:>6}  {r['worst']:<6} {r['fault']}")
        ok += WANT[f] in r["fault"] or (s < 0.5 and r["fault"] == "none")
    print(f"\n{ok}/{len(cases)} cases named correctly (a mild fault still rated healthy counts as correct)")
    E = [k for k, v in EXTRA.items() if WANT_ALL[k] not in v["text"]]
    print("type names missing from their messages:", E or "none")
