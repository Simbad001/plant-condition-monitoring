"""Machine 9.5 - UPS and battery bank (example base: online double-conversion UPS 200 kVA, static bypass, valve-regulated
lead-acid (VRLA) battery string of 40 x 12 V blocks (240 cells, 200 Ah), 15 min autonomy; no specific make assumed).
Supply and switchgear: see 9.1 / 9.2.  Battery room ventilation and HVAC: see 1.3.  Cables: see 9.4.

Feature-level simulation with noise (battery monitoring system on every block plus the UPS's own log, averaged per day;
discharge test once a year; example values):
  capf    capacity drop from the last discharge test or runtime estimate (%) - battery ageing
  rint    worst block internal resistance rise vs the string (%) - ageing, sulfation, dry-out
  vspread float voltage spread between blocks (mV) - weak or shorted cell
  conn    intercell connector resistance rise (micro-ohm) - loose or corroded connector, fire risk
  fcur    float current rise (%) - onset of thermal runaway (also dry-out)
  battT   battery temperature above room set point (K)
  dccap   UPS DC link capacitance drop (%) - capacitor ageing
  ripple  battery ripple current rise (%) - confirming sign for capacitor ageing, not used alone
  fan     UPS fan speed drop (%)
  xfer    static bypass transfer time rise (ms)
  openc   string current shortfall in the UPS's automatic battery test (% of expected) - open string (broken connector,
          blown string fuse, open string breaker): no backup at the next mains loss
Gap fixes 27 Dec (audit item 19 / P2-10; drawn after all others, so the old results stay the same):
  chg     charger / rectifier output voltage deviation from its set point incl. temperature compensation (%) - over- or
          undercharging; on the DC system type this is the charger check
  cellv   BMS cell voltage spread within a module (mV) - lithium cell imbalance (lithium type only)
  gas     electrolyte vapour (off-gas) detector in the battery cabinet (ppm) - the earliest sign of a lithium cell
          venting before thermal runaway (lithium type only)
  The lithium type no longer uses the lead-acid signals block float voltage spread (weak cell) and float current
  (thermal runaway): a lithium string has no float current; cell imbalance and off-gas take their place.Faults: battery ageing, weak cell, loose connector, thermal runaway, room overtemperature, capacitor ageing, fan fault,
slow bypass transfer, open string (added 27 Dec, audit A4), charger voltage off, lithium cell imbalance, lithium off-gas.
UPS types (VALVES): online VRLA (base), lithium-ion with BMS (cell temperature spread), vented lead-acid / NiCd
(electrolyte level), DC battery system 110 V with charger (DC earth fault; no inverter, fan or bypass), rotary flywheel
UPS (flywheel bearing; no battery).
Fault keys avoid the word "valve" (the re-check harness reserves it).  All values are *example* values.
Safety-related alerts (not raised to hide scatter; near-alert retest note where applicable): thermal runaway, lithium off-gas, loose connector (fire), open string, bypass transfer (load drop)
Simbad has no rules here.

Run:  python -I m9_5_ups_battery.py
"""
import numpy as np

FAULTS = ["healthy", "battery_ageing", "weak_cell", "loose_connector", "thermal_runaway", "room_overtemp",
          "capacitor_ageing", "fan_fault", "bypass_slow", "open_string", "charger_fault", "cell_imbalance", "li_offgas"]
BASE_FAULTS = FAULTS[1:]
LIONLY = ["cell_imbalance", "li_offgas"]                       # lithium type only
BATTERY = ["battery_ageing", "weak_cell", "loose_connector", "thermal_runaway", "room_overtemp", "open_string",
           "charger_fault"] + LIONLY
