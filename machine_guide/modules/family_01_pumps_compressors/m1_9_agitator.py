"""Machine 1.9 - top-entry agitator (motor, two-stage gearbox, overhung shaft, 6-blade impeller).

Simulates a gearbox housing accelerometer (mesh lines, sidebands, low-speed output bearing), a
motor axial accelerometer, a low-frequency velocity sensor at the drive top (shaft 1x, blade pass,
broadband), motor power, tank level and seal pot pressure; then detects the fault.
All values are *example* values.
Safety-related alerts (not raised to hide scatter; near-alert retest note added): seal leak, blade loss (loss of mixing in reactive batches)

Run:  python -I m1_9_agitator.py
"""
import numpy as np
from scipy.signal import hilbert

FM = 1470 / 60                      # motor 24.5 Hz
Z1, Z2, Z3, Z4 = 17, 68, 12, 49     # helical 17:68, bevel 12:49
F_INT = FM * Z1 / Z2                # 6.125 Hz
F_OUT = F_INT * Z3 / Z4             # 1.5 Hz = 90 rpm
GM1, GM2 = Z1 * FM, Z3 * F_INT      # 416.5 Hz, 73.5 Hz
BLADES = 6
BPFO_OUT = 7.8 * F_OUT              # example factor for the output spherical roller bearing: 11.7 Hz
FS, DUR = 12800, 4.0
P0 = 5.5                            # kW absorbed (turbulent, water)

FAULTS = ["healthy", "gear_tooth", "gear_wear", "output_bearing", "unbalance", "blade_loss",
          "steady_bearing", "low_level", "seal", "misalignment"]


def simulate(fault="healthy", sev=1.0, seed=0):
    rng = np.random.default_rng(seed)
    t = np.arange(int(FS * DUR)) / FS
    g = 1 + (1.5 * sev if fault == "gear_wear" else 0)
    # gearbox accelerometer
    x = (0.5 * np.sin(2 * np.pi * GM1 * t + rng.uniform(0, 6)) +
         0.6 * g * np.sin(2 * np.pi * GM2 * t + rng.uniform(0, 6)) +
         0.15 * g * (1 + 1.0 * (g - 1)) * np.sin(2 * np.pi * 2 * GM2 * t) +
         0.08 * g * (1 + 1.0 * (g - 1)) * np.sin(2 * np.pi * 3 * GM2 * t) +
         rng.normal(0, 0.12, t.size))
    if fault == "gear_tooth":       # one damaged tooth on the bevel pinion: modulation once per pinion turn
        mod = 1 + 0.8 * sev * np.exp(-((t * F_INT) % 1 - 0.5) ** 2 / 0.002)
        x += 0.6 * (mod - 1) * np.sin(2 * np.pi * GM2 * t)
    if fault == "output_bearing":
        imp = np.zeros_like(t)
        imp[(np.arange(0, DUR, 1 / BPFO_OUT) * FS).astype(int)] = 2.5 * sev
        x += np.convolve(imp, np.exp(-np.arange(60) / 8) * np.sin(2 * np.pi * 3000 * np.arange(60) / FS))[:t.size]
    # motor axial accelerometer
    ax = 0.05 * np.sin(2 * np.pi * FM * t) + (0.05 + (0.3 * sev if fault == "misalignment" else 0)) * \
        np.sin(2 * np.pi * 2 * FM * t) + rng.normal(0, 0.03, t.size)
    # low-frequency velocity at the drive top, mm/s
    a1 = 1.0 + (3 * sev if fault == "unbalance" else 0) + (4 * sev if fault == "blade_loss" else 0) + \
        (1.5 * sev if fault == "steady_bearing" else 0)
    v = (a1 * np.sin(2 * np.pi * F_OUT * t + rng.uniform(0, 6)) +
         0.5 * np.sin(2 * np.pi * BLADES * F_OUT * t + rng.uniform(0, 6)) + rng.normal(0, 0.25, t.size))
    bb = 0.0 + (1.0 * sev if fault == "steady_bearing" else 0) + (1.0 * sev if fault == "low_level" else 0)
    if bb:
        n = rng.normal(0, 1, t.size)
        N = np.fft.rfft(n)
        f = np.fft.rfftfreq(t.size, 1 / FS)
        N[(f < 2) | (f > 20)] = 0
        n = np.fft.irfft(N, t.size)
        v += bb * n / n.std()
    level = 2.5 * (1 + rng.normal(0, 0.005)) - (1.2 * sev if fault == "low_level" else 0)       # m
    P = P0 * (1 + rng.normal(0, 0.01)) * (1 - 0.12 * sev if fault == "blade_loss" else 1) * \
        (1 - 0.25 * sev if fault == "low_level" else 1) * (1 + 0.03 * sev if fault == "gear_wear" else 1)
    seal = 3.0 * (1 + rng.normal(0, 0.01)) - (1.0 * sev if fault == "seal" else 0)               # bar g, seal pot
    return dict(x=x, ax=ax, v=v, P=P, level=level, seal=seal)


