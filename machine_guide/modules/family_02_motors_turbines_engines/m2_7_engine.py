"""Machine 2.7 - 4-stroke gas/diesel engine (12 cylinders, 2 MW, 1500 rpm, generator set).

Simulates instantaneous crankshaft speed through each engine cycle (720 crank degrees; each cylinder
adds a torque pulse, so a weak cylinder raises the half-order), and logged values: exhaust temperature
and peak pressure per cylinder, knock index per cylinder, blow-by, oil analysis (iron, glycol marker,
bearing metals), boost pressure, main bearing temperature and torsional damper temperature.
Then detects the fault. All values are *example* values.
Safety-related alerts (not raised to hide scatter; near-alert retest note added): knock, bearing wear (crankcase explosion risk), torsional damper

Run:  python -I m2_7_engine.py
"""
import numpy as np

CYL = 12
RPM = 1500.0
F1 = RPM / 60                     # 25 Hz
F_FIRE = CYL * RPM / 120          # 150 Hz firing frequency
CYCLES = 40
FAULTS = ["healthy", "misfire", "injector", "knock", "ring_wear", "coolant_leak", "turbo", "bearing_wear", "damper"]


def simulate(fault="healthy", sev=1.0, seed=0):
    rng = np.random.default_rng(seed)
    k = int(rng.integers(0, CYL))                                         # faulty cylinder
    pmax = 180 * (1 + rng.normal(0, 0.015, CYL))                          # bar
    exh = 480 + rng.normal(0, 6, CYL)                                     # C
    knock = 1.0 * np.exp(rng.normal(0, 0.1, CYL))
    if fault == "misfire":
        pmax[k] *= 1 - 0.4 * sev
        exh[k] -= 80 * sev
    if fault == "injector":                                               # dribbling / late injection: after-burning
        pmax[k] *= 1 - 0.12 * sev
        exh[k] += 70 * sev
    if fault == "knock":
        knock[k] *= 1 + 4 * sev
        pmax[k] *= 1 + 0.08 * sev
    boost = 3.0 * (1 + rng.normal(0, 0.005)) * (1 - 0.08 * sev if fault == "turbo" else 1)      # bar(g)
    if fault == "turbo":
        exh += 25 * sev
    # crank speed: torque pulses at each firing angle (equal spacing of 60 deg in 720)
    th = np.arange(720 * CYCLES)
    torque = np.zeros(th.size)
    for c in range(CYL):
        ang = (th - c * 60) % 720
        torque += pmax[c] * np.exp(-((ang - 10) / 12.0) ** 2)
    torque += rng.normal(0, 2, th.size)
    speed = np.cumsum(torque - torque.mean())
    speed -= np.convolve(speed, np.ones(720) / 720, mode="same")            # remove slow drift
    blowby = 50 * (1 + rng.normal(0, 0.03)) * (1 + 1.2 * sev if fault == "ring_wear" else 1)      # l/min
    fe = 8 * np.exp(rng.normal(0, 0.1)) * (1 + 2.5 * sev if fault == "ring_wear" else 1)          # ppm
    glycol = 3 * np.exp(rng.normal(0, 0.15)) * (1 + 8 * sev if fault == "coolant_leak" else 1)    # ppm Na/K marker
    cupb = 6 * np.exp(rng.normal(0, 0.1)) * (1 + 3 * sev if fault == "bearing_wear" else 1)       # ppm Cu+Pb+Sn
    t_bear = 85 + rng.normal(0, 0.7) + (8 * sev if fault == "bearing_wear" else 0)
    t_damp = 70 + rng.normal(0, 0.7) + (15 * sev if fault == "damper" else 0)
    return dict(k=k, pmax=pmax, exh=exh, knock=knock, boost=boost, speed=speed, blowby=blowby, fe=fe,
                glycol=glycol, cupb=cupb, t_bear=t_bear, t_damp=t_damp)


def features(sig):
    sp = sig["speed"][720:-720]                                           # skip edges of the drift filter
    S = np.abs(np.fft.rfft(sp)) / sp.size
    n_cyc = sp.size / 720
    half = float(S[int(round(n_cyc * 1))])                                # 1 cycle per 720 deg = order 0.5
    fire = float(S[int(round(n_cyc * CYL))])
    exh = sig["exh"]
    dev = exh - np.median(exh)
    pm = sig["pmax"]
    return dict(half=half / fire, exh_lo=float(dev.min()), exh_hi=float(dev.max()), exh_mean=float(exh.mean()),
                p_dev=float((np.median(pm) - pm.min()) / np.median(pm) * 100), knock=float(sig["knock"].max()),
                boost=sig["boost"], blowby=sig["blowby"], fe=sig["fe"], glycol=sig["glycol"], cupb=sig["cupb"],
                t_bear=sig["t_bear"], t_damp=sig["t_damp"], cyl_lo=int(np.argmin(exh)) + 1,
                cyl_p=int(np.argmin(pm)) + 1, exh_at_p=float(dev[int(np.argmin(pm))]),
                cyl_hi=int(np.argmax(exh)) + 1, cyl_knock=int(np.argmax(sig["knock"])) + 1)


