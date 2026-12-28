"""Machine 1.4 Axial fan (cooling tower fan, two-stage right-angle gearbox): simulate and detect.

Plug-in module for the plant core: detect(...) returns health 0..1 and a named fault.
Main ideas: a long low-frequency velocity record resolves the 2.2 Hz fan speed; axial vs radial 1x
separates aerodynamic (pitch) unbalance from mass unbalance; a line at the blade natural frequency flags
blade resonance; sideband spacing around each gear-mesh frequency names the damaged gear; motor power
drop plus broad low-frequency energy flags stall.

All machine values are EXAMPLES from the guide (1480 rpm, bevel 14:43, helical 17:62, 6 blades,
Safety-related alerts (not raised to hide scatter; near-alert retest note added): blade resonance (blade failure, thrown parts)
blade flap 9.5 Hz). Limits are rules of thumb.

Run:  python m1_4_axial_fan.py      (needs numpy and scipy)
"""
import numpy as np
from scipy.signal import lfilter

CFG = dict(rpm=1480, z1=14, z2=43, z3=17, z4=62, blades=6, f_blade=9.5, power=75.0)
FS, T = 2048, 32.0     # 0.031 Hz resolution


def frequencies(c=CFG):
    fi = c["rpm"] / 60
    fm = fi * c["z1"] / c["z2"]
    fo = fm * c["z3"] / c["z4"]
    return dict(fin=fi, fint=fm, ffan=fo, gmf1=c["z1"] * fi, gmf2=c["z3"] * fm, fbp=c["blades"] * fo)


def simulate(fault="healthy", sev=1.0, seed=1, c=CFG):
    """Returns radial velocity, axial velocity (mm/s, at gearbox output) and motor power (kW).
    fault: healthy, mass_unbalance, aero_unbalance, blade_resonance, stall, bevel_pinion, helical_wheel, shaft_misalignment."""
    rng = np.random.default_rng(seed)
    f = frequencies(c)
    t = np.arange(int(FS * T)) / FS
    sw = lambda fr, a: a * np.sin(2 * np.pi * fr * t + rng.uniform(0, 2 * np.pi))
    vr = sw(f["ffan"], 1.0) + sw(f["fbp"], 0.4) + sw(f["fin"], 0.3) + sw(f["gmf1"], 0.25) + sw(f["gmf2"], 0.3)
    va = sw(f["ffan"], 0.5) + sw(f["fbp"], 0.3) + sw(2 * f["fin"], 0.1)
    vr += 0.05 * rng.standard_normal(t.size); va += 0.05 * rng.standard_normal(t.size)
    P = c["power"] * (1 + 0.01 * rng.standard_normal())
    if fault == "mass_unbalance":
        vr += sw(f["ffan"], 3.5 * sev); va += sw(f["ffan"], 0.4 * sev)
    elif fault == "aero_unbalance":
        va += sw(f["ffan"], 3.0 * sev); vr += sw(f["ffan"], 1.2 * sev)
        vr += 0.6 * sev * np.sin(2 * np.pi * f["fbp"] * t) * np.sin(2 * np.pi * f["ffan"] * t)   # blade-pass modulated at 1x
    elif fault == "blade_resonance":
        env = 0.5 + 0.5 * np.abs(np.sin(2 * np.pi * 0.05 * t + rng.uniform(0, 6)))         # unsteady response
        vr += 2.0 * sev * env * np.sin(2 * np.pi * c["f_blade"] * t); va += 1.5 * sev * env * np.sin(2 * np.pi * c["f_blade"] * t + 1)
    elif fault == "stall":
        a = np.exp(-2 * np.pi * 0.8 / FS)                                           # first-order low-pass, ~0.8 Hz
        noise = lfilter([1 - a], [1, -a], rng.standard_normal(t.size)) * 25          # broad energy below ~2 Hz
        vr += 1.5 * sev * noise; va += 1.5 * sev * noise
        P *= 1 - 0.18 * sev
    elif fault == "bevel_pinion":           # sidebands at input-shaft speed around GMF1
        for s in (-2, -1, 1, 2):
            vr += sw(f["gmf1"] + s * f["fin"], 0.5 * sev / abs(s))
        vr += sw(f["gmf1"], 0.3 * sev)
    elif fault == "helical_wheel":          # sidebands at output (fan) speed around GMF2
        for s in (-3, -2, -1, 1, 2, 3):
            vr += sw(f["gmf2"] + s * f["ffan"], 0.5 * sev / abs(s) ** 0.5)
    elif fault == "shaft_misalignment":     # long drive shaft between motor and gearbox: 2x input, axial
        va += sw(2 * f["fin"], 2.5 * sev); vr += sw(2 * f["fin"], 0.6 * sev)
    return vr, va, P


