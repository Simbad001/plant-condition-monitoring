"""Machine 3.4 - planetary gearbox (one stage, ring fixed, sun input 1500 rpm, carrier output; Zs 21, Zp 30, Zr 81, 3 planets).

Signal-level simulation of the acceleration on the ring gear housing (g), 5120 Hz, 8 s. Each planet's mesh is seen
louder when that planet passes the sensor (planet-pass modulation, present in every healthy planetary).
Faults: sun tooth, planet tooth, ring tooth, uneven load sharing (one planet carries more), distributed wear,
oil debris. Detection: mesh rise and carrier-sideband energy against the healthy run (Simbad gear rules), and
fault lines found by demodulating the mesh band, counted only when they rose over the healthy run (birth-run rule
applied to planetary lines - a proposal; Simbad today checks these lines in the plain spectrum without a baseline).
All values are *example* values.
Safety-related alerts: none (production / reliability faults only)

Run:  python -I m3_4_planetary.py      (needs numpy and scipy)
"""
import numpy as np
from scipy.signal import butter, sosfiltfilt, hilbert

ZS, ZP, ZR, NP = 21, 30, 81, 3
F_SUN = 25.0
FC = F_SUN * ZS / (ZS + ZR)                 # carrier (output) Hz
GMF = ZR * FC                               # mesh frequency Hz
F_PP = NP * FC                              # planet pass = ring tooth fault frequency
F_SUNF = NP * (F_SUN - FC)                  # sun tooth fault
F_PLF = GMF / ZP                            # planet tooth fault (one flank); 2x when sun and ring side
FS, T = 5120, 8.0
FAULTS = ["healthy", "sun_tooth", "planet_tooth", "ring_tooth", "load_sharing", "wear", "oil_debris"]


def _pulses(rate, t, width=0.03):
    d = (rate * t) % 1.0
    d = np.minimum(d, 1 - d)
    return np.exp(-0.5 * (d / width) ** 2)


def simulate(fault="healthy", sev=1.0, seed=0):
    rng = np.random.default_rng(seed)
    is_ = lambda f: fault == f
    t = np.arange(int(FS * T)) / FS
    th = 2 * np.pi * FC * t + rng.uniform(0, 6)
    a = 0.3 * (1 + rng.normal(0, 0.04, NP))
    if is_("load_sharing"):
        a *= np.r_[1 + 0.6 * sev, np.full(NP - 1, 1 - 0.3 * sev)]
    H = np.array([1.0, 0.33, 0.13]) * (1 + rng.normal(0, 0.04, 3))
    if is_("wear"):
        H *= [1 + 0.3 * sev, 1 + 1.5 * sev, 1 + 2 * sev]
    sun_m = 0.35 * sev * _pulses(F_SUNF, t) if is_("sun_tooth") else 0.0
    ph = rng.uniform(0, 6, 3)
    x = np.zeros_like(t)
    for i in range(NP):
        ang = th + 2 * np.pi * i / NP
        w = (0.5 + 0.5 * np.cos(ang)) ** 2                                   # planet i near the sensor
        m = 1 - sun_m
        if is_("planet_tooth") and i == 0:
            m = m - 0.35 * sev * _pulses(2 * F_PLF, t)
        if is_("ring_tooth"):
            d = np.angle(np.exp(1j * (ang - 0.4)))                           # planet i passing the damaged ring tooth
            m = m - 0.5 * sev * np.exp(-0.5 * (d / 0.08) ** 2)
        x += a[i] * (0.3 + w) * m * sum(H[k] * np.sin((k + 1) * 2 * np.pi * GMF * t + ph[k]) for k in range(3))
    x += 0.01 * np.sin(2 * np.pi * F_PP * t + rng.uniform(0, 6))             # small structural planet-pass line
    x += 0.03 * np.sin(2 * np.pi * F_SUN * t + rng.uniform(0, 6))
    x += 0.05 * rng.standard_normal(t.size)
    debris = 10 * np.exp(rng.normal(0, 0.12)) * (1 + 4 * sev if is_("oil_debris") else 1) * \
        (1 + 0.5 * sev if fault in ("wear", "sun_tooth", "planet_tooth", "ring_tooth") else 1)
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


LINES = {"sun": F_SUNF, "planet": 2 * F_PLF, "ring": F_PP}


def features(sig):
    x = sig["x"]
    n = x.size
    fq = np.fft.rfftfreq(n, 1 / FS)
    A = np.abs(np.fft.rfft(x * np.hanning(n))) * 2 / n * 2
    out = {f"gmf{k}": find_peak(fq, A, k * GMF, 0.005)[0] for k in (1, 2, 3)}
    sb = {k: np.sqrt(sum(find_peak(fq, A, GMF + s * k * FC, 0.0005)[0] ** 2 for s in (-1, 1))) for k in range(1, 7)}
    out["ser_pp"] = float(sum(sb[k] ** 2 for k in (3, 6)) / out["gmf1"] ** 2)           # planet-pass family (normal)
    out["ser_c"] = float(sum(sb[k] ** 2 for k in (1, 2, 4, 5)) / out["gmf1"] ** 2)      # carrier orders: uneven planets
    env = np.abs(hilbert(sosfiltfilt(butter(4, [GMF - 140, GMF + 140], "bandpass", fs=FS, output="sos"), x)))
    env -= env.mean()
    E = np.abs(np.fft.rfft(env * np.hanning(n))) * 2 / n
    for lab, f0 in LINES.items():
        for h in (1, 2):
            out[f"{lab}{h}_amp"], out[f"{lab}{h}_r"] = find_peak(fq, E, h * f0, 0.005)
    raw = {lab: find_peak(fq, A, f0, 0.02)[1] for lab, f0 in LINES.items()}              # Simbad today: plain spectrum
    out.update({f"simbad_{k}": v for k, v in raw.items()})
    out["debris"] = sig["debris"]
    return out


