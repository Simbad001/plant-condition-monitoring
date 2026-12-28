"""Machine 1.3 Centrifugal fan (belt driven): simulate healthy and faulty vibration, then detect the fault.

Plug-in module for the plant core: detect(...) returns health 0..1 and a named fault.
Main ideas: a fine low-frequency velocity spectrum separates fan 1x, motor 1x and the belt
frequency harmonics; the axial/radial ratio of 1x separates pulley misalignment from unbalance;
sub-synchronous random energy (away from belt lines) flags rotating stall; the envelope finds bearings.

All machine values are EXAMPLES from the guide (1475 rpm motor, 200/315 mm pulleys, 2.5 m belt,
Safety-related alerts: none (production / reliability faults only)
12 blades, bearing N=17, d=17 mm, D=110 mm, 10 deg). Limits are rules of thumb.

Run:  python m1_3_fan.py      (needs numpy and scipy)
"""
import numpy as np
from scipy.signal import butter, sosfiltfilt, hilbert
from scipy.stats import kurtosis

CFG = dict(n_mot=1475, d_mot=0.200, d_fan=0.315, belt=2.5, blades=12, N=17, d=17.0, D=110.0, phi=10.0)
FSV, TV = 2560, 16.0      # velocity record: 0.0625 Hz resolution for belt lines
FSA, TA = 12800, 2.0      # acceleration record for the envelope


def frequencies(c=CFG):
    fm = c["n_mot"] / 60
    ff = fm * c["d_mot"] / c["d_fan"]
    fb = np.pi * c["d_mot"] * fm / c["belt"]
    r = c["d"] / c["D"] * np.cos(np.radians(c["phi"]))
    return dict(fmot=fm, ffan=ff, fbelt=fb, fbp=c["blades"] * ff,
                bpfo=c["N"] / 2 * ff * (1 - r), bpfi=c["N"] / 2 * ff * (1 + r))


def simulate(fault="healthy", sev=1.0, seed=1, c=CFG):
    """Returns (radial velocity mm/s, axial velocity mm/s) at FSV and acceleration g at FSA.
    fault: healthy, unbalance, belt, misalignment, looseness, bearing, stall, blade_pass."""
    rng = np.random.default_rng(seed)
    f = frequencies(c)
    t = np.arange(int(FSV * TV)) / FSV
    sw = lambda fr, a: a * np.sin(2 * np.pi * fr * t + rng.uniform(0, 2 * np.pi))
    vr = sw(f["ffan"], 0.8) + sw(f["fmot"], 0.4) + sw(f["fbelt"], 0.08) + sw(f["fbp"], 0.3) + 0.05 * rng.standard_normal(t.size)
    va = sw(f["ffan"], 0.3) + sw(f["fmot"], 0.2) + 0.05 * rng.standard_normal(t.size)
    if fault == "unbalance":
        vr += sw(f["ffan"], 4.0 * sev); va += sw(f["ffan"], 0.3 * sev)
    elif fault == "belt":
        for k in range(1, 5):
            vr += sw(k * f["fbelt"], 1.5 * sev / k ** 0.5)
        va += sw(f["fbelt"], 0.4 * sev)
    elif fault == "misalignment":
        va += sw(f["ffan"], 3.0 * sev) + sw(f["fmot"], 1.5 * sev); vr += sw(f["ffan"], 0.5 * sev)
    elif fault == "looseness":
        for k in range(1, 9):
            vr += sw(k * f["ffan"], 1.2 * sev / k ** 0.5)
        vr += sw(0.5 * f["ffan"], 0.5 * sev)
    elif fault == "stall":
        # random-amplitude sub-synchronous component near 0.55x fan speed
        env = np.abs(sosfiltfilt(butter(2, 0.5, fs=FSV, output="sos"), rng.standard_normal(t.size))) * 4
        vr += 1.8 * sev * env * np.sin(2 * np.pi * 0.55 * f["ffan"] * t + 0.3 * np.cumsum(rng.standard_normal(t.size)) / FSV)
    elif fault == "blade_pass":
        vr += sw(f["fbp"], 2.5 * sev)
    ta = np.arange(int(FSA * TA)) / FSA
    acc = 0.02 * rng.standard_normal(ta.size) + 0.01 * np.sin(2 * np.pi * f["fbp"] * ta)
    if fault == "bearing":
        imp = np.zeros(ta.size); tk = 0.0
        while tk < TA:
            imp[min(int(tk * FSA), ta.size - 1)] = 1
            tk += (1 / f["bpfo"]) * (1 + 0.01 * rng.standard_normal())
        tr = np.arange(int(0.004 * FSA)) / FSA
        acc += 0.6 * sev * np.convolve(imp, np.exp(-800 * tr) * np.sin(2 * np.pi * 3000 * tr))[: ta.size]
    return vr, va, acc


