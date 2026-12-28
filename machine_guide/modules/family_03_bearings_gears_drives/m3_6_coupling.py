"""Machine 3.6 - flexible coupling (elastomer jaw coupling between a 30 kW motor and a pump, 1480 rpm).

Feature-level simulation with noise, two measuring points: A = motor drive end, B = pump drive end.
Each has radial and axial 1x as vectors (amplitude and phase from a once-per-turn pulse), radial 2x, shaft
harmonics 3-6x, and the 1x phase scatter between sub-records; plus coupling surface temperature (thermography).
Faults: coupling unbalance, angular misalignment, parallel misalignment, worn elastomer insert, loose hub.
Detection uses the 1x vector CHANGE against the healthy run and the phase of that change across the coupling
(world rules: VDI 3839-2, ISO 13373-3, Vibration Institute). Simbad has no phase rules today.
All values are *example* values.
Safety-related alerts: none (production / reliability faults only)

Run:  python -I m3_6_coupling.py
"""
import numpy as np

FAULTS = ["healthy", "unbalance", "angular_mis", "parallel_mis", "insert_wear", "hub_loose"]
D = np.deg2rad


def simulate(fault="healthy", sev=1.0, seed=0):
    rng = np.random.default_rng(seed)
    is_ = lambda f: fault == f
    th = D(rng.uniform(0, 360))                                   # phase of the new force (unknown in advance)
    vec = lambda amp, ph: amp * np.exp(1j * ph)
    jit = lambda: vec(1 + rng.normal(0, 0.04), D(rng.normal(0, 3)))
    rA = vec(1.0, D(40)) * jit(); rB = vec(0.9, D(70)) * jit()     # mm/s healthy radial 1x (same machine every run)
    aA = vec(0.3, D(10)) * jit(); aB = vec(0.3, D(200)) * jit()    # axial 1x
    r2 = 0.3 * (1 + rng.normal(0, 0.05))
    harm = 0.2 * (1 + rng.normal(0, 0.06))
    temp = 35 + rng.normal(0, 0.8)                                 # deg C coupling surface
    scatter = abs(rng.normal(3, 1))                                # deg, 1x phase scatter between sub-records
    if is_("unbalance"):
        rA += vec(2.0 * sev, th); rB += vec(2.0 * sev, th)                      # in phase across the coupling
    if is_("angular_mis"):
        aA += vec(2.0 * sev, th); aB += vec(2.0 * sev, th + np.pi)              # axial, 180 deg across
        r2 *= 1 + 1.5 * sev
    if is_("parallel_mis"):
        rA += vec(1.0 * sev, th); rB += vec(1.0 * sev, th + np.pi)              # radial, 180 deg across
        r2 *= 1 + 3 * sev
    if is_("insert_wear"):
        harm *= 1 + 3 * sev; temp += 15 * sev
    if is_("hub_loose"):
        harm *= 1 + 2 * sev; scatter += 30 * sev
    return dict(rA=rA, rB=rB, aA=aA, aB=aB, r2=r2, harm=harm, temp=temp, scatter=scatter)


def features(sig):
    out = {k: sig[k] for k in ("r2", "harm", "temp", "scatter")}
    for k in ("rA", "rB", "aA", "aB"):
        out[k + "_re"], out[k + "_im"] = float(sig[k].real), float(sig[k].imag)
    return out


def detect(sig, base):
    c = lambda k, s: complex(s[k + "_re"], s[k + "_im"])
    dv = {k: c(k, sig) - c(k, base) for k in ("rA", "rB", "aA", "aB")}           # 1x vector change
    rel = {k: abs(dv[k]) / abs(c(k, base)) for k in dv}
    across = lambda a, b: abs(np.rad2deg(np.angle(dv[b] / dv[a]))) if abs(dv[a]) and abs(dv[b]) else 0.0
    dB = lambda k: 20 * np.log10(sig[k] / base[k])
    h = {"radial_1x": 1 - 0.3 * max(rel["rA"], rel["rB"]) / 1.0, "axial_1x": 1 - 0.3 * max(rel["aA"], rel["aB"]) / 1.0,
         "radial_2x": 1 - 0.3 * dB("r2") / 6, "harm": 1 - 0.3 * dB("harm") / 6, "temp": 1 - 0.3 * (sig["temp"] - base["temp"]) / 5,
         "phase_scatter": 1 - 0.3 * (sig["scatter"] - base["scatter"]) / 12}
    h = {k: float(np.clip(v, 0, 1)) for k, v in h.items()}
    health = min(h.values())
    pr, pa = across("rA", "rB"), across("aA", "aB")
    fault = "none"
    if health < 0.7:
        if h["phase_scatter"] < 0.7:
            fault = "loose coupling hub / key (1x phase unsteady between readings, harmonics up): check hub fit, key, set screws"
        elif h["harm"] < 0.7 or h["temp"] < 0.7:
            fault = "worn elastomer insert (shaft harmonics up, coupling warmer): replace insert, check alignment" \
                if sig["temp"] - base["temp"] > 3 else \
                "coupling looseness or insert wear (harmonics up, coupling not warmer): inspect coupling"
        elif h["axial_1x"] < 0.7 and pa > 135:
            fault = f"angular misalignment (axial 1x change {pa:.0f} deg out of phase across the coupling): laser alignment"
        elif h["radial_2x"] < 0.7 or (h["radial_1x"] < 0.7 and pr > 135):
            fault = f"parallel (offset) misalignment (radial 2x up / radial 1x change {pr:.0f} deg across): laser alignment, check thermal growth"
        elif h["radial_1x"] < 0.7 and pr < 45:
            fault = f"unbalance (radial 1x change in phase across the coupling, {pr:.0f} deg): balance coupling/rotor"
        else:
            fault = "unclear: analyst review"
    return dict(health=round(health, 2), fault=fault, across_radial=round(pr), across_axial=round(pa), worst=min(h, key=h.get))


def baseline(n=5):
    runs = [features(simulate("healthy", seed=s)) for s in range(n)]
    return {k: float(np.mean([x[k] for x in runs])) for k in runs[0]}


WANT = {"healthy": "none", "unbalance": "unbalance", "angular_mis": "angular misalignment",
        "parallel_mis": "parallel", "insert_wear": "insert", "hub_loose": "loose coupling hub"}

if __name__ == "__main__":
    base = baseline()
    cases = [("healthy", 1)] + [(f, s) for f in FAULTS[1:] for s in (0.3, 1.0)]
    ok = miss = 0; hok = False   # named faults, mild faults missed, healthy case clean
    print(f"{'true condition':<14}{'sev':>4}  {'health':>6} {'rad.deg':>7} {'ax.deg':>6}  {'worst':<13} detected")
    for f, s in cases:
        r = detect(features(simulate(f, s, seed=99)), base)
        print(f"{f:<14}{s:>4}  {r['health']:>6} {r['across_radial']:>7} {r['across_axial']:>6}  {r['worst']:<13} {r['fault']}")
        good = bool(WANT[f] in r["fault"])
        if f == "healthy":
            hok = good
        else:
            ok += good; miss += (not good) and s < 0.5 and r["fault"] == "none"
    print(f"\nnamed {ok} of {len(cases) - 1} faults; {miss} mild faults still rated healthy; healthy case {'rated healthy' if hok else 'FALSE ALARM'}")
