"""Machine 1.1 Centrifugal pump: simulate healthy and faulty vibration, then detect the fault.

Plug-in module for the plant core: detect(signal, fs, cfg) returns a dict with a health
number 0..1 and a named fault, so the core never needs to know how the analysis works.

All machine values are EXAMPLES from the guide chapter (2960 rpm, 6 vanes, bearing 6309).
Safety-related alerts: none (production / reliability faults only)
Limits are rules of thumb and must be tuned on the plant's own repair results.

Run:  python m1_1_centrifugal_pump.py      (needs numpy and scipy)
"""
import numpy as np
from scipy.signal import butter, sosfiltfilt, hilbert
from scipy.stats import kurtosis

CFG = dict(rpm=2960, vanes=6, n_balls=8, d=17.462, D=72.5, phi=0.0)


def frequencies(c=CFG):
    fr = c["rpm"] / 60
    r = c["d"] / c["D"] * np.cos(np.radians(c["phi"]))
    return dict(fr=fr, vp=c["vanes"] * fr,
                bpfo=c["n_balls"] / 2 * fr * (1 - r), bpfi=c["n_balls"] / 2 * fr * (1 + r),
                ftf=fr / 2 * (1 - r), bsf=c["D"] / (2 * c["d"]) * fr * (1 - r * r))


def simulate(fault="healthy", sev=1.0, fs=25600, T=2.0, seed=1, c=CFG):
    """Acceleration in g. fault: healthy, unbalance, misalignment, outer_race, inner_race, rolling_element, cavitation, looseness."""
    rng = np.random.default_rng(seed)
    f = frequencies(c)
    t = np.arange(int(fs * T)) / fs
    w = 2 * np.pi * f["fr"]
    x = 0.05 * np.sin(w * t) + 0.02 * np.sin(2 * w * t + 0.4) + 0.03 * np.sin(2 * np.pi * f["vp"] * t)
    x += 0.02 * rng.standard_normal(t.size)
    if fault == "unbalance":
        x += 0.25 * sev * np.sin(w * t + 0.3)
    elif fault == "misalignment":
        x += 0.20 * sev * np.sin(2 * w * t + 1.0) + 0.06 * sev * np.sin(w * t)
    elif fault == "looseness":
        for k in range(1, 9):
            x += 0.06 * sev / k ** 0.5 * np.sin(k * w * t + rng.uniform(0, 6))
        x += 0.03 * sev * np.sin(0.5 * w * t)
    elif fault in ("outer_race", "inner_race"):
        # train of decaying 3.5 kHz resonance bursts at the defect rate, 1 % random slip
        rate = f["bpfo"] if fault == "outer_race" else f["bpfi"]
        imp = np.zeros_like(t)
        tk = 0.0
        while tk < T:
            i = int(tk * fs)
            if i < t.size:
                amp = 1.0
                if fault == "inner_race":  # load zone modulation once per turn
                    amp = 0.5 * (1 + np.cos(w * tk))
                imp[i] = amp
            tk += (1 / rate) * (1 + 0.01 * rng.standard_normal())
        tr = np.arange(int(0.004 * fs)) / fs
        ring = np.exp(-900 * tr) * np.sin(2 * np.pi * 3500 * tr)
        x += 0.8 * sev * np.convolve(imp, ring)[: t.size]
    elif fault == "rolling_element":
        # a damaged ball hits both races once per spin turn: bursts at 2 x BSF, strength modulated by the cage (FTF)
        imp = np.zeros_like(t)
        tk = 0.0
        while tk < T:
            i = int(tk * fs)
            if i < t.size:
                imp[i] = 0.5 * (1 + np.cos(2 * np.pi * f["ftf"] * tk))
            tk += (1 / (2 * f["bsf"])) * (1 + 0.01 * rng.standard_normal())
        tr = np.arange(int(0.004 * fs)) / fs
        ring = np.exp(-900 * tr) * np.sin(2 * np.pi * 3500 * tr)
        x += 0.8 * sev * np.convolve(imp, ring)[: t.size]
    elif fault == "cavitation":
        sos = butter(4, [2000, 10000], "bandpass", fs=fs, output="sos")
        x += 0.25 * sev * sosfiltfilt(sos, rng.standard_normal(t.size)) * (1 + 0.5 * rng.standard_normal(t.size) ** 2)
    return t, x


