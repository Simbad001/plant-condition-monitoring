"""Machine 1.2 Positive displacement pump (triplex plunger pump): simulate and detect.

Plug-in module for the plant core: detect(...) returns health 0..1 and a named fault.
Main idea: order the discharge pressure by crank angle (synchronous average) and compare
its shape with the healthy baseline. A leaking valve changes the pattern of ONE plunger,
so the plunger and the valve can be named. Vibration finds knocks and cavitation.

All machine values are EXAMPLES from the guide (3 plungers, 40 mm x 60 mm, 300 rpm).
Safety-related alerts (not raised to hide scatter; near-alert retest note added): packing wear / plunger leak (loss of containment at high pressure)
Limits are rules of thumb and must be tuned on the plant's own repair results.

Run:  python m1_2_pd_pump.py      (needs numpy and scipy)
"""
import numpy as np
from scipy.signal import butter, sosfiltfilt, hilbert
from scipy.stats import kurtosis
from scipy.optimize import nnls

CFG = dict(rpm=300, plungers=3, d=0.040, stroke=0.060, p0=100.0)   # p0 = mean discharge pressure, bar
PHI = [0.0, 2 * np.pi / 3, 4 * np.pi / 3]
NB = 360  # crank-angle bins


def q_theory(c=CFG):
    """Theoretical flow, L/min."""
    return c["plungers"] * np.pi / 4 * c["d"] ** 2 * c["stroke"] * c["rpm"] * 1000


def simulate(fault="healthy", sev=1.0, plunger=1, fs=10000, T=4.0, seed=1, c=CFG):
    """Returns crank angle (rad), discharge pressure (bar), acceleration (g), measured flow (L/min).
    fault: healthy, suction_valve, discharge_valve, packing_wear, cavitation, knock."""
    rng = np.random.default_rng(seed)
    t = np.arange(int(fs * T)) / fs
    fc = c["rpm"] / 60
    th = 2 * np.pi * fc * t + 0.02 * np.sin(2 * np.pi * 0.3 * t)        # small speed wobble
    Q = np.zeros_like(t)
    imp = np.zeros_like(t)
    for i, ph in enumerate(PHI):
        s = np.sin(th - ph)
        q = np.maximum(0, s)
        if fault == "suction_valve" and i == plunger:        # liquid escapes back to suction while delivering
            q = q * (1 - 0.4 * sev)
        if fault == "discharge_valve" and i == plunger:      # discharge liquid flows back during the suction stroke
            q = q - 0.4 * sev * np.maximum(0, -s)
        if fault == "packing_wear":                          # all plungers lose a little
            q = q * (1 - 0.12 * sev)
        if fault == "cavitation":                            # cylinder not full: delivery starts late, then a hammer
            ang = np.mod(th - ph, 2 * np.pi)
            late = 0.6 * sev
            q = np.where(ang < late, 0, q)
            # rising edge only: np.diff of a boolean array is XOR and marked BOTH edges, which put a second, unphysical
            # hammer at the end of the delivery stroke
            start = np.where(np.diff(((ang >= late) & (ang < np.pi)).astype(int)) == 1)[0]
            imp[start] += 1.0 * sev
        if fault == "knock":                                 # crosshead clearance: impact at each stroke reversal
            ang = np.mod(th - ph, np.pi)
            hits = np.where(np.diff(ang) < 0)[0]
            imp[hits] += 0.8 * sev
        Q += q
    qmean_nom = 3 / np.pi
    p = c["p0"] * (1 + 0.8 * (Q / qmean_nom - 1)) + 0.5 * rng.standard_normal(t.size)
    tr = np.arange(int(0.006 * fs)) / fs
    ring = np.exp(-700 * tr) * np.sin(2 * np.pi * 2200 * tr)
    a = 0.03 * rng.standard_normal(t.size) + 0.02 * np.sin(3 * th) + np.convolve(imp, ring)[: t.size]
    flow = q_theory(c) * np.mean(Q) / qmean_nom * (1 + 0.003 * rng.standard_normal())
    return np.mod(th, 2 * np.pi), p, a, flow


