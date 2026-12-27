"""Machine 2.5 - steam turbine (mechanical drive, 10 MW, 6000 rpm, 40 bar / 400 C to 4 bar back-pressure).

Simulates a proximity probe (1x, 0.5x rub, 0.43x whirl), the 1x vector trend (step = blade loss),
slow-roll eccentricity before start (bow), thrust position, first-stage pressure per unit steam flow,
isentropic efficiency, casing top-bottom temperature difference (water induction), speed hunting and
oil varnish potential (MPC). Then detects the fault. All values are *example* values.
Safety-related alerts (not raised to hide scatter; near-alert retest note where applicable): blade loss, water induction, governor fault (overspeed), rub

Run:  python -I m2_5_steam_turbine.py
"""
import numpy as np

N = 6000.0
FR = N / 60                 # 100 Hz
FS, DUR = 4096, 2.0
FAULTS = ["healthy", "blade_loss", "bowed_rotor", "rub", "oil_whirl", "fouling", "erosion", "water_induction",
          "governor", "varnish"]


def simulate(fault="healthy", sev=1.0, seed=0):
    rng = np.random.default_rng(seed)
    t = np.arange(int(FS * DUR)) / FS
    v1 = 25 * np.exp(1j * rng.uniform(0, 6.28))                              # um p-p 1x vector, last hour
    step = (30 * sev * np.exp(1j * rng.uniform(0, 6.28)) if fault == "blade_loss" else 0)
    v1_now = v1 + step + (rng.normal(0, 1) + 1j * rng.normal(0, 1))
    half = 0.5 + (10 * sev if fault == "rub" else 0)
    whirl = 0.5 + (12 * sev if fault == "oil_whirl" else 0)
    x = (abs(v1_now) / 2 * np.sin(2 * np.pi * FR * t) + 2 * np.sin(2 * np.pi * 2 * FR * t) +
         half * (np.sin(2 * np.pi * 0.5 * FR * t) + 0.5 * np.sin(2 * np.pi * 1.5 * FR * t)) +
         whirl * np.sin(2 * np.pi * 0.43 * FR * t + rng.uniform(0, 6)) + rng.normal(0, 0.5, t.size))
    slow_roll = 15 + rng.normal(0, 1.0) + (40 * sev if fault == "bowed_rotor" else 0)     # um p-p before start
    flow = 22.7 * (1 + rng.normal(0, 0.005))                                              # kg/s
    p1_ratio = 1.00 * (1 + rng.normal(0, 0.003)) * (1 + 0.08 * sev if fault == "fouling" else 1) * \
        (1 - 0.06 * sev if fault == "erosion" else 1)                                    # first-stage p / flow
    eta = 0.833 + rng.normal(0, 0.002) - (0.03 * sev if fault in ("fouling", "erosion") else 0)
    thrust = 0 + rng.normal(0, 5) + (60 * sev if fault == "fouling" else 0)              # um towards active pads
    dT_casing = 8 + rng.normal(0, 2) + (45 * sev if fault == "water_induction" else 0)   # K top minus bottom
    speed_sd = 2.0 * (1 + rng.normal(0, 0.1)) * (1 + 4 * sev if fault == "governor" else 1)   # rpm
    mpc = 12 * np.exp(rng.normal(0, 0.1)) * (1 + 2.5 * sev if fault == "varnish" else 1)    # dE (ASTM D7843)
    return dict(x=x, v1=v1, v1_now=v1_now, slow_roll=slow_roll, p1_ratio=p1_ratio, eta=eta, thrust=thrust,
                dT_casing=dT_casing, speed_sd=speed_sd, mpc=mpc)


def features(sig):
    x = sig["x"]
    X = np.abs(np.fft.rfft(x * np.hanning(x.size))) * 4 / x.size
    f = np.fft.rfftfreq(x.size, 1 / FS)
    a = lambda f0, w=0.6: float(X[np.abs(f - f0) < w].max())
    return dict(step=float(abs(sig["v1_now"] - sig["v1"])), half=a(0.5 * FR) + a(1.5 * FR),
                whirl=float(X[(f > 0.38 * FR) & (f < 0.48 * FR)].max()), slow_roll=sig["slow_roll"],
                p1=sig["p1_ratio"], eta=sig["eta"], thrust=sig["thrust"], dT=sig["dT_casing"],
                speed_sd=sig["speed_sd"], mpc=sig["mpc"])


