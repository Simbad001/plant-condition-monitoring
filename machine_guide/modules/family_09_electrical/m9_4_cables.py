"""Machine 9.4 - Cables and busbars (example base: 20 kV XLPE cable circuit, 3 x 1 x 240 mm2 aluminium, 2 km in the
ground, with two terminations and three joints per phase, cross-bonded sheaths; no specific make assumed).
Transformer: see 9.1.  Switchgear and cable terminations inside the panel: see 9.2.  VFD motor cables and bearing
currents: see 9.3 and 3.1.

Feature-level simulation with noise (online HFCT partial discharge sensors at joints/terminations, joint temperature
sensors, distributed temperature sensing (DTS) fibre, sheath current clamps, offline VLF tan delta and sheath tests at
outages; example values):
  jointT  joint / termination temperature above the other phases (K)
  pd      partial discharge level rise at joints / terminations (dB)
  tand    VLF tan delta rise at U0 (1e-3) - water treeing in XLPE
  sheath  outer sheath insulation resistance drop vs baseline (%) - sheath damage, water in the screen
  circ    circulating sheath current rise (% points of load current) - cross-bonding link or sheath voltage limiter fault
  condT   conductor temperature above the thermal model (K, DTS) - overload, dried-out soil, new heat source nearby
Faults: joint / termination hot spot, partial discharge, water treeing, sheath damage, sheath bonding fault,
thermal overload (soil dry-out).
Cable types (VALVES): MV XLPE in the ground (base), LV power cable in trays, old paper-insulated / oil-filled cable,
busbar trunking (busduct), shielded VFD motor cable.
Fault keys avoid the word "valve" (the re-check harness reserves it).  All values are *example* values.
Partial discharge, sheath faults (earth fault risk) and joint hot spots (fire risk) are safety-related: their alerts are
not raised to hide scatter (retest note instead).  Safety per DGUV V3 / EN 50110-1 (verify).  Simbad has no rules here.

Run:  python -I m9_4_cables.py
"""
import numpy as np

FAULTS = ["healthy", "joint_hotspot", "partial_discharge", "water_treeing", "sheath_damage", "sheath_bonding",
          "thermal_overload"]
BASE_FAULTS = FAULTS[1:]
VALVES = {
    "mv_xlpe":   dict(extra=None, drop=[]),
    "lv_tray":   dict(extra="ins_drop", drop=["partial_discharge", "water_treeing", "sheath_damage", "sheath_bonding"]),  # LV, IT or TN system
    "pilc_oil":  dict(extra="oil_loss", drop=["water_treeing"]),                               # paper-insulated lead-covered / oil-filled
    "busduct":   dict(extra="bolt_loose", drop=["partial_discharge", "water_treeing", "sheath_damage", "sheath_bonding"]),  # LV busbar trunking
    "vfd_cable": dict(extra="cm_current", drop=["water_treeing", "sheath_bonding"]),            # shielded motor cable, short run
}
EXTRA = {
    "ins_drop":   dict(feat="ins", mode="drop", alert=30.0, step=80.0, name="insulation resistance loss",
                       text="insulation resistance loss (insulation to earth {:.0f} % down, insulation monitor): find the circuit by switching off feeders one by one - damp, crushed or aged cable"),
    "oil_loss":   dict(feat="oilp", mode="drop", alert=5.0, step=30.0, name="cable oil pressure loss",
                       text="cable oil pressure loss ({:.0f} % down): oil leak at a joint or the lead sheath - locate, top up, plan repair (environmental report if oil reaches soil)"),
    "bolt_loose": dict(feat="jres", mode="add", alert=5.0, step=30.0, name="busbar joint loosening",
                       text="busbar joint loosening (joint resistance {:+.0f} micro-ohm): retighten the joint to the maker torque, check for discoloration"),
    "cm_current": dict(feat="cm", mode="add", alert=20.0, step=80.0, name="common-mode shield current",
                       text="common-mode shield current ({:+.0f} %): check shield bonding at both ends and the motor earth strap - bearing currents follow (3.1, 9.3)"),
}
ALERT = dict(jointT=5.0, pd=6.0, tand=1.0, sheath=30.0, circ=5.0, condT=5.0)
JOINT_RETEST = 1.5     # near-alert retest note below this many alerts (hot spot is a fire risk: alert not raised)


def simulate(fault="healthy", sev=1.0, seed=0, kind="mv_xlpe"):
    rng = np.random.default_rng(seed)
    V = VALVES[kind]
    is_ = lambda f: fault == f
    jointT = rng.normal(0, 1.0) + (25 * sev if is_("joint_hotspot") else 0)
    pd = rng.normal(0, 1.2) + (25 * sev if is_("partial_discharge") else 2 * sev if is_("joint_hotspot") else 0)
    tand = rng.normal(0, 0.2) + (6 * sev if is_("water_treeing") else 0)
    sheath = rng.normal(0, 6.0) + (80 * sev if is_("sheath_damage") else 0)
    circ = rng.normal(0, 1.0) + (25 * sev if is_("sheath_bonding") else 1.5 * sev if is_("sheath_damage") else 0)
    condT = rng.normal(0, 1.2) + (20 * sev if is_("thermal_overload") else 1 * sev if is_("sheath_bonding") else 0)
    sig = dict(jointT=jointT, pd=pd, tand=tand, sheath=sheath, circ=circ, condT=condT)
    if V["extra"]:                                                 # drawn last: base results unchanged
        E = EXTRA[V["extra"]]
        sgn = -1 if E["mode"] == "drop" else 1
        sig[E["feat"]] = rng.normal(0, E["alert"] / 4) + (sgn * E["step"] * sev if is_(V["extra"]) else 0)
    return sig