def spec(x):
    X = np.abs(np.fft.rfft(x * np.hanning(x.size))) * 4 / x.size
    return np.fft.rfftfreq(x.size, 1 / FS), X


def amp(f, X, f0, w=0.3):
    return float(X[np.abs(f - f0) < w].max())


def features(sig):
    f, X = spec(sig["x"])
    m2 = amp(f, X, GM2)
    sb = sum(amp(f, X, GM2 + s * k * F_INT, 0.15) for k in (1, 2, 3) for s in (-1, 1))
    harm = amp(f, X, 2 * GM2) + amp(f, X, 3 * GM2)
    # envelope 2-4 kHz, BPFO lines against the envelope floor
    Xc = np.fft.rfft(sig["x"])
    Xc[(f < 2000) | (f > 4000)] = 0
    env = np.abs(hilbert(np.fft.irfft(Xc, sig["x"].size)))
    e = np.abs(np.fft.rfft(env - env.mean())) / env.size
    lines = sum(e[np.abs(f - k * BPFO_OUT) < 0.2].max() for k in (1, 2, 3))
    floor = np.median(e[(f > 5) & (f < 60)])
    fa, A = spec(sig["ax"])
    fv, V = spec(sig["v"])
    Vc = np.fft.rfft(sig["v"])
    Vc[(fv < 2.5) | (fv > 20) | (np.abs(fv - BLADES * F_OUT) < 0.5)] = 0
    return dict(m2=m2, sb=sb / m2, harm=harm, env=float(lines / (3 * floor)), ax2=amp(fa, A, 2 * FM),
                v1x=amp(fv, V, F_OUT, 0.2), vbb=float(np.sqrt(np.mean(np.fft.irfft(Vc, sig["v"].size) ** 2))),
                P=sig["P"], level=sig["level"], seal=sig["seal"])


