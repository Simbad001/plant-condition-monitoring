"""Machine 1.10 - decanter centrifuge (belt-driven bowl, planetary gearbox, backdrive for the scroll).

Simulates main bearing and frame accelerometers, gearbox housing accelerometer, scroll torque,
bowl and motor speeds (belt slip), motor power and centrate solids; then detects the fault.
All values are *example* values.
Safety-related alerts (not raised to hide scatter; near-alert retest note where applicable): unbalance, main bearing (high-speed bowl)

Run:  python -I m1_10_decanter.py
"""
import numpy as np
from scipy.signal import hilbert

N_BOWL = 3200.0                     # rpm
FB = N_BOWL / 60                    # 53.33 Hz (kept away from 50 Hz mains)
PULLEY = 2.155                      # motor 1485 rpm x 2.155 = 3200 rpm
FMOT = N_BOWL / PULLEY / 60
I_GB = 59                           # gearbox ratio
DN = 10.0                           # rpm differential speed
GM = 680.0                          # example gearbox mesh line seen on the housing, Hz
BPFO = 4.1 * FB                     # example main bearing outer-race factor -> 218.7 Hz
FS, DUR = 20480, 1.0
T0 = 3.0                            # kN m scroll torque at normal solids load
C0 = 0.10                           # % solids in centrate

FAULTS = ["healthy", "unbalance", "main_bearing", "plugging", "scroll_wear", "gearbox", "isolators", "belt_slip"]


def simulate(fault="healthy", sev=1.0, seed=0):
    rng = np.random.default_rng(seed)
    t = np.arange(int(FS * DUR)) / FS
    a1 = 0.8 * (1 + 2.5 * sev if fault == "unbalance" else 1)
    ph = rng.uniform(0, 6)
    x = (a1 * np.sin(2 * np.pi * FB * t + ph) + 0.2 * np.sin(2 * np.pi * 2 * FB * t) +
         rng.normal(0, 0.15, t.size))
    if fault == "main_bearing":
        imp = np.zeros_like(t)
        imp[(np.arange(0, DUR, 1 / BPFO) * FS).astype(int)] = 3 * sev
        x += np.convolve(imp, np.exp(-np.arange(60) / 8) * np.sin(2 * np.pi * 5000 * np.arange(60) / FS))[:t.size]
    # frame below the rubber isolators: normally a fraction of the bearing 1x
    trans = 0.15 * (1 + 2 * sev if fault == "isolators" else 1) * (1 + rng.normal(0, 0.03))
    frame = trans * a1 * np.sin(2 * np.pi * FB * t + ph + 0.3) + rng.normal(0, 0.03, t.size)
    # gearbox housing
    g = 1 + (1.5 * sev if fault == "gearbox" else 0)
    gx = (0.4 * g * np.sin(2 * np.pi * GM * t) + 0.08 * g * g * np.sin(2 * np.pi * 2 * GM * t) +
          0.04 * g * g * np.sin(2 * np.pi * 3 * GM * t) + rng.normal(0, 0.1, t.size))
    # process and drive (one value per minute over 30 min, so trends and ripple can be seen)
    n = 30
    torque = T0 * (1 + rng.normal(0, 0.01, n))
    if fault == "plugging":
        torque *= 1 + 0.30 * sev * np.linspace(0, 1, n) + rng.normal(0, 0.05 * sev, n)
    centrate = C0 * (1 + rng.normal(0, 0.05)) + (0.4 * sev if fault == "scroll_wear" else 0)
    slip = rng.normal(0, 0.1) - (2.0 * sev if fault == "belt_slip" else 0)          # %
    P = 45 * (1 + rng.normal(0, 0.01)) * (1 + 0.08 * sev if fault == "plugging" else 1)
    return dict(x=x, frame=frame, gx=gx, torque=torque, centrate=centrate, slip=slip, P=P)


def spec(x):
    X = np.abs(np.fft.rfft(x * np.hanning(x.size))) * 4 / x.size
    return np.fft.rfftfreq(x.size, 1 / FS), X


def amp(f, X, f0, w=1.5):
    return float(X[np.abs(f - f0) < w].max())


