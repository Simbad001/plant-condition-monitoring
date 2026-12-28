"""Machine 1.8 - liquid ring vacuum pump (water as seal liquid).

Simulates the operating point (suction pressure from gas load and pump capacity, which falls as the
seal liquid's vapour pressure rises), seal water temperatures and flow, motor power, a periodic
blank-off test, and a bearing accelerometer (1x, 2x axial, vane pass, bearing impacts, cavitation
noise). Then detects the fault. All values are *example* values.
Safety-related alerts: none (production / reliability faults only)

Run:  python -I m1_8_vacuum_pump.py
"""
import numpy as np
from scipy.optimize import brentq
from scipy.signal import hilbert

RPM = 1480.0
F1 = RPM / 60                 # 24.67 Hz
BLADES = 12
BPFO = 3.6 * F1               # example bearing outer-race factor
FS, DUR = 25600, 1.0
S0 = 600.0                    # m3/h nominal suction capacity
G0 = 60.0                     # m3/h free air (101.3 kPa) process gas load
G_INT = 3.0                   # m3/h free air internal back-leak (sets the blank-off pressure)
P0_KW = 37.0
M_SEAL = 3.0 / 3.6            # kg/s seal water (3 m3/h)
T_IN0 = 15.0
P_ATM = 101.3

FAULTS = ["healthy", "hot_seal_water", "low_seal_flow", "too_deep", "internal_wear", "air_leak",
          "scale", "bearing", "misalignment"]


def pv(T):
    """Water vapour pressure, kPa (Antoine, 1-100 C)."""
    return 10 ** (8.07131 - 1730.63 / (233.426 + T)) * 0.133322


PV_REF = pv(15.0)


def capacity(p, T_ring, wear=0.0, ring=1.0):
    """Suction capacity m3/h at pressure p (kPa). Simple model: falls to 0 as p approaches pv."""
    return S0 * (1 - 0.25 * wear) * ring * max(p - pv(T_ring), 0) / (p - PV_REF)


def operating_p(G, T_ring, wear, ring):
    f = lambda p: p * capacity(p, T_ring, wear, ring) - G * P_ATM
    return brentq(f, pv(T_ring) + 1e-3, P_ATM)


def simulate(fault="healthy", sev=1.0, seed=0):
    rng = np.random.default_rng(seed)
    T_in = T_IN0 + rng.normal(0, 0.3) + (20 * sev if fault == "hot_seal_water" else 0)
    m = M_SEAL * (1 + rng.normal(0, 0.01)) * (1 - 0.5 * sev if fault == "low_seal_flow" else 1)
    ring = 1 - 0.3 * sev if fault == "low_seal_flow" else 1.0
    wear = sev if fault == "internal_wear" else 0.0
    G = G0 * (1 + rng.normal(0, 0.02))
    if fault == "air_leak":
        G += 25 * sev
    if fault == "too_deep":
        G *= 1 - 0.75 * sev                    # little gas, no air bleed: pump runs near vapour pressure
    g_int = G_INT * (1 + 6 * wear)
    P = P0_KW * (1 + rng.normal(0, 0.01)) * (1 + 0.15 * sev if fault == "scale" else 1) * \
        (1 - 0.10 * sev if fault == "low_seal_flow" else 1)
    T_out = T_in + P * 1e3 / (m * 4186)
    for _ in range(3):                         # ring temperature and pressure settle together
        T_ring = 0.5 * (T_in + T_out)
        p = operating_p(G + g_int, T_ring, wear, ring)
        P_run = P * (1 + 0.004 * (p - 10))
        T_out = T_in + P_run * 1e3 / (m * 4186)
    p *= 1 + rng.normal(0, 0.01)
    p_blank = operating_p(g_int, T_IN0 + 5, wear, 1.0) * (1 + rng.normal(0, 0.02))   # test at standard water
    ci = p / pv(T_ring)                        # cavitation margin: suction pressure / vapour pressure

    t = np.arange(int(FS * DUR)) / FS
    a1 = 0.3 * (1 + 2 * sev if fault == "scale" else 1)
    x = (a1 * np.sin(2 * np.pi * F1 * t + rng.uniform(0, 6)) +
         0.1 * np.sin(2 * np.pi * 2 * F1 * t) +
         0.4 * np.sin(2 * np.pi * BLADES * F1 * t + rng.uniform(0, 6)) +
         rng.normal(0, 0.15, t.size))
    ax = 0.1 * np.sin(2 * np.pi * F1 * t) + (0.1 + (0.6 * sev if fault == "misalignment" else 0)) * \
        np.sin(2 * np.pi * 2 * F1 * t) + rng.normal(0, 0.05, t.size)
    if fault == "bearing":
        imp = np.zeros_like(t)
        imp[(np.arange(0, DUR, 1 / BPFO) * FS).astype(int)] = 3 * sev
        x += np.convolve(imp, np.exp(-np.arange(80) / 12) * np.sin(2 * np.pi * 3500 * np.arange(80) / FS))[:t.size]
    cav = max(0.0, 2.2 - ci)                   # cavitation noise starts below a margin of about 2 (example)
    if cav > 0:
        bursts = rng.normal(0, 1, t.size) * (rng.uniform(size=t.size) < 0.05)
        x += 3 * cav * bursts
    return dict(p=p, p_blank=p_blank, T_in=T_in, T_out=T_out, flow=m * 3.6, P=P_run, ci=ci, x=x, ax=ax)


