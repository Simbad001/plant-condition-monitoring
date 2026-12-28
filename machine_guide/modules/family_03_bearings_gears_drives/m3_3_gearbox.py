"""Machine 3.3 - parallel-shaft gearbox (single stage helical, z1 = 23 pinion, z2 = 41 wheel, input 1500 rpm).

Signal-level simulation: housing acceleration (g), 12.8 kHz, 4 s (= 100 pinion turns of exactly 512 samples),
plus an oil debris count. Faults: uniform wear, pitting on the pinion, pinion eccentricity, wheel eccentricity,
broken pinion tooth, misalignment, input bearing outer race, oil debris.
Detection uses the Simbad gear rules (change against the healthy baseline: mesh +6 dB or sideband energy x2 =
Warning, +12 dB or x4 = Critical; sideband spacing names the gear) plus TSA/FM4, which in Simbad is information only.
All values are *example* values.
Safety-related alerts: none (production / reliability faults only)

Run:  python -I m3_3_gearbox.py      (needs numpy and scipy)
"""
import numpy as np
from scipy.signal import butter, sosfiltfilt, hilbert
from scipy.stats import kurtosis

Z1, Z2, FR = 23, 41, 25.0                 # pinion teeth, wheel teeth, input shaft Hz (1500 rpm)
FO = FR * Z1 / Z2                          # output shaft Hz
GMF = Z1 * FR                              # 575 Hz
FS, T = 12800, 4.0
SPR = int(FS / FR)                         # 512 samples per pinion turn
BPFO = 3.585 * FR                          # input bearing 6205 outer race (orders from 3.1)
FAULTS = ["healthy", "wear", "pitting", "pinion_ecc", "wheel_ecc", "broken_tooth", "misalignment", "bearing", "oil_debris"]


def simulate(fault="healthy", sev=1.0, seed=0):
    rng = np.random.default_rng(seed)
    is_ = lambda f: fault == f
    t = np.arange(int(FS * T)) / FS
    wi, wo = 2 * np.pi * FR * t, 2 * np.pi * FO * t
    A = np.array([0.30, 0.10, 0.04]) * (1 + rng.normal(0, 0.04, 3))
    if is_("wear"):
        A *= [1 + 0.3 * sev, 1 + 1.5 * sev, 1 + 2.0 * sev]
    if is_("misalignment"):
        A[1] *= 1 + 0.8 * sev
    if is_("pitting"):
        A[0] *= 1 + 0.2 * sev
    m = 0.03 * np.cos(wi + rng.uniform(0, 6)) + 0.03 * np.cos(wo + rng.uniform(0, 6))     # normal small modulation
    if is_("pinion_ecc"):
        m += 0.25 * sev * np.cos(wi + 0.5)
    if is_("wheel_ecc"):
        m += 0.25 * sev * np.cos(wo + 0.5)
    if is_("pitting"):
        m += sev * (0.12 * np.cos(wi) + 0.10 * np.cos(2 * wi + 1) + 0.08 * np.cos(3 * wi + 2))
    if is_("misalignment"):
        m += 0.08 * sev * np.cos(2 * wi)
    if is_("broken_tooth"):                                                               # one tooth: dip once per turn
        ph = (wi / (2 * np.pi)) % 1.0
        m -= 0.5 * sev * np.exp(-0.5 * ((ph - 0.3) / (0.5 / Z1)) ** 2)
    x = sum(A[k] * (1 + m) * np.sin((k + 1) * 2 * np.pi * GMF * t + rng.uniform(0, 6)) for k in range(3))
    x += 0.03 * np.sin(wi + rng.uniform(0, 6)) + 0.015 * (1 + (3 * sev if is_("misalignment") else 0)) * \
        np.sin(2 * wi + rng.uniform(0, 6))
    x += 0.05 * rng.standard_normal(t.size)
    if is_("broken_tooth"):                                                               # impact at the tooth
        imp = np.zeros_like(t); imp[(np.arange(100) * SPR + int(0.3 * SPR))] = 1
        tr = np.arange(int(0.003 * FS)) / FS
        x += 0.5 * sev * np.convolve(imp, np.exp(-1500 * tr) * np.sin(2 * np.pi * 3000 * tr))[: t.size]
    if is_("bearing"):
        imp = np.zeros_like(t); tk = rng.uniform(0, 1 / BPFO)
        while tk < T:
            imp[int(tk * FS)] = 1; tk += (1 / BPFO) * (1 + 0.01 * rng.standard_normal())
        tr = np.arange(int(0.003 * FS)) / FS
        x += 0.15 * sev * np.convolve(imp, np.exp(-1200 * tr) * np.sin(2 * np.pi * 4500 * tr))[: t.size]
    debris = 10 * np.exp(rng.normal(0, 0.12)) * (1 + 4 * sev if is_("oil_debris") else 1) * \
        (1 + 0.5 * sev if is_("wear") or is_("pitting") else 1)                          # ferrous particles / h
    return dict(x=x, debris=debris)


