"""Machine 3.2 - plain (journal) bearing (D = 100 mm, L = 50 mm, 6000 rpm, 10 kN, ISO VG 32, proximity probes).

Signal-level simulation of the shaft displacement from a proximity probe (um, 1 kHz, 4 s) plus scalars:
shaft centerline position (vertical change in um, attitude angle), babbitt (bearing metal) temperature,
oil drain temperature, oil supply pressure, oil particle code. Then detects the fault.
The oil-whirl rule is the Simbad rule (peak 0.38-0.48x shaft speed, >= 6x local floor; Warning if >= 50 % of 1x).
All values are *example* values.
Safety-related alerts: none (production / reliability faults only)

Run:  python -I m3_2_plain_bearing.py
"""
import numpy as np

FR = 6000 / 60            # Hz shaft speed
FS, T = 1000, 4.0
CLR = 75.0                # um radial clearance (example, 1.5 per mille diametral)
FAULTS = ["healthy", "oil_whirl", "rub", "wear", "overheat", "oil_supply", "misalignment", "unbalance", "contamination"]


def simulate(fault="healthy", sev=1.0, seed=0):
    rng = np.random.default_rng(seed)
    is_ = lambda f: fault == f
    t = np.arange(int(FS * T)) / FS
    w = 2 * np.pi * FR * (1 + rng.normal(0, 0.0005))
    a1 = 10.0 * (1 + rng.normal(0, 0.04)) * (1 + 2 * sev if is_("unbalance") else 1) * \
        (1 + 0.3 * sev if is_("wear") else 1) * (1 + 0.2 * sev if is_("rub") else 1)       # um 0-pk at 1x
    a2 = 1.5 * (1 + rng.normal(0, 0.06)) * (1 + 2.5 * sev if is_("misalignment") else 1)
    x = a1 * np.sin(w * t + rng.uniform(0, 6)) + a2 * np.sin(2 * w * t + rng.uniform(0, 6))
    x += 0.4 * rng.standard_normal(t.size)
    if is_("oil_whirl"):
        x += 0.6 * sev * a1 * np.sin(2 * np.pi * rng.uniform(0.42, 0.46) * FR * t)
    if is_("rub"):
        x += 0.25 * sev * a1 * np.sin(w / 2 * t + 1.0) + 0.08 * sev * a1 * np.sin(1.5 * w * t)
    drop = rng.normal(0, 1.5) + (40 * sev if is_("wear") else 0)                         # um lower than at birth
    att = 40 + rng.normal(0, 1.5) - (20 * sev if is_("misalignment") else 0)             # deg attitude angle
    tmetal = 85 + rng.normal(0, 0.8) + (20 * sev if is_("overheat") else 0) + (15 * sev if is_("oil_supply") else 0) + \
        (4 * sev if is_("misalignment") else 0) + (2 * sev if is_("contamination") else 0) + (2 * sev if is_("rub") else 0)
    tdrain = 60 + rng.normal(0, 0.5) + (5 * sev if is_("overheat") else 0) + (6 * sev if is_("oil_supply") else 0)
    psup = 1.5 * (1 + rng.normal(0, 0.02)) * (1 - 0.5 * sev if is_("oil_supply") else 1)  # bar
    iso = 15 + rng.normal(0, 0.3) + (4 * sev if is_("contamination") else 0)
    return dict(x=x, drop=drop, att=att, tmetal=tmetal, tdrain=tdrain, psup=psup, iso=iso)


def find_peak(fq, A, target, tol):
    """Simbad findPeak: largest bin within +-tol (>= 2 bins) against the median of a 6x wider window."""
    df = fq[1] - fq[0]
    half = max(target * tol, 2 * df)
    lo, hi = int(np.floor((target - half) / df)), int(np.ceil((target + half) / df))
    k = lo + int(np.argmax(A[lo:hi + 1]))
    outer = max(6 * half, 20 * df)
    olo, ohi = max(1, int(np.floor((target - outer) / df))), min(A.size - 1, int(np.ceil((target + outer) / df)))
    around = np.r_[A[olo:lo], A[hi + 1:ohi + 1]]
    return float(fq[k]), float(A[k]), float(A[k] / max(np.median(around), 1e-12))


def features(sig):
    x = sig["x"]
    n = x.size
    fq = np.fft.rfftfreq(n, 1 / FS)
    A = np.abs(np.fft.rfft(x * np.hanning(n))) * 2 / n * 2         # um 0-pk (x2 for the Hann gain)
    _, a1, _ = find_peak(fq, A, FR, 0.02)
    _, a2, _ = find_peak(fq, A, 2 * FR, 0.02)
    wh_hz, wh_a, wh_r = find_peak(fq, A, 0.43 * FR, 0.12)
    hx_hz, hx_a, hx_r = find_peak(fq, A, 0.5 * FR, 0.01)
    whirl = wh_r >= 6 and 0.38 * FR <= wh_hz <= 0.48 * FR and abs(wh_hz - 0.5 * FR) > 0.01 * FR
    return dict(a1=a1, a2=a2, whirl=float(whirl), whirl_hz=wh_hz, whirl_rel=wh_a / a1,
                half=float(hx_r >= 6), half_rel=hx_a / a1, pp=float(2 * np.sqrt(2) * x.std()),
                drop=sig["drop"], att=sig["att"], tmetal=sig["tmetal"], tdrain=sig["tdrain"], psup=sig["psup"],
                iso=sig["iso"])