def detect(sig, base):
    d_step = sig["step"] - base["step"]
    r = {k: sig[k] / max(base[k], 1e-9) for k in ("half", "whirl", "speed_sd", "mpc")}
    d_sr = sig["slow_roll"] - base["slow_roll"]
    d_p1 = (sig["p1"] / base["p1"] - 1) * 100
    d_eta = (base["eta"] - sig["eta"]) * 100            # percentage points lost
    d_th = sig["thrust"] - base["thrust"]
    d_dT = sig["dT"] - base["dT"]
    h = {"step": 1 - d_step / 20, "half": 1 - (r["half"] - 1) / 5, "whirl": 1 - (r["whirl"] - 1) / 5,
         "sr": 1 - d_sr / 30, "p1": 1 - abs(d_p1) / 10, "eta": 1 - d_eta / 3.33, "th": 1 - abs(d_th) / 100,
         "dT": 1 - d_dT / 50, "spd": 1 - (r["speed_sd"] - 1) / 3, "mpc": 1 - (r["mpc"] - 1) / 3.33}
    h = {k: float(np.clip(v, 0, 1)) for k, v in h.items()}
    health = min(h.values())
    fault = "none"
    if health < 0.7:
        if d_dT > 15:
            fault = "water induction risk (casing top-bottom difference up): check drains, attemperator, extraction lines - TRIP if large"
        elif d_step > 6:
            fault = "sudden 1x vector change: possible blade or shroud loss - reduce load, analyse, prepare to stop"
        elif d_sr > 9:
            fault = "rotor bow before start (slow-roll eccentricity up): keep on turning gear until it recovers"
        elif r["half"] > 2.5:
            fault = "rub (0.5x with odd half orders): check seals, differential expansion, alignment"
        elif r["whirl"] > 2.5:
            fault = "oil whirl (0.38-0.48x): oil temperature, bearing clearance, load on bearing"
        elif d_p1 > 3 or (d_eta > 1 and d_p1 > 1):        # p1 scatter ~0.3 %, so 1 % is clear once efficiency is down
            fault = "steam path fouling (first-stage pressure per flow up, efficiency down, thrust up): water wash or clean"
        elif d_p1 < -3 or (d_eta > 1 and d_p1 < -1):
            fault = "steam path erosion / damage (first-stage pressure per flow down, efficiency down): inspect nozzles"
        elif r["speed_sd"] > 1.9:
            fault = "governor / valve hunting (speed oscillates): check actuator, valve stem, servo oil, tuning"
        elif r["mpc"] > 2:
            fault = "lube oil varnish potential up (MPC): varnish removal, check oil temperature hot spots"
        elif d_eta > 1:
            fault = "efficiency down with normal stage pressure: seal (packing) leakage or valve problem"
        else:
            fault = "unclear: analyst review"
    return dict(health=round(health, 2), fault=fault, eta=round(sig["eta"], 3), worst=min(h, key=h.get))


def baseline(n=5):
    runs = [features(simulate("healthy", seed=s)) for s in range(n)]
    return {k: float(np.mean([x[k] for x in runs])) for k in runs[0]}


WANT = {"healthy": "none", "blade_loss": "blade", "bowed_rotor": "bow", "rub": "rub", "oil_whirl": "oil whirl",
        "fouling": "fouling", "erosion": "erosion", "water_induction": "water induction", "governor": "governor",
        "varnish": "varnish"}

if __name__ == "__main__":
    base = baseline()
    print(f"Running speed {FR:.0f} Hz; baseline efficiency {base['eta']:.3f}, slow roll {base['slow_roll']:.1f} um")
    cases = [("healthy", 1)] + [(f, s) for f in FAULTS[1:] for s in (0.3, 1.0)]
    ok = 0
    print(f"\n{'true condition':<16}{'sev':>4}  {'health':>6} {'eta':>6}  detected")
    for f, s in cases:
        r = detect(features(simulate(f, s, seed=99)), base)
        print(f"{f:<16}{s:>4}  {r['health']:>6} {r['eta']:>6}  {r['fault']}")
        ok += WANT[f] in r["fault"] or (s < 0.5 and r["fault"] == "none")
    print(f"\n{ok}/{len(cases)} cases named correctly (a mild fault still rated healthy counts as correct)")