def find_peak(fq, A, target, tol):
    df = fq[1] - fq[0]
    half = max(target * tol, 2 * df)
    lo, hi = int(np.floor((target - half) / df)), int(np.ceil((target + half) / df))
    k = lo + int(np.argmax(A[lo:hi + 1]))
    outer = max(6 * half, 20 * df)
    olo, ohi = max(1, int(np.floor((target - outer) / df))), min(A.size - 1, int(np.ceil((target + outer) / df)))
    around = np.r_[A[olo:lo], A[hi + 1:ohi + 1]]
    return float(A[k]), float(A[k] / max(np.median(around), 1e-15))


def fm4(x):
    """TSA over pinion turns, then the difference signal (mesh harmonics and shaft orders 1-2 removed): kurtosis."""
    n = (x.size // SPR) * SPR
    avg = x[:n].reshape(-1, SPR).mean(axis=0)
    X = np.fft.rfft(avg)
    keep = np.ones(X.size, bool)
    keep[[k * Z1 for k in range(1, X.size // Z1 + 1) if k * Z1 < X.size]] = False
    keep[[0, 1, 2]] = False
    d = np.fft.irfft(np.where(keep, X, 0), SPR)
    return float(kurtosis(d, fisher=False))


def features(sig):
    x = sig["x"]
    n = x.size
    fq = np.fft.rfftfreq(n, 1 / FS)
    A = np.abs(np.fft.rfft(x * np.hanning(n))) * 2 / n * 2
    out = {}
    for k in (1, 2, 3):
        out[f"gmf{k}"], _ = find_peak(fq, A, k * GMF, 0.01)
    for lab, f0 in (("in", FR), ("out", FO)):
        for j in (1, 2, 3):
            out[f"sb_{lab}{j}"] = float(np.sqrt(sum(find_peak(fq, A, GMF + s * j * f0, 0.0005)[0] ** 2 for s in (-1, 1))))
        out[f"ser_{lab}"] = sum(out[f"sb_{lab}{j}"] ** 2 for j in (1, 2, 3)) / out["gmf1"] ** 2
    out["shaft2x"], _ = find_peak(fq, A, 2 * FR, 0.01)
    env = np.abs(hilbert(sosfiltfilt(butter(4, [2000, 6000], "bandpass", fs=FS, output="sos"), x)))
    env -= env.mean()
    E = np.abs(np.fft.rfft(env * np.hanning(n))) * 2 / n
    r = [find_peak(fq, E, h * BPFO, 0.02)[1] for h in (1, 2, 3)]
    out["bpfo_present"] = float(r[0] >= 6 and (r[1] >= 6 or r[2] >= 6 or r[0] >= 8))      # Simbad line rule
    out["fm4"] = fm4(x)
    out["kurt"] = float(kurtosis(x, fisher=False))
    out["debris"] = sig["debris"]
    return out


def detect(sig, base):
    dB = lambda k: 20 * np.log10(max(sig[k], 1e-12) / max(base[k], 1e-12))
    g_in, g_out = sig["ser_in"] / base["ser_in"], sig["ser_out"] / base["ser_out"]
    rise = dB("gmf1")
    mesh = "Critical" if rise > 12 or max(g_in, g_out) > 4 else "Warning" if rise > 6 or max(g_in, g_out) > 2 else "Normal"
    harm = max(dB("gmf2"), dB("gmf3"))
    h = {"mesh": {"Normal": 1.0, "Warning": 0.4, "Critical": 0.15}[mesh],
         "harm": 1 - 0.3 * harm / 6, "shaft2x": 1 - 0.3 * dB("shaft2x") / 6,
         "bearing": 0.65 if sig["bpfo_present"] else 1.0,
         "fm4": 1 - 0.3 * (sig["fm4"] / base["fm4"] - 1) / 1.0,           # yellow at x2                                # info only in Simbad
         "debris": 1 - 0.3 * (sig["debris"] / base["debris"] - 1) / 1.0}
    h = {k: float(np.clip(v, 0, 1)) for k, v in h.items()}
    health = min(h.values())
    gear = "pinion (input)" if g_in >= g_out else "wheel (output)"
    first_only = lambda lab: dB(f"sb_{lab}1") > 2 and max(dB(f"sb_{lab}2"), dB(f"sb_{lab}3")) < 6
    fault = "none"
    if health < 0.7:
        if sig["bpfo_present"]:
            fault = "input bearing outer race (envelope line at BPFO) - see chapter 3.1"
        elif h["fm4"] < 0.7:
            fault = "local tooth damage on the pinion (TSA FM4 up, once-per-turn pattern) - INFORMATION ONLY: " \
                    "not reliable on real data for broken/chipped teeth; inspect with borescope"
        elif h["shaft2x"] < 0.7 or (mesh != "Normal" and dB("sb_in2") > 6 and
                                                    dB("sb_in3") < 6 and dB("sb_in2") > dB("sb_in1") + 3):
            fault = "misalignment (2x shaft line, 2x GMF or 2x-shaft sidebands up; looseness can also raise 2x): check shaft alignment and housing distortion"
        elif mesh != "Normal" and first_only("in" if g_in >= g_out else "out"):
            fault = f"eccentricity / runout of the {gear} (only 1x sidebands grew, mesh {mesh}): check runout, bore and fit"
        elif mesh != "Normal" and max(g_in, g_out) > 2:
            fault = f"pitting / distributed flank damage on the {gear} (sideband energy x{max(g_in, g_out):.1f}, several orders, mesh {mesh}): inspect flanks, oil analysis"
        elif h["harm"] < 0.7:
            fault = "uniform wear / profile change (2x and 3x GMF up, few sidebands): inspect contact pattern, oil analysis"
        elif mesh != "Normal":
            why = ([f"mesh amplitude up {rise:+.1f} dB (load or wear)"] if rise > 6 else []) + ([f"mesh sidebands x{max(g_in, g_out):.1f} over the healthy run"] if max(g_in, g_out) > 2 else [])
            fault = f"{' and '.join(why)} - {mesh}: check load first, then inspect"
        elif h["debris"] < 0.7:
            fault = "oil debris up with vibration normal (early wear): oil analysis, ferrography, filter check"
        else:
            fault = "unclear: analyst review"
    return dict(health=round(health, 2), fault=fault, mesh=mesh, fm4=round(sig["fm4"], 2), worst=min(h, key=h.get))


def baseline(n=5):
    runs = [features(simulate("healthy", seed=s)) for s in range(n)]
    return {k: float(np.mean([x[k] for x in runs])) for k in runs[0]}


WANT = {"healthy": "none", "wear": "uniform wear", "pitting": "pitting", "pinion_ecc": "eccentricity / runout of the pinion",
        "wheel_ecc": "eccentricity / runout of the wheel", "broken_tooth": "tooth damage", "misalignment": "misalignment",
        "bearing": "bearing", "oil_debris": "oil debris"}

if __name__ == "__main__":
    base = baseline()
    print(f"GMF {GMF:.1f} Hz, output {FO:.3f} Hz; baseline: GMF {base['gmf1']:.3f} g, SER in {base['ser_in']:.4f}, "
          f"SER out {base['ser_out']:.4f}, FM4 {base['fm4']:.2f}")
    cases = [("healthy", 1)] + [(f, s) for f in FAULTS[1:] for s in (0.3, 1.0)]
    ok = miss = 0; hok = False   # named faults, mild faults missed, healthy case clean
    print(f"\n{'true condition':<14}{'sev':>4}  {'health':>6} {'mesh':<9} {'FM4':>5}  {'worst':<8} detected")
    for f, s in cases:
        r = detect(features(simulate(f, s, seed=99)), base)
        print(f"{f:<14}{s:>4}  {r['health']:>6} {r['mesh']:<9} {r['fm4']:>5}  {r['worst']:<8} {r['fault']}")
        good = bool(WANT[f] in r["fault"])
        if f == "healthy":
            hok = good
        else:
            ok += good; miss += (not good) and s < 0.5 and r["fault"] == "none"
    print(f"\nnamed {ok} of {len(cases) - 1} faults; {miss} mild faults still rated healthy; healthy case {'rated healthy' if hok else 'FALSE ALARM'}")