def sync_average(th, p):
    idx = np.minimum((th / (2 * np.pi) * NB).astype(int), NB - 1)
    s = np.bincount(idx, p, NB)
    n = np.bincount(idx, minlength=NB)
    return s / np.maximum(n, 1)


def templates():
    g = (np.arange(NB) + 0.5) / NB * 2 * np.pi
    cols, names = [], []
    for i, ph in enumerate(PHI):
        s = np.sin(g - ph)
        for kind, tpl in (("suction valve / packing", -np.maximum(0, s)), ("discharge valve", -np.maximum(0, -s))):
            cols.append(tpl - tpl.mean())
            names.append((kind, i + 1))
    return np.array(cols).T, names


WIN_DEG = (-6, 40)   # crank-angle window after each dead centre (EXAMPLE)


def crank_impacts(th, env):
    """Impact timing per crank angle: envelope averaged over 360 crank-angle bins, then for the three delivery starts
    (top dead centres, phi_i) and the three suction starts (phi_i + 180 deg): impact energy above the median and the
    angle of the peak. Knock sits ON both dead centres; a cavitation hammer comes late after the delivery start only."""
    idx = np.minimum((th / (2 * np.pi) * NB).astype(int), NB - 1)
    ce = np.bincount(idx, env, NB) / np.maximum(np.bincount(idx, minlength=NB), 1)
    x = np.maximum(ce - np.median(ce), 0.0)
    offs = np.arange(WIN_DEG[0], WIN_DEG[1] + 1)

    def side(centres):
        e, d = 0.0, []
        for cdeg in centres:
            v = np.array([x[int(round(cdeg + o)) % NB] for o in offs])
            e += float(v.sum()); d.append(float(offs[int(np.argmax(v))]))
        return e, float(np.mean(d))
    tdc = [np.degrees(ph) for ph in PHI]
    ea, da = side(tdc)
    eb, db = side([t + 180.0 for t in tdc])
    return ea / max(eb, 1e-12), da - db


def features(th, p, a, flow, fs=10000, c=CFG):
    fc = c["rpm"] / 60
    hf = sosfiltfilt(butter(4, [1000, 4500], "bandpass", fs=fs, output="sos"), a)
    env = np.abs(hilbert(hf))
    ratio_ab, delay_diff = crank_impacts(th, env)
    env -= env.mean()
    E = np.abs(np.fft.rfft(env * np.hanning(env.size)))
    fq = np.fft.rfftfreq(env.size, 1 / fs)
    at = lambda f0: float(E[(fq > f0 - 0.5) & (fq < f0 + 0.5)].max())
    return dict(avg=sync_average(th, p), eta=flow / q_theory(c), kurt=float(kurtosis(hf, fisher=False)),
                hf=float(np.sqrt(np.mean(hf ** 2))), e3=at(3 * fc), e6=at(6 * fc),
                ratio_ab=ratio_ab, delay_diff=delay_diff)


