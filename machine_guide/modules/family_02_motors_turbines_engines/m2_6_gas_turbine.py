"""Machine 2.6 - industrial gas turbine (30 MW class, single shaft, dry low-NOx combustor).

Feature-level simulation with noise: compressor inlet/outlet temperature and pressure ratio
(compressor efficiency is recomputed from them), corrected air flow, inlet filter pressure drop,
12 exhaust thermocouples (spread and the position of the cold spot), heat rate, combustion
dynamics amplitude, 1x vibration, oil debris count, compressor discharge pressure fluctuation.
Then detects the fault. All values are *example* values.
Gap fixes 27 Dec (audit item 11, drawn after the old signals so the old results stay the same): enclosure gas
detector (% LEL) and enclosure ventilation flow, flame scanner signal (flame-out / failed ignition risk), axial
position with thrust pad temperature, lube oil header pressure and lube oil filter differential pressure.
Safety-related alerts (not raised to hide scatter; near-alert retest note where applicable): hot section, combustion dynamics, compressor stall, fuel nozzle, enclosure gas, enclosure ventilation, flame signal, lube oil header pressure, axial position / thrust wear

Run:  python -I m2_6_gas_turbine.py
"""
import numpy as np

G = 1.4
FAULTS = ["healthy", "comp_fouling", "inlet_filter", "fuel_nozzle", "hot_section", "combustion_dynamics",
          "unbalance", "bearing_debris", "stall", "gas_leak", "enclosure_vent", "flame_signal", "lube_header",
          "thrust_wear", "oil_filter"]
ALERT = dict(lel=2.0, vent=10.0, flame=15.0, hdr=0.15, pad=6.0, axial=30.0, fdp=0.2)  # %LEL, %, %, bar, K, um, bar (example, 4 x scatter)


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
    # gap-fix signals, drawn last so the old signals keep their random numbers
    lel = abs(rng.normal(0, 0.5)) + (20 * sev if fault == "gas_leak" else 0)            # % LEL, worst enclosure detector
    vent = 100 + rng.normal(0, 2.5) - (40 * sev if fault == "enclosure_vent" else 0)    # % of design ventilation flow
    flame = 100 + rng.normal(0, 3.75) - (50 * sev if fault == "flame_signal" else 0)    # % flame scanner intensity
    hdr = 1.7 + rng.normal(0, 0.04) - (0.6 * sev if fault == "lube_header" else 0)      # bar g lube oil header
    axial = rng.normal(0, 7.5) + (250 * sev if fault == "thrust_wear" else 0)           # um towards the active pads
    pad_T = 85 + rng.normal(0, 1.5) + (20 * sev if fault == "thrust_wear" else 0)       # C active thrust pad
    fdp = 0.3 + rng.normal(0, 0.05) + (0.8 * sev if fault == "oil_filter" else 0)       # bar across duty filter
    return dict(T1=T1, T2=T2, pr=pr, flow=flow, dp_filter=dp_filter, egt=egt, hr=hr, dyn=dyn, v1=v1,
                debris=debris, pcd_sd=pcd_sd, lel=lel, vent=vent, flame=flame, hdr=hdr, axial=axial, pad_T=pad_T, fdp=fdp)


def features(sig):
    eta_c = (sig["pr"] ** ((G - 1) / G) - 1) / (sig["T2"] / sig["T1"] - 1)
    egt = sig["egt"]
    lo = np.argsort(egt)[:2]
    adjacent = int(abs(lo[0] - lo[1]) in (1, 11))
    return dict(eta_c=float(eta_c), flow=sig["flow"], dp=sig["dp_filter"], spread=float(egt.max() - egt.min()),
                adjacent=adjacent, egt_mean=float(egt.mean()), hr=sig["hr"], dyn=sig["dyn"], v1=sig["v1"],
                debris=sig["debris"], pcd=sig["pcd_sd"], lel=sig["lel"], vent=sig["vent"], flame=sig["flame"],
                hdr=sig["hdr"], axial=sig["axial"], pad_T=sig["pad_T"], fdp=sig["fdp"])


