"""Machine 2.4 - DC motor (500 V, 200 kW, 1000 rpm, separately excited, 6-pulse thyristor drive, 150 commutator bars).

Simulates the armature current waveform (thyristor ripple), a brush-holder accelerometer (commutator
out-of-round, high bar), a frame accelerometer (1x, bearing envelope), and logged values: brush wear
rate, sparking grade, armature voltage/current/speed (flux estimate), cooling air filter pressure drop,
armature temperature and insulation resistance. Then detects the fault. All values are *example* values.
Safety-related alerts (not raised to hide scatter; near-alert retest note added): field short / field loss (overspeed risk), insulation

Run:  python -I m2_4_dc_motor.py
"""
import numpy as np
from scipy.signal import hilbert

N = 1000.0
FR = N / 60                     # 16.67 Hz
BARS = 150
F_BAR = BARS * FR               # 2500 Hz
F_LINE = 50.0
RA = 0.04                       # ohm
BPFO = 3.6 * FR                 # example bearing factor -> 60 Hz
FS_I, DUR_I = 5000, 2.0
FS, DUR = 20480, 1.0
FAULTS = ["healthy", "scr_misfire", "out_of_round", "high_bar", "brush_wear", "field_short", "filter",
          "insulation", "bearing", "unbalance"]


def simulate(fault="healthy", sev=1.0, seed=0):
    rng = np.random.default_rng(seed)
    Ia = 430 * (1 + rng.normal(0, 0.01))
    t = np.arange(int(FS_I * DUR_I)) / FS_I
    mis = 0.002 + (0.06 * sev if fault == "scr_misfire" else 0)      # 50 Hz component when one thyristor misfires
    i = Ia * (1 + 0.04 * np.sin(2 * np.pi * 6 * F_LINE * t) + mis * np.sin(2 * np.pi * F_LINE * t + 0.4) +
              mis * 0.5 * np.sin(2 * np.pi * 2 * F_LINE * t)) + rng.normal(0, 1.0, t.size)
    tv = np.arange(int(FS * DUR)) / FS
    oor = 0.2 * (1 + 3 * sev if fault == "out_of_round" else 1)
    bh = (oor * np.sin(2 * np.pi * FR * tv + rng.uniform(0, 6)) + 0.1 * np.sin(2 * np.pi * F_BAR * tv) +
          rng.normal(0, 0.08, tv.size))
    if fault == "high_bar":                                           # one impact per turn on the brush
        imp = np.zeros_like(tv)
        imp[(np.arange(0, DUR, 1 / FR) * FS + rng.integers(0, 100)).astype(int)] = 4 * sev
        bh += np.convolve(imp, np.exp(-np.arange(40) / 6) * np.sin(2 * np.pi * 4000 * np.arange(40) / FS))[:tv.size]
    a1 = 0.5 * (1 + 2.5 * sev if fault == "unbalance" else 1)
    fx = a1 * np.sin(2 * np.pi * FR * tv + rng.uniform(0, 6)) + rng.normal(0, 0.08, tv.size)
    if fault == "bearing":
        imp = np.zeros_like(tv)
        imp[(np.arange(0, DUR, 1 / BPFO) * FS).astype(int)] = 2.5 * sev
        fx += np.convolve(imp, np.exp(-np.arange(50) / 7) * np.sin(2 * np.pi * 3500 * np.arange(50) / FS))[:tv.size]
    spark = 1.0 + abs(rng.normal(0, 0.1)) + (1.5 * sev if fault in ("out_of_round", "high_bar") else 0)   # grade 1-5
    wear = 2.5 * (1 + rng.normal(0, 0.05)) * (1 + 1.5 * sev if fault == "brush_wear" else 1)           # mm per 1000 h
    kphi = 4.61 * (1 + rng.normal(0, 0.004)) * (1 - 0.10 * sev if fault == "field_short" else 1)       # V s/rad
    omega = 2 * np.pi * FR
    Va = kphi * omega + Ia * RA + rng.normal(0, 0.5)                   # drive holds speed, voltage follows flux
    dp = 150 * (1 + rng.normal(0, 0.03)) * (1 + 1.5 * sev if fault == "filter" else 1)                # Pa across filter
    T_arm = 95 + rng.normal(0, 0.8) + (12 * sev if fault == "filter" else 0)
    R_ins = 200 * np.exp(rng.normal(0, 0.1)) * (10 ** (-2 * sev) if fault == "insulation" else 1)    # Mohm
    return dict(i=i, bh=bh, fx=fx, spark=spark, wear=wear, Va=Va, Ia=Ia, omega=omega, dp=dp, T_arm=T_arm,
                R_ins=R_ins)


def spec(x, fs):
    X = np.abs(np.fft.rfft(x * np.hanning(x.size))) * 4 / x.size
    return np.fft.rfftfreq(x.size, 1 / fs), X


def amp(f, X, f0, w=1.0):
    return float(X[np.abs(f - f0) < w].max())


