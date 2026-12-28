"""Machine 4.4 - Cooling tower (induced-draft counterflow, 2 cells, film fill). Water 300 kg/s, 38 -> 28 degC at
22 degC wet bulb: range 10 K, approach 6 K, duty 12.5 MW. Cycles of concentration 4. The fan is chapter 1.4, the
fan gearbox 3.3; this module covers the tower's own thermal and water-side health.

Feature-level simulation with noise:
  dev     cold water temperature minus the maker's performance curve at today's wet bulb, range and flow (K)
  spread  cold water temperature difference between cells / fill zones (K) - uneven water distribution
  power   fan power at the same speed and blade angle / clean        filldp  air-side pressure drop across fill / clean
  cond    basin conductivity vs set point (%) - blowdown control     bio     heterotrophic plate count, log10 CFU/mL
  water   make-up minus (evaporation + blowdown + drift) in % of make-up - leaks or overflow
Faults: fill fouling (scale/biofilm), clogged distribution nozzles, low air flow (blade pitch / belt), blowdown
failure (scaling risk), biological growth, basin leak or overflow.
All values are *example* values. Simbad has no rules here; these follow CTI ATC-105 testing practice, VDI 2047-2
Safety-related alerts (not raised to hide scatter; near-alert retest note added): biological growth (Legionella health risk)
(hygiene) and water-treatment practice.

Run:  python -I m4_4_cooling_tower.py
"""
import numpy as np

FAULTS = ["healthy", "fill_fouling", "nozzle_clog", "low_airflow", "blowdown_failure", "bio_growth", "basin_leak"]


def simulate(fault="healthy", sev=1.0, seed=0):
    rng = np.random.default_rng(seed)
    is_ = lambda f: fault == f
    dev = rng.normal(0, 0.2) + (3 * sev if is_("fill_fouling") else 0) + (2 * sev if is_("nozzle_clog") else 0) \
        + (2.5 * sev if is_("low_airflow") else 0)
    spread = 0.5 + abs(rng.normal(0, 0.2)) + (3 * sev if is_("nozzle_clog") else 0) + (0.5 * sev if is_("fill_fouling") else 0)
    power = (1 + rng.normal(0, 0.02)) * (1 - 0.3 * sev if is_("low_airflow") else 1) * (1 + 0.05 * sev if is_("fill_fouling") else 1)
    filldp = (1 + rng.normal(0, 0.03)) * (1 + 0.6 * sev if is_("fill_fouling") else 1)
    cond = rng.normal(0, 3) + (40 * sev if is_("blowdown_failure") else 0)
    bio = 3.0 + rng.normal(0, 0.15) + (2 * sev if is_("bio_growth") else 0)
    water = rng.normal(0, 3) + (30 * sev if is_("basin_leak") else 0)
    return dict(dev=dev, spread=spread, power=power, filldp=filldp, cond=cond, bio=bio, water=water)


def features(sig):
    return dict(sig)


def detect(sig, base):
    pct = lambda k: (sig[k] / base[k] - 1) * 100
    h = {"bio": 1 - 0.3 * (sig["bio"] - base["bio"]) / 1.0, "cond": 1 - 0.3 * (sig["cond"] - base["cond"]) / 10,   # controllers hold about +-10 %
         "water": 1 - 0.3 * (sig["water"] - base["water"]) / 15, "spread": 1 - 0.3 * (sig["spread"] - base["spread"]) / 2,
         "power": 1 - 0.3 * abs(pct("power")) / 10, "fill_dp": 1 - 0.3 * pct("filldp") / 30,
         "capability": 1 - 0.3 * (sig["dev"] - base["dev"]) / 1.5}
    h = {k: float(np.clip(v, 0, 1)) for k, v in h.items()}
    health = min(h.values())
    d_spread = sig["spread"] - base["spread"]
    fault = "none"
    if health < 0.7:
        if h["bio"] < 0.7:
            fault = f"biological growth (10^{sig['bio']:.1f} CFU/mL): shock-dose biocide, test for Legionella, check dead legs"
            if sig["bio"] - base["bio"] < 1.5 * 1.0:               # safety (Legionella): alert = 1.0 log10 CFU/mL rise
                fault += " (near the alert: repeat the dip-slide count at once to confirm)"
        elif h["cond"] < 0.7:
            fault = f"blowdown failure (conductivity {sig['cond']:+.0f} % over set point): check blowdown valve and controller - scaling risk"
        elif h["water"] < 0.7:
            fault = f"basin leak or overflow (make-up {sig['water']:+.0f} % above the water balance): check float valve, basin, drift eliminators"
        elif h["spread"] < 0.7 or (h["capability"] < 0.7 and d_spread > 1.0):
            fault = f"clogged distribution nozzles (cell spread +{d_spread:.1f} K): clean nozzles and distribution basin"
        elif pct("power") < -10:
            fault = f"low air flow (fan power {pct('power'):+.0f} % at same speed): check blade pitch and belts (chapters 1.4, 3.7)"
        elif pct("filldp") > 20:
            fault = f"fill fouling (capability {sig['dev']:+.1f} K, fill dp {pct('filldp'):+.0f} %): inspect and clean or replace fill"
        else:
            fault = "unclear: analyst review (capability loss without a matching pattern - re-test to CTI ATC-105)"
    return dict(health=round(health, 2), fault=fault, dev=round(sig["dev"], 2), worst=min(h, key=h.get))


def baseline(n=5):
    runs = [features(simulate("healthy", seed=s)) for s in range(n)]
    return {k: float(np.mean([x[k] for x in runs])) for k in runs[0]}


WANT = {"healthy": "none", "fill_fouling": "fill fouling", "nozzle_clog": "clogged distribution nozzles",
        "low_airflow": "low air flow", "blowdown_failure": "blowdown failure", "bio_growth": "biological growth",
        "basin_leak": "basin leak"}

if __name__ == "__main__":
    base = baseline()
    cases = [("healthy", 1)] + [(f, s) for f in FAULTS[1:] for s in (0.3, 1.0)]
    ok = miss = 0; hok = False   # named faults, mild faults missed, healthy case clean
    print(f"{'true condition':<17}{'sev':>4}  {'health':>6} {'dev K':>6}  {'worst':<10} detected")
    for f, s in cases:
        r = detect(features(simulate(f, s, seed=99)), base)
        print(f"{f:<17}{s:>4}  {r['health']:>6} {r['dev']:>6}  {r['worst']:<10} {r['fault']}")
        good = bool(WANT[f] in r["fault"])
        if f == "healthy":
            hok = good
        else:
            ok += good; miss += (not good) and s < 0.5 and r["fault"] == "none"
    print(f"\nnamed {ok} of {len(cases) - 1} faults; {miss} mild faults still rated healthy; healthy case {'rated healthy' if hok else 'FALSE ALARM'}")