def velocity_rms(x, fs):
    """Overall velocity, mm/s RMS, 10 Hz to 1 kHz, by integrating in the frequency domain."""
    X = np.fft.rfft(x * 9.81)
    fq = np.fft.rfftfreq(x.size, 1 / fs)
    band = (fq >= 10) & (fq <= 1000)
    V = np.zeros_like(X)
    V[band] = X[band] / (2j * np.pi * fq[band])
    v = np.fft.irfft(V, x.size) * 1000
    return float(np.sqrt(np.mean(v ** 2)))


def amp_at(fq, A, f0, tol=0.02):
    m = (fq > f0 * (1 - tol)) & (fq < f0 * (1 + tol))
    return float(A[m].max()) if m.any() else 0.0


def features(x, fs, c=CFG):
    f = frequencies(c)
    n = x.size
    A = np.abs(np.fft.rfft(x * np.hanning(n))) * 2 / n
    fq = np.fft.rfftfreq(n, 1 / fs)
    sos = butter(4, [500, 10000], "bandpass", fs=fs, output="sos")
    env = np.abs(hilbert(sosfiltfilt(sos, x)))
    env -= env.mean()
    E = np.abs(np.fft.rfft(env * np.hanning(n))) * 2 / n
    floor = float(np.median(E[(fq > 5) & (fq < 1000)])) + 1e-12
    hf = sosfiltfilt(butter(4, [2000, 10000], "bandpass", fs=fs, output="sos"), x)
    return dict(
        v_rms=velocity_rms(x, fs),
        kurt=float(kurtosis(x, fisher=False)),
        a1x=amp_at(fq, A, f["fr"]), a2x=amp_at(fq, A, 2 * f["fr"]),
        harm=sum(amp_at(fq, A, k * f["fr"]) for k in range(3, 9)),
        bpfo=sum(amp_at(fq, E, k * f["bpfo"]) for k in (1, 2, 3)) / floor,
        bpfi=sum(amp_at(fq, E, k * f["bpfi"]) for k in (1, 2, 3)) / floor,
        bsf=sum(amp_at(fq, E, k * 2 * f["bsf"]) for k in (1, 2, 3)) / floor,   # rolling element: envelope lines at 2 x BSF
        hf_rms=float(np.sqrt(np.mean(hf ** 2))),
        env_floor=floor,   # median envelope-spectrum level: random (cavitation) energy lifts it as much as the HF RMS
    )


def suction_link(npsh_series):
    """npsh_series: [(NPSH margin or NPSHa in m, hf_rms ratio), ...] over >= 4 operating points.
    Returns 'confirmed' (HF rises as the margin falls), 'not linked', or None (no data / in between)."""
    if npsh_series is None or len(npsh_series) < 4:
        return None
    from scipy.stats import spearmanr
    m_, h_ = zip(*npsh_series)
    rho = spearmanr(m_, h_).correlation
    if rho <= -0.8 and max(h_) / max(min(h_), 1e-12) >= 1.5:
        return "confirmed"
    return "not linked" if rho > -0.3 else None


