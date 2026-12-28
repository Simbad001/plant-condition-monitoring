"""Machine 2.2 - medium-voltage induction motor (6.6 kV, 1.5 MW, 2 poles, sleeve bearings, air-to-water cooler).

Simulates online partial discharge per phase, six stator RTDs and the cooler's cold-air temperature,
1x shaft vibration vectors cold and hot (thermal bow), a proximity probe (oil whirl), stator
current sidebands (rotor bars), frame vibration at 2x line frequency (with 0.05 Hz resolution, to
separate it from 2x running speed on a 2-pole machine) and shaft grounding current. Then detects
the fault. All values are *example* values.
Safety-related alerts (not raised to hide scatter; near-alert retest note added): partial discharge (local and contamination), stator hot spot

Run:  python -I m2_2_mv_motor.py
"""
import numpy as np

F_LINE = 50.0
N = 2985.0
FR = N / 60                         # 49.75 Hz
S = (3000 - N) / 3000               # 0.005
FS, DUR = 1024, 20.0                # current and frame records: 0.05 Hz resolution
FAULTS = ["healthy", "pd_local", "pd_contamination", "cooler_fouling", "hotspot", "thermal_bow",
          "oil_whirl", "broken_bar", "stator_2lf", "bearing_insulation"]


def db(x):
    return 20 * np.log10(max(x, 1e-12))


def simulate(fault="healthy", sev=1.0, seed=0):
    rng = np.random.default_rng(seed)
    pd = 100 * (1 + rng.normal(0, 0.08, 3))                         # mV peak PD (Qm) per phase
    if fault == "pd_local":
        pd[1] *= 1 + 4 * sev
    if fault == "pd_contamination":
        pd *= 1 + 2.5 * sev
    cold_air = 35 + rng.normal(0, 0.4) + (12 * sev if fault == "cooler_fouling" else 0)
    rtd = 95 + rng.normal(0, 1.0, 6) + (cold_air - 35)
    if fault == "hotspot":
        rtd[3] += 15 * sev
    # 1x vectors (um p-p) cold and hot
    v_cold = 20 * np.exp(1j * rng.uniform(0, 6.28))
    bow = 4 * np.exp(1j * rng.uniform(0, 6.28)) + (25 * sev * np.exp(1j * 1.0) if fault == "thermal_bow" else 0)
    v_hot = v_cold + bow + rng.normal(0, 1, 2) @ np.array([1, 1j])
    t = np.arange(int(FS * DUR)) / FS
    # proximity probe X (um): 1x, small 2x, oil whirl at 0.44x
    w = 1.0 + (12 * sev if fault == "oil_whirl" else 0)
    px = (abs(v_hot) / 2 * np.sin(2 * np.pi * FR * t) + 2 * np.sin(2 * np.pi * 2 * FR * t) +
          w * np.sin(2 * np.pi * 0.44 * FR * t + rng.uniform(0, 6)) + rng.normal(0, 0.5, t.size))
    babbitt = 75 + rng.normal(0, 0.8) + (6 * sev if fault == "oil_whirl" else 0)
    # stator current (per unit) with rotor bar sidebands at f(1 +/- 2s)
    brb = 10 ** ((-60 + (24 * sev if fault == "broken_bar" else 0)) / 20)
    i = (np.sin(2 * np.pi * F_LINE * t) + brb * (np.sin(2 * np.pi * F_LINE * (1 - 2 * S) * t) +
                                                np.sin(2 * np.pi * F_LINE * (1 + 2 * S) * t + 1))
         + rng.normal(0, 10 ** (-72 / 20), t.size))
    # frame vibration (mm/s): 2x running speed 99.5 Hz and 2x line 100 Hz, 0.5 Hz apart
    l2 = 0.4 * (1 + 3 * sev if fault == "stator_2lf" else 1)
    fv = (1.0 * np.sin(2 * np.pi * FR * t) + 0.3 * np.sin(2 * np.pi * 2 * FR * t) +
          l2 * np.sin(2 * np.pi * 2 * F_LINE * t + rng.uniform(0, 6)) + rng.normal(0, 0.1, t.size))
    shaft_mA = 5 * (1 + rng.normal(0, 0.1)) * (1 + 10 * sev if fault == "bearing_insulation" else 1)
    return dict(pd=pd, cold_air=cold_air, rtd=rtd, v_cold=v_cold, v_hot=v_hot, px=px, babbitt=babbitt,
                i=i, fv=fv, shaft_mA=shaft_mA)


def spec(x):
    X = np.abs(np.fft.rfft(x * np.hanning(x.size))) * 4 / x.size
    return np.fft.rfftfreq(x.size, 1 / FS), X


def amp(f, X, f0, w):
    return float(X[np.abs(f - f0) < w].max())


def features(sig):
    f, P = spec(sig["px"])
    whirl = float(P[(f > 0.38 * FR) & (f < 0.49 * FR)].max())
    _, I = spec(sig["i"])
    sb = max(amp(f, I, F_LINE * (1 - 2 * S), 0.06), amp(f, I, F_LINE * (1 + 2 * S), 0.06))
    _, V = spec(sig["fv"])
    rtd = sig["rtd"]
    return dict(pd_max=float(sig["pd"].max()), pd_min=float(sig["pd"].min()), cold_air=sig["cold_air"],
                rtd_mean=float(rtd.mean()), rtd_spread=float(rtd.max() - np.median(rtd)),
                bow=float(abs(sig["v_hot"] - sig["v_cold"])), whirl=whirl, babbitt=sig["babbitt"],
                brb_db=db(amp(f, I, F_LINE, 0.06)) - db(sb), l2=amp(f, V, 2 * F_LINE, 0.12),
                x2=amp(f, V, 2 * FR, 0.12), shaft=sig["shaft_mA"])


