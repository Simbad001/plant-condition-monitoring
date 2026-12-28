"""Machine 9.3 - Variable-frequency drive (example base: low-voltage drive 400 V, 132 kW, 6-pulse diode rectifier with
DC choke, DC link electrolytic capacitors, IGBT inverter, forced-air cooling fans; no specific make assumed).
Motor: see 2.1.  Motor bearings and bearing currents: see 3.1.  Motor cable: see 9.4.  Supply: see 9.1 / 9.2.

Feature-level simulation with noise (values the drive itself logs, read over the fieldbus, averaged per day; example values):
  cap     DC link capacitance drop vs commissioning (%) - electrolytic capacitor ageing (estimated by the drive)
  ripple  DC link voltage ripple rise (% points) - confirming sign only (capacitors or supply), not used alone
  sink    heatsink temperature above the load model (K) - cooling problem
  fan     cooling fan speed drop (%) - fan bearing or fan motor fault
  vce     IGBT on-state voltage rise at the same current (%) - bond wire / solder ageing from power cycling
  imbal   input current imbalance (%) - input phase loss, blown fuse, rectifier diode fault
  leak    earth leakage current rise (mA) - motor cable or motor winding insulation
  outimb  output current imbalance (%) - motor winding or cable phase fault, loose output terminal
  chg     DC link pre-charge time rise (s) - pre-charge resistor or contactor fault
Faults: capacitor ageing, IGBT ageing, fan fault, heatsink fouling, input phase loss, earth leakage, output imbalance,
pre-charge fault.
Drive types (VALVES): LV 6-pulse (base), active front end (line filter capacitors), MV liquid-cooled (coolant
conductivity; no fans), servo drive (encoder errors), common DC bus multi-drive (brake chopper; no own rectifier or
pre-charge).
Fault keys avoid the word "valve" (the re-check harness reserves it).  All values are *example* values.
Earth leakage is safety-related (shock, fire): its alert is not raised to hide scatter.  Simbad has no rules here.

Run:  python -I m9_3_vfd.py
"""
import numpy as np

FAULTS = ["healthy", "capacitor_ageing", "igbt_ageing", "fan_fault", "heatsink_fouling", "input_phase_loss",
          "earth_leakage", "output_imbalance", "precharge_fault"]
BASE_FAULTS = FAULTS[1:]
VALVES = {
    "lv_6pulse": dict(extra=None, drop=[]),
    "afe":       dict(extra="lcl_cap", drop=[]),                                           # regenerative, LCL line filter
    "mv_liquid": dict(extra="coolant", drop=["fan_fault"]),                                # liquid cooled, no fans
    "servo":     dict(extra="encoder", drop=[]),                                           # servo axis with encoder feedback
    "dc_bus":    dict(extra="brake_chopper", drop=["input_phase_loss", "precharge_fault"]),  # inverter on a common DC bus
}
EXTRA = {
    "lcl_cap":       dict(feat="lcl", mode="drop", alert=4.0, step=20.0, name="line filter capacitor ageing",
                          text="line filter capacitor ageing (LCL capacitance {:.0f} % down): exchange the filter capacitors before resonance trips"),
    "coolant":       dict(feat="cond", mode="add", alert=0.5, step=3.0, name="coolant conductivity rise",
                          text="coolant conductivity rise ({:+.1f} uS/cm): change the deioniser cartridge, check for leaks - risk of flashover"),
    "encoder":       dict(feat="enc", mode="add", alert=2.0, step=10.0, name="encoder fault",
                          text="encoder fault ({:+.0f} signal errors per hour): check encoder cable shield, connector and encoder bearing"),
    "brake_chopper": dict(feat="brk", mode="add", alert=10.0, step=50.0, name="brake chopper fault",
                          text="brake chopper fault (brake resistor {:+.0f} K hotter than expected): check the chopper IGBT and resistor, overvoltage trips follow"),
}
FAN_HINT = 0.0     # fan drop (%) naming a fan fault when only the heatsink alarms; 27 Dec wide sweep: off 4 wrong (mild fan read as heatsink fouling), 4 % 272, 5 % 108, 6 % 28 - kept off
ALERT = dict(cap=5.0, sink=5.0, fan=10.0, vce=3.0, imbal=10.0, leak=10.0, outimb=3.0, chg=0.3)


