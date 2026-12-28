"""Machine 8.4 - Extruder (example base: single-screw plastics extruder, 90 mm screw, L/D 30, 100 rpm, 5 barrel heater zones,
water-cooled feed throat, screen changer, gearbox with thrust bearing (gearbox see 3.3), PE melt; no specific make assumed).

Feature-level simulation with noise (extruder controller data, averaged per shift; example values):
  dps     pressure drop across the screen changer vs baseline (bar)
  surge   melt pressure fluctuation at the die (% of mean)
  outrpm  output per screw turn vs baseline (% change) - from the gravimetric feeder or line speed x weight
  heat    worst barrel zone deviation from setpoint (K)
  thrust  thrust bearing temperature rise (K)
  meltT   melt temperature rise at the die (K)
  feedT   feed throat temperature rise (K)
  diep    melt pressure after the screen (head pressure minus screen pressure drop) vs baseline (bar) - blocked or cold
          die, the cause of melt overpressure (gap fix 27 Dec, audit item 16; drawn last, old results unchanged; the
          rupture disc and the pressure trip are checked by inspection and test - catalogue rows)
Faults: screen clogging, surging, screw and barrel wear, heater band failure, thrust bearing wear, melt overheating,
feed throat cooling failure.
Extruder types (VALVES): single-screw (base), twin-screw compounder, blown film line, pipe / profile line, rubber extruder.
Fault keys avoid the word "valve" (the re-check harness reserves it).  All values are *example* values.
Safety-related alerts (not raised to hide scatter; near-alert retest note where applicable): melt overpressure (die blocked), melt overheating (decomposition, overpressure), screen clogging (melt pressure rise)
Safety per EN 1114-1 (extruders) - verify.  Simbad has no rules here.

Run:  python -I m8_4_extruder.py
"""
import numpy as np

FAULTS = ["healthy", "screen_clog", "surging", "screw_wear", "heater_band", "thrust_bearing", "melt_overheat", "feed_cooling",
          "melt_overpressure"]
DIE_ALERT = 25.0     # bar more die pressure than normal (example; scatter 6 bar)
BASE_FAULTS = FAULTS[1:]
SURGE_HINT = 0.0     # 27 Dec wide sweep: hint 0.8 moved the 5 wrong cases from mild surging to strong screw wear (5 -> 5) - no gain, off
VALVES = {
    "single_screw": dict(extra=None, drop=[]),
    "twin_screw":   dict(extra="vent_flood", drop=[]),                      # co-rotating compounder with vacuum vent
    "blown_film":   dict(extra="bubble", drop=[]),                          # annular die, film bubble
    "pipe_profile": dict(extra="vacuum_tank", drop=[]),                     # vacuum calibration tank after the die
    "rubber":       dict(extra="scorch", drop=["heater_band"]),             # cold-feed rubber: water temperature units, no heater bands
}
EXTRA = {
    "vent_flood":  dict(feat="vent", mode="drop", alert=8.0, step=30.0, name="vacuum vent flooding",
                        text="vacuum vent flooding (vent vacuum {:.0f} % down): melt rising in the vent - reduce feed rate, check screw elements and the vacuum pump"),
    "bubble":      dict(feat="bub", mode="add", alert=2.0, step=8.0, name="bubble instability",
                        text="bubble instability (film thickness variation {:+.1f} % points): check cooling air ring, die gap and melt temperature"),
    "vacuum_tank": dict(feat="vac", mode="drop", alert=8.0, step=30.0, name="calibration vacuum loss",
                        text="calibration vacuum loss ({:.0f} % down): check tank seals, pump and water level - pipe goes out of round"),
    "scorch":      dict(feat="scor", mode="add", alert=1.5, step=5.0, name="compound scorch",
                        text="compound scorch ({:.0f} scorch events per shift): lower barrel water temperature or screw speed, check compound age"),
}


def simulate(fault="healthy", sev=1.0, seed=0, kind="single_screw"):
    rng = np.random.default_rng(seed)
    V = VALVES[kind]
    is_ = lambda f: fault == f
    dps = rng.normal(0, 3.0) + (50 * sev if is_("screen_clog") else 0)
    surge = abs(rng.normal(0, 0.3)) + (5 * sev if is_("surging") else 1.5 * sev if is_("feed_cooling") else 0)
    outrpm = rng.normal(0, 1.0) + (-15 * sev if is_("screw_wear") else -3 * sev if is_("surging") else 0)
    heat = rng.normal(0, 1.0) + (20 * sev if is_("heater_band") else 0)
    thrust = abs(rng.normal(0, 2.0)) + (30 * sev if is_("thrust_bearing") else 0)
    meltT = rng.normal(0, 1.0) + (15 * sev if is_("melt_overheat") else 3 * sev if is_("screw_wear") else 0)
    feedT = rng.normal(0, 1.0) + (20 * sev if is_("feed_cooling") else 0)
    sig = dict(dps=dps, surge=surge, outrpm=outrpm, heat=heat, thrust=thrust, meltT=meltT, feedT=feedT)
    if V["extra"]:                                                 # drawn last: base results unchanged
        E = EXTRA[V["extra"]]
        sgn = -1 if E["mode"] == "drop" else 1
        sig[E["feat"]] = rng.normal(0, E["alert"] / 4) + (sgn * E["step"] * sev if is_(V["extra"]) else 0)
    sig["diep"] = 200 + rng.normal(0, 6.0) + (150 * sev if is_("melt_overpressure") else 0)   # bar, drawn after everything
    return sig


def features(sig):
    return dict(sig)


