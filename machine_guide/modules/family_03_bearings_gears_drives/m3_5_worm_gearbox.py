"""Machine 3.5 - worm gearbox (2-start steel worm, 40-tooth bronze wheel, ratio 20, worm 1450 rpm, 5.5 kW).

Feature-level simulation with noise: oil temperature rise over ambient at the same load, efficiency (input power
and output torque), oil copper (bronze wheel) and iron (steel worm) in ppm, backlash from the periodic check,
mesh amplitude and 2x mesh, sidebands at worm and wheel speed, worm thrust bearing envelope line, particle code,
oil level. Then detects the fault. Line and mesh rules follow the Simbad change-against-baseline idea
(+6 dB = yellow; a bearing line counts at >= 6x floor and +6 dB over the healthy run). All values are *example* values.
Safety-related alerts: none (production / reliability faults only)

Run:  python -I m3_5_worm_gearbox.py
"""
import numpy as np

FAULTS = ["healthy", "wheel_wear", "wheel_pitting", "lubrication", "worm_bearing", "misalignment", "worm_scoring",
          "contamination", "oil_leak"]


def simulate(fault="healthy", sev=1.0, seed=0):
    rng = np.random.default_rng(seed)
    is_ = lambda f: fault == f
    g = lambda s: np.exp(rng.normal(0, s))
    dT = 40 + rng.normal(0, 1.0) + (2 * sev if is_("wheel_wear") else 0) + (12 * sev if is_("lubrication") else 0) + \
        (3 * sev if is_("misalignment") else 0) + (3 * sev if is_("oil_leak") else 0)              # K over ambient
    eff = 0.878 + rng.normal(0, 0.004) - (0.01 * sev if is_("wheel_wear") else 0) - \
        (0.04 * sev if is_("lubrication") else 0) - (0.01 * sev if is_("worm_scoring") else 0)
    cu = 30 * g(0.1) * (1 + 3 * sev if is_("wheel_wear") else 1) * (1 + 1 * sev if is_("wheel_pitting") else 1) * \
        (1 + 0.3 * sev if is_("lubrication") else 1)                                                 # ppm
    fe = 10 * g(0.1) * (1 + 4 * sev if is_("worm_scoring") else 1) * (1 + 0.5 * sev if is_("contamination") else 1)
    backlash = 0.20 + rng.normal(0, 0.01) + (0.25 * sev if is_("wheel_wear") else 0)                 # mm at wheel pitch circle
    mesh = 0.20 * g(0.04) * (1 + 0.5 * sev if is_("wheel_pitting") else 1)                           # g at mesh frequency
    mesh2 = 0.05 * g(0.06) * (1 + 2 * sev if is_("misalignment") else 1)
    sb_worm = 0.010 * g(0.06) * (1 + 3 * sev if is_("misalignment") else 1)
    sb_wheel = 0.010 * g(0.06) * (1 + 4 * sev if is_("wheel_pitting") else 1)
    env = 2.0 * g(0.1) * (1 + 4 * sev if is_("worm_bearing") else 1)                                # line / local floor
    iso = 16 + rng.normal(0, 0.3) + (4 * sev if is_("contamination") else 0)
    level = 100 + rng.normal(0, 1.0) - (30 * sev if is_("oil_leak") else 0)                          # % of normal
    return dict(dT=dT, eff=eff, cu=cu, fe=fe, backlash=backlash, mesh=mesh, mesh2=mesh2, sb_worm=sb_worm,
                sb_wheel=sb_wheel, env=env, iso=iso, level=level)


def features(sig):
    return dict(sig)