def detect(sig, base):
    dB = lambda k: 20 * np.log10(sig[k] / base[k])
    whirl_sev = "Warning" if sig["whirl"] and sig["whirl_rel"] >= 0.5 else "Attention" if sig["whirl"] else "Normal"
    h = {"whirl": {"Normal": 1.0, "Attention": 0.65, "Warning": 0.4}[whirl_sev],
         "half": 0.65 if sig["half"] else 1.0,
         "1x": 1 - 0.3 * dB("a1") / 6, "2x": 1 - 0.3 * dB("a2") / 6,                    # +6 dB = yellow (Simbad)
         "centerline": 1 - 0.3 * abs(sig["drop"] - base["drop"]) / (0.2 * CLR),           # 20 % of clearance = yellow
         "attitude": 1 - 0.3 * abs(sig["att"] - base["att"]) / 8,
         "metal_T": 1 - 0.3 * (sig["tmetal"] - base["tmetal"]) / 8,
         "supply_p": 1 - 0.3 * (1 - sig["psup"] / base["psup"]) / 0.15,
         "iso": 1 - 0.3 * (sig["iso"] - base["iso"]) / 1.0}
    h = {k: float(np.clip(v, 0, 1)) for k, v in h.items()}
    health = min(h.values())
    fault = "none"
    if health < 0.7:
        if h["supply_p"] < 0.7:
            fault = "oil supply low (supply pressure down, metal temperature up): check pump, filter, orifice - risk of wiping"
        elif sig["half"]:
            fault = "rub (line at exactly 0.5x shaft speed, 1x up): check seals and clearances, thermal bow"
        elif sig["whirl"]:
            fault = f"oil whirl - {whirl_sev} (sub-synchronous line at {sig['whirl_hz'] / FR:.2f}x): check oil temperature/viscosity, " \
                    "bearing load and clearance; if it locks onto a natural frequency when speed rises it is oil whip"
        elif h["centerline"] < 0.7:
            fault = "bearing wear (shaft centerline lower, clearance up, 1x up): plan babbitt inspection, measure clearance"
        elif h["2x"] < 0.7 or h["attitude"] < 0.7:
            fault = "misalignment / load shift (2x up, attitude angle changed): check alignment and thermal growth"
        elif h["metal_T"] < 0.7:
            fault = "bearing overheating (babbitt temperature up with oil supply normal): check oil cooler, viscosity, load - wiping risk"
        elif h["1x"] < 0.7:
            fault = "unbalance (1x up, centerline and temperature normal): check 1x phase, balance"
        elif h["iso"] < 0.7:
            fault = "oil contamination (particle code up): filter, find ingress - scoring of the babbitt"
        else:
            fault = "unclear: analyst review"
    return dict(health=round(health, 2), fault=fault, pp=round(sig["pp"], 1), tmetal=round(sig["tmetal"], 1),
                worst=min(h, key=h.get))


def baseline(n=5):
    runs = [features(simulate("healthy", seed=s)) for s in range(n)]
    return {k: float(np.mean([x[k] for x in runs])) for k in runs[0]}


WANT = {"healthy": "none", "oil_whirl": "oil whirl", "rub": "rub", "wear": "wear", "overheat": "overheating",
        "oil_supply": "oil supply", "misalignment": "misalignment", "unbalance": "unbalance",
        "contamination": "contamination"}

if __name__ == "__main__":
    base = baseline()
    print(f"Baseline: 1x {base['a1']:.1f} um 0-pk, overall {base['pp']:.1f} um pk-pk, metal {base['tmetal']:.1f} C, "
          f"attitude {base['att']:.0f} deg")
    cases = [("healthy", 1)] + [(f, s) for f in FAULTS[1:] for s in (0.3, 1.0)]
    ok = miss = 0; hok = False   # named faults, mild faults missed, healthy case clean
    print(f"\n{'true condition':<15}{'sev':>4}  {'health':>6} {'pp um':>6} {'metal':>6}  {'worst':<10} detected")
    for f, s in cases:
        r = detect(features(simulate(f, s, seed=99)), base)
        print(f"{f:<15}{s:>4}  {r['health']:>6} {r['pp']:>6} {r['tmetal']:>6}  {r['worst']:<10} {r['fault']}")
        good = bool(WANT[f] in r["fault"])
        if f == "healthy":
            hok = good
        else:
            ok += good; miss += (not good) and s < 0.5 and r["fault"] == "none"
    print(f"\nnamed {ok} of {len(cases) - 1} faults; {miss} mild faults still rated healthy; healthy case {'rated healthy' if hok else 'FALSE ALARM'}")