def detect(x, fs, base, c=CFG, npsh_series=None):
    """Compare with a healthy baseline (features of a healthy run). Returns health 0..1 and the fault.
    Cavitation is NAMED only when suction data confirm it (npsh_series, see suction_link): on real bearing data
    (CWRU) a broadband HF rise without a clear bearing comb was common, so vibration alone cannot tell the two apart."""
    ft = features(x, fs, c)
    ratio = {k: ft[k] / max(base[k], 1e-9) for k in ft}
    # health of each feature: 1 at baseline, 0 at the alarm ratio (example: x4 velocity, x8 envelope)
    alarm = dict(v_rms=4, a1x=4, a2x=4, harm=4, bpfo=8, bpfi=8, bsf=8, hf_rms=4, kurt=2)
    h = {k: float(np.clip(1 - (ratio[k] - 1) / (alarm[k] - 1), 0, 1)) for k in alarm}
    health = min(h.values())
    # random share of the HF rise: bearing impacts lift the HF RMS more than the
    # envelope floor (simulation 0.4-0.9), random cavitation noise lifts both about equally (1.2-1.3). Limit 1.0 = EXAMPLE.
    rnd = ratio.get("env_floor", 1.0) / max(ratio["hf_rms"], 1e-9)
    broadband = ratio["hf_rms"] > 1.9 and rnd >= 1.0
    link = suction_link(npsh_series) if broadband else None
    fault = "none"
    if health < 0.7:
        # naming thresholds sit where each feature's health reaches 0.7 (yellow), so a yellow light always gets a name
        # rules follow section 6 of the chapter; the order matters
        if ratio["bpfo"] > 3 and ratio["bpfo"] > ratio["bpfi"]:
            fault = "outer race bearing defect"
        elif ratio["bpfi"] > 3:
            fault = "inner race bearing defect"
        elif ratio["bsf"] > 3:
            fault = "rolling element bearing defect (ball or roller; envelope at 2 x BSF)"
        elif broadband and ratio["bpfo"] < 3 and ratio["bpfi"] < 3 and ratio["bsf"] < 3:
            # cavitation is random broadband noise: only when no bearing defect tone is present (27 Dec fix:
            # ball damage used to be read as cavitation because no BSF check existed); named only with suction data
            if link == "confirmed":
                fault = "cavitation (HF rises as the NPSH margin falls)"
            elif link == "not linked":
                fault = "broadband HF rise not linked to suction (HF does not follow NPSH margin): check bearing, rubbing, flow noise"
            else:
                fault = "unclear: HF rise without bearing comb - cavitation or bearing damage (check suction pressure and bearing)"
        elif ratio["hf_rms"] > 1.9 and ratio["bpfo"] < 3 and ratio["bpfi"] < 3 and ratio["bsf"] < 3:
            fault = "unclear: HF rise is not random and has no bearing comb (analyst review)"
        elif ratio["harm"] > 1.9 and ratio["harm"] > ratio["a1x"]:
            fault = "mechanical looseness"
        elif ratio["a2x"] > 1.9 and ratio["a2x"] > ratio["a1x"]:
            fault = "misalignment"
        elif ratio["a1x"] > 1.9:
            fault = "unbalance"
        else:
            # early stage: name the strongest shaft-order pattern if it clearly stands out
            cand = {"unbalance": ratio["a1x"], "misalignment": ratio["a2x"], "mechanical looseness": ratio["harm"]}
            best = max(cand, key=cand.get)
            fault = f"early {best} (low confidence)" if cand[best] > 1.5 else "unclear: analyst review"
    if health < 0.7 and "bearing defect" in fault and link == "confirmed":
        fault += "; cavitation (HF rises as the NPSH margin falls)"
    zone = "A" if ft["v_rms"] <= 2.5 else "B" if ft["v_rms"] <= 4.0 else "C" if ft["v_rms"] <= 6.6 else "D"
    return dict(health=round(health, 2), fault=fault, iso_zone_example=zone, v_rms=round(ft["v_rms"], 2),
                worst_feature=min(h, key=h.get))


if __name__ == "__main__":
    fs = 25600
    f = frequencies()
    print("Fault frequencies, Hz:", {k: round(v, 1) for k, v in f.items()})
    # baseline = average of 5 healthy runs
    runs = [features(simulate("healthy", seed=s)[1], fs) for s in range(5)]
    base = {k: float(np.mean([r[k] for r in runs])) for k in runs[0]}
    cases = [("healthy", 1)] + [(fl, s) for fl in ("unbalance", "misalignment", "looseness", "outer_race", "inner_race", "rolling_element", "cavitation") for s in (0.3, 1.0)]
    ok = miss = 0; hok = False   # named faults, mild faults missed, healthy case clean
    print(f"\n{'true condition':<22}{'sev':>5}  {'health':>6}  {'zone':>4}  {'v mm/s':>7}  detected")
    for fl, s in cases:
        r = detect(simulate(fl, s, seed=99)[1], fs, base)
        print(f"{fl:<22}{s:>5}  {r['health']:>6}  {r['iso_zone_example']:>4}  {r['v_rms']:>7}  {r['fault']}")
        want = {"healthy": "none", "unbalance": "unbalance", "misalignment": "misalignment", "looseness": "looseness",
                "outer_race": "outer race", "inner_race": "inner race", "rolling_element": "rolling element",
                "cavitation": "cavitation"}[fl]
        good = bool(want in r["fault"]) and not r["fault"].startswith("unclear")   # "unclear: cavitation or bearing" is not a name
        if fl == "healthy":
            hok = good
        else:
            ok += good; miss += (not good) and s < 0.5 and r["fault"] == "none"
    print(f"\nnamed {ok} of {len(cases) - 1} faults; {miss} mild faults still rated healthy; healthy case {'rated healthy' if hok else 'FALSE ALARM'}")
