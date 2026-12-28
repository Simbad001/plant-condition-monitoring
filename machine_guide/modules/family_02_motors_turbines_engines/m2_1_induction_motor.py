"""Machine 2.1 - low-voltage induction motor (55 kW, 400 V, 50 Hz, 4 poles, direct on line).

Simulates the stator current of one phase (motor current signature analysis, MCSA), the three
phase voltages and currents (unbalance), winding temperature, and a bearing accelerometer
(1x, 2x line frequency, axial 2x, bearing envelope). Then detects the fault.
All values are *example* values.
Safety-related alerts (not raised to hide scatter; near-alert retest note added): turn short (fire), cooling fault (overheating; Ex surface temperature)

Run:  python -I m2_1_induction_motor.py
"""
import numpy as np
from scipy.signal import hilbert

F_LINE = 50.0
POLES = 4
NS = 120 * F_LINE / POLES          # 1500 rpm synchronous
N_RATED = 1480.0
S_RATED = (NS - N_RATED) / NS      # 0.01333
FR = N_RATED / 60                  # 24.67 Hz
BPFO = 3.58 * FR                   # example bearing factor -> 88.3 Hz
I_RATED = 100.0                    # A
FS_I, DUR_I = 2000, 20.0           # current record: 0.05 Hz resolution
FS_V, DUR_V = 12800, 1.0           # vibration record

FAULTS = ["healthy", "broken_bar", "eccentricity", "bearing", "unbalance", "soft_foot", "misalignment",
          "voltage_unbalance", "turn_short", "cooling"]


def db(x):
    return 20 * np.log10(max(x, 1e-12))


def simulate(fault="healthy", sev=1.0, seed=0):
    rng = np.random.default_rng(seed)
    load = 0.85 * (1 + rng.normal(0, 0.01))
    s = S_RATED * load                                  # slip roughly proportional to load
    fr = NS * (1 - s) / 60
    t = np.arange(int(FS_I * DUR_I)) / FS_I
    I = I_RATED * load
    brb = 10 ** ((-62 + (26 * sev if fault == "broken_bar" else 0)) / 20)
    ecc = 10 ** ((-56 + (20 * sev if fault == "eccentricity" else 0)) / 20)
    i = np.sqrt(2) * I * (np.sin(2 * np.pi * F_LINE * t) +
                          brb * (np.sin(2 * np.pi * F_LINE * (1 - 2 * s) * t + 1.0) +
                                 np.sin(2 * np.pi * F_LINE * (1 + 2 * s) * t + 2.0)) +
                          ecc * (np.sin(2 * np.pi * (F_LINE - fr) * t + 0.5) +
                                 np.sin(2 * np.pi * (F_LINE + fr) * t + 1.5)))
    i += rng.normal(0, np.sqrt(2) * I * 10 ** (-70 / 20), t.size)

    vu = abs(rng.normal(0, 0.15)) + (3.0 * sev if fault == "voltage_unbalance" else 0)   # % voltage unbalance
    V = 400 * np.array([1 + vu / 100, 1, 1 - vu / 100]) * (1 + rng.normal(0, 0.002, 3))
    cu_extra = 7 * vu                                   # current unbalance ~7x voltage unbalance (example factor)
    cu_extra += 8 * sev if fault == "turn_short" else 0
    Iph = I * np.array([1 + cu_extra / 100, 1, 1 - cu_extra / 100]) * (1 + rng.normal(0, 0.003, 3))
    rise = 80 * load ** 2 * (1 + 2 * vu ** 2 / 100)                                       # K
    rise *= 1 + (0.4 * sev if fault == "cooling" else 0)
    rise += 6 * sev if fault == "turn_short" else 0
    T_amb = 30 + rng.normal(0, 0.5)
    T_wind = T_amb + rise + rng.normal(0, 0.5)

    tv = np.arange(int(FS_V * DUR_V)) / FS_V
    a1 = 0.3 * (1 + 2.5 * sev if fault == "unbalance" else 1)
    l2 = 0.1 * (1 + 3 * sev if fault == "soft_foot" else 1) * (1 + 1.5 * sev if fault == "eccentricity" else 1)
    x = (a1 * np.sin(2 * np.pi * fr * tv + rng.uniform(0, 6)) + 0.08 * np.sin(2 * np.pi * 2 * fr * tv) +
         l2 * np.sin(2 * np.pi * 2 * F_LINE * tv + rng.uniform(0, 6)) + rng.normal(0, 0.05, tv.size))
    ax = 0.05 * np.sin(2 * np.pi * fr * tv) + (0.05 + (0.3 * sev if fault == "misalignment" else 0)) * \
        np.sin(2 * np.pi * 2 * fr * tv) + rng.normal(0, 0.03, tv.size)
    if fault == "bearing":
        imp = np.zeros_like(tv)
        imp[(np.arange(0, DUR_V, 1 / (BPFO * fr / FR)) * FS_V).astype(int)] = 2.5 * sev
        x += np.convolve(imp, np.exp(-np.arange(50) / 7) * np.sin(2 * np.pi * 3500 * np.arange(50) / FS_V))[:tv.size]
    speed = fr * 60 * (1 + rng.normal(0, 0.0002))       # rpm from a speed sensor or the current spectrum
    return dict(i=i, V=V, Iph=Iph, T_wind=T_wind, T_amb=T_amb, load=Iph.mean() / I_RATED, x=x, ax=ax, speed=speed)


