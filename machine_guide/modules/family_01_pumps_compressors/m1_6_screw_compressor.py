"""Machine 1.6 Screw compressor (oil-injected): simulate vibration + process data and detect the fault.

Plug-in module for the plant core: detect(...) returns health 0..1 and a named fault.
Main ideas: lobe-pass harmonics and rotor-speed sidebands show rotor contact; the envelope shows the
discharge-end bearing; AXIAL 2x of the male rotor shows coupling misalignment (radially, 2x male = 99 Hz
falls on 3x female, so radial 2x alone is ambiguous); discharge temperature, separator pressure drop and
specific power separate the oil/air-circuit faults that vibration cannot see.

All machine values are EXAMPLES from the guide (male 4 lobes at 2970 rpm, female 6 lobes, 75 kW,
Safety-related alerts (not raised to hide scatter; near-alert retest note added): cooler fouling, thermostat stuck open (high discharge temperature - oil fire risk), separator (oil carry-over)
12.5 m3/min). Bearing: angular contact, N=12, d=15 mm, D=75 mm, 40 deg (example). Limits are rules of thumb.

Run:  python m1_6_screw_compressor.py      (needs numpy and scipy)
"""
import numpy as np
from scipy.signal import butter, sosfiltfilt, hilbert

CFG = dict(rpm=2970, zm=4, zf=6, N=12, d=15.0, D=75.0, phi=40.0, P=75.0, Q=12.5, T_dis=85.0, dp=0.25)
FS, T = 25600, 1.0


def frequencies(c=CFG):
    fm = c["rpm"] / 60
    r = c["d"] / c["D"] * np.cos(np.radians(c["phi"]))
    return dict(fm=fm, ff=fm * c["zm"] / c["zf"], lp=c["zm"] * fm, bpfo=c["N"] / 2 * fm * (1 - r))


def simulate(fault="healthy", sev=1.0, seed=1, c=CFG):
    """Returns radial accel (g), axial accel (g) and a dict of process values.
    fault: healthy, rotor_contact, bearing, misalignment, cooler_fouling, thermostat_open, separator, internal_wear."""
    rng = np.random.default_rng(seed)
    f = frequencies(c)
    t = np.arange(int(FS * T)) / FS
    sw = lambda fr, a: a * np.sin(2 * np.pi * fr * t + rng.uniform(0, 2 * np.pi))
    ar = sw(f["lp"], 0.30) + sw(2 * f["lp"], 0.08) + sw(f["fm"], 0.03) + sw(f["ff"], 0.02) + 0.03 * rng.standard_normal(t.size)
    ax = sw(f["fm"], 0.02) + sw(2 * f["fm"], 0.01) + 0.02 * rng.standard_normal(t.size)
    if fault == "rotor_contact":
        ar += sw(2 * f["lp"], 0.3 * sev) + sw(3 * f["lp"], 0.2 * sev)
        for k in (-2, -1, 1, 2):
            ar += sw(f["lp"] + k * f["fm"], 0.12 * sev / abs(k))
    elif fault == "bearing":
        imp = np.zeros(t.size); tk = 0.0
        while tk < T:
            imp[min(int(tk * FS), t.size - 1)] = 1
            tk += (1 / f["bpfo"]) * (1 + 0.01 * rng.standard_normal())
        tr = np.arange(int(0.003 * FS)) / FS
        ar += 0.7 * sev * np.convolve(imp, np.exp(-1200 * tr) * np.sin(2 * np.pi * 4500 * tr))[: t.size]
    elif fault == "misalignment":
        ax += sw(2 * f["fm"], 0.12 * sev) + sw(f["fm"], 0.06 * sev)
        ar += sw(2 * f["fm"], 0.03 * sev)
    p = dict(T_dis=c["T_dis"] + 0.8 * rng.standard_normal(), dp=c["dp"] + 0.01 * rng.standard_normal(),
             P=c["P"] * (1 + 0.005 * rng.standard_normal()), Q=c["Q"] * (1 + 0.005 * rng.standard_normal()))
    if fault == "cooler_fouling":
        p["T_dis"] += 14 * sev
    elif fault == "thermostat_open":
        p["T_dis"] -= 16 * sev
    elif fault == "separator":
        p["dp"] += 0.6 * sev; p["P"] *= 1 + 0.05 * sev
    elif fault == "internal_wear":
        p["Q"] *= 1 - 0.09 * sev
    return ar, ax, p


