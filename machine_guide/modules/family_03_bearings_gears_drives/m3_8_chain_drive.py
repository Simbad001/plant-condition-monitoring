"""Machine 3.8 - Roller chain drive (conveyor: 16B-1 chain, pitch 25.4 mm, sprockets 19/57 teeth, 300 rpm, 7.5 kW,
centre distance 1016 mm = 40 pitches, 120 links).

Feature-level simulation with noise: chain elongation (two pulse sensors, phase between sprockets, or gauge), chain
sag, mesh-frequency lines 1x-3x (fm = z1 * n1 / 60 = 95 Hz), chain-pass frequency line (fc = v / chain length,
0.79 Hz - one stiff link hits once per pass), kurtosis, axial 1x on both shafts, high-frequency (envelope) level,
chain temperature.
Faults: chain wear (elongation), slack chain, sprocket tooth wear, sprocket misalignment, poor lubrication, stiff link.
All values are *example* values. Simbad has no chain rules; these follow standard practice (ISO 606, ISO 10823, makers).
Safety-related alerts: none (production / reliability faults only)

Run:  python -I m3_8_chain_drive.py
"""
import numpy as np

FAULTS = ["healthy", "chain_wear", "slack", "sprocket_wear", "misalignment", "lubrication", "stiff_link"]


def simulate(fault="healthy", sev=1.0, seed=0):
    rng = np.random.default_rng(seed)
    is_ = lambda f: fault == f
    g = lambda s: np.exp(rng.normal(0, s))
    elong = 0.3 + rng.normal(0, 0.04) + (2.0 * sev if is_("chain_wear") else 0)            # % over nominal
    sag = 2.0 + rng.normal(0, 0.1) + (3.0 * sev if is_("slack") else 0) + (1.5 * sev if is_("chain_wear") else 0)
    m = np.array([1.0, 0.4, 0.2]) * np.exp(rng.normal(0, 0.06, 3))                         # mm/s at 1-3 x fm
    if is_("sprocket_wear"):
        m *= [1 + 1.0 * sev, 1 + 3 * sev, 1 + 3 * sev]
    if is_("chain_wear"):
        m *= 1 + 0.5 * sev
    fc = 0.10 * g(0.06) * (1 + 3 * sev if is_("stiff_link") else 1) * (1 + 0.5 * sev if is_("slack") else 1)
    kurt = 3.0 + rng.normal(0, 0.1) + (1.5 * sev if is_("stiff_link") else 0) + (0.4 * sev if is_("lubrication") else 0)
    ax1 = 0.4 * g(0.05) * (1 + 3 * sev if is_("misalignment") else 1)
    ax2 = 0.4 * g(0.05) * (1 + 3 * sev if is_("misalignment") else 1)
    hf = 0.5 * g(0.06) * (1 + 3 * sev if is_("lubrication") else 1)
    t = 40 + rng.normal(0, 1) + (8 * sev if is_("lubrication") else 0) + (2 * sev if is_("misalignment") else 0)
    return dict(elong=elong, sag=sag, m1=m[0], m2=m[1], m3=m[2], fc=fc, kurt=kurt, ax1=ax1, ax2=ax2, hf=hf, t=t)


def features(sig):
    return dict(sig)


def detect(sig, base):
    dB = lambda k: 20 * np.log10(sig[k] / base[k])
    h = {"elong": 1 - 0.3 * (sig["elong"] - base["elong"]) / 0.5, "sag": 1 - 0.3 * (sig["sag"] - base["sag"]) / 1.0,
         "axial": 1 - 0.3 * min(dB("ax1"), dB("ax2")) / 6, "chainpass": 1 - 0.3 * dB("fc") / 6,
         "mesh": 1 - 0.3 * max(dB("m1"), dB("m2"), dB("m3")) / 6, "temp": 1 - 0.3 * (sig["t"] - base["t"]) / 5,
         "hf": 1 - 0.3 * dB("hf") / 6}
    h = {k: float(np.clip(v, 0, 1)) for k, v in h.items()}
    health = min(h.values())
    fault = "none"
    if health < 0.7:
        if h["elong"] < 0.7:
            fault = f"chain wear (elongation {sig['elong']:.1f} %): plan chain change; check sprockets - replace both if teeth hooked"
        elif h["sag"] < 0.7:
            fault = f"slack chain (sag {sig['sag']:.1f} % of centres, elongation normal): adjust tensioner or centres"
        elif h["axial"] < 0.7:
            fault = "sprocket misalignment (axial 1x up on both shafts): align sprockets with a straight edge or laser"
        elif h["chainpass"] < 0.7:
            fault = "stiff or damaged link (one hit per chain pass, kurtosis up): find the link with a strobe, replace it"
        elif h["mesh"] < 0.7:
            fault = "sprocket tooth wear (mesh harmonics up, elongation normal): inspect teeth, replace sprocket and chain together"
        elif h["temp"] < 0.7 or h["hf"] < 0.7:
            fault = "poor lubrication (chain warmer, high-frequency level up): check oiler, relubricate, look for rust"
        else:
            fault = "unclear: analyst review"
    return dict(health=round(health, 2), fault=fault, elong=round(sig["elong"], 2), sag=round(sig["sag"], 2),
                worst=min(h, key=h.get))


def baseline(n=5):
    runs = [features(simulate("healthy", seed=s)) for s in range(n)]
    return {k: float(np.mean([x[k] for x in runs])) for k in runs[0]}


WANT = {"healthy": "none", "chain_wear": "chain wear", "slack": "slack chain", "sprocket_wear": "sprocket tooth wear",
        "misalignment": "sprocket misalignment", "lubrication": "poor lubrication", "stiff_link": "stiff or damaged link"}

if __name__ == "__main__":
    base = baseline()
    cases = [("healthy", 1)] + [(f, s) for f in FAULTS[1:] for s in (0.3, 1.0)]
    ok = miss = 0; hok = False   # named faults, mild faults missed, healthy case clean
    print(f"{'true condition':<15}{'sev':>4}  {'health':>6} {'elong%':>6} {'sag%':>5}  {'worst':<9} detected")
    for f, s in cases:
        r = detect(features(simulate(f, s, seed=99)), base)
        print(f"{f:<15}{s:>4}  {r['health']:>6} {r['elong']:>6} {r['sag']:>5}  {r['worst']:<9} {r['fault']}")
        good = bool(WANT[f] in r["fault"])
        if f == "healthy":
            hok = good
        else:
            ok += good; miss += (not good) and s < 0.5 and r["fault"] == "none"
    print(f"\nnamed {ok} of {len(cases) - 1} faults; {miss} mild faults still rated healthy; healthy case {'rated healthy' if hok else 'FALSE ALARM'}")