def features(vr, va, P, c=CFG):
    f = frequencies(c)
    fq = np.fft.rfftfreq(vr.size, 1 / FS)
    spec = lambda x: np.abs(np.fft.rfft(x * np.hanning(x.size))) * 4 / x.size / np.sqrt(2)
    R, A = spec(vr), spec(va)
    at = lambda S, f0, w=0.06: float(S[(fq > f0 - w) & (fq < f0 + w)].max())
    sb = lambda g, d, ks: sum(at(R, g + k * d) for k in ks)
    low = (fq > 0.1) & (fq < 1.8)
    nb = (np.abs(fq - c["f_blade"]) > 0.3) & (np.abs(fq - c["f_blade"]) < 2.0)
    prom = lambda S: at(S, c["f_blade"], 0.1) / (float(np.median(S[nb])) + 1e-9)   # sharp peak vs neighbours
    return dict(r1=at(R, f["ffan"]), a1=at(A, f["ffan"]), blade=max(prom(R), prom(A)),
                low=float(np.sqrt(np.sum(R[low] ** 2))), power=P,
                sb1=sb(f["gmf1"], f["fin"], (-2, -1, 1, 2)), sb2=sb(f["gmf2"], f["ffan"], (-3, -2, -1, 1, 2, 3)),
                a2x=at(A, 2 * f["fin"]))


def detect(sig, base):
    r = {k: sig[k] / max(base[k], 1e-9) for k in sig}
    p_drop = (1 - r["power"]) * 100
    alarm = dict(r1=4, a1=4, blade=6, low=6, sb1=6, sb2=6, a2x=4)
    h = {k: float(np.clip(1 - (r[k] - 1) / (alarm[k] - 1), 0, 1)) for k in alarm}
    h["power"] = float(np.clip(1 - p_drop / 20, 0, 1))
    health = min(h.values())
    fault = "none"
    # naming thresholds sit where each feature's health reaches 0.7 (yellow), so a yellow light always gets a name
    if health < 0.7:
        if r["low"] > 2.5 and r["blade"] < 2.5:
            fault = "stall: check fill/filter blockage, blade pitch and operating point"
        elif r["blade"] > 2.5:
            fault = "blade resonance: check speed vs blade natural frequency, inspect blades for cracks"
            if r["blade"] - 1 < 1.5 * (2.5 - 1):                  # safety: alert = blade-line ratio 2.5 (rise 1.5 over baseline)
                fault += " (near the alert: repeat the vibration measurement at once to confirm)"
        elif r["sb1"] > 2.5 and r["sb1"] >= r["sb2"]:
            fault = "gear damage on the bevel pinion (input shaft): sidebands at input speed around GMF1"
        elif r["sb2"] > 2.5:
            fault = "gear damage on the helical output wheel: sidebands at fan speed around GMF2"
        elif r["a2x"] > 1.9:
            fault = "drive-shaft / coupling misalignment (2x input, axial)"
        elif r["a1"] > 1.9 and r["a1"] > r["r1"]:
            fault = "aerodynamic unbalance: check blade pitch angles and tracking"
        elif r["r1"] > 1.9:
            fault = "mass unbalance: clean blades, check for water in blades, then balance"
        else:
            fault = "unclear: analyst review"
    return dict(health=round(health, 2), fault=fault, worst_feature=min(h, key=h.get))


WANT = {"healthy": "none", "mass_unbalance": "mass unbalance", "aero_unbalance": "aerodynamic unbalance",
        "blade_resonance": "blade resonance", "stall": "stall", "bevel_pinion": "bevel pinion",
        "helical_wheel": "helical output wheel", "shaft_misalignment": "misalignment"}

if __name__ == "__main__":
    print("Frequencies, Hz:", {k: round(float(v), 3) for k, v in frequencies().items()})
    runs = [features(*simulate("healthy", seed=s)) for s in range(5)]
    base = {k: float(np.mean([x[k] for x in runs])) for k in runs[0]}
    cases = [("healthy", 1)] + [(f, s) for f in list(WANT)[1:] for s in (0.3, 1.0)]
    ok = miss = 0; hok = False   # named faults, mild faults missed, healthy case clean
    print(f"\n{'true condition':<20}{'sev':>4}  {'health':>6}  detected")
    for f, s in cases:
        r = detect(features(*simulate(f, s, seed=99)), base)
        print(f"{f:<20}{s:>4}  {r['health']:>6}  {r['fault']}")
        good = bool(WANT[f] in r["fault"])
        if f == "healthy":
            hok = good
        else:
            ok += good; miss += (not good) and s < 0.5 and r["fault"] == "none"
    print(f"\nnamed {ok} of {len(cases) - 1} faults; {miss} mild faults still rated healthy; healthy case {'rated healthy' if hok else 'FALSE ALARM'}")
