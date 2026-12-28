"""Machine 3.9 - Machine tool motor spindle (HSK-A63, 25 kW, max 24 000 rpm, tested at 12 000 rpm; front bearings
angular contact hybrid 7014 type, oil-air lubrication; 4-flute end mill). The same rules apply to a driven toolholder
on a lathe turret (Simbad's toolholder workflow).

Feature-level simulation with noise, one test against the spindle's own birth certificate (acceptance test) at the
same speed - the Simbad holder rule (holder-health.ts): the largest rise of velocity or HF is the health number,
limit +6 dB; kurtosis x2 once = "impulsive - re-test", two tests in a row = confirmed (returns.ts KURT_FACTOR = 2).
Features: velocity RMS, 1x, HF (envelope band) RMS, bearing outer-race line in the envelope (BPFO), kurtosis, front
bearing temperature, tool runout (TIR), drawbar clamping force, non-synchronous (chatter) peak.
Faults: bearing damage, lubrication/preload loss, tool unbalance, clamping fault (drawbar/taper), crash damage (bent
shaft), chatter.  All values are *example* values.
Safety-related alerts (not raised to hide scatter; near-alert retest note added): clamping fault (drawbar / taper - tool can be ejected), crash damage

Run:  python -I m3_9_spindle.py
"""
import numpy as np

FAULTS = ["healthy", "bearing_damage", "lubrication", "unbalance", "clamping", "crash", "chatter"]
KURT_FACTOR = 2.0           # Simbad returns.ts
LIMIT_DB = 6.0              # Simbad holder-health.ts DEFAULT_LIMIT_DB


def simulate(fault="healthy", sev=1.0, seed=0):
    rng = np.random.default_rng(seed)
    is_ = lambda f: fault == f
    g = lambda s: np.exp(rng.normal(0, s))
    one_x = 0.6 * g(0.05) * (1 + 2 * sev if is_("unbalance") else 1) * (1 + 1.5 * sev if is_("crash") else 1) \
        * (1 + 0.8 * sev if is_("clamping") else 1)                                         # mm/s
    bpfo = 0.02 * g(0.08) * (1 + 6 * sev if is_("bearing_damage") else 1)                  # g, envelope line
    hf = 0.8 * g(0.05) * (1 + 1.5 * sev if is_("bearing_damage") else 1) * (1 + 2 * sev if is_("lubrication") else 1)
    chat = 0.1 * g(0.08) * (1 + 6 * sev if is_("chatter") else 1)                           # mm/s, non-sync peak
    rest = 0.8 * g(0.04)                                                                   # other broadband velocity
    vel = np.sqrt(one_x ** 2 + rest ** 2 + chat ** 2 + (0.3 * sev if is_("bearing_damage") else 0) ** 2)
    kurt = 3.0 + rng.normal(0, 0.1) + (5 * sev if is_("bearing_damage") else 0) + (0.5 * sev if is_("lubrication") else 0)
    t_brg = 32 + rng.normal(0, 0.6) + (8 * sev if is_("lubrication") else 0) + (2 * sev if is_("bearing_damage") else 0)
    tir = 2.0 + abs(rng.normal(0, 0.15)) + (4 * sev if is_("crash") else 0) + (3 * sev if is_("clamping") else 0)  # um
    clamp = 25.0 * (1 + rng.normal(0, 0.015)) * (1 - 0.4 * sev if is_("clamping") else 1)  # kN
    return dict(vel=vel, one_x=one_x, hf=hf, bpfo=bpfo, kurt=kurt, t_brg=t_brg, tir=tir, clamp=clamp, chat=chat)


def features(sig):
    return dict(sig)


