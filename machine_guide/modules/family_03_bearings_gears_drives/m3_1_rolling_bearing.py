"""Machine 3.1 - rolling-element bearing (deep groove ball bearing 6205 on a 4-pole motor, 1480 rpm).

Signal-level simulation: acceleration on the bearing housing (g), 25.6 kHz, 2 s, plus a temperature.
Faults: outer race, inner race, ball, cage, poor lubrication, electrical fluting (VFD bearing currents),
loose fit / ring creep. Then detects the fault from the envelope spectrum (BPFO, BPFI, 2xBSF, FTF),
kurtosis, high-frequency noise, a narrow-band hump and shaft harmonics. All values are *example* values.
Safety-related alerts: none (production / reliability faults only)

Run:  python -I m3_1_rolling_bearing.py      (needs numpy and scipy)
"""
import numpy as np
from scipy.signal import butter, sosfiltfilt, hilbert
from scipy.stats import kurtosis

CFG = dict(rpm=1480, n_balls=9, d=7.94, D=39.04, phi=0.0)     # 6205 geometry (verify against catalogue)
FS, T = 25600, 2.0
RES = 4500                                                     # housing resonance excited by impacts, Hz
FAULTS = ["healthy", "outer_race", "inner_race", "ball", "cage", "lubrication", "fluting", "loose_fit"]


def frequencies(c=CFG):
    fr = c["rpm"] / 60
    r = c["d"] / c["D"] * np.cos(np.radians(c["phi"]))
    return dict(fr=fr, bpfo=c["n_balls"] / 2 * fr * (1 - r), bpfi=c["n_balls"] / 2 * fr * (1 + r),
                ftf=fr / 2 * (1 - r), bsf=c["D"] / (2 * c["d"]) * fr * (1 - r * r))


def _impacts(rate, t, rng, amp_fn=lambda tk: 1.0):
    imp = np.zeros_like(t)
    tk = rng.uniform(0, 1 / rate)
    while tk < t[-1]:
        imp[int(tk * FS)] = amp_fn(tk)
        tk += (1 / rate) * (1 + 0.01 * rng.standard_normal())          # 1 % slip
    tr = np.arange(int(0.003 * FS)) / FS
    ring = np.exp(-1200 * tr) * np.sin(2 * np.pi * RES * tr)
    return np.convolve(imp, ring)[: t.size]


def simulate(fault="healthy", sev=1.0, seed=0, c=CFG):
    rng = np.random.default_rng(seed)
    f = frequencies(c)
    t = np.arange(int(FS * T)) / FS
    w = 2 * np.pi * f["fr"]
    x = 0.04 * np.sin(w * t + rng.uniform(0, 6)) + 0.015 * np.sin(2 * w * t + rng.uniform(0, 6))
    x += 0.02 * rng.standard_normal(t.size)
    temp = 55 + rng.normal(0, 0.8)                                     # deg C housing (example)
    hfband = butter(4, [2000, 10000], "bandpass", fs=FS, output="sos")
    if fault == "outer_race":
        x += 0.12 * sev * _impacts(f["bpfo"], t, rng)
    elif fault == "inner_race":
        x += 0.16 * sev * _impacts(f["bpfi"], t, rng, lambda tk: 0.5 * (1 + np.cos(w * tk)))
    elif fault == "ball":
        x += 0.14 * sev * _impacts(2 * f["bsf"], t, rng, lambda tk: 0.5 * (1 + np.cos(2 * np.pi * f["ftf"] * tk)))
    elif fault == "cage":
        x += 0.012 * sev * sosfiltfilt(hfband, rng.standard_normal(t.size)) * 6 * (1 + np.cos(2 * np.pi * f["ftf"] * t))
    elif fault == "lubrication":
        x += 0.02 * sev * sosfiltfilt(hfband, rng.standard_normal(t.size)) * 6
        temp += 10 * sev
    elif fault == "fluting":
        x += 0.004 * sev * np.sin(2 * np.pi * 2200 * t) * (1 + 0.3 * np.cos(2 * np.pi * f["bpfo"] * t))
    elif fault == "loose_fit":
        for k in range(1, 9):
            x += 0.006 * sev / k ** 0.5 * np.sin(k * w * t + rng.uniform(0, 6))
        temp += 2 * sev
    return dict(x=x, temp=temp)


PRESENT, SB_FRAC, TOL = 6.0, 0.6, 0.02          # Simbad: peak / local median floor >= 6, sidebands at 0.6 x 6, +-2 %
AT_BIRTH_DB, AT_BIRTH_LOW_DB, RISE_DB, KURT_LIM = 3.0, -6.0, 6.0, 4.0
LABELS = ("BPFO", "BPFI", "BSF", "FTF")
BALL_2X = True          # count 2xBSF as a ball fundamental (proposed change to Simbad; False = Simbad as it is)