def detect(sig, base):
    r_pdmax = sig["pd_max"] / base["pd_max"]
    r_pdmin = sig["pd_min"] / base["pd_min"]
    r = {k: sig[k] / max(base[k], 1e-9) for k in ("whirl", "l2", "shaft")}
    d_air = sig["cold_air"] - base["cold_air"]
    d_spread = sig["rtd_spread"] - base["rtd_spread"]
    d_bow = sig["bow"] - base["bow"]
    d_brb = base["brb_db"] - sig["brb_db"]
    h = {"pd": 1 - (r_pdmax - 1) / 3.33, "air": 1 - d_air / 15, "spread": 1 - d_spread / 15,
         "bow": 1 - d_bow / 20, "whirl": 1 - (r["whirl"] - 1) / 5, "brb": 1 - d_brb / 20,
         "l2": 1 - (r["l2"] - 1) / 3, "shaft": 1 - (r["shaft"] - 1) / 5}
    h = {k: float(np.clip(v, 0, 1)) for k, v in h.items()}
    health = min(h.values())
    fault = "none"
    if health < 0.7:
        if r_pdmax > 2:
            if r_pdmin > 1.6:
                fault = "partial discharge up in all phases: contamination / end-winding tracking - check humidity, clean"
            else:
                fault = "partial discharge up in one phase: local insulation defect (slot or end-winding) - offline tests"
            if r_pdmax - 1 < 1.5 * 1.0:                             # safety: alert = PD ratio 2.0 (rise 1.0, pd health 0.7)
                fault += " (near the alert: repeat the PD measurement at once to confirm)"
        elif d_air > 4.5:
            fault = "cooler fouling (cold-air temperature and all RTDs up): clean the air-water cooler"
        elif d_spread > 4.5:
            fault = "local hotspot (one RTD far above the others): blocked vent duct or RTD fault - check RTD first"
            if d_spread < 1.5 * 4.5:                                # safety (stator hot spot): alert = 4.5 K RTD spread rise
                fault += " (near the alert: repeat the RTD readings at once to confirm)"
        elif r["shaft"] > 2.5:
            fault = "bearing insulation failure (shaft current up): test pedestal insulation, check grounding brush"
        elif r["whirl"] > 2.5:
            fault = "oil whirl in sleeve bearing (0.38-0.49x): check oil temperature, bearing clearance"
        elif d_brb > 6:
            fault = "broken rotor bar / end ring (current sidebands at 2sf)"
        elif d_bow > 6:
            fault = "thermal bow (1x vector changes from cold to hot): rotor thermal sensitivity, shorted laminations or uneven cooling"
        elif r["l2"] > 1.9:
            fault = "2x line-frequency vibration: stator core / frame looseness or soft foot (air-gap)"
        else:
            fault = "unclear: analyst review"
    return dict(health=round(health, 2), fault=fault, worst=min(h, key=h.get), pd=round(sig["pd_max"]),
                bow=round(sig["bow"], 1))


def baseline(n=5):
    runs = [features(simulate("healthy", seed=s)) for s in range(n)]
    return {k: float(np.mean([x[k] for x in runs])) for k in runs[0]}


WANT = {"healthy": "none", "pd_local": "one phase", "pd_contamination": "all phases", "cooler_fouling": "cooler",
        "hotspot": "hotspot", "thermal_bow": "thermal bow", "oil_whirl": "oil whirl", "broken_bar": "rotor bar",
        "stator_2lf": "2x line", "bearing_insulation": "bearing insulation"}

if __name__ == "__main__":
    base = baseline()
    print(f"Running speed {FR:.2f} Hz, 2x running {2 * FR:.1f} Hz vs 2x line {2 * F_LINE:.1f} Hz; "
          f"rotor bar sidebands {F_LINE * (1 - 2 * S):.2f} / {F_LINE * (1 + 2 * S):.2f} Hz; "
          f"whirl band {0.38 * FR:.1f}-{0.49 * FR:.1f} Hz")
    print(f"Baseline: PD max {base['pd_max']:.0f} mV, bow {base['bow']:.1f} um, bar sidebands {base['brb_db']:.1f} dB")
    cases = [("healthy", 1)] + [(f, s) for f in FAULTS[1:] for s in (0.3, 1.0)]
    ok = miss = 0; hok = False   # named faults, mild faults missed, healthy case clean
    print(f"\n{'true condition':<20}{'sev':>4}  {'health':>6} {'PD mV':>6} {'bow um':>6}  detected")
    for f, s in cases:
        r = detect(features(simulate(f, s, seed=99)), base)
        print(f"{f:<20}{s:>4}  {r['health']:>6} {r['pd']:>6} {r['bow']:>6}  {r['fault']}")
        good = bool(WANT[f] in r["fault"])
        if f == "healthy":
            hok = good
        else:
            ok += good; miss += (not good) and s < 0.5 and r["fault"] == "none"
    print(f"\nnamed {ok} of {len(cases) - 1} faults; {miss} mild faults still rated healthy; healthy case {'rated healthy' if hok else 'FALSE ALARM'}")