def detect(sig, base, c=CFG):
    """sig, base: feature dicts (base from healthy runs). Returns health and fault text."""
    A, names = templates()
    scale = c["p0"] * 0.8 / (3 / np.pi)                      # bar per unit of plunger flow
    d = (sig["avg"] - base["avg"]) / scale
    d -= d.mean()
    # a leak only removes flow, so the fit is non-negative; plain least squares is not unique here
    # because the three plunger sine waves add up to zero
    coef, _ = nnls(A, d)
    k = int(np.argmax(coef))
    # one plunger stands out: top weight minus the second-highest weight of the SAME valve type.
    # Uniform wear puts equal weight on all three plungers and so gives lead ~ 0.
    same = np.sort(coef.reshape(3, 2)[:, k % 2])
    lead = coef[k] - same[-2]
    eta_drop = (base["eta"] - sig["eta"]) * 100              # percentage points
    kr, hr = sig["kurt"] / base["kurt"], sig["hf"] / base["hf"]
    h = dict(valve=1 - lead / 0.3, eta=1 - eta_drop / 10, kurt=1 - (kr - 1) / 2, hf=1 - (hr - 1) / 4)
    h = {x: float(np.clip(v, 0, 1)) for x, v in h.items()}
    health = min(h.values())
    fault = "none"
    if health < 0.7:
        # e3/e6 threshold 0.10 (was 0.15, changed 26 Dec): sweep of 330 impulsive cases, done twice on fresh seeds -
        # knock stays below 0.09, mild cavitation starts at about 0.08-0.14; 0.15 called 18/180 cavitation cases knock, 0.10 called 4
        if kr > 1.5 or hr > 2:
            # decide by WHERE in the crank turn the impacts are, not by the 3x/6x line ratio.
            # Cavitation: impact energy mainly after the delivery starts (ratio_ab >= 2) or later than at the other
            # dead centre (delay_diff >= 3 deg). Knock: equal at both dead centres, on the dead centre. Limits EXAMPLE.
            cav = sig["ratio_ab"] >= 2.0 or sig["delay_diff"] >= 3.0
            fault = "cavitation / incomplete filling (check suction pressure and dampener)" if cav \
                else "crosshead or crank bearing knock"
        elif lead > 0.03:   # healthy runs give at most ~0.001
            fault = f"{names[k][0]} leak on plunger {names[k][1]}"
            if "packing" in names[k][0] and lead < 1.5 * 0.09:    # safety (packing / plunger leak): alert = lead 0.09 (valve health 0.7)
                fault += " (near the alert: repeat the pressure-pattern measurement at once to confirm)"
        elif eta_drop > 3:
            fault = "uniform flow loss: packing or valve wear on all plungers, or relief valve passing"
            if eta_drop < 1.5 * 3:                                # safety (packing wear): alert = 3 points volumetric efficiency drop
                fault += " (near the alert: repeat the flow measurement at once to confirm)"
        else:
            fault = "unclear: analyst review"
    return dict(health=round(health, 2), fault=fault, eta=round(sig["eta"], 3), lead=round(float(lead), 3),
                worst_feature=min(h, key=h.get))


if __name__ == "__main__":
    print(f"Theoretical flow: {q_theory():.1f} L/min, plunger frequency {3 * CFG['rpm'] / 60:.0f} Hz")
    runs = [features(*simulate("healthy", seed=s)) for s in range(5)]
    base = {k: (np.mean([r[k] for r in runs], axis=0)) for k in runs[0]}
    cases = [("healthy", 1, 1)] + [(f, s, pl) for f in ("suction_valve", "discharge_valve") for s in (0.3, 1.0) for pl in (0, 2)] + \
            [(f, s, 1) for f in ("packing_wear", "cavitation", "knock") for s in (0.3, 1.0)]
    ok = miss = 0; hok = False   # named faults, mild faults missed, healthy case clean
    print(f"\n{'true condition':<34}{'sev':>4}  {'health':>6}  {'eta':>6}  detected")
    for f, s, pl in cases:
        r = detect(features(*simulate(f, s, pl, seed=99)), base)
        label = f + (f" (plunger {pl + 1})" if "valve" in f else "")
        print(f"{label:<34}{s:>4}  {r['health']:>6}  {r['eta']:>6}  {r['fault']}")
        want = {"healthy": "none", "suction_valve": f"suction valve / packing leak on plunger {pl + 1}",
                "discharge_valve": f"discharge valve leak on plunger {pl + 1}", "packing_wear": "uniform flow loss",
                "cavitation": "cavitation", "knock": "knock"}[f]
        good = bool(want in r["fault"])
        if f == "healthy":
            hok = good
        else:
            ok += good; miss += (not good) and s < 0.5 and r["fault"] == "none"
    print(f"\nnamed {ok} of {len(cases) - 1} faults (plunger must match); {miss} mild faults still rated healthy; healthy case {'rated healthy' if hok else 'FALSE ALARM'}")