def detect(sig, base):
    dB = lambda k: 20 * np.log10(max(sig[k], 1e-12) / max(base[k], 1e-12))
    rise = dB("gmf1")
    g_pp, g_c = sig["ser_pp"] / base["ser_pp"], sig["ser_c"] / base["ser_c"]
    mesh = "Critical" if rise > 12 or g_pp > 4 else "Warning" if rise > 6 or g_pp > 2 else "Normal"
    sev_of = {}
    for lab in LINES:                         # present (>= 6x floor) AND risen > 6 dB over the healthy run
        c = [sig[f"{lab}{h}_r"] >= 6 and dB(f"{lab}{h}_amp") > 6 for h in (1, 2)]
        sev_of[lab] = "Warning" if all(c) else "Attention" if c[0] or c[1] else "Normal"
    H = {"Normal": 1.0, "Attention": 0.65, "Warning": 0.4, "Critical": 0.15}
    h = {f"line_{k}": H[v] for k, v in sev_of.items()}
    # carrier-order sidebands: yellow at x4 (healthy scatter reaches x1.6)
    h.update(mesh=H[mesh], carrier_sb=1 - 0.3 * (g_c - 1) / 3.0, harm=1 - 0.3 * max(dB("gmf2"), dB("gmf3")) / 6,
             debris=1 - 0.3 * (sig["debris"] / base["debris"] - 1) / 1.0)
    h = {k: float(np.clip(v, 0, 1)) for k, v in h.items()}
    health = min(h.values())
    fault = "none"
    if health < 0.7:
        counted = [k for k in ("sun", "planet", "ring") if sev_of[k] != "Normal"]
        if counted:
            best = max(counted, key=lambda k: (H[sev_of[k]] * -1, dB(f"{k}1_amp")))
            fault = {"sun": f"sun gear tooth damage (demodulated line at {F_SUNF:.2f} Hz rose)",
                     "planet": f"planet gear tooth damage (demodulated line at 2x{F_PLF:.2f} Hz rose)",
                     "ring": f"ring gear tooth damage (planet-pass line {F_PP:.2f} Hz rose over the healthy run)"}[best] + \
                f" - {sev_of[best]}: borescope the stage"
        elif h["carrier_sb"] < 0.7:
            fault = "uneven load sharing / carrier eccentricity (carrier-order sidebands up): check planet pins, carrier and float"
        elif h["harm"] < 0.7:
            fault = "distributed wear (2x/3x GMF up): contact pattern, oil analysis"
        elif mesh != "Normal":
            why = ([f"mesh amplitude up {rise:+.1f} dB"] if rise > 6 else []) + ([f"planet-pass sidebands x{g_pp:.1f} over the healthy run"] if g_pp > 2 else [])
            fault = f"{' and '.join(why)} - {mesh}: compare at the same load, then inspect"
        elif h["debris"] < 0.7:
            fault = "oil debris up with vibration normal (early wear): oil analysis, chip detector"
        else:
            fault = "unclear: analyst review"
    simbad_flags = [k for k in LINES if sig[f"simbad_{k}"] >= 6]
    return dict(health=round(health, 2), fault=fault, mesh=mesh, simbad_today=",".join(simbad_flags) or "-",
                worst=min(h, key=h.get))


def baseline(n=5):
    runs = [features(simulate("healthy", seed=s)) for s in range(n)]
    return {k: float(np.mean([x[k] for x in runs])) for k in runs[0]}


WANT = {"healthy": "none", "sun_tooth": "sun gear", "planet_tooth": "planet gear", "ring_tooth": "ring gear",
        "load_sharing": "load sharing", "wear": "distributed wear", "oil_debris": "oil debris"}

if __name__ == "__main__":
    base = baseline()
    print(f"Carrier {FC:.3f} Hz, GMF {GMF:.2f} Hz, planet pass {F_PP:.3f} Hz, sun fault {F_SUNF:.2f} Hz, "
          f"planet fault {F_PLF:.3f} Hz (2x {2 * F_PLF:.3f}), ratio {F_SUN / FC:.3f}")
    cases = [("healthy", 1)] + [(f, s) for f in FAULTS[1:] for s in (0.3, 1.0)]
    ok = miss = 0; hok = False   # named faults, mild faults missed, healthy case clean
    print(f"\n{'true condition':<14}{'sev':>4}  {'health':>6} {'mesh':<9} {'Simbad today':<14} {'worst':<11} detected")
    for f, s in cases:
        r = detect(features(simulate(f, s, seed=99)), base)
        print(f"{f:<14}{s:>4}  {r['health']:>6} {r['mesh']:<9} {r['simbad_today']:<14} {r['worst']:<11} {r['fault']}")
        good = bool(WANT[f] in r["fault"])
        if f == "healthy":
            hok = good
        else:
            ok += good; miss += (not good) and s < 0.5 and r["fault"] == "none"
    print(f"\nnamed {ok} of {len(cases) - 1} faults; {miss} mild faults still rated healthy; healthy case {'rated healthy' if hok else 'FALSE ALARM'}")