VALVES = {
    "online_vrla": dict(extra=None, drop=LIONLY),
    "lithium":     dict(extra="cell_temp", drop=["weak_cell", "thermal_runaway"]),           # Li-ion with BMS: own signals (27 Dec)
    "vented":      dict(extra="electrolyte", drop=LIONLY),                                    # flooded lead-acid or NiCd
    "dc_system":   dict(extra="dc_earth", drop=["capacitor_ageing", "fan_fault", "bypass_slow"] + LIONLY),  # 110 V DC, charger only
    "flywheel":    dict(extra="flywheel_bearing", drop=BATTERY),                              # rotary UPS, no battery
}
EXTRA = {
    "cell_temp":        dict(feat="ctemp", mode="add", alert=2.0, step=10.0, name="cell temperature spread",
                             text="cell temperature spread ({:+.1f} K between cells): check the module fan and cell balancing - lithium cells can run away"),
    "electrolyte":      dict(feat="elec", mode="drop", alert=10.0, step=40.0, name="electrolyte level low",
                             text="electrolyte level low ({:.0f} % down): top up with distilled water, check charge voltage and ventilation"),
    "dc_earth":         dict(feat="dcins", mode="drop", alert=30.0, step=80.0, name="DC earth fault",
                             text="DC earth fault (insulation to earth {:.0f} % down): find the feeder by switching off one by one - a second earth fault can trip or block protection"),
    "flywheel_bearing": dict(feat="fvib", mode="add", alert=1.0, step=5.0, name="flywheel bearing wear",
                             text="flywheel bearing wear (vibration {:+.1f} mm/s): plan bearing exchange (3.1), check vacuum and temperature"),
}
WEAK_HINT = 12.0   # voltage spread (mV) naming a weak cell when only the worst-block resistance alarms (capacity normal); 27 Dec wide sweep: off 12 wrong (mild weak cell read as ageing), 10/12/15 mV all 0 - middle value kept
ALERT = dict(capf=5.0, rint=10.0, vspread=30.0, conn=20.0, fcur=30.0, battT=3.0, dccap=5.0, fan=10.0, xfer=2.0, openc=15.0,
             chg=1.2, cellv=12.0, gas=2.0)       # gap-fix alerts: % voltage, mV, ppm (example, 4 x scatter)
CHG_ALERT = 1.2    # charger voltage alert (%), read in detect so the sweep tool can vary it (not a safety alert); 1.2 chosen by sweep: 1.0 gave 25 healthy-scatter wrong names


def simulate(fault="healthy", sev=1.0, seed=0, kind="online_vrla"):
    rng = np.random.default_rng(seed)
    V = VALVES[kind]
    is_ = lambda f: fault == f
    capf = rng.normal(0, 1.5) + (30 * sev if is_("battery_ageing") else 0)
    rint = rng.normal(0, 2.0) + (15 * sev if is_("battery_ageing") else 25 * sev if is_("weak_cell") else 0)
    vspread = abs(rng.normal(0, 6.0)) + (150 * sev if is_("weak_cell") else 0)
    conn = abs(rng.normal(0, 4.0)) + (100 * sev if is_("loose_connector") else 0)
    fcur = rng.normal(0, 5.0) + (200 * sev if is_("thermal_runaway") else 0)
    battT = rng.normal(0, 0.7) + (10 * sev if is_("room_overtemp") else 3 * sev if is_("thermal_runaway") else 0)
    dccap = rng.normal(0, 1.0) + (20 * sev if is_("capacitor_ageing") else 0)
    ripple = rng.normal(0, 2.0) + (25 * sev if is_("capacitor_ageing") else 0)
    fan = rng.normal(0, 2.0) + (40 * sev if is_("fan_fault") else 0)
    xfer = abs(rng.normal(0, 0.4)) + (8 * sev if is_("bypass_slow") else 0)
    sig = dict(capf=capf, rint=rint, vspread=vspread, conn=conn, fcur=fcur, battT=battT, dccap=dccap, ripple=ripple,
               fan=fan, xfer=xfer)
    if V["extra"]:                                                 # drawn last: base results unchanged
        E = EXTRA[V["extra"]]
        sgn = -1 if E["mode"] == "drop" else 1
        sig[E["feat"]] = rng.normal(0, E["alert"] / 4) + (sgn * E["step"] * sev if is_(V["extra"]) else 0)
    sig["openc"] = abs(rng.normal(0, 2.0)) + (100 * sev if is_("open_string") else 0)   # drawn after all others
    # gap-fix signals (27 Dec), drawn after openc so every older result stays the same
    sgn = 1 if rng.uniform() < 0.5 else -1                                               # over- or undercharge
    new = dict(chg=rng.normal(0, 0.25) + (4 * sev * sgn if is_("charger_fault") else 0),
               cellv=abs(rng.normal(0, 3.0)) + (60 * sev if is_("cell_imbalance") else 0),
               gas=abs(rng.normal(0, 0.5)) + (20 * sev if is_("li_offgas") else 0))
    for k, f in (("chg", "charger_fault"), ("cellv", "cell_imbalance"), ("gas", "li_offgas")):
        if f not in V["drop"]:
            sig[k] = new[k]
    return sig