def features(vr, va, acc, c=CFG):
    f = frequencies(c)
    def spec(x):
        A = np.abs(np.fft.rfft(x * np.hanning(x.size))) * 4 / x.size / np.sqrt(2)   # RMS amplitude, Hann corrected
        return np.fft.rfftfreq(x.size, 1 / FSV), A
    fq, R = spec(vr)
    _, Ax = spec(va)
    at = lambda A, f0, w=0.15: float(A[(fq > f0 - w) & (fq < f0 + w)].max())
    sub = (fq > 0.2 * f["ffan"]) & (fq < 0.85 * f["ffan"])
    for k in range(1, 5):                                   # keep belt lines out of the stall band
        sub &= np.abs(fq - k * f["fbelt"]) > 0.4
    sub &= np.abs(fq - 0.5 * f["ffan"]) > 0.4               # the 1/2x line of looseness is an order, not stall
    hf = sosfiltfilt(butter(4, [1000, 5000], "bandpass", fs=FSA, output="sos"), acc)
    env = np.abs(hilbert(hf)); env -= env.mean()
    E = np.abs(np.fft.rfft(env * np.hanning(env.size)))
    fe = np.fft.rfftfreq(env.size, 1 / FSA)
    floor = float(np.median(E[(fe > 10) & (fe < 500)])) + 1e-12
    eat = lambda f0: float(E[(fe > f0 * 0.98) & (fe < f0 * 1.02)].max())
    return dict(r1=at(R, f["ffan"]), a1=at(Ax, f["ffan"]), am=at(Ax, f["fmot"]),
                belt=sum(at(R, k * f["fbelt"]) for k in range(1, 5)),
                harm=sum(at(R, k * f["ffan"]) for k in range(3, 9)) + at(R, 0.5 * f["ffan"]),
                sub=float(np.sqrt(np.sum(R[sub] ** 2))), bp=at(R, f["fbp"], 0.5),
                env=sum(eat(k * f["bpfo"]) for k in (1, 2, 3)) / floor,
                kurt=float(kurtosis(acc, fisher=False)),
                v_rms=float(np.sqrt(np.mean(vr ** 2))))


def detect(sig, base):
    r = {k: sig[k] / max(base[k], 1e-9) for k in sig}
    alarm = dict(r1=4, a1=4, am=4, belt=6, harm=4, sub=6, bp=4, env=8, kurt=2)
    h = {k: float(np.clip(1 - (r[k] - 1) / (alarm[k] - 1), 0, 1)) for k in alarm}
    health = min(h.values())
    fault = "none"
    # naming thresholds sit where each feature's health reaches 0.7 (yellow), so a yellow light always gets a name
    if health < 0.7:
        if r["env"] > 3:
            fault = "rolling bearing defect (outer race)"
        elif r["belt"] > 2.5:
            fault = "belt wear / slack belt (lines at belt frequency harmonics)"
        elif r["sub"] > 2.5:
            fault = "rotating stall: check damper position, filter and operating point"
        elif max(r["a1"], r["am"]) > 1.9 and max(r["a1"], r["am"]) > r["r1"]:
            fault = "pulley / shaft misalignment (high axial 1x)"
        elif r["harm"] > 1.9 and r["harm"] > r["r1"]:
            fault = "mechanical looseness"
        elif r["r1"] > 1.9:
            fault = "unbalance (clean impeller, then balance)"
        elif r["bp"] > 1.9:
            fault = "high blade-pass: check cut-off gap, inlet obstruction, damper vanes"
        else:
            fault = "unclear: analyst review"
    return dict(health=round(health, 2), fault=fault, v_rms=round(sig["v_rms"], 2), worst_feature=min(h, key=h.get))


WANT = {"healthy": "none", "unbalance": "unbalance", "belt": "belt", "misalignment": "misalignment",
        "looseness": "looseness", "bearing": "bearing", "stall": "stall", "blade_pass": "blade-pass"}

if __name__ == "__main__":
    print("Frequencies, Hz:", {k: round(float(v), 2) for k, v in frequencies().items()})
    runs = [features(*simulate("healthy", seed=s)) for s in range(5)]
    base = {k: float(np.mean([x[k] for x in runs])) for k in runs[0]}
    cases = [("healthy", 1)] + [(f, s) for f in list(WANT)[1:] for s in (0.3, 1.0)]
    ok = miss = 0; hok = False   # named faults, mild faults missed, healthy case clean
    print(f"\n{'true condition':<16}{'sev':>4}  {'health':>6}  {'v mm/s':>7}  detected")
    for f, s in cases:
        r = detect(features(*simulate(f, s, seed=99)), base)
        print(f"{f:<16}{s:>4}  {r['health']:>6}  {r['v_rms']:>7}  {r['fault']}")
        good = bool(WANT[f] in r["fault"])
        if f == "healthy":
            hok = good
        else:
            ok += good; miss += (not good) and s < 0.5 and r["fault"] == "none"
    print(f"\nnamed {ok} of {len(cases) - 1} faults; {miss} mild faults still rated healthy; healthy case {'rated healthy' if hok else 'FALSE ALARM'}")