def peak(f, X, f0, w):
    m = np.abs(f - f0) < w
    return float(X[m].max())


def unbalance(v):
    return float(np.max(np.abs(v - v.mean())) / v.mean() * 100)


def features(sig):
    i = sig["i"]
    X = np.abs(np.fft.rfft(i * np.hanning(i.size)))
    f = np.fft.rfftfreq(i.size, 1 / FS_I)
    fr = sig["speed"] / 60
    s = (NS / 60 - fr) / (NS / 60)
    line = peak(f, X, F_LINE, 0.2)
    sb_brb = max(peak(f, X, F_LINE * (1 - 2 * s), 0.1), peak(f, X, F_LINE * (1 + 2 * s), 0.1))
    sb_ecc = max(peak(f, X, F_LINE - fr, 0.15), peak(f, X, F_LINE + fr, 0.15))
    x = sig["x"]
    V = np.abs(np.fft.rfft(x * np.hanning(x.size))) * 4 / x.size
    fv = np.fft.rfftfreq(x.size, 1 / FS_V)
    A = np.abs(np.fft.rfft(sig["ax"] * np.hanning(x.size))) * 4 / x.size
    Xc = np.fft.rfft(x)
    Xc[(fv < 2000) | (fv > 5000)] = 0
    env = np.abs(hilbert(np.fft.irfft(Xc, x.size)))
    e = np.abs(np.fft.rfft(env - env.mean())) / env.size
    bp = BPFO * fr / FR
    lines = sum(e[np.abs(fv - k * bp) < 1.5].max() for k in (1, 2, 3))
    floor = np.median(e[(fv > 10) & (fv < 400)])
    # expected winding rise from load and voltage unbalance, so cooling faults stand out
    vu = unbalance(sig["V"])
    expected = 80 * sig["load"] ** 2 * (1 + 2 * vu ** 2 / 100)
    return dict(brb_db=db(line) - db(sb_brb), ecc_db=db(line) - db(sb_ecc), vu=vu, cu=unbalance(sig["Iph"]),
                dT=sig["T_wind"] - sig["T_amb"] - expected, a1x=peak(fv, V, fr, 1.5), l2=peak(fv, V, 2 * F_LINE, 1.5),
                ax2=peak(fv, A, 2 * fr, 1.5), env=float(lines / (3 * floor)))