def simulate(fault="healthy", sev=1.0, seed=0, kind="lv_6pulse"):
    rng = np.random.default_rng(seed)
    V = VALVES[kind]
    is_ = lambda f: fault == f
    cap = rng.normal(0, 1.0) + (20 * sev if is_("capacitor_ageing") else 0)
    ripple = rng.normal(0, 0.2) + (1.5 * sev if is_("capacitor_ageing") else 6 * sev if is_("input_phase_loss") else 0)
    sink = rng.normal(0, 1.0) + (12 * sev if is_("fan_fault") or is_("heatsink_fouling") else 1 * sev if is_("igbt_ageing") else 0)
    fan = rng.normal(0, 2.0) + (40 * sev if is_("fan_fault") else 0)
    vce = rng.normal(0, 0.5) + (12 * sev if is_("igbt_ageing") else 0)
    imbal = abs(rng.normal(0, 1.0)) + (40 * sev if is_("input_phase_loss") else 0)
    leak = abs(rng.normal(0, 2.0)) + (60 * sev if is_("earth_leakage") else 0)
    outimb = abs(rng.normal(0, 0.5)) + (15 * sev if is_("output_imbalance") else 0)
    chg = rng.normal(0, 0.05) + (1.5 * sev if is_("precharge_fault") else 0)
    sig = dict(cap=cap, ripple=ripple, sink=sink, fan=fan, vce=vce, imbal=imbal, leak=leak, outimb=outimb, chg=chg)
    if V["extra"]:                                                 # drawn last: base results unchanged
        E = EXTRA[V["extra"]]
        sgn = -1 if E["mode"] == "drop" else 1
        sig[E["feat"]] = rng.normal(0, E["alert"] / 4) + (sgn * E["step"] * sev if is_(V["extra"]) else 0)
    return sig


def features(sig):
    return dict(sig)


def detect(sig, base, kind="lv_6pulse"):
    V = VALVES[kind]
    ch = lambda k: sig[k] - base[k]
    h = {k: 1 - 0.3 * ch(k) / a for k, a in ALERT.items()}
    off = {"fan_fault": "fan", "input_phase_loss": "imbal", "precharge_fault": "chg"}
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
        elif g("leak") < 0.7:
            note = " (near the alert: repeat the insulation test at once to confirm)" if ch("leak") < 1.5 * ALERT["leak"] else ""
            fault = f"earth leakage ({ch('leak'):+.0f} mA): test motor cable and motor insulation (9.4, 2.1){note}"
        elif g("imbal") < 0.7:
            fault = f"input phase loss (input current imbalance {ch('imbal'):+.0f} %, DC ripple {ch('ripple'):+.1f} % points): check input fuses, supply and rectifier"
        elif g("cap") < 0.7:
            fault = f"capacitor ageing (DC link capacitance {ch('cap'):.0f} % down, ripple {ch('ripple'):+.1f} % points): plan capacitor exchange"
        elif g("fan") < 0.7:
            fault = f"fan fault (fan speed {ch('fan'):.0f} % down, heatsink {ch('sink'):+.0f} K): exchange the fan before the drive derates or trips"
        elif g("vce") < 0.7:
            fault = f"IGBT ageing (on-state voltage {ch('vce'):+.1f} %): power-cycling wear - plan module exchange, check load cycles"
        elif g("outimb") < 0.7:
            fault = f"output imbalance (output current imbalance {ch('outimb'):+.0f} %): check output terminals, motor cable and motor winding"
        elif g("chg") < 0.7:
            fault = f"pre-charge fault (DC link charge time {ch('chg'):+.2f} s): check the pre-charge resistor and contactor"
        elif g("sink") < 0.7 and FAN_HINT and "fan" in h and ch("fan") > FAN_HINT:
            fault = f"fan fault starting (fan speed {ch('fan'):.0f} % down, heatsink {ch('sink'):+.0f} K): check the fan before the drive derates"
        elif g("sink") < 0.7:
            fault = f"heatsink fouling (heatsink {ch('sink'):+.0f} K above the load model, fan normal): clean the heatsink and cabinet filters"
        else:
            fault = "unclear: analyst review"
    return dict(health=round(health, 2), fault=fault, worst=min(h, key=h.get))


def baseline(n=5, kind="lv_6pulse"):
    runs = [features(simulate("healthy", seed=s, kind=kind)) for s in range(n)]
    return {k: float(np.mean([x[k] for x in runs])) for k in runs[0]}


WANT = {"healthy": "none", "capacitor_ageing": "capacitor ageing", "igbt_ageing": "IGBT ageing", "fan_fault": "fan fault",
        "heatsink_fouling": "heatsink fouling", "input_phase_loss": "input phase loss", "earth_leakage": "earth leakage",
        "output_imbalance": "output imbalance", "precharge_fault": "pre-charge fault"}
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