def detect(sig, base):
    r = {k: sig[k] / max(base[k], 1e-9) for k in ("m2", "sb", "harm", "env", "ax2", "v1x", "vbb")}
    dP = (sig["P"] / base["P"] - 1) * 100
    dlev = sig["level"] - base["level"]
    dseal = sig["seal"] - base["seal"]
    h = {"sb": 1 - (r["sb"] - 1) / 5, "harm": 1 - (r["harm"] - 1) / 5, "env": 1 - (r["env"] - 1) / 7,
         "ax2": 1 - (r["ax2"] - 1) / 3, "v1x": 1 - (r["v1x"] - 1) / 3, "vbb": 1 - (r["vbb"] - 1) / 5,
         "P": 1 - abs(dP) / 15, "level": 1 - abs(dlev) / 1.0, "seal": 1 - abs(dseal) / 1.0}
    h = {k: float(np.clip(v, 0, 1)) for k, v in h.items()}
    health = min(h.values())
    fault = "none"
    if health < 0.7:
        if dseal < -0.3:
            fault = "mechanical seal leak (seal pot pressure falling)"
            if -dseal < 1.5 * 0.3:                                  # safety: alert = 0.3 bar seal pot pressure drop (seal health 0.7)
                fault += " (near the alert: repeat the seal pot pressure reading at once to confirm)"
        elif dlev < -0.3 or (dlev < -0.1 and (r["vbb"] > 2.5 or dP < -4.5)):   # level noise ~0.0125 m
            fault = "low liquid level: impeller near the surface (power down, sloshing) - process, not machine"
        elif r["env"] > 3:
            fault = "output bearing defect (envelope at BPFO, low speed)"
        elif r["sb"] > 2.5:
            fault = "gear tooth damage on the bevel pinion (sidebands at 6.125 Hz around mesh 2)"
        elif r["harm"] > 2.5:
            fault = "gear wear (mesh harmonics up, no strong sidebands): oil analysis"
        elif r["ax2"] > 1.9:
            fault = "motor-gearbox coupling misalignment (axial 2x motor)"
        elif r["v1x"] > 1.9 and dP < -3.0:   # was -4.5 (26 Dec): sweep done twice - unbalance never below -3 %, blade loss missed 17 -> 4 of 100
            fault = "impeller blade loss or damage (1x up, power down): stop and inspect"
            if r["v1x"] - 1 < 1.5 * 0.9:                            # safety: alert = 1x ratio 1.9 (rise 0.9, v1x health 0.7)
                fault += " (near the alert: repeat the vibration and power reading at once to confirm)"
        elif r["vbb"] > 2.5:
            fault = "steady (bottom) bearing wear or loose baffle (broadband low-frequency rattling)"
        elif r["v1x"] > 1.9:
            fault = "impeller unbalance (build-up or erosion) or bent shaft: check runout"
        elif dP < -4.5:
            fault = "power down with normal level: blade loss / damage, or lighter / thinner product, or gas flooding"
            if -dP < 1.5 * 4.5:                                     # safety (blade loss): alert = 4.5 % power drop (P health 0.7)
                fault += " (near the alert: repeat the vibration and power reading at once to confirm)"
        elif dP > 4.5:
            fault = "power up: build-up on the impeller, more viscous product, or gear / bearing friction"
        else:
            fault = "unclear: analyst review"
    return dict(health=round(health, 2), fault=fault, P=round(sig["P"], 2), worst=min(h, key=h.get))


def baseline(n=5):
    runs = [features(simulate("healthy", seed=s)) for s in range(n)]
    return {k: float(np.mean([x[k] for x in runs])) for k in runs[0]}


WANT = {"healthy": "none", "gear_tooth": "tooth", "gear_wear": "gear wear", "output_bearing": "output bearing",
        "unbalance": "unbalance", "blade_loss": "blade loss", "steady_bearing": "steady", "low_level": "low liquid",
        "seal": "seal", "misalignment": "misalignment"}

if __name__ == "__main__":
    base = baseline()
    print(f"Frequencies, Hz: motor {FM:.2f}, intermediate {F_INT:.3f}, output {F_OUT:.3f}, mesh1 {GM1:.1f}, "
          f"mesh2 {GM2:.1f}, blade pass {BLADES * F_OUT:.1f}, output BPFO {BPFO_OUT:.1f}")
    cases = [("healthy", 1)] + [(f, s) for f in FAULTS[1:] for s in (0.3, 1.0)]
    ok = miss = 0; hok = False   # named faults, mild faults missed, healthy case clean
    print(f"\n{'true condition':<16}{'sev':>4}  {'health':>6}  {'P kW':>5}  detected")
    for f, s in cases:
        r = detect(features(simulate(f, s, seed=99)), base)
        print(f"{f:<16}{s:>4}  {r['health']:>6}  {r['P']:>5}  {r['fault']}")
        good = bool(WANT[f] in r["fault"])
        if f == "healthy":
            hok = good
        else:
            ok += good; miss += (not good) and s < 0.5 and r["fault"] == "none"
    print(f"\nnamed {ok} of {len(cases) - 1} faults; {miss} mild faults still rated healthy; healthy case {'rated healthy' if hok else 'FALSE ALARM'}")