def detect(sig, base):
    r = {k: sig[k] / max(base[k], 1e-9) for k in ("a1x", "l2", "ax2", "env")}
    d_brb = base["brb_db"] - sig["brb_db"]      # dB the sideband came closer to the line
    d_ecc = base["ecc_db"] - sig["ecc_db"]
    K_VI = 7.0                                  # current unbalance per % voltage unbalance (example; measure per motor)
    resid = sig["cu"] - K_VI * sig["vu"] - (base["cu"] - K_VI * base["vu"])   # current unbalance the voltage does not explain
    cu_x = sig["cu"] - base["cu"]
    dT = sig["dT"] - base["dT"]
    h = {"brb": 1 - d_brb / 20, "ecc": 1 - d_ecc / 20, "vu": 1 - sig["vu"] / 3.33, "cu": 1 - max(cu_x, 0) / 10, "resid": 1 - resid / 10,
         "T": 1 - dT / 15, "a1x": 1 - (r["a1x"] - 1) / 3, "l2": 1 - (r["l2"] - 1) / 3,
         "ax2": 1 - (r["ax2"] - 1) / 3, "env": 1 - (r["env"] - 1) / 7}
    h = {k: float(np.clip(v, 0, 1)) for k, v in h.items()}
    health = min(h.values())
    fault = "none"
    if health < 0.7:
        if resid > 3:
            fault = "stator winding fault (current unbalance with balanced voltage): insulation tests"
            if resid < 1.5 * 3:                                     # safety (turn short, fire): alert = 3 % unexplained current unbalance
                fault += " (near the alert: repeat the phase current measurement at once to confirm)"
        elif sig["vu"] <= 1.0 and cu_x > 3 and resid > 2.0 and resid >= cu_x - resid:
            # overlap zone (added 26 Dec): voltage is balanced but explains part of the current unbalance; a mild winding
            # short and a mild supply unbalance both land here. Sweep done twice: guessing gave 3-6 wrong per 150 either way
            fault = (f"unclear: current unbalance {cu_x:+.1f} %, voltage explains {cu_x - resid:.1f} % - measure voltage at the "
                     "motor terminals and run an insulation test (winding short or supply)")
        elif sig["vu"] > 1.0 or cu_x > 3:
            fault = "supply voltage unbalance (motor not at fault): check supply, connections, fuses"
        elif False:
            fault = "stator winding fault (current unbalance with balanced voltage): insulation tests"
        elif d_brb > 6:
            fault = f"broken rotor bar (sidebands at 2sf, line-to-sideband {sig['brb_db']:.0f} dB)"
        elif d_ecc > 6:
            fault = "air-gap eccentricity (current sidebands at line +/- running speed)"
        elif r["env"] > 3:
            fault = "bearing defect (envelope at BPFO): check for VFD bearing currents if inverter-fed"
        elif r["l2"] > 1.9:
            fault = "2x line-frequency vibration without eccentricity sidebands: soft foot or loose stator"
        elif r["ax2"] > 1.9:
            fault = "coupling misalignment (axial 2x running speed)"
        elif r["a1x"] > 1.9:
            fault = "rotor unbalance (1x)"
        elif dT > 4.5:
            fault = "winding hotter than load explains: cooling blocked (fan, fins, cowl) or high ambient"
            if dT < 1.5 * 4.5:                                      # safety (overheating, Ex surface temperature): alert = 4.5 K
                fault += " (near the alert: repeat the winding temperature reading at once to confirm)"
        else:
            fault = "unclear: analyst review"
    return dict(health=round(health, 2), fault=fault, brb_db=round(sig["brb_db"], 1), cu=round(sig["cu"], 2),
                vu=round(sig["vu"], 2), worst=min(h, key=h.get))


def baseline(n=5):
    runs = [features(simulate("healthy", seed=s)) for s in range(n)]
    return {k: float(np.mean([x[k] for x in runs])) for k in runs[0]}


WANT = {"healthy": "none", "broken_bar": "broken rotor bar", "eccentricity": "eccentricity", "bearing": "bearing",
        "unbalance": "unbalance", "soft_foot": "soft foot", "misalignment": "misalignment",
        "voltage_unbalance": "voltage unbalance", "turn_short": "stator winding", "cooling": "cooling"}

if __name__ == "__main__":
    base = baseline()
    print(f"Slip at rated load {S_RATED:.4f}; broken-bar sidebands at rated load "
          f"{F_LINE * (1 - 2 * S_RATED):.2f} / {F_LINE * (1 + 2 * S_RATED):.2f} Hz; eccentricity "
          f"{F_LINE - FR:.2f} / {F_LINE + FR:.2f} Hz; BPFO {BPFO:.1f} Hz")
    print(f"Baseline line-to-sideband: rotor bars {base['brb_db']:.1f} dB, eccentricity {base['ecc_db']:.1f} dB")
    cases = [("healthy", 1)] + [(f, s) for f in FAULTS[1:] for s in (0.3, 1.0)]
    ok = miss = 0; hok = False   # named faults, mild faults missed, healthy case clean
    print(f"\n{'true condition':<18}{'sev':>4}  {'health':>6} {'bar dB':>6} {'I unb%':>6} {'V unb%':>6}  detected")
    for f, s in cases:
        r = detect(features(simulate(f, s, seed=99)), base)
        print(f"{f:<18}{s:>4}  {r['health']:>6} {r['brb_db']:>6} {r['cu']:>6} {r['vu']:>6}  {r['fault']}")
        good = bool(WANT[f] in r["fault"])
        if f == "healthy":
            hok = good
        else:
            ok += good; miss += (not good) and s < 0.5 and r["fault"] == "none"
    print(f"\nnamed {ok} of {len(cases) - 1} faults; {miss} mild faults still rated healthy; healthy case {'rated healthy' if hok else 'FALSE ALARM'}")
