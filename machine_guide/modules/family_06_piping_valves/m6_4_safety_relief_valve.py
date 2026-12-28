"""Machine 6.4 - Safety relief valve (example base: conventional spring-loaded safety valve, 3K4 (K orifice 1186 mm2),
set 10 barg, air/gas service, discharging to a flare header; in-situ set-pressure tests between overhauls).

Feature-level simulation with noise (acoustic monitoring, in-situ lift tests, discharge line pressure, pop records):
  pas     acoustic level at the outlet with the valve closed vs baseline (dB) - seat leak / simmer
  setdev  set-pressure deviation found in the last in-situ test (% of set; + = opens late, - = opens early)
  chat    chatter: open-close cycles per lift, from a fast pressure transmitter or acoustic sensor (count)
  bp      back pressure in the discharge line at relief (% of set)
  iso     inlet / outlet isolation (block) position: travel away from fully open (%), from a position transmitter or
          limit switch on the car-sealed-open block (gap fix 27 Dec, audit item 14; drawn last, old results unchanged).
          Plants without a position signal keep the car-seal register check (catalogue row, inspection).
Faults: seat leak, set pressure high (fouled, corroded, stuck - may not open), set pressure low (weak spring - opens
early), chatter (inlet loss over 3 %, oversized valve), back pressure (blocked or overloaded discharge).
On a conventional valve back pressure adds to the opening pressure; bellows and pilot valves are balanced.
Valve types (VALVES): conventional (base), balanced bellows, pilot-operated, rupture disc + valve, thermal relief,
tank breather (pressure/vacuum).  Fault keys avoid the word "valve" (the re-check harness reserves it).
All values are *example* values.  Simbad has no rules here; these follow API 520/521/576/527, ISO 4126, AD 2000-A2.
Safety-related alerts (not raised to hide scatter; near-alert retest note where applicable): isolation closed, seat leak, set pressure high, set pressure low, chatter, back pressure
Order (27 Dec, audit M13): isolation closed first (the relief path is blocked), set pressure high is never named behind
a seat leak - a leak found at the same time is added as a note.

Run:  python -I m6_4_safety_relief_valve.py
"""
import numpy as np

FAULTS = ["healthy", "seat_leak", "set_high", "set_low", "chatter", "back_pressure", "isolation_closed"]
BASE_FAULTS = FAULTS[1:]
RANK = False      # was True (seat leak named first when worse); off 27 Dec (audit M13): set pressure high is the danger
ISO_ALERT = 2.0   # % travel away from fully open (example; position scatter 0.5 %)
VALVES = {
    "conventional": dict(extra=None, drop=[], balanced=False),
    "bellows":      dict(extra="bellows_leak", drop=[], balanced=True),       # balanced: back pressure does not move set
    "pilot":        dict(extra="pilot_fault", drop=[], balanced=True),
    "disc_combo":   dict(extra="disc_leak", drop=[], balanced=False),         # rupture disc upstream of the valve
    "thermal":      dict(extra=None, drop=["chatter", "back_pressure", "isolation_closed"], balanced=False),   # small liquid relief, open outlet, no block
    "breather":     dict(extra=None, drop=["chatter", "back_pressure", "isolation_closed"], balanced=False),   # tank P/V valve, to atmosphere, no block
}
EXTRA = {
    "bellows_leak": dict(feat="bvent", mode="add", alert=50.0, step=300.0, name="bellows leak",
                         text="bellows leak (bonnet vent {:+.0f} ppm): bellows cracked - valve no longer balanced, replace bellows"),
    "pilot_fault":  dict(feat="dome", mode="add", alert=2.0, step=8.0, name="pilot fault",
                         text="pilot fault (dome pressure {:+.1f} % off): check pilot seat, filter and sensing line"),
    "disc_leak":    dict(feat="tell", mode="add", alert=0.2, step=1.0, name="rupture disc leak",
                         text="rupture disc leak or burst (tell-tale {:+.2f} bar between disc and valve): replace disc, check excess-flow"),
}


def simulate(fault="healthy", sev=1.0, seed=0, kind="conventional"):
    rng = np.random.default_rng(seed)
    V = VALVES[kind]
    is_ = lambda f: fault == f
    pas = rng.normal(0, 1.0) + (20 * sev if is_("seat_leak") else 4 * sev if is_("set_low") else 0)
    setdev = rng.normal(0, 1.0) + (12 * sev if is_("set_high") else -10 * sev if is_("set_low") else 0)
    chat = abs(rng.normal(0, 0.3)) + (6 * sev if is_("chatter") else 0)
    dbp = 12 * sev if is_("back_pressure") else 0.0
    bp = 3 + rng.normal(0, 0.5) + dbp
    if not V["balanced"]:
        setdev += 0.4 * dbp                                        # superimposed back pressure raises opening pressure
    sig = dict(pas=pas, setdev=setdev, chat=chat, bp=bp)
    if V["extra"]:                                                 # drawn last: base results unchanged
        E = EXTRA[V["extra"]]
        sig[E["feat"]] = rng.normal(0, E["alert"] / 4) + (E["step"] * sev if is_(V["extra"]) else 0)
    if "isolation_closed" not in V["drop"]:                        # drawn after everything else: old results unchanged
        sig["iso"] = abs(rng.normal(0, 0.5)) + (100 * sev if is_("isolation_closed") else 0)
    return sig