def features(sig):
    return dict(sig)


def detect(sig, base, kind="mv_xlpe"):
    V = VALVES[kind]
    ch = lambda k: sig[k] - base[k]
    h = {k: 1 - 0.3 * ch(k) / a for k, a in ALERT.items()}
    off = {"joint_hotspot": "jointT", "partial_discharge": "pd", "water_treeing": "tand", "sheath_damage": "sheath",
           "sheath_bonding": "circ", "thermal_overload": "condT"}
    for f in V["drop"]:
        h.pop(off[f], None)
    if V["extra"]:
        E = EXTRA[V["extra"]]
        c = ch(E["feat"])
        h[E["feat"]] = 1 - 0.3 * (-c if E["mode"] == "drop" else c) / E["alert"]
    h = {k: float(np.clip(v, 0, 1)) for k, v in h.items()}
    health = min(h.values())
    g = lambda k: h.get(k, 1.0)
    fault = "none"
    if health < 0.7:
        if V["extra"] and h[EXTRA[V["extra"]]["feat"]] < 0.7:
            E = EXTRA[V["extra"]]
            c = ch(E["feat"])
            fault = E["text"].format(-c if E["mode"] == "drop" else c)
        elif g("pd") < 0.7 and g("pd") <= g("jointT"):
            rt = " (near the alert: repeat the PD measurement at once to confirm)" if ch('pd') < 1.5 * ALERT['pd'] else ""
            fault = f"partial discharge (level {ch('pd'):+.0f} dB at a joint or termination): locate with HFCT time-of-flight, plan an outage - risk of breakdown{rt}"
        elif g("jointT") < 0.7:
            note = " (near the alert: repeat the measurement at once to confirm)" if ch("jointT") < JOINT_RETEST * ALERT["jointT"] else ""
            fault = f"joint / termination hot spot ({ch('jointT'):+.0f} K above the other phases): bad connector crimp or bolt - plan repair, fire risk{note}"
        elif g("sheath") < 0.7:
            fault = f"sheath damage (sheath insulation resistance {ch('sheath'):.0f} % lower): locate the fault (sheath fault location), seal it before water reaches the screen"
        elif g("tand") < 0.7:
            fault = f"water treeing (VLF tan delta {ch('tand'):+.1f} x1e-3): plan further tests (tan delta stability, PD) and section replacement"
        elif g("circ") < 0.7:
            fault = f"sheath bonding fault (circulating sheath current {ch('circ'):+.0f} % points of load): check cross-bonding links and sheath voltage limiters"
        elif g("condT") < 0.7:
            fault = f"thermal overload (conductor {ch('condT'):+.0f} K above the model): check load, soil dry-out and new heat sources nearby - derate"
        else:
            fault = "unclear: analyst review"
    return dict(health=round(health, 2), fault=fault, worst=min(h, key=h.get))


def baseline(n=5, kind="mv_xlpe"):
    runs = [features(simulate("healthy", seed=s, kind=kind)) for s in range(n)]
    return {k: float(np.mean([x[k] for x in runs])) for k in runs[0]}


WANT = {"healthy": "none", "joint_hotspot": "hot spot", "partial_discharge": "partial discharge",
        "water_treeing": "water treeing", "sheath_damage": "sheath damage", "sheath_bonding": "sheath bonding fault",
        "thermal_overload": "thermal overload"}
WANT_ALL = dict(WANT, **{k: v["name"] for k, v in EXTRA.items()})


def faults_for(kind):
    V = VALVES[kind]
    return ["healthy"] + [f for f in BASE_FAULTS if f not in V["drop"]] + ([V["extra"]] if V["extra"] else [])


if __name__ == "__main__":
    base = baseline()
    cases = [("healthy", 1)] + [(f, s) for f in FAULTS[1:] for s in (0.3, 1.0)]
    ok = miss = 0; hok = False   # named faults, mild faults missed, healthy case clean
    print(f"{'true condition':<20}{'sev':>4}  {'health':>6}  {'worst':<6} detected")
    for f, s in cases:
        r = detect(features(simulate(f, s, seed=99)), base)
        print(f"{f:<20}{s:>4}  {r['health']:>6}  {r['worst']:<6} {r['fault']}")
        good = bool(WANT[f] in r["fault"])
        if f == "healthy":
            hok = good
        else:
            ok += good; miss += (not good) and s < 0.5 and r["fault"] == "none"
    print(f"\nnamed {ok} of {len(cases) - 1} faults; {miss} mild faults still rated healthy; healthy case {'rated healthy' if hok else 'FALSE ALARM'}")
    E = [k for k, v in EXTRA.items() if WANT_ALL[k] not in v["text"]]
    print("type names missing from their messages:", E or "none")