def detect(sig, base):
    r = {k: sig[k] / max(base[k], 1e-9) for k in ("half", "knock", "blowby", "fe", "glycol", "cupb")}
    d_lo = base["exh_lo"] - sig["exh_lo"]          # K the coldest cylinder moved down
    d_hi = sig["exh_hi"] - base["exh_hi"]
    d_mean = sig["exh_mean"] - base["exh_mean"]
    d_p = sig["p_dev"] - base["p_dev"]
    d_boost = (1 - sig["boost"] / base["boost"]) * 100
    d_tb = sig["t_bear"] - base["t_bear"]
    d_td = sig["t_damp"] - base["t_damp"]
    h = {"half": 1 - (r["half"] - 1) / 5, "lo": 1 - d_lo / 100, "hi": 1 - d_hi / 100, "p": 1 - d_p / 20,
         "knock": 1 - (r["knock"] - 1) / 5, "blowby": 1 - (r["blowby"] - 1) / 1.67, "fe": 1 - (r["fe"] - 1) / 5,
         "gly": 1 - (r["glycol"] - 1) / 5, "boost": 1 - d_boost / 10, "cupb": 1 - (r["cupb"] - 1) / 5,
         "tb": 1 - d_tb / 15, "td": 1 - d_td / 15}
    h = {k: float(np.clip(v, 0, 1)) for k, v in h.items()}
    health = min(h.values())
    fault = "none"
    if health < 0.7:
        if r["glycol"] > 2.5:
            fault = "coolant in oil (glycol marker up): stop soon - liner seals, head gasket, oil cooler"
        elif r["knock"] > 2.5:
            fault = f"knock on cylinder {sig['cyl_knock']}: retard timing / reduce load, check gas quality and charge temperature"
            if r["knock"] - 1 < 1.5 * 1.5:                          # safety: alert = knock ratio 2.5 (rise 1.5, knock health 0.7)
                fault += " (near the alert: repeat the knock sensor reading at once to confirm)"
        elif d_lo > 30 or (r["half"] > 2.5 and d_hi < 30):
            # cylinder from lowest peak pressure (changed 26 Dec, was coldest exhaust): sweep done twice - at severity 0.15-0.2
            # peak pressure found the right cylinder 38-40/40, exhaust 25-34/40 (exhaust scatter 6 K). Without cylinder
            # pressure sensors use cyl_lo (coldest exhaust) and confirm by cutting cylinders one at a time.
            fault = f"misfire on cylinder {sig['cyl_p']} (cold exhaust, half-order speed ripple, lowest peak pressure): spark plug / ignition / gas valve"
        elif d_hi > 30:
            fault = f"injector or combustion fault on cylinder {sig['cyl_hi']} (hot exhaust, lower peak pressure): test injector"
        elif d_boost > 3:
            fault = "turbocharger fouling or charge air leak (boost down, all exhaust temperatures up): wash turbo, check intercooler"
        elif d_tb > 4.5 or r["cupb"] > 2.5:
            fault = "main / big-end bearing wear (bearing metals or temperature up): oil analysis, inspect bearing shells"
            if d_tb < 1.5 * 4.5 and r["cupb"] - 1 < 1.5 * 1.5:      # safety (crankcase explosion risk): alerts 4.5 K and metals ratio 2.5
                fault += " (near the alert: repeat the bearing temperature reading and oil sample at once to confirm)"
        elif r["blowby"] > 1.5 or r["fe"] > 2.5:
            fault = "piston ring / liner wear (blow-by and iron up): compression test, borescope liners"
        elif d_td > 4.5:
            fault = "torsional vibration damper degrading (damper temperature up): sample damper fluid, check torsional vibration"
            if d_td < 1.5 * 4.5:                                    # safety: alert = 4.5 K damper temperature rise
                fault += " (near the alert: repeat the damper temperature reading at once to confirm)"
        elif d_p > 6:
            c, e = sig["cyl_p"], sig["exh_at_p"]       # exhaust scatter ~6 K, so 12 K is clear
            if e < -12:
                fault = f"misfire on cylinder {c} (low peak pressure, colder exhaust): spark plug / ignition / gas valve"
            elif e > 12:
                fault = f"injector or combustion fault on cylinder {c} (low peak pressure, hotter exhaust): test injector"
            else:
                fault = f"cylinder {c} low peak pressure: valves or compression - cylinder balance check"
        else:
            fault = "unclear: analyst review"
    return dict(health=round(health, 2), fault=fault, worst=min(h, key=h.get))


def baseline(n=5):
    runs = [features(simulate("healthy", seed=s)) for s in range(n)]
    return {k: float(np.mean([x[k] for x in runs])) for k in runs[0]}


WANT = {"healthy": "none", "misfire": "misfire", "injector": "injector", "knock": "knock", "ring_wear": "ring",
        "coolant_leak": "coolant", "turbo": "turbo", "bearing_wear": "bearing", "damper": "damper"}

if __name__ == "__main__":
    base = baseline()
    print(f"1x {F1:.1f} Hz, half order {F1 / 2:.1f} Hz, firing frequency {F_FIRE:.0f} Hz")
    cases = [("healthy", 1)] + [(f, s) for f in FAULTS[1:] for s in (0.3, 1.0)]
    ok = miss = 0; hok = False   # named faults, mild faults missed, healthy case clean
    print(f"\n{'true condition':<14}{'sev':>4} cyl  {'health':>6}  detected")
    for f, s in cases:
        sig = simulate(f, s, seed=99)
        r = detect(features(sig), base)
        print(f"{f:<14}{s:>4} {sig['k'] + 1:>3}  {r['health']:>6}  {r['fault']}")
        good = WANT[f] in r["fault"]
        if good and f in ("misfire", "injector", "knock"):
            good = f"cylinder {sig['k'] + 1}" in r["fault"]
        good = bool(good)
        if f == "healthy":
            hok = good
        else:
            ok += good; miss += (not good) and s < 0.5 and r["fault"] == "none"
    print(f"\nnamed {ok} of {len(cases) - 1} faults incl. cylinder; {miss} mild faults still rated healthy; healthy case {'rated healthy' if hok else 'FALSE ALARM'}")