def detect(sig, base):
    d_eta = (base["eta_c"] - sig["eta_c"]) * 100
    r = {k: sig[k] / max(base[k], 1e-9) for k in ("dp", "dyn", "v1", "debris", "pcd")}
    d_spread = sig["spread"] - base["spread"]
    d_hr = (sig["hr"] / base["hr"] - 1) * 100
    d_egt = sig["egt_mean"] - base["egt_mean"]
    c = dict(lel=sig["lel"] - base["lel"], vent=base["vent"] - sig["vent"], flame=base["flame"] - sig["flame"],
             hdr=base["hdr"] - sig["hdr"], axial=sig["axial"] - base["axial"], pad=sig["pad_T"] - base["pad_T"],
             fdp=sig["fdp"] - base["fdp"])                # change in the bad direction
    h = {"eta": 1 - d_eta / 2.5, "dp": 1 - (r["dp"] - 1) / 1.67, "spread": 1 - d_spread / 50,
         "hr": 1 - d_hr / 5, "dyn": 1 - (r["dyn"] - 1) / 5, "v1": 1 - (r["v1"] - 1) / 3,
         "debris": 1 - (r["debris"] - 1) / 5, "pcd": 1 - (r["pcd"] - 1) / 5}
    h.update({k: 1 - 0.3 * (abs(c[k]) if k == "axial" else c[k]) / a for k, a in ALERT.items()})
    near = lambda *ks: all(c[k] < 1.5 * ALERT[k] for k in ks)
    # ranking (27 Dec sweep): a flame reading only just over its alert gives way to a clearly worse old sign (e.g. an EGT
    # spread from a plugged nozzle); it is still reported as a note, its alert is not raised
    old = min(v for k, v in h.items() if k not in ALERT)
    flame_defer = c["flame"] < 1.5 * ALERT["flame"] and old < h["flame"] - 0.1
    h = {k: float(np.clip(v, 0, 1)) for k, v in h.items()}
    health = min(h.values())
    fault = "none"
    if health < 0.7:
        if c["lel"] > ALERT["lel"]:
            rt = " (near the alert: repeat the gas reading with a portable detector at once to confirm)" if near("lel") else ""
            fault = (f"enclosure gas detected ({c['lel']:+.1f} % LEL): find the fuel gas leak (fittings, flanges, fuel module), "
                     f"keep the ventilation running, no hot work - trip and isolate fuel at the high alarm{rt}")
        elif c["vent"] > ALERT["vent"]:
            rt = " (near the alert: repeat the airflow reading at once to confirm)" if near("vent") else ""
            fault = (f"enclosure ventilation flow low ({c['vent']:.0f} % down): start the standby fan, check dampers and filters - "
                     f"gas could build up and the enclosure overheats{rt}")
        elif c["flame"] > ALERT["flame"] and not flame_defer:
            rt = " (near the alert: repeat the scanner check at once to confirm)" if near("flame") else ""
            fault = (f"flame signal weak (scanner intensity {c['flame']:.0f} % down): clean the scanner lens and cooling air, "
                     f"check igniter and fuel pressure, read the failed-start log - flame-out or failed ignition risk{rt}")
        elif c["hdr"] > ALERT["hdr"]:
            rt = " (near the alert: repeat the header pressure reading at once to confirm)" if near("hdr") else ""
            fault = (f"lube oil header pressure low ({c['hdr']:.2f} bar down): check the running pump, pressure control, "
                     f"cooler, and that the auxiliary pump starts - trip on the low-low switch{rt}")
        elif c["pad"] > ALERT["pad"] or abs(c["axial"]) > ALERT["axial"]:
            rt = " (near the alert: repeat the axial position and pad temperature reading at once to confirm)" \
                if near("pad") and abs(c["axial"]) < 1.5 * ALERT["axial"] else ""
            fault = (f"axial position / thrust wear (rotor moved {c['axial']:+.0f} um, thrust pad {c['pad']:+.1f} K): check thrust "
                     f"balance, oil supply to the pads, compressor condition - trip at the axial trip value{rt}")
        elif r["pcd"] > 2.5:
            fault = "compressor stall / surge precursor (discharge pressure fluctuating): unload, check IGVs and bleed valves"
        elif r["debris"] > 2.5:
            fault = "bearing distress (oil debris rising): check chip detectors, oil analysis, plan inspection"
        elif r["dyn"] > 2.5:
            fault = "combustion dynamics up: DLN tuning, fuel split, fuel quality - risk to combustor hardware"
        elif r["v1"] > 1.9:
            fault = "rotor unbalance or blade damage (1x up): check 1x vector trend for a step"
        elif c["fdp"] > ALERT["fdp"]:
            fault = f"lube oil filter dp high ({c['fdp']:+.2f} bar): change over to the clean filter, renew the element, check oil cleanliness"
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
        if c["flame"] > ALERT["flame"] and flame_defer:
            fault += f"; also the flame scanner reading is near its alert ({c['flame']:.0f} % down): repeat the scanner check at once"
    return dict(health=round(health, 2), fault=fault, eta_c=round(sig["eta_c"], 4), spread=round(sig["spread"], 1),
                worst=min(h, key=h.get))


def baseline(n=5):
    runs = [features(simulate("healthy", seed=s)) for s in range(n)]
    return {k: float(np.mean([x[k] for x in runs])) for k in runs[0]}


WANT = {"healthy": "none", "comp_fouling": "compressor fouling", "inlet_filter": "inlet filter",
        "fuel_nozzle": "spread", "hot_section": "hot section", "combustion_dynamics": "combustion dynamics",
        "unbalance": "unbalance", "bearing_debris": "bearing", "stall": "stall", "gas_leak": "enclosure gas",
        "enclosure_vent": "enclosure ventilation", "flame_signal": "flame signal", "lube_header": "lube oil header pressure",
        "thrust_wear": "axial position", "oil_filter": "lube oil filter dp"}

if __name__ == "__main__":
    base = baseline()
    print(f"Baseline: compressor efficiency {base['eta_c']:.4f}, EGT spread {base['spread']:.1f} K, "
          f"heat rate {base['hr']:.0f} kJ/kWh")
    cases = [("healthy", 1)] + [(f, s) for f in FAULTS[1:] for s in (0.3, 1.0)]
    ok = miss = 0; hok = False   # named faults, mild faults missed, healthy case clean
    print(f"\n{'true condition':<20}{'sev':>4}  {'health':>6} {'eta_c':>7} {'spread':>6}  detected")
    for f, s in cases:
        r = detect(features(simulate(f, s, seed=99)), base)
        print(f"{f:<20}{s:>4}  {r['health']:>6} {r['eta_c']:>7} {r['spread']:>6}  {r['fault']}")
        good = bool(WANT[f] in r["fault"])
        if f == "healthy":
            hok = good
        else:
            ok += good; miss += (not good) and s < 0.5 and r["fault"] == "none"
    print(f"\nnamed {ok} of {len(cases) - 1} faults; {miss} mild faults still rated healthy; healthy case {'rated healthy' if hok else 'FALSE ALARM'}")
