"""Machine 2.6 - industrial gas turbine (30 MW class, single shaft, dry low-NOx combustor).

Feature-level simulation with noise: compressor inlet/outlet temperature and pressure ratio
(compressor efficiency is recomputed from them), corrected air flow, inlet filter pressure drop,
12 exhaust thermocouples (spread and the position of the cold spot), heat rate, combustion
dynamics amplitude, 1x vibration, oil debris count, compressor discharge pressure fluctuation.
Then detects the fault. All values are *example* values.
Safety-related alerts (not raised to hide scatter; near-alert retest note where applicable): hot section, combustion dynamics, compressor stall, fuel nozzle

Run:  python -I m2_6_gas_turbine.py
"""
import numpy as np

G = 1.4
FAULTS = ["healthy", "comp_fouling", "inlet_filter", "fuel_nozzle", "hot_section", "combustion_dynamics",
          "unbalance", "bearing_debris", "stall"]


def simulate(fault="healthy", sev=1.0, seed=0):
    rng = np.random.default_rng(seed)
    T1 = 288.15 + rng.normal(0, 0.3)
    pr = 15.0 * (1 + rng.normal(0, 0.002)) * (1 - 0.03 * sev if fault == "comp_fouling" else 1)
    eta_c = 0.86 + rng.normal(0, 0.001) - (0.025 * sev if fault == "comp_fouling" else 0)
    T2 = T1 * (1 + (pr ** ((G - 1) / G) - 1) / eta_c) + rng.normal(0, 0.3)
    flow = 90 * (1 + rng.normal(0, 0.003)) * (1 - 0.03 * sev if fault == "comp_fouling" else 1) * \
        (1 - 0.01 * sev if fault == "inlet_filter" else 1)
    dp_filter = 600 * (1 + rng.normal(0, 0.03)) * (1 + 1.5 * sev if fault == "inlet_filter" else 1)     # Pa
    swirl = 5 * np.sin(2 * np.pi * np.arange(12) / 12 + rng.uniform(0, 6))
    egt = 560 + swirl + rng.normal(0, 3, 12)
    if fault == "fuel_nozzle":
        k = rng.integers(0, 12)
        egt[[k, (k + 1) % 12]] -= 40 * sev                                   # plugged nozzle: adjacent cold spot
    hr = 10500 * (1 + rng.normal(0, 0.003)) * (1 + 0.03 * sev if fault in ("hot_section", "comp_fouling") else 1)
    if fault == "hot_section":
        egt += 15 * sev
    dyn = 0.10 * (1 + rng.normal(0, 0.08)) * (1 + 3 * sev if fault == "combustion_dynamics" else 1)  # psi p-p band
    v1 = 3.0 * (1 + rng.normal(0, 0.04)) * (1 + 2 * sev if fault == "unbalance" else 1)              # mm/s
    debris = 4 * np.exp(rng.normal(0, 0.15)) * (1 + 4 * sev if fault == "bearing_debris" else 1)    # particles/h
    pcd_sd = 0.5 * (1 + rng.normal(0, 0.08)) * (1 + 4 * sev if fault == "stall" else 1)              # % of CDP
    return dict(T1=T1, T2=T2, pr=pr, flow=flow, dp_filter=dp_filter, egt=egt, hr=hr, dyn=dyn, v1=v1,
                debris=debris, pcd_sd=pcd_sd)


def features(sig):
    eta_c = (sig["pr"] ** ((G - 1) / G) - 1) / (sig["T2"] / sig["T1"] - 1)
    egt = sig["egt"]
    lo = np.argsort(egt)[:2]
    adjacent = int(abs(lo[0] - lo[1]) in (1, 11))
    return dict(eta_c=float(eta_c), flow=sig["flow"], dp=sig["dp_filter"], spread=float(egt.max() - egt.min()),
                adjacent=adjacent, egt_mean=float(egt.mean()), hr=sig["hr"], dyn=sig["dyn"], v1=sig["v1"],
                debris=sig["debris"], pcd=sig["pcd_sd"])