def features(ar, ax, p, c=CFG):
    f = frequencies(c)
    fq = np.fft.rfftfreq(ar.size, 1 / FS)
    spec = lambda x: np.abs(np.fft.rfft(x * np.hanning(x.size))) * 4 / x.size
    R, A = spec(ar), spec(ax)
    at = lambda S, f0, w=1.5: float(S[np.abs(fq - f0) < w].max())
    hf = sosfiltfilt(butter(4, [2000, 8000], "bandpass", fs=FS, output="sos"), ar)
    env = np.abs(hilbert(hf)); env -= env.mean()
    E = np.abs(np.fft.rfft(env * np.hanning(env.size)))
    floor = float(np.median(E[(fq > 20) & (fq < 1000)])) + 1e-12
    return dict(lph=at(R, 2 * f["lp"]) + at(R, 3 * f["lp"]),
                sb=sum(at(R, f["lp"] + k * f["fm"]) for k in (-2, -1, 1, 2)),
                env=sum(at(E, k * f["bpfo"], 2.5) for k in (1, 2, 3)) / floor,
                ax2=at(A, 2 * f["fm"]), T_dis=p["T_dis"], dp=p["dp"], sp=p["P"] / p["Q"])


def detect(sig, base):
    r = {k: sig[k] / max(base[k], 1e-9) for k in ("lph", "sb", "env", "ax2")}
    dT = sig["T_dis"] - base["T_dis"]
    ddp = sig["dp"] - base["dp"]
    sp_rise = (sig["sp"] / base["sp"] - 1) * 100
    h = dict(lph=1 - (r["lph"] - 1) / 5, env=1 - (r["env"] - 1) / 7, ax2=1 - (r["ax2"] - 1) / 3,
             T=1 - abs(dT) / 15, dp=1 - ddp / 0.7, sp=1 - sp_rise / 10)
    h = {k: float(np.clip(v, 0, 1)) for k, v in h.items()}
    health = min(h.values())
    fault = "none"
    # naming thresholds sit at the same point where each feature's health reaches 0.7 (yellow),
    # so a yellow light always gets a name
    if health < 0.7:
        if r["env"] > 3:
            fault = "rotor bearing defect (discharge end): check oil condition and water content"
        elif r["lph"] > 2.5:
            fault = "rotor contact / clearance loss" + (" (sidebands at male-rotor speed)" if r["sb"] > 2 else "")
        elif r["ax2"] > 1.9:
            fault = "coupling / motor misalignment (axial 2x)"
        elif dT > 4.5:
            fault = "high discharge temperature: cooler fouling or thermostatic valve stuck"
            if dT < 1.5 * 4.5:                                     # safety (oil fire risk): alert = 4.5 K (T health 0.7)
                fault += " (near the alert: repeat the discharge temperature reading at once to confirm)"
        elif dT < -4.5:
            fault = "low discharge temperature: thermostatic valve stuck open, condensate risk in oil"
            if -dT < 1.5 * 4.5:                                    # safety: alert = 4.5 K (T health 0.7)
                fault += " (near the alert: repeat the discharge temperature reading at once to confirm)"
        elif ddp > 0.2:
            fault = "oil separator clogged: replace element"
            if ddp < 1.5 * 0.21:                                   # safety (oil carry-over): alert = 0.21 bar (dp health 0.7)
                fault += " (near the alert: repeat the separator pressure-drop reading at once to confirm)"
        elif sp_rise > 3:
            fault = "specific power up with normal separator: internal wear, inlet valve not fully open or internal leak"
        else:
            fault = "unclear: analyst review"
    return dict(health=round(health, 2), fault=fault, sp=round(sig["sp"], 2), T_dis=round(sig["T_dis"], 1),
                worst_feature=min(h, key=h.get))


WANT = {"healthy": "none", "rotor_contact": "rotor contact", "bearing": "bearing", "misalignment": "misalignment",
        "cooler_fouling": "cooler fouling", "thermostat_open": "stuck open", "separator": "separator",
        "internal_wear": "internal wear"}

if __name__ == "__main__":
    print("Frequencies, Hz:", {k: round(float(v), 1) for k, v in frequencies().items()})
    runs = [features(*simulate("healthy", seed=s)) for s in range(5)]
    base = {k: float(np.mean([x[k] for x in runs])) for k in runs[0]}
    cases = [("healthy", 1)] + [(f, s) for f in list(WANT)[1:] for s in (0.3, 1.0)]
    ok = miss = 0; hok = False   # named faults, mild faults missed, healthy case clean
    print(f"\n{'true condition':<16}{'sev':>4}  {'health':>6}  {'SP':>5}  {'T_dis':>5}  detected")
    for f, s in cases:
        r = detect(features(*simulate(f, s, seed=99)), base)
        print(f"{f:<16}{s:>4}  {r['health']:>6}  {r['sp']:>5}  {r['T_dis']:>5}  {r['fault']}")
        good = bool(WANT[f] in r["fault"])
        if f == "healthy":
            hok = good
        else:
            ok += good; miss += (not good) and s < 0.5 and r["fault"] == "none"
    print(f"\nnamed {ok} of {len(cases) - 1} faults; {miss} mild faults still rated healthy; healthy case {'rated healthy' if hok else 'FALSE ALARM'}")
