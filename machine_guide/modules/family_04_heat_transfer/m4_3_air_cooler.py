"""Machine 4.3 - Air-cooled heat exchanger (fin-fan), forced draft, 2 fans 4.3 m, 4 blades, 240 rpm, V-belt drive
from 1480 rpm motors. Process: glycol-water 30 kg/s, cp 3.6 kJ/kgK, 70 -> 50 degC = 2160 kW; air 200 kg/s from 25 degC.

Feature-level simulation with noise (historian + one accelerometer per fan bearing housing):
  ua       UA from duty and corrected LMTD, using the measured air INLET temperature / clean value
  dpa      air-side bundle dp normalised to fan speed^2 / clean     dpp  process dp / flow^2 / clean
  power    fan motor power at the same fan speed / clean            slip motor-to-fan speed slip in %
  v1x      fan 1x vibration (mm/s)                                  env  bearing line in envelope (Simbad 3.1 rule: +6 dB)
  recirc   air inlet temperature minus ambient (K) - hot air drawn back in
Faults: air-side (fin) fouling, tube-side fouling, blade pitch loss, belt slip, fan unbalance, fan bearing damage,
hot-air recirculation. All values are *example* values. Simbad: bearing-line rule only (proven for outer race at
Safety-related alerts: none (production / reliability faults only)
constant speed - a fin-fan runs at constant speed); the rest is standard practice (API 661, ISO 13706).

Run:  python -I m4_3_air_cooler.py
"""
import numpy as np

FAULTS = ["healthy", "fin_fouling", "tube_fouling", "pitch_loss", "belt_slip", "unbalance", "bearing", "recirculation"]


def simulate(fault="healthy", sev=1.0, seed=0):
    rng = np.random.default_rng(seed)
    is_ = lambda f: fault == f
    g = lambda s: np.exp(rng.normal(0, s))
    ua = (1 + rng.normal(0, 0.02)) * (1 - 0.3 * sev if is_("fin_fouling") else 1) * (1 - 0.25 * sev if is_("tube_fouling") else 1) \
        * (1 - 0.2 * sev if is_("pitch_loss") else 1) * (1 - 0.15 * sev if is_("belt_slip") else 1)
    dpa = (1 + rng.normal(0, 0.03)) * (1 + 0.6 * sev if is_("fin_fouling") else 1) * (1 - 0.3 * sev if is_("pitch_loss") else 1)
    dpp = (1 + rng.normal(0, 0.02)) * (1 + 0.4 * sev if is_("tube_fouling") else 1)
    power = (1 + rng.normal(0, 0.02)) * (1 - 0.35 * sev if is_("pitch_loss") else 1) * (1 - 0.3 * sev if is_("belt_slip") else 1) \
        * (1 + 0.05 * sev if is_("fin_fouling") else 1)
    slip = 2.0 + rng.normal(0, 0.1) + (4 * sev if is_("belt_slip") else 0)
    v1x = 1.5 * g(0.06) * (1 + 2 * sev if is_("unbalance") else 1)
    env = 0.02 * g(0.08) * (1 + 5 * sev if is_("bearing") else 1)
    recirc = 0.5 + rng.normal(0, 0.3) + (5 * sev if is_("recirculation") else 0)
    return dict(ua=ua, dpa=dpa, dpp=dpp, power=power, slip=slip, v1x=v1x, env=env, recirc=recirc)


def features(sig):
    return dict(sig)


def detect(sig, base):
    dB = lambda k: 20 * np.log10(sig[k] / base[k])
    pct = lambda k: (sig[k] / base[k] - 1) * 100
    du = -pct("ua")
    h = {"recirc": 1 - 0.3 * (sig["recirc"] - base["recirc"]) / 2, "slip": 1 - 0.3 * (sig["slip"] - base["slip"]) / 1.0,
         "bearing": 1 - 0.3 * dB("env") / 6, "1x": 1 - 0.3 * dB("v1x") / 6, "power": 1 - 0.3 * abs(pct("power")) / 10,
         "UA": 1 - 0.3 * du / 10, "dp_air": 1 - 0.3 * abs(pct("dpa")) / 30, "dp_proc": 1 - 0.3 * pct("dpp") / 30}
    h = {k: float(np.clip(v, 0, 1)) for k, v in h.items()}
    health = min(h.values())
    fault = "none"
    if health < 0.7:
        if h["recirc"] < 0.7:
            fault = f"hot-air recirculation (air inlet {sig['recirc']:.1f} K above ambient): check wind walls, seals, plot layout"
        elif h["slip"] < 0.7:
            fault = f"belt slip (motor-to-fan slip {sig['slip']:.1f} %, fan power down): re-tension or replace belts"
        elif h["bearing"] < 0.7:
            fault = "fan bearing damage (bearing line in envelope up - Simbad rule): plan bearing change"
        elif h["1x"] < 0.7:
            fault = "fan unbalance (1x up): clean blades, check for damaged or iced blade, balance"
        elif pct("power") < -10:
            fault = f"blade pitch loss (fan power {pct('power'):+.0f} % at the same speed, UA {-du:+.0f} %): reset blade angle, check hub"
        elif pct("dpa") > pct("dpp"):
            fault = f"air-side fin fouling (UA {-du:+.0f} %, air dp {pct('dpa'):+.0f} %): wash the fins (low-pressure water or air)"
        else:
            fault = f"tube-side fouling (UA {-du:+.0f} %, process dp {pct('dpp'):+.0f} %): clean tubes, check process side"
    return dict(health=round(health, 2), fault=fault, UA_loss=round(du, 1), worst=min(h, key=h.get))


def baseline(n=5):
    runs = [features(simulate("healthy", seed=s)) for s in range(n)]
    return {k: float(np.mean([x[k] for x in runs])) for k in runs[0]}


WANT = {"healthy": "none", "fin_fouling": "fin fouling", "tube_fouling": "tube-side fouling", "pitch_loss": "blade pitch loss",
        "belt_slip": "belt slip", "unbalance": "fan unbalance", "bearing": "fan bearing damage",
        "recirculation": "hot-air recirculation"}

if __name__ == "__main__":
    base = baseline()
    cases = [("healthy", 1)] + [(f, s) for f in FAULTS[1:] for s in (0.3, 1.0)]
    ok = miss = 0; hok = False   # named faults, mild faults missed, healthy case clean
    print(f"{'true condition':<15}{'sev':>4}  {'health':>6} {'UA loss%':>8}  {'worst':<8} detected")
    for f, s in cases:
        r = detect(features(simulate(f, s, seed=99)), base)
        print(f"{f:<15}{s:>4}  {r['health']:>6} {r['UA_loss']:>8}  {r['worst']:<8} {r['fault']}")
        good = bool(WANT[f] in r["fault"])
        if f == "healthy":
            hok = good
        else:
            ok += good; miss += (not good) and s < 0.5 and r["fault"] == "none"
    print(f"\nnamed {ok} of {len(cases) - 1} faults; {miss} mild faults still rated healthy; healthy case {'rated healthy' if hok else 'FALSE ALARM'}")