def features(sig):
    f, I = spec(sig["i"], FS_I)
    mis = amp(f, I, F_LINE) / amp(f, I, 6 * F_LINE)
    fv, B = spec(sig["bh"], FS)
    bc = np.fft.rfft(sig["bh"])
    bc[(fv < 3000) | (fv > 6000)] = 0
    bh_hf = np.fft.irfft(bc, sig["bh"].size)
    kurt = float(np.mean(bh_hf ** 4) / np.mean(bh_hf ** 2) ** 2)
    _, F = spec(sig["fx"], FS)
    xc = np.fft.rfft(sig["fx"])
    xc[(fv < 2000) | (fv > 6000)] = 0
    env = np.abs(hilbert(np.fft.irfft(xc, sig["fx"].size)))
    e = np.abs(np.fft.rfft(env - env.mean())) / env.size
    lines = sum(e[np.abs(fv - k * BPFO) < 1.5].max() for k in (1, 2, 3))
    floor = np.median(e[(fv > 10) & (fv < 400)])
    return dict(mis=mis, bh1x=amp(fv, B, FR), kurt=kurt, a1x=amp(fv, F, FR), env=float(lines / (3 * floor)),
                spark=sig["spark"], wear=sig["wear"], kphi=(sig["Va"] - sig["Ia"] * RA) / sig["omega"],
                dp=sig["dp"], T_arm=sig["T_arm"], logR=float(np.log10(sig["R_ins"])))


def detect(sig, base):
    r = {k: sig[k] / max(base[k], 1e-9) for k in ("mis", "bh1x", "kurt", "a1x", "env", "wear", "dp")}
    d_spark = sig["spark"] - base["spark"]
    d_kphi = (1 - sig["kphi"] / base["kphi"]) * 100
    d_T = sig["T_arm"] - base["T_arm"]
    d_logR = base["logR"] - sig["logR"]
    h = {"mis": 1 - (r["mis"] - 1) / 5, "bh1x": 1 - (r["bh1x"] - 1) / 3, "kurt": 1 - (r["kurt"] - 1) / 5,
         "a1x": 1 - (r["a1x"] - 1) / 3, "env": 1 - (r["env"] - 1) / 7, "wear": 1 - (r["wear"] - 1) / 1.67,
         "dp": 1 - (r["dp"] - 1) / 1.67, "spark": 1 - d_spark / 2, "kphi": 1 - d_kphi / 10,
         "T": 1 - d_T / 15, "ins": 1 - d_logR / 2.33}
    h = {k: float(np.clip(v, 0, 1)) for k, v in h.items()}
    health = min(h.values())
    fault = "none"
    if health < 0.7:
        if d_logR > 0.7:
            fault = "insulation resistance falling (carbon dust / moisture): clean and dry, check brush dust extraction"
            if d_logR < 1.5 * 0.7:                                  # safety: alert = 0.7 drop in log10(R) (ins health 0.7)
                fault += " (near the alert: repeat the insulation resistance test at once to confirm)"
        elif r["kurt"] > 2.5:
            fault = "high or low commutator bar (impact once per turn at the brush): measure bar-to-bar profile"
        elif r["bh1x"] > 1.9:
            fault = "commutator out of round (brush holder 1x up, sparking): measure runout, skim commutator"
        elif r["mis"] > 2.5:
            fault = "thyristor drive fault (50 Hz ripple in armature current): misfiring thyristor or gate circuit"
        elif d_kphi > 3:
            fault = "field weak (flux estimate down): field winding shorted turns or field supply fault"
            if d_kphi < 1.5 * 3:                                    # safety (overspeed risk): alert = 3 % flux drop (kphi health 0.7)
                fault += " (near the alert: repeat the field current and speed check at once to confirm)"
        elif r["env"] > 3:
            fault = "bearing defect (envelope at BPFO)"
        elif r["a1x"] > 1.9:
            fault = "armature unbalance (1x)"
        elif r["dp"] > 1.5 or d_T > 4.5:
            fault = "cooling air filter clogged (filter dp and armature temperature up): replace filter"
        elif r["wear"] > 1.5:
            fault = "brush wear rate high: check grade, spring pressure, current density, contamination"
        elif d_spark > 0.6:
            fault = "sparking up: check brush neutral position, interpoles, spring pressure"
        else:
            fault = "unclear: analyst review"
    return dict(health=round(health, 2), fault=fault, kphi=round(sig["kphi"], 3), worst=min(h, key=h.get))


def baseline(n=5):
    runs = [features(simulate("healthy", seed=s)) for s in range(n)]
    return {k: float(np.mean([x[k] for x in runs])) for k in runs[0]}


WANT = {"healthy": "none", "scr_misfire": "thyristor", "out_of_round": "out of round", "high_bar": "bar",
        "brush_wear": "brush wear", "field_short": "field", "filter": "filter", "insulation": "insulation",
        "bearing": "bearing", "unbalance": "unbalance"}

if __name__ == "__main__":
    base = baseline()
    print(f"Running speed {FR:.2f} Hz, bar pass {F_BAR:.0f} Hz, drive ripple {6 * F_LINE:.0f} Hz, "
          f"flux constant {base['kphi']:.3f} V s/rad")
    cases = [("healthy", 1)] + [(f, s) for f in FAULTS[1:] for s in (0.3, 1.0)]
    ok = miss = 0; hok = False   # named faults, mild faults missed, healthy case clean
    print(f"\n{'true condition':<16}{'sev':>4}  {'health':>6}  detected")
    for f, s in cases:
        r = detect(features(simulate(f, s, seed=99)), base)
        print(f"{f:<16}{s:>4}  {r['health']:>6}  {r['fault']}")
        good = bool(WANT[f] in r["fault"])
        if f == "healthy":
            hok = good
        else:
            ok += good; miss += (not good) and s < 0.5 and r["fault"] == "none"
    print(f"\nnamed {ok} of {len(cases) - 1} faults; {miss} mild faults still rated healthy; healthy case {'rated healthy' if hok else 'FALSE ALARM'}")