def features(sig):
    return dict(sig)


def detect(sig, base, kind="conventional"):
    V = VALVES[kind]
    d = sig["setdev"] - base["setdev"]
    h = {"leak": 1 - 0.3 * (sig["pas"] - base["pas"]) / 6, "set_hi": 1 - 0.3 * max(d, 0) / 3,
         "set_lo": 1 - 0.3 * max(-d, 0) / 3, "chatter": 1 - 0.3 * (sig["chat"] - base["chat"]) / 2,
         "bp": 1 - 0.3 * (sig["bp"] - base["bp"]) / 3}
    off = {"chatter": "chatter", "back_pressure": "bp", "isolation_closed": "iso"}
    if "iso" in sig:
        h["iso"] = 1 - 0.3 * (sig["iso"] - base["iso"]) / ISO_ALERT
    for f in V["drop"]:
        h.pop(off[f], None)
    if V["extra"]:
        E = EXTRA[V["extra"]]
        h[E["feat"]] = 1 - 0.3 * (sig[E["feat"]] - base[E["feat"]]) / E["alert"]
    h = {k: float(np.clip(v, 0, 1)) for k, v in h.items()}
    health = min(h.values())
    fault = "none"
    if health < 0.7:
        if h.get("iso", 1) < 0.7:
            di = sig["iso"] - base["iso"]
            fault = (f"isolation closed or partly closed (block {di:.0f} % away from fully open): the relief path is blocked - "
                     f"open it and car-seal it open, find out who closed it, check the car-seal register"
                     + (" (near the alert: check the block position on site at once to confirm)" if di < 1.5 * ISO_ALERT else ""))
        elif V["extra"] and h[EXTRA[V["extra"]]["feat"]] < 0.7:
            E = EXTRA[V["extra"]]
            fault = E["text"].format(sig[E["feat"]] - base[E["feat"]])
        elif h.get("bp", 1) < 0.7:
            fault = f"back pressure high ({sig['bp']:.0f} % of set at relief): check discharge line and flare header" + \
                ("" if V["balanced"] else " - conventional valve: opening pressure rises with it")
        elif RANK and h["set_hi"] < 0.7 and h["leak"] < h["set_hi"]:
            fault = f"seat leak (outlet acoustic {sig['pas'] - base['pas']:+.0f} dB): simmer or seat damage - check operating margin, lap seat" \
                f"; also set test {d:+.1f} % late - retest the set pressure"
        elif h["set_hi"] < 0.7:
            fault = f"set pressure high (opens {d:+.1f} % late): DANGER - fouling, corrosion or sticking; overhaul and retest now" + \
                (" (near the 3 % tolerance: retest immediately to confirm - test scatter is about 1 %)" if d < 4 else "") + (
                f"; also a seat leak (outlet acoustic {sig['pas'] - base['pas']:+.0f} dB) - lap the seat at the overhaul" if h["leak"] < 0.7 else "")
        elif h["set_lo"] < 0.7:
            fault = f"set pressure low (opens {d:+.1f} % early): spring weak or wrong - early lifts and simmer; reset or replace spring"
        elif h["leak"] < 0.7:
            fault = f"seat leak (outlet acoustic {sig['pas'] - base['pas']:+.0f} dB): simmer or seat damage - check operating margin, lap seat"
        elif h.get("chatter", 1) < 0.7:
            fault = f"chatter ({sig['chat']:.0f} cycles per lift): inlet loss over 3 % or valve oversized - check inlet line and sizing"
        else:
            fault = "unclear: analyst review"
    return dict(health=round(health, 2), fault=fault, worst=min(h, key=h.get))


def baseline(n=5, kind="conventional"):
    runs = [features(simulate("healthy", seed=s, kind=kind)) for s in range(n)]
    return {k: float(np.mean([x[k] for x in runs])) for k in runs[0]}


WANT = {"healthy": "none", "seat_leak": "seat leak", "set_high": "set pressure high", "set_low": "set pressure low",
        "chatter": "chatter", "back_pressure": "back pressure", "isolation_closed": "isolation closed"}
WANT_ALL = dict(WANT, **{k: v["name"] for k, v in EXTRA.items()})


def faults_for(kind):
    V = VALVES[kind]
    return ["healthy"] + [f for f in BASE_FAULTS if f not in V["drop"]] + ([V["extra"]] if V["extra"] else [])


if __name__ == "__main__":
    base = baseline()
    cases = [("healthy", 1)] + [(f, s) for f in FAULTS[1:] for s in (0.3, 1.0)]
    ok = miss = 0; hok = False   # named faults, mild faults missed, healthy case clean
    print(f"{'true condition':<16}{'sev':>4}  {'health':>6}  {'worst':<8} detected")
    for f, s in cases:
        r = detect(features(simulate(f, s, seed=99)), base)
        print(f"{f:<16}{s:>4}  {r['health']:>6}  {r['worst']:<8} {r['fault']}")
        good = bool(WANT[f] in r["fault"])
        if f == "healthy":
            hok = good
        else:
            ok += good; miss += (not good) and s < 0.5 and r["fault"] == "none"
    print(f"\nnamed {ok} of {len(cases) - 1} faults; {miss} mild faults still rated healthy; healthy case {'rated healthy' if hok else 'FALSE ALARM'}")