def detect(sig, base):
    dB = lambda k: 20 * np.log10(sig[k] / base[k])
    r = lambda k: sig[k] / base[k]
    bearing = sig["env"] >= 6 and dB("env") > 6
    h = {"temp": 1 - 0.3 * (sig["dT"] - base["dT"]) / 5, "eff": 1 - 0.3 * (base["eff"] - sig["eff"]) * 100 / 2,
         "cu": 1 - 0.3 * (r("cu") - 1) / 1, "fe": 1 - 0.3 * (r("fe") - 1) / 1,
         "backlash": 1 - 0.3 * (r("backlash") - 1) / 0.5, "mesh": 1 - 0.3 * dB("mesh") / 6,
         "mesh2": 1 - 0.3 * dB("mesh2") / 6, "sb_worm": 1 - 0.3 * dB("sb_worm") / 6,
         "sb_wheel": 1 - 0.3 * dB("sb_wheel") / 6, "bearing": 0.65 if bearing else 1.0,
         "iso": 1 - 0.3 * (sig["iso"] - base["iso"]) / 1, "level": 1 - 0.3 * (base["level"] - sig["level"]) / 10}
    h = {k: float(np.clip(v, 0, 1)) for k, v in h.items()}
    health = min(h.values())
    fault = "none"
    if health < 0.7:
        if h["level"] < 0.7:
            fault = "oil level low (leak at seals - worm shaft seal most often): refill, find and fix the leak"
        elif bearing:
            fault = "worm thrust bearing damage (envelope line at its defect frequency rose): plan bearing change - axial load is high"
        elif h["sb_wheel"] < 0.7 or h["mesh"] < 0.7:
            fault = "wheel flank pitting (wheel-rate sidebands / mesh up, copper rising): inspect wheel flanks, oil analysis"
        elif h["cu"] < 0.7 or h["backlash"] < 0.7:
            fault = "bronze wheel wear (copper in oil and/or backlash up): trend backlash, check oil type and temperature, plan wheel change"
        elif h["mesh2"] < 0.7 or h["sb_worm"] < 0.7:
            fault = "misalignment / center distance or contact pattern error (2x mesh or worm-rate sidebands up): check contact pattern and mounting"
        elif h["temp"] < 0.7 or h["eff"] < 0.7:
            fault = "lubrication problem (oil hotter and efficiency down at the same load, copper normal): check oil grade (synthetic PAG/PAO), level, cooling"
        elif h["fe"] < 0.7:
            fault = "worm flank scoring (iron in oil up): check oil cleanliness and the worm surface"
        elif h["iso"] < 0.7:
            fault = "oil contamination (particle code up): filter/change oil, seal breather"
        else:
            fault = "unclear: analyst review"
    return dict(health=round(health, 2), fault=fault, eff=round(sig["eff"], 3), dT=round(sig["dT"], 1),
                worst=min(h, key=h.get))


def baseline(n=5):
    runs = [features(simulate("healthy", seed=s)) for s in range(n)]
    return {k: float(np.mean([x[k] for x in runs])) for k in runs[0]}


WANT = {"healthy": "none", "wheel_wear": "bronze wheel wear", "wheel_pitting": "pitting", "lubrication": "lubrication",
        "worm_bearing": "thrust bearing", "misalignment": "misalignment", "worm_scoring": "scoring",
        "contamination": "contamination", "oil_leak": "oil level"}

if __name__ == "__main__":
    base = baseline()
    print(f"Baseline: efficiency {base['eff']:.3f}, oil {base['dT']:.1f} K over ambient, Cu {base['cu']:.0f} ppm, "
          f"backlash {base['backlash']:.2f} mm")
    cases = [("healthy", 1)] + [(f, s) for f in FAULTS[1:] for s in (0.3, 1.0)]
    ok = miss = 0; hok = False   # named faults, mild faults missed, healthy case clean
    print(f"\n{'true condition':<14}{'sev':>4}  {'health':>6} {'eff':>6} {'dT':>5}  {'worst':<9} detected")
    for f, s in cases:
        r = detect(features(simulate(f, s, seed=99)), base)
        print(f"{f:<14}{s:>4}  {r['health']:>6} {r['eff']:>6} {r['dT']:>5}  {r['worst']:<9} {r['fault']}")
        good = bool(WANT[f] in r["fault"])
        if f == "healthy":
            hok = good
        else:
            ok += good; miss += (not good) and s < 0.5 and r["fault"] == "none"
    print(f"\nnamed {ok} of {len(cases) - 1} faults; {miss} mild faults still rated healthy; healthy case {'rated healthy' if hok else 'FALSE ALARM'}")
