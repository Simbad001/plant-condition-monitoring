"""Machine 2.8 - hydraulic motor (axial piston, 160 cm3/rev, 9 pistons, 1500 rpm, 250 bar).

Feature-level simulation with noise: supply flow, speed, pressure difference, torque (volumetric and
mechanical efficiency are recomputed from them), case drain flow, case temperature rise over supply,
case pressure, boost (replenishing) pressure, pressure ripple at the piston frequency, 1x speed ripple,
bearing envelope prominence, high-frequency noise, oil particle code (ISO 4406, >14 um) and water.
Then detects the fault. All values are *example* values.
Safety-related alerts (not raised to hide scatter; near-alert retest note added): internal leakage (loss of load holding on winches and cranes), case drain restricted (shaft seal blow-out)

Run:  python -I m2_8_hydraulic_motor.py
"""
import numpy as np

V = 160e-6          # m3/rev displacement (example)
FAULTS = ["healthy", "internal_leakage", "port_plate", "piston_damage", "bearing", "friction",
          "cavitation", "case_drain_restricted", "contamination", "water"]


def simulate(fault="healthy", sev=1.0, seed=0):
    rng = np.random.default_rng(seed)
    is_ = lambda f: fault == f
    Q = 250 * (1 + rng.normal(0, 0.003))                         # L/min supplied
    leak = 0.04 * (1 + (1.5 * sev if is_("internal_leakage") else 0) + (0.8 * sev if is_("port_plate") else 0)
                   + (0.4 * sev if is_("piston_damage") else 0))
    n = Q * (1 - leak) / (V * 1000) * (1 + rng.normal(0, 0.001))   # rpm
    dp = 250 * (1 + rng.normal(0, 0.003))                         # bar
    eta_hm = 0.94 - (0.04 * sev if is_("friction") else 0) - (0.01 * sev if is_("bearing") else 0)
    T = dp * 1e5 * V / (2 * np.pi) * eta_hm * (1 + rng.normal(0, 0.005))   # N.m
    q_drain = leak * Q * (1 + rng.normal(0, 0.03))                # L/min
    dT_case = 10 * (1 + rng.normal(0, 0.05)) + (3 * sev if is_("internal_leakage") else 0) + \
        (8 * sev if is_("port_plate") else 0) + (6 * sev if is_("friction") else 0) + \
        (2 * sev if is_("case_drain_restricted") else 0)          # K above supply
    p_case = 1.0 * (1 + rng.normal(0, 0.04)) + (3 * sev if is_("case_drain_restricted") else 0)   # bar
    p_boost = 15 * (1 + rng.normal(0, 0.02)) * (1 - 0.35 * sev if is_("cavitation") else 1)       # bar
    ripple_z = 1.0 * (1 + rng.normal(0, 0.08)) * (1 + 2 * sev if is_("port_plate") else 1)   # % of dp at z*n
    ripple_1x = 0.3 * (1 + rng.normal(0, 0.08)) * (1 + 3 * sev if is_("piston_damage") else 1)  # % speed at 1x
    env = 1.5 * (1 + rng.normal(0, 0.08)) * (1 + 4 * sev if is_("bearing") else 1)           # prominence ratio
    hf = 1.0 * (1 + rng.normal(0, 0.06)) * (1 + 3 * sev if is_("cavitation") else 1)          # g rms 5-20 kHz
    iso14 = 12 + rng.normal(0, 0.3) + (4 * sev if is_("contamination") else 0)               # ISO 4406 code
    water = 150 * np.exp(rng.normal(0, 0.1)) * (1 + 5 * sev if is_("water") else 1)          # ppm
    return dict(Q=Q, n=n, dp=dp, T=T, q_drain=q_drain, dT_case=dT_case, p_case=p_case, p_boost=p_boost,
                ripple_z=ripple_z, ripple_1x=ripple_1x, env=env, hf=hf, iso14=iso14, water=water)


def features(sig):
    eta_v = sig["n"] * V * 1000 / sig["Q"]
    eta_hm = sig["T"] / (sig["dp"] * 1e5 * V / (2 * np.pi))
    out = dict(sig)
    out.update(eta_v=float(eta_v), eta_hm=float(eta_hm))
    return out