def features(sig):
    return dict(sig)


def detect(sig, base, kind="online_vrla"):
    V = VALVES[kind]
    ch = lambda k: sig[k] - base[k]
    h = {k: 1 - 0.3 * (abs(ch(k)) if k == "chg" else ch(k)) / (CHG_ALERT if k == "chg" else a) for k, a in ALERT.items() if k in sig}
    off = {"battery_ageing": ["capf", "rint"], "weak_cell": ["vspread"], "loose_connector": ["conn"],
           "thermal_runaway": ["fcur"], "room_overtemp": ["battT"], "capacitor_ageing": ["dccap"], "fan_fault": ["fan"],
           "bypass_slow": ["xfer"], "open_string": ["openc"], "charger_fault": ["chg"], "cell_imbalance": ["cellv"],
           "li_offgas": ["gas"]}
    for f in V["drop"]:
        for k in off[f]:
            h.pop(k, None)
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
        elif g("gas") < 0.7:
            rt = " (near the alert: check the detector reading again at once to confirm)" if ch('gas') < 1.5 * ALERT['gas'] else ""
            fault = (f"lithium off-gas detected (electrolyte vapour {ch('gas'):+.1f} ppm in the battery cabinet): a cell is venting - "
                     f"stop charging, isolate the rack, find the module from the BMS cell temperatures, keep people away - "
                     f"thermal runaway can follow within minutes{rt}")
        elif g("fcur") < 0.7:
            rt = " (near the alert: repeat the float current and temperature check at once to confirm)" if ch('fcur') < 1.5 * ALERT['fcur'] else ""
            fault = f"thermal runaway starting (float current {ch('fcur'):+.0f} %, battery {ch('battT'):+.1f} K): reduce float voltage or disconnect the string, ventilate - do not leave unattended{rt}"
        elif g("openc") < 0.7:
            rt = " (near the alert: repeat the battery test at once to confirm)" if ch('openc') < 1.5 * ALERT['openc'] else ""
            fault = f"open string (battery test current {ch('openc'):.0f} % short): find the break - string fuse, breaker or a broken connector - the load is NOT backed up at the next mains loss{rt}"
        elif g("conn") < 0.7:
            note = " (near the alert: repeat the measurement at once to confirm)" if ch("conn") < 1.5 * ALERT["conn"] else ""
            fault = f"loose connector (intercell connector {ch('conn'):+.0f} micro-ohm): retighten to maker torque, check for corrosion - fire risk{note}"
        elif g("cellv") < 0.7:
            fault = (f"lithium cell imbalance (BMS cell voltage spread {ch('cellv'):+.0f} mV): check cell balancing and the module, "
                     f"exchange the module if it does not balance - weak cells overcharge first")
        elif g("vspread") < 0.7:
            fault = f"weak cell (block float voltage spread {ch('vspread'):+.0f} mV, worst block resistance {ch('rint'):+.0f} %): exchange the block"
        elif WEAK_HINT and g("capf") >= 0.7 and g("rint") < 0.7 and "vspread" in h and ch("vspread") > WEAK_HINT:
            fault = f"weak cell starting (worst block resistance {ch('rint'):+.0f} %, float voltage spread {ch('vspread'):+.0f} mV, capacity normal): measure the block, plan exchange"
        elif g("capf") < 0.7 or g("rint") < 0.7:
            fault = f"battery ageing (capacity {ch('capf'):.0f} % down, internal resistance {ch('rint'):+.0f} %): plan string replacement - autonomy is shrinking"
        elif g("chg") < 0.7:
            c = ch("chg")
            fault = (f"charger voltage off ({c:+.1f} % from the set point, {'overcharging' if c > 0 else 'undercharging'}): check the "
                     f"charger / rectifier setting, temperature compensation and voltage sensing - overcharge heats and dries the "
                     f"battery, undercharge sulphates it and shortens autonomy")
        elif g("battT") < 0.7:
            fault = f"room overtemperature (battery {ch('battT'):+.1f} K above set point, float current normal): fix the room cooling - every 10 K halves VRLA life"
        elif g("dccap") < 0.7:
            fault = f"capacitor ageing (UPS DC capacitance {ch('dccap'):.0f} % down, battery ripple {ch('ripple'):+.0f} %): plan capacitor exchange - ripple also ages the battery"
        elif g("fan") < 0.7:
            fault = f"fan fault (UPS fan speed {ch('fan'):.0f} % down): exchange the fan before the UPS derates"
        elif g("xfer") < 0.7:
            rt = " (near the alert: repeat the transfer test at once to confirm)" if ch('xfer') < 1.5 * ALERT['xfer'] else ""
            fault = f"slow bypass transfer (transfer time {ch('xfer'):+.1f} ms): test the static switch and its control - the load can drop out{rt}"
        else:
            fault = "unclear: analyst review"
    return dict(health=round(health, 2), fault=fault, worst=min(h, key=h.get))