def band_rms(x, lo, hi):
    X = np.fft.rfft(x)
    f = np.fft.rfftfreq(x.size, 1 / FS)
    X[(f < lo) | (f > hi)] = 0
    return float(np.sqrt(np.mean(np.fft.irfft(X, x.size) ** 2)))


def amp_at(x, f0):
    X = np.abs(np.fft.rfft(x * np.hanning(x.size))) * 4 / x.size
    f = np.fft.rfftfreq(x.size, 1 / FS)
    return float(X[np.abs(f - f0) < 1.5].max())


def features(sig):
    x = sig["x"]
    # envelope in the 2-5 kHz band; BPFO lines measured against the envelope floor near them
    X = np.fft.rfft(x)
    f = np.fft.rfftfreq(x.size, 1 / FS)
    X[(f < 2000) | (f > 5000)] = 0
    env = np.abs(hilbert(np.fft.irfft(X, x.size)))
    e = np.abs(np.fft.rfft(env - env.mean())) / env.size
    fe = np.fft.rfftfreq(env.size, 1 / FS)
    lines = sum(e[np.abs(fe - k * BPFO) < 1.5].max() for k in (1, 2, 3))
    floor = np.median(e[(fe > 20) & (fe < 400)])
    env_bpfo = float(lines / (3 * floor))
    hf = band_rms(x, 6000, 12000)
    return dict(p=sig["p"], p_blank=sig["p_blank"], T_in=sig["T_in"], dT=sig["T_out"] - sig["T_in"],
                flow=sig["flow"], P=sig["P"], ci=sig["ci"], a1x=amp_at(x, F1), ax2=amp_at(sig["ax"], 2 * F1),
                env=env_bpfo, hf=hf)