def find_peak(fq, E, target, tol=TOL):
    """Simbad findPeak: largest bin within +-tol (at least 2 bins), against the median of a 6x wider window around it."""
    df = fq[1] - fq[0]
    half = max(target * tol, 2 * df)
    lo, hi = int(np.floor((target - half) / df)), int(np.ceil((target + half) / df))
    k = lo + int(np.argmax(E[lo:hi + 1]))
    outer = max(6 * half, 20 * df)
    olo, ohi = max(1, int(np.floor((target - outer) / df))), int(np.ceil((target + outer) / df))
    around = np.r_[E[olo:lo], E[hi + 1:ohi + 1]]
    return float(fq[k]), float(E[k]), float(E[k] / max(np.median(around), 1e-15))


def features(sig, c=CFG):
    x = sig["x"]
    f = frequencies(c)
    lab_hz = dict(BPFO=f["bpfo"], BPFI=f["bpfi"], BSF=f["bsf"], FTF=f["ftf"])
    n = x.size
    fq = np.fft.rfftfreq(n, 1 / FS)
    A = np.abs(np.fft.rfft(x * np.hanning(n))) * 2 / n
    env = np.abs(hilbert(sosfiltfilt(butter(4, [2000, 8000], "bandpass", fs=FS, output="sos"), x)))   # Simbad band 2-8 kHz
    env -= env.mean()
    E = np.abs(np.fft.rfft(env * np.hanning(n))) * 2 / n
    out = {}
    for lab, f0 in lab_hz.items():
        for h in (1, 2, 3):
            hz, amp, ratio = find_peak(fq, E, h * f0)
            k = round(hz / f["fr"])                                    # whole shaft order guard (single shaft)
            on_order = k >= 1 and abs(hz - k * f["fr"]) <= max(0.5 * (fq[1] - fq[0]), 0.003 * hz) and \
                abs(hz - k * f["fr"]) < abs(hz - h * f0)
            out[f"{lab}_{h}"] = 0.0 if on_order else ratio
            out[f"{lab}_{h}_amp"] = amp
        mod = f["fr"] if lab == "BPFI" else f["ftf"] if lab == "BSF" else 0
        out[f"{lab}_sb"] = sum(find_peak(fq, E, f0 + s * mod)[2] >= SB_FRAC * PRESENT for s in (-1, 1)) if mod else 0
    hf = sosfiltfilt(butter(4, [2000, 10000], "bandpass", fs=FS, output="sos"), x)
    band = (fq > 1500) & (fq < 3000)
    out.update(kurt=float(kurtosis(x, fisher=False)), hf=float(np.sqrt(np.mean(hf ** 2))),
               hump=float(A[band].max() / np.median(A[band])),
               harm=sum(_amp_at(fq, A, k * f["fr"]) for k in range(3, 9)), temp=sig["temp"])
    return out


def _amp_at(fq, A, f0, tol=0.01):
    half = max(f0 * tol, 1.5 * (fq[1] - fq[0]))
    m = (fq > f0 - half) & (fq < f0 + half)
    return float(A[m].max()) if m.any() else 0.0


def bearing_lines(sig, base, ball_2x=None):
    """Simbad evidence per line -> (severity text, evidence, facts)."""
    ball_2x = BALL_2X if ball_2x is None else ball_2x
    db = lambda a, b: 20 * np.log10(max(a, 1e-15) / max(b, 1e-15))
    res = {}
    for lab in LABELS:
        pres = {h: sig[f"{lab}_{h}"] >= PRESENT for h in (1, 2, 3)}
        fund = 2 if (lab == "BSF" and ball_2x and not pres[1] and pres[2]) else 1
        if not pres[fund]:
            res[lab] = (0.0, "Normal"); continue
        others = [h for h in (1, 2, 3) if h != fund and pres[h]]
        sb = sig[f"{lab}_sb"]
        if not (others or sb or sig[f"{lab}_{fund}"] >= 4 / 3 * PRESENT):
            res[lab] = (0.0, "Normal"); continue                     # lone peak: information - watch
        d = db(sig[f"{lab}_{fund}_amp"], base[f"{lab}_{fund}_amp"])
        if base[f"{lab}_{fund}"] >= PRESENT and AT_BIRTH_LOW_DB < d < AT_BIRTH_DB:
            res[lab] = (0.0, "Normal"); continue                     # birth-run rule
        ev = 1.5 + len(others) + (1 if sb else 0) + (1 if d > RISE_DB else -1) + (0.5 if sig["kurt"] > KURT_LIM else 0)
        if not others and not sb:
            ev = min(ev, 1)
        ev = np.floor(ev) if (others or sb) else ev
        sev = "Critical" if ev >= 4 else "Warning" if ev >= 3 else "Attention" if ev >= 1 else "Normal"
        res[lab] = (float(ev), sev)
    return res