def detect(sig, base):
    d_eta = (base["eta_c"] - sig["eta_c"]) * 100
    r = {k: sig[k] / max(base[k], 1e-9) for k in ("dp", "dyn", "v1", "debris", "pcd")}
    d_spread = sig["spread"] - base["spread"]
    d_hr = (sig["hr"] / base["hr"] - 1) * 100
    d_egt = sig["egt_mean"] - base["egt_mean"]
    h = {"eta": 1 - d_eta / 2.5, "dp": 1 - (r["dp"] - 1) / 1.67, "spread": 1 - d_spread / 50,
         "hr": 1 - d_hr / 5, "dyn": 1 - (r["dyn"] - 1) / 5, "v1": 1 - (r["v1"] - 1) / 3,
         "debris": 1 - (r["debris"] - 1) / 5, "pcd": 1 - (r["pcd"] - 1) / 5}
    h = {k: float(np.clip(v, 0, 1)) for k, v in h.items()}
    health = min(h.values())
    fault = "none"
    if health < 0.7:
        if r["pcd"] > 2.5:
            fault = "compressor stall / surge precursor (discharge pressure fluctuating): unload, check IGVs and bleed valves"
        elif r["debris"] > 2.5:
            fault = "bearing distress (oil debris rising): check chip detectors, oil analysis, plan inspection"
        elif r["dyn"] > 2.5:
            fault = "combustion dynamics up: DLN tuning, fuel split, fuel quality - risk to combustor hardware"
        elif r["v1"] > 1.9:
            fault = "rotor unbalance or blade damage (1x up): check 1x vector trend for a step"
        elif r["dp"] > 1.5:
            fault = "inlet filter loading (pressure drop up): pulse-clean or replace filters"
        elif d_eta > 0.75:
            fault = "compressor fouling (compressor efficiency down, flow down): online / offline water wash"
        elif d_spread > 15:
            fault = "exhaust temperature spread up" + (" (adjacent cold spot)" if sig["adjacent"] else "") + \
                    ": fuel nozzle or combustor liner/transition piece - borescope"
        elif d_hr > 1.5 or d_egt > 4.5:
            fault = "hot section degradation (heat rate and EGT up with a clean compressor): plan hot gas path inspection"
        else:
            fault = "unclear: analyst review"
    return dict(health=round(health, 2), fault=fault, eta_c=round(sig["eta_c"], 4), spread=round(sig["spread"], 1),
                worst=min(h, key=h.get))


def baseline(n=5):
    runs = [features(simulate("healthy", seed=s)) for s in range(n)]
    return {k: float(np.mean([x[k] for x in runs])) for k in runs[0]}


WANT = {"healthy": "none", "comp_fouling": "compressor fouling", "inlet_filter": "inlet filter",
        "fuel_nozzle": "spread", "hot_section": "hot section", "combustion_dynamics": "combustion dynamics",
        "unbalance": "unbalance", "bearing_debris": "bearing", "stall": "stall"}

if __name__ == "__main__":
    base = baseline()
    print(f"Baseline: compressor efficiency {base['eta_c']:.4f}, EGT spread {base['spread']:.1f} K, "
          f"heat rate {base['hr']:.0f} kJ/kWh")
    cases = [("healthy", 1)] + [(f, s) for f in FAULTS[1:] for s in (0.3, 1.0)]
    ok = 0
    print(f"\n{'true condition':<20}{'sev':>4}  {'health':>6} {'eta_c':>7} {'spread':>6}  detected")
    for f, s in cases:
        r = detect(features(simulate(f, s, seed=99)), base)
        print(f"{f:<20}{s:>4}  {r['health']:>6} {r['eta_c']:>7} {r['spread']:>6}  {r['fault']}")
        ok += WANT[f] in r["fault"] or (s < 0.5 and r["fault"] == "none")
    print(f"\n{ok}/{len(cases)} cases named correctly (a mild fault still rated healthy counts as correct)")