def detect(sig, base):
    r = {k: sig[k] / max(base[k], 1e-9) for k in ("a1x", "ax2", "env", "hf")}
    dTin = sig["T_in"] - base["T_in"]
    flow_drop = (1 - sig["flow"] / base["flow"]) * 100
    p_rise = sig["p"] / base["p"] - 1
    pb_rise = sig["p_blank"] / base["p_blank"] - 1
    P_rise = (sig["P"] / base["P"] - 1) * 100
    h = {"env": 1 - (r["env"] - 1) / 7, "ax2": 1 - (r["ax2"] - 1) / 3, "a1x": 1 - (r["a1x"] - 1) / 3,
         "hf": 1 - (r["hf"] - 1) / 5, "T_in": 1 - abs(dTin) / 15, "flow": 1 - flow_drop / 50,
         "p": 1 - abs(p_rise) / 0.5, "p_blank": 1 - pb_rise / 0.67, "P": 1 - abs(P_rise) / 15}
    h = {k: float(np.clip(v, 0, 1)) for k, v in h.items()}
    health = min(h.values())
    fault = "none"
    if health < 0.7:
        if r["env"] > 3:
            fault = "bearing defect (envelope at BPFO)"
        elif r["ax2"] > 1.9:
            fault = "coupling misalignment (axial 2x)"
        elif dTin > 4.5:
            fault = "seal liquid too hot: capacity loss" + (", cavitation" if r["hf"] > 2.5 else "") + \
                    " - check seal water cooler / supply temperature"
        elif flow_drop > 15:
            fault = "low seal liquid flow: check strainer, valve, supply pressure"
        elif r["hf"] > 2.5 or p_rise < -0.15:
            fault = "cavitation: running too close to vapour pressure - open the anti-cavitation (air bleed) valve"
        elif pb_rise > 0.2 or (p_rise > 0.15 and pb_rise > 0.08):   # a leak leaves blank-off flat (noise ~2 %)
            fault = "internal wear: blank-off pressure up (impeller / port plate clearance)"
        elif P_rise > 4.5 or r["a1x"] > 1.9:
            fault = "scale or deposits on impeller (power and 1x up): descale"
        elif p_rise > 0.15:
            fault = "air leak into the system: pump healthy (blank-off normal) - leak-up test and leak search"
        else:
            fault = "unclear: analyst review"
    return dict(health=round(health, 2), fault=fault, p=round(sig["p"], 2), p_blank=round(sig["p_blank"], 2),
                ci=round(sig["ci"], 2), worst=min(h, key=h.get))


def baseline(n=5):
    runs = [features(simulate("healthy", seed=s)) for s in range(n)]
    return {k: float(np.mean([x[k] for x in runs])) for k in runs[0]}


WANT = {"healthy": "none", "hot_seal_water": "too hot", "low_seal_flow": "low seal liquid flow",
        "too_deep": "cavitation", "internal_wear": "internal wear", "air_leak": "air leak",
        "scale": "scale", "bearing": "bearing", "misalignment": "misalignment"}

if __name__ == "__main__":
    base = baseline()
    print(f"Frequencies, Hz: 1x {F1:.2f}, vane pass {BLADES * F1:.1f}, BPFO {BPFO:.1f}")
    print(f"Baseline: p {base['p']:.2f} kPa, blank-off {base['p_blank']:.2f} kPa, seal dT {base['dT']:.1f} K, "
          f"cavitation margin {base['ci']:.2f}, power {base['P']:.1f} kW")
    cases = [("healthy", 1)] + [(f, s) for f in FAULTS[1:] for s in (0.3, 1.0)]
    ok = miss = 0; hok = False   # named faults, mild faults missed, healthy case clean
    print(f"\n{'true condition':<16}{'sev':>4}  {'health':>6}  {'p kPa':>6} {'blank':>6} {'margin':>6}  detected")
    for f, s in cases:
        r = detect(features(simulate(f, s, seed=99)), base)
        print(f"{f:<16}{s:>4}  {r['health']:>6}  {r['p']:>6} {r['p_blank']:>6} {r['ci']:>6}  {r['fault']}")
        good = bool(WANT[f] in r["fault"])
        if f == "healthy":
            hok = good
        else:
            ok += good; miss += (not good) and s < 0.5 and r["fault"] == "none"
    print(f"\nnamed {ok} of {len(cases) - 1} faults; {miss} mild faults still rated healthy; healthy case {'rated healthy' if hok else 'FALSE ALARM'}")