H_OF = {"Normal": 1.0, "Attention": 0.65, "Warning": 0.4, "Critical": 0.15}


def detect(sig, base, ball_2x=None):
    lines = bearing_lines(sig, base, ball_2x)
    r = {k: sig[k] / max(base[k], 1e-12) for k in ("hf", "hump", "harm")}
    dT = sig["temp"] - base["temp"]
    h = {lab: H_OF[lines[lab][1]] for lab in LABELS}
    # non-line signs: +6 dB over the birth run = yellow (Simbad RMS rule), temperature +5 K
    h.update(hf=1 - 0.3 * (20 * np.log10(r["hf"]) / 6), hump=1 - 0.3 * (20 * np.log10(r["hump"]) / 6),
             harm=1 - 0.3 * (20 * np.log10(r["harm"]) / 6), temp=1 - 0.3 * dT / 5)
    h = {k: float(np.clip(v, 0, 1)) for k, v in h.items()}
    health = min(h.values())
    fault = "none"
    counted = sorted([lab for lab in LABELS if lines[lab][1] != "Normal"], key=lambda l: -lines[l][0])
    if health < 0.7:
        if h["hump"] < 0.7 and sig["kurt"] < KURT_LIM and not counted:
            fault = "electrical fluting (narrow hump 1.5-3 kHz, no impacts): check shaft grounding, insulated bearing, VFD common-mode"
        elif counted:
            lab = "BSF" if "BSF" in counted and "FTF" in counted else counted[0]
            fault = {"BPFO": "outer race defect (envelope lines at BPFO)",
                     "BPFI": "inner race defect (envelope lines at BPFI, 1x sidebands)",
                     "BSF": "rolling element (ball) defect (envelope lines at BSF / 2xBSF, FTF sidebands)",
                     "FTF": "cage defect (envelope lines at FTF): replace soon - cage failures progress fast"}[lab] + \
                f" - {lines[lab][1]}"
        elif h["harm"] < 0.7:
            fault = "loose fit / ring creep (shaft harmonics 3-8x up): check housing and shaft fits"
        elif h["hf"] < 0.7 or h["temp"] < 0.7:
            fault = "poor lubrication (high-frequency noise / temperature up, no defect lines): re-grease, check grease type and amount"
        else:
            fault = "unclear: analyst review"
    return dict(health=round(health, 2), fault=fault, kurt=round(sig["kurt"], 2), worst=min(h, key=h.get))


def baseline(n=5):
    runs = [features(simulate("healthy", seed=s)) for s in range(n)]
    return {k: float(np.mean([x[k] for x in runs])) for k in runs[0]}


def summary(base):
    return {k: round(base[k], 3) for k in ("kurt", "hf", "hump", "harm", "temp", "BPFO_1", "BPFI_1", "BSF_1", "FTF_1")}


WANT = {"healthy": "none", "outer_race": "outer race", "inner_race": "inner race", "ball": "ball", "cage": "cage",
        "lubrication": "lubrication", "fluting": "fluting", "loose_fit": "loose fit"}

if __name__ == "__main__":
    f = frequencies()
    print("Fault frequencies, Hz:", {k: round(v, 2) for k, v in f.items()})
    base = baseline()
    print("Baseline:", summary(base))
    cases = [("healthy", 1)] + [(fl, s) for fl in FAULTS[1:] for s in (0.3, 1.0)]
    ok = miss = 0; hok = False   # named faults, mild faults missed, healthy case clean
    print(f"\n{'true condition':<14}{'sev':>4}  {'health':>6} {'kurt':>5}  {'worst':<6} detected")
    for fl, s in cases:
        r = detect(features(simulate(fl, s, seed=99)), base)
        print(f"{fl:<14}{s:>4}  {r['health']:>6} {r['kurt']:>5}  {r['worst']:<6} {r['fault']}")
        good = bool(WANT[fl] in r["fault"])
        if fl == "healthy":
            hok = good
        else:
            ok += good; miss += (not good) and s < 0.5 and r["fault"] == "none"
    print(f"\nnamed {ok} of {len(cases) - 1} faults; {miss} mild faults still rated healthy; healthy case {'rated healthy' if hok else 'FALSE ALARM'}")
