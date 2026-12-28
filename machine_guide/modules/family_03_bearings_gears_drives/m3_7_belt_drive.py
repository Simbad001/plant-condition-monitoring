"""Machine 3.7 - V-belt drive (15 kW motor 1480 rpm, driver pulley 150 mm, fan pulley 300 mm, centre distance 600 mm).

Feature-level simulation with noise: belt frequency lines 1x-3x (fb = belt speed / belt length), slip from the
two shaft speeds, belt span natural frequency (sonic tension meter), axial 1x on both shafts, driven radial 1x in
the belt direction and across it, belt surface temperature (thermography), motor drive-end bearing temperature.
Faults: belt wear/cracks, low tension, over-tension, pulley misalignment, eccentric driven pulley, unbalanced fan.
All values are *example* values. Simbad has no belt rules; these follow standard practice (ISO 13373-3, VDI 3839).
Safety-related alerts: none (production / reliability faults only)

Run:  python -I m3_7_belt_drive.py
"""
import numpy as np

FAULTS = ["healthy", "belt_wear", "low_tension", "over_tension", "misalignment", "eccentric_pulley", "unbalance"]


def simulate(fault="healthy", sev=1.0, seed=0):
    rng = np.random.default_rng(seed)
    is_ = lambda f: fault == f
    g = lambda s: np.exp(rng.normal(0, s))
    fb = np.array([0.30, 0.15, 0.08]) * np.exp(rng.normal(0, 0.06, 3))                  # mm/s at 1-3 x fb
    if is_("belt_wear"):
        fb *= [1 + 2 * sev, 1 + 3 * sev, 1 + 3 * sev]
    if is_("low_tension"):
        fb *= 1 + 0.8 * sev
    slip = 1.5 + rng.normal(0, 0.1) + (3 * sev if is_("low_tension") else 0) - (0.5 * sev if is_("over_tension") else 0)
    span_f = 48.5 * (1 + rng.normal(0, 0.01)) * (1 - 0.25 * sev if is_("low_tension") else 1) * \
        (1 + 0.2 * sev if is_("over_tension") else 1)                                     # Hz
    ax_drv = 0.5 * g(0.05) * (1 + 3 * sev if is_("misalignment") else 1)
    ax_dvn = 0.5 * g(0.05) * (1 + 3 * sev if is_("misalignment") else 1)
    r_belt = 1.2 * g(0.05) * (1 + 2.5 * sev if is_("eccentric_pulley") else 1) * (1 + 2 * sev if is_("unbalance") else 1)
    r_perp = 1.0 * g(0.05) * (1 + 0.3 * sev if is_("eccentric_pulley") else 1) * (1 + 2 * sev if is_("unbalance") else 1)
    t_belt = 45 + rng.normal(0, 1) + (4 * sev if is_("belt_wear") else 0) + (8 * sev if is_("low_tension") else 0) + \
        (3 * sev if is_("misalignment") else 0)
    t_brg = 60 + rng.normal(0, 0.8) + (10 * sev if is_("over_tension") else 0)
    return dict(fb1=fb[0], fb2=fb[1], fb3=fb[2], slip=slip, span_f=span_f, ax_drv=ax_drv, ax_dvn=ax_dvn,
                r_belt=r_belt, r_perp=r_perp, t_belt=t_belt, t_brg=t_brg)


def features(sig):
    return dict(sig)


def detect(sig, base):
    dB = lambda k: 20 * np.log10(sig[k] / base[k])
    dspan = (sig["span_f"] / base["span_f"] - 1) * 100
    h = {"fb": 1 - 0.3 * max(dB("fb1"), dB("fb2"), dB("fb3")) / 6, "slip": 1 - 0.3 * (sig["slip"] - base["slip"]) / 1.0,
         "tension": 1 - 0.3 * abs(dspan) / 8, "axial": 1 - 0.3 * min(dB("ax_drv"), dB("ax_dvn")) / 6,
         "radial": 1 - 0.3 * max(dB("r_belt"), dB("r_perp")) / 6, "belt_T": 1 - 0.3 * (sig["t_belt"] - base["t_belt"]) / 5,
         "bearing_T": 1 - 0.3 * (sig["t_brg"] - base["t_brg"]) / 5}
    h = {k: float(np.clip(v, 0, 1)) for k, v in h.items()}
    health = min(h.values())
    fault = "none"
    if health < 0.7:
        if h["slip"] < 0.7 or (h["tension"] < 0.7 and dspan < 0):
            fault = f"low belt tension (slip {sig['slip']:.1f} %, span frequency {dspan:+.0f} %): re-tension to the maker's value, check belt wear"
        elif h["tension"] < 0.7 or h["bearing_T"] < 0.7:
            fault = f"belt over-tension (span frequency {dspan:+.0f} %, motor bearing warmer): reduce tension - bearing and shaft overload"
        elif h["axial"] < 0.7:
            fault = "pulley misalignment (axial 1x up on both shafts): laser pulley alignment, check pulleys run true"
        elif h["radial"] < 0.7:
            fault = "eccentric driven pulley (1x up mainly in the belt direction): check pulley run-out and bore" \
                if dB("r_belt") - dB("r_perp") > 4 else \
                "fan unbalance (driven 1x up in both directions): clean and balance the fan"
        elif h["fb"] < 0.7 or h["belt_T"] < 0.7:
            fault = "belt wear / cracks (belt frequency harmonics up, belt warmer): inspect and replace the full belt set"
        else:
            fault = "unclear: analyst review"
    return dict(health=round(health, 2), fault=fault, slip=round(sig["slip"], 2), span=round(dspan, 1), worst=min(h, key=h.get))


def baseline(n=5):
    runs = [features(simulate("healthy", seed=s)) for s in range(n)]
    return {k: float(np.mean([x[k] for x in runs])) for k in runs[0]}


WANT = {"healthy": "none", "belt_wear": "belt wear", "low_tension": "low belt tension", "over_tension": "over-tension",
        "misalignment": "pulley misalignment", "eccentric_pulley": "eccentric", "unbalance": "fan unbalance"}

if __name__ == "__main__":
    base = baseline()
    cases = [("healthy", 1)] + [(f, s) for f in FAULTS[1:] for s in (0.3, 1.0)]
    ok = miss = 0; hok = False   # named faults, mild faults missed, healthy case clean
    print(f"{'true condition':<16}{'sev':>4}  {'health':>6} {'slip%':>6} {'span%':>6}  {'worst':<9} detected")
    for f, s in cases:
        r = detect(features(simulate(f, s, seed=99)), base)
        print(f"{f:<16}{s:>4}  {r['health']:>6} {r['slip']:>6} {r['span']:>6}  {r['worst']:<9} {r['fault']}")
        good = bool(WANT[f] in r["fault"])
        if f == "healthy":
            hok = good
        else:
            ok += good; miss += (not good) and s < 0.5 and r["fault"] == "none"
    print(f"\nnamed {ok} of {len(cases) - 1} faults; {miss} mild faults still rated healthy; healthy case {'rated healthy' if hok else 'FALSE ALARM'}")