def detect(sig, base):
    dB = lambda k: 20 * np.log10(sig[k] / base[k])
    holder_db = max(dB("vel"), dB("hf"))                       # Simbad holder health number vs birth certificate
    kf = sig["kurt"] / base["kurt"]
    h = {"clamp": 1 - 0.3 * (1 - sig["clamp"] / base["clamp"]) / 0.10,
         "runout": 1 - 0.3 * (sig["tir"] - base["tir"]) / 1.5,
         "bearing_line": 1 - 0.3 * dB("bpfo") / 6,
         "temp": 1 - 0.3 * (sig["t_brg"] - base["t_brg"]) / 5,
         "hf": 1 - 0.3 * dB("hf") / LIMIT_DB,
         "chatter": 1 - 0.3 * dB("chat") / 6,
         "one_x": 1 - 0.3 * dB("one_x") / 6}
    h = {k: float(np.clip(v, 0, 1)) for k, v in h.items()}
    health = min(h.values())
    imp = f"; impulsive (kurtosis x{kf:.1f}) - re-test to confirm" if kf >= KURT_FACTOR else ""
    fault = "none"
    if health < 0.7:
        if h["clamp"] < 0.7:
            fault = f"clamping fault (drawbar force {sig['clamp']:.1f} kN, runout {sig['tir']:.1f} um): check disc springs, clean taper"
            if 1 - sig["clamp"] / base["clamp"] < 1.5 * 0.10:       # safety (tool ejection): alert = 10 % drawbar force loss
                fault += " (near the alert: repeat the drawbar force measurement at once to confirm)"
        elif h["runout"] < 0.7:
            fault = f"crash damage (runout {sig['tir']:.1f} um with normal clamping, 1x up): check spindle nose and shaft run-out"
            if sig["tir"] - base["tir"] < 1.5 * 1.5:                # safety: alert = 1.5 um runout rise
                fault += " (near the alert: repeat the runout measurement at once to confirm)"
        elif h["bearing_line"] < 0.7:
            fault = "bearing damage (outer-race line in envelope up, HF up" + imp + "): plan spindle repair"
        elif h["temp"] < 0.7 or h["hf"] < 0.7:
            fault = "lubrication or preload fault (bearing warmer, HF up, no bearing line): check oil-air supply and preload"
        elif h["chatter"] < 0.7:
            fault = "chatter (non-synchronous peak up, not a tooth-pass multiple): change speed to a stable lobe or cut depth"
        elif h["one_x"] < 0.7:
            fault = "tool unbalance (1x up, runout and clamping normal): balance tool and holder (ISO 16084 / G2.5)"
        else:
            fault = "unclear: analyst review"
    return dict(health=round(health, 2), fault=fault, holder_db=round(holder_db, 1), kurt_factor=round(kf, 2),
                worst=min(h, key=h.get))


def baseline(n=5):
    runs = [features(simulate("healthy", seed=s)) for s in range(n)]
    return {k: float(np.mean([x[k] for x in runs])) for k in runs[0]}


WANT = {"healthy": "none", "bearing_damage": "bearing damage", "lubrication": "lubrication or preload",
        "unbalance": "tool unbalance", "clamping": "clamping fault", "crash": "crash damage", "chatter": "chatter"}

if __name__ == "__main__":
    base = baseline()
    cases = [("healthy", 1)] + [(f, s) for f in FAULTS[1:] for s in (0.3, 1.0)]
    ok = miss = 0; hok = False   # named faults, mild faults missed, healthy case clean
    print(f"{'true condition':<15}{'sev':>4}  {'health':>6} {'holder dB':>9} {'kurt x':>6}  {'worst':<12} detected")
    for f, s in cases:
        r = detect(features(simulate(f, s, seed=99)), base)
        print(f"{f:<15}{s:>4}  {r['health']:>6} {r['holder_db']:>9} {r['kurt_factor']:>6}  {r['worst']:<12} {r['fault']}")
        good = bool(WANT[f] in r["fault"])
        if f == "healthy":
            hok = good
        else:
            ok += good; miss += (not good) and s < 0.5 and r["fault"] == "none"
    print(f"\nnamed {ok} of {len(cases) - 1} faults; {miss} mild faults still rated healthy; healthy case {'rated healthy' if hok else 'FALSE ALARM'}")
    print("holder dB = Simbad holder health number (largest velocity or HF rise vs birth certificate; limit +6 dB)")