def detect(sig, base):
    d_v = (base["eta_v"] - sig["eta_v"]) * 100          # points
    d_hm = (base["eta_hm"] - sig["eta_hm"]) * 100
    r = {k: sig[k] / base[k] for k in ("q_drain", "ripple_z", "ripple_1x", "env", "hf", "water", "p_boost")}
    d_case = sig["dT_case"] - base["dT_case"]
    d_pc = sig["p_case"] - base["p_case"]
    d_iso = sig["iso14"] - base["iso14"]
    h = {"eta_v": 1 - d_v / 3, "drain": 1 - (r["q_drain"] - 1) / 1.67, "eta_hm": 1 - d_hm / 4,
         "case_T": 1 - d_case / 10, "p_case": 1 - d_pc / 2, "boost": 1 - (1 - r["p_boost"]) / 0.33,
         "ripple_z": 1 - (r["ripple_z"] - 1) / 2, "ripple_1x": 1 - (r["ripple_1x"] - 1) / 2,
         "env": 1 - (r["env"] - 1) / 3, "hf": 1 - (r["hf"] - 1) / 2,
         "iso": 1 - d_iso / 3.3, "water": 1 - (r["water"] - 1) / 3.3}
    h = {k: float(np.clip(v, 0, 1)) for k, v in h.items()}
    health = min(h.values())
    fault = "none"
    if health < 0.7:
        if r["p_boost"] < 0.9 or (r["hf"] > 1.6 and r["p_boost"] < 0.95):
            fault = "cavitation (boost/replenishing pressure low, high-frequency noise up): check charge pump, anti-cavitation valves, overrunning load"
        elif d_pc > 0.6:
            fault = "case pressure high (case drain line restricted): clear drain line/filter - shaft seal at risk"
            if d_pc < 1.5 * 0.6:                                    # safety (shaft seal blow-out): alert = 0.6 bar case pressure rise
                fault += " (near the alert: repeat the case pressure reading at once to confirm)"
        elif r["env"] > 1.6:
            fault = "bearing damage (envelope line at bearing defect frequency): oil analysis, plan bearing change"
        elif r["ripple_1x"] > 1.6:
            fault = "piston / bore damage on one piston (once-per-turn speed ripple): strip and inspect rotating group"
        elif r["ripple_z"] > 1.4:
            fault = "valve plate / port plate scoring (piston-frequency pressure ripple up, case hotter): inspect valve plate and barrel face"
        elif d_hm > 1.2 and r["q_drain"] < 1.15:
            fault = "mechanical friction up (torque efficiency down, drain normal, case hotter): check lubrication, side load, internal rubbing"
        elif d_v > 1.0 or r["q_drain"] > 1.4:
            fault = "internal leakage (case drain up, volumetric efficiency down): piston/barrel wear - plan exchange unit"
            if d_v < 1.5 * 0.9 and r["q_drain"] - 1 < 1.5 * 0.5:    # safety (load holding): alerts 0.9 points eta_v and drain ratio 1.5
                fault += " (near the alert: repeat the drain flow measurement at once to confirm)"
        elif d_iso > 1.0:
            fault = "oil contamination (particle code up): find ingress, filter, check filter bypass"
        elif r["water"] > 1.95:
            fault = "water in oil: find source (cooler, breather), dehydrate oil"
        else:
            fault = "unclear: analyst review"
    return dict(health=round(health, 2), fault=fault, eta_v=round(sig["eta_v"], 4), eta_hm=round(sig["eta_hm"], 4),
                drain=round(sig["q_drain"], 1), worst=min(h, key=h.get))


def baseline(n=5):
    runs = [features(simulate("healthy", seed=s)) for s in range(n)]
    return {k: float(np.mean([x[k] for x in runs])) for k in runs[0]}


WANT = {"healthy": "none", "internal_leakage": "internal leakage", "port_plate": "valve plate",
        "piston_damage": "piston", "bearing": "bearing", "friction": "friction", "cavitation": "cavitation",
        "case_drain_restricted": "case pressure", "contamination": "contamination", "water": "water"}

if __name__ == "__main__":
    base = baseline()
    print(f"Baseline: volumetric eff {base['eta_v']:.4f}, mechanical eff {base['eta_hm']:.4f}, "
          f"case drain {base['q_drain']:.1f} L/min, speed {base['n']:.0f} rpm, torque {base['T']:.0f} N.m")
    cases = [("healthy", 1)] + [(f, s) for f in FAULTS[1:] for s in (0.3, 1.0)]
    ok = miss = 0; hok = False   # named faults, mild faults missed, healthy case clean
    print(f"\n{'true condition':<22}{'sev':>4}  {'health':>6} {'eta_v':>7} {'eta_hm':>7} {'drain':>6}  detected")
    for f, s in cases:
        r = detect(features(simulate(f, s, seed=99)), base)
        print(f"{f:<22}{s:>4}  {r['health']:>6} {r['eta_v']:>7} {r['eta_hm']:>7} {r['drain']:>6}  {r['fault']}")
        good = bool(WANT[f] in r["fault"])
        if f == "healthy":
            hok = good
        else:
            ok += good; miss += (not good) and s < 0.5 and r["fault"] == "none"
    print(f"\nnamed {ok} of {len(cases) - 1} faults; {miss} mild faults still rated healthy; healthy case {'rated healthy' if hok else 'FALSE ALARM'}")