def detect(sig, base, kind="single_screw"):
    V = VALVES[kind]
    ch = lambda k: sig[k] - base[k]
    h = {"dps": 1 - 0.3 * ch("dps") / 12, "surge": 1 - 0.3 * ch("surge") / 1.5, "outrpm": 1 - 0.3 * (-ch("outrpm")) / 4,
         "heat": 1 - 0.3 * abs(ch("heat")) / 5, "thrust": 1 - 0.3 * ch("thrust") / 8, "meltT": 1 - 0.3 * ch("meltT") / 5,
         "feedT": 1 - 0.3 * ch("feedT") / 5, "diep": 1 - 0.3 * ch("diep") / DIE_ALERT}
    off = {"heater_band": "heat"}
    for f in V["drop"]:
        h.pop(off[f], None)
    if V["extra"]:
        E = EXTRA[V["extra"]]
        c = ch(E["feat"])
        h[E["feat"]] = 1 - 0.3 * (-c if E["mode"] == "drop" else c) / E["alert"]
    h = {k: float(np.clip(v, 0, 1)) for k, v in h.items()}
    health = min(h.values())
    fault = "none"
    if health < 0.7:
        if h["diep"] < 0.7:
            fault = (f"melt overpressure (pressure after the screen {ch('diep'):+.0f} bar, screen dp {ch('dps'):+.0f} bar): blocked or cold "
                     f"die - slow or stop the screw before the pressure trip and the rupture disc, check die heaters and die"
                     + (" (near the alert: read the melt pressure again at once to confirm)" if ch("diep") < 1.5 * DIE_ALERT else ""))
        elif V["extra"] and h[EXTRA[V["extra"]]["feat"]] < 0.7:
            E = EXTRA[V["extra"]]
            c = ch(E["feat"])
            fault = E["text"].format(-c if E["mode"] == "drop" else c)
        elif h["dps"] < 0.7:
            fault = f"screen clogging (pressure drop across the screen {ch('dps'):+.0f} bar): change the screen pack, check melt cleanliness"
        elif h["feedT"] < 0.7:
            fault = f"feed throat cooling failure (feed throat {ch('feedT'):+.0f} K): check cooling water flow - pellets stick and bridge"
        elif h["surge"] < 0.7:
            fault = f"surging (melt pressure swings {ch('surge'):+.1f} % of mean): check hopper flow, feed zone temperatures and screw speed"
        elif h["thrust"] < 0.7:
            fault = f"thrust bearing wear (thrust bearing {ch('thrust'):+.0f} K): check lubrication, plan bearing change (3.1 / 3.3)"
        elif h.get("heat", 1) < 0.7:
            fault = f"heater band failure (barrel zone {ch('heat'):+.0f} K off setpoint): check heater current and thermocouple"
        elif h["meltT"] < 0.7 and h["outrpm"] >= 0.7:
            fault = f"melt overheating (melt {ch('meltT'):+.0f} K at the die): lower screw speed or barrel setpoints - polymer can degrade"
        elif h["outrpm"] < 0.7 and SURGE_HINT and ch("surge") > SURGE_HINT:
            fault = f"surging starting (output per turn {ch('outrpm'):+.0f} %, pressure swings {ch('surge'):+.1f} % of mean): check hopper flow and feed zone"
        elif h["outrpm"] < 0.7:
            fault = f"screw and barrel wear (output per turn {ch('outrpm'):+.0f} %, melt {ch('meltT'):+.0f} K): measure flight clearance, plan screw / barrel repair"
        else:
            fault = "unclear: analyst review"
    return dict(health=round(health, 2), fault=fault, worst=min(h, key=h.get))


def baseline(n=5, kind="single_screw"):
    runs = [features(simulate("healthy", seed=s, kind=kind)) for s in range(n)]
    return {k: float(np.mean([x[k] for x in runs])) for k in runs[0]}


WANT = {"healthy": "none", "screen_clog": "screen clogging", "surging": "surging", "screw_wear": "screw and barrel wear",
        "heater_band": "heater band failure", "thrust_bearing": "thrust bearing wear", "melt_overheat": "melt overheating",
        "feed_cooling": "feed throat cooling failure", "melt_overpressure": "melt overpressure"}
WANT_ALL = dict(WANT, **{k: v["name"] for k, v in EXTRA.items()})


def faults_for(kind):
    V = VALVES[kind]
    return ["healthy"] + [f for f in BASE_FAULTS if f not in V["drop"]] + ([V["extra"]] if V["extra"] else [])


if __name__ == "__main__":
    base = baseline()
    cases = [("healthy", 1)] + [(f, s) for f in FAULTS[1:] for s in (0.3, 1.0)]
    ok = miss = 0; hok = False   # named faults, mild faults missed, healthy case clean
    print(f"{'true condition':<16}{'sev':>4}  {'health':>6}  {'worst':<6} detected")
    for f, s in cases:
        r = detect(features(simulate(f, s, seed=99)), base)
        print(f"{f:<16}{s:>4}  {r['health']:>6}  {r['worst']:<6} {r['fault']}")
        good = bool(WANT[f] in r["fault"])
        if f == "healthy":
            hok = good
        else:
            ok += good; miss += (not good) and s < 0.5 and r["fault"] == "none"
    print(f"\nnamed {ok} of {len(cases) - 1} faults; {miss} mild faults still rated healthy; healthy case {'rated healthy' if hok else 'FALSE ALARM'}")
    E = [k for k, v in EXTRA.items() if WANT_ALL[k] not in v["text"]]
    print("type names missing from their messages:", E or "none")