def features(sig):
    f, X = spec(sig["x"])
    _, Fr = spec(sig["frame"])
    _, G = spec(sig["gx"])
    Xc = np.fft.rfft(sig["x"])
    Xc[(f < 3000) | (f > 8000)] = 0
    env = np.abs(hilbert(np.fft.irfft(Xc, sig["x"].size)))
    e = np.abs(np.fft.rfft(env - env.mean())) / env.size
    lines = sum(e[np.abs(f - k * BPFO) < 1.5].max() for k in (1, 2, 3))
    floor = np.median(e[(f > 20) & (f < 800)])
    tq = sig["torque"]
    return dict(a1x=amp(f, X, FB), env=float(lines / (3 * floor)), trans=amp(f, Fr, FB) / amp(f, X, FB),
                gh=amp(f, G, 2 * GM) + amp(f, G, 3 * GM), tq=float(tq[-5:].mean()),
                tq_rise=float(tq[-5:].mean() - tq[:5].mean()), centrate=sig["centrate"], slip=sig["slip"],
                P=sig["P"])


def detect(sig, base):
    r = {k: sig[k] / max(base[k], 1e-9) for k in ("a1x", "env", "trans", "gh", "centrate")}
    dtq = (sig["tq"] / base["tq"] - 1) * 100
    rise = sig["tq_rise"] / base["tq"] * 100
    dslip = sig["slip"] - base["slip"]
    h = {"a1x": 1 - (r["a1x"] - 1) / 3, "env": 1 - (r["env"] - 1) / 7, "trans": 1 - (r["trans"] - 1) / 3,
         "gh": 1 - (r["gh"] - 1) / 5, "tq": 1 - abs(dtq) / 15, "cen": 1 - (r["centrate"] - 1) / 5,
         "slip": 1 - abs(dslip) / 1.67}
    h = {k: float(np.clip(v, 0, 1)) for k, v in h.items()}
    health = min(h.values())
    fault = "none"
    if health < 0.7:
        if dtq > 4.5 or rise > 4.5:
            fault = "scroll torque rising: solids overload / plugging starting - reduce feed, raise differential speed"
        elif r["env"] > 3:
            fault = "main bearing defect (envelope at BPFO)"
        elif r["a1x"] > 1.9:
            fault = "bowl unbalance: uneven solids build-up (flush) or scroll/bowl wear - check after CIP"
        elif r["trans"] > 1.9:
            fault = "vibration isolators degraded (frame 1x / bearing 1x up): replace rubber mounts"
        elif r["gh"] > 2.5:
            fault = "gearbox wear (mesh harmonics up): oil analysis, plan gearbox service"
        elif abs(dslip) > 0.5:
            fault = "belt slip (bowl speed below motor x pulley ratio): tension or replace belts"
        elif r["centrate"] > 2.5:
            fault = "centrate solids up at normal torque: scroll flight wear (or chemistry / feed change) - inspect hard-facing"
        else:
            fault = "unclear: analyst review"
    return dict(health=round(health, 2), fault=fault, tq=round(sig["tq"], 2), worst=min(h, key=h.get))


def baseline(n=5):
    runs = [features(simulate("healthy", seed=s)) for s in range(n)]
    return {k: float(np.mean([x[k] for x in runs])) for k in runs[0]}


WANT = {"healthy": "none", "unbalance": "unbalance", "main_bearing": "main bearing", "plugging": "plugging",
        "scroll_wear": "scroll flight wear", "gearbox": "gearbox", "isolators": "isolators", "belt_slip": "belt slip"}

if __name__ == "__main__":
    base = baseline()
    print(f"Frequencies, Hz: bowl {FB:.2f}, motor {FMOT:.2f}, gearbox mesh {GM:.0f}, BPFO {BPFO:.1f}")
    cases = [("healthy", 1)] + [(f, s) for f in FAULTS[1:] for s in (0.3, 1.0)]
    ok = miss = 0; hok = False   # named faults, mild faults missed, healthy case clean
    print(f"\n{'true condition':<16}{'sev':>4}  {'health':>6}  {'torque':>6}  detected")
    for f, s in cases:
        r = detect(features(simulate(f, s, seed=99)), base)
        print(f"{f:<16}{s:>4}  {r['health']:>6}  {r['tq']:>6}  {r['fault']}")
        good = bool(WANT[f] in r["fault"])
        if f == "healthy":
            hok = good
        else:
            ok += good; miss += (not good) and s < 0.5 and r["fault"] == "none"
    print(f"\nnamed {ok} of {len(cases) - 1} faults; {miss} mild faults still rated healthy; healthy case {'rated healthy' if hok else 'FALSE ALARM'}")