def baseline(n=5, kind="online_vrla"):
    runs = [features(simulate("healthy", seed=s, kind=kind)) for s in range(n)]
    return {k: float(np.mean([x[k] for x in runs])) for k in runs[0]}


WANT = {"healthy": "none", "battery_ageing": "battery ageing", "weak_cell": "weak cell", "loose_connector": "loose connector",
        "thermal_runaway": "thermal runaway", "room_overtemp": "room overtemperature", "capacitor_ageing": "capacitor ageing",
        "fan_fault": "fan fault", "bypass_slow": "slow bypass transfer", "open_string": "open string",
        "charger_fault": "charger voltage off", "cell_imbalance": "lithium cell imbalance", "li_offgas": "lithium off-gas"}
WANT_ALL = dict(WANT, **{k: v["name"] for k, v in EXTRA.items()})


def faults_for(kind):
    V = VALVES[kind]
    return ["healthy"] + [f for f in BASE_FAULTS if f not in V["drop"]] + ([V["extra"]] if V["extra"] else [])


if __name__ == "__main__":
    base = baseline()
    cases = [("healthy", 1)] + [(f, s) for f in faults_for("online_vrla")[1:] for s in (0.3, 1.0)]   # lithium faults: lithium type
    ok = miss = 0; hok = False   # named faults, mild faults missed, healthy case clean
    print(f"{'true condition':<20}{'sev':>4}  {'health':>6}  {'worst':<7} detected")
    for f, s in cases:
        r = detect(features(simulate(f, s, seed=99)), base)
        print(f"{f:<20}{s:>4}  {r['health']:>6}  {r['worst']:<7} {r['fault']}")
        good = bool(WANT[f] in r["fault"])
        if f == "healthy":
            hok = good
        else:
            ok += good; miss += (not good) and s < 0.5 and r["fault"] == "none"
    print(f"\nnamed {ok} of {len(cases) - 1} faults; {miss} mild faults still rated healthy; healthy case {'rated healthy' if hok else 'FALSE ALARM'}")
    E = [k for k, v in EXTRA.items() if WANT_ALL[k] not in v["text"]]
    print("type names missing from their messages:", E or "none")
