"""Family 3 machine types (retrofit, 26 Dec; 3.10 magnetic bearings added 30 Dec).  Base models are the unchanged chapter modules (3.1/3.3/3.9 use
Simbad-based rules - unchanged); each type drops the faults it cannot have and adds its own sensor + fault
(see plant_types.py).  All values are *example* values.

Run:  python -I family3_types.py  [machine prefix, e.g. 3.1]   -> family3_types_output.txt (full run only)
"""
import sys
import os, glob
_here = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [_here] + sorted(glob.glob(os.path.join(_here, 'modules', 'family_*')))
from plant_types import Machine, check
import m3_1_rolling_bearing as s31, m3_2_plain_bearing as t32, m3_3_gearbox as u33, m3_4_planetary as v34, \
    m3_5_worm_gearbox as w35, m3_6_coupling as x36, m3_7_belt_drive as y37, m3_8_chain_drive as z38, m3_9_spindle as z39
import m3_10_magnetic_bearing as z310


def X(fault, feat, mode, alert, step, name, text):
    return dict(fault=fault, feat=feat, mode=mode, alert=alert, step=step, name=name, text=text)


def std(m):
    B = m.baseline()
    return lambda f, s, sd: m.detect(m.features(m.simulate(f, s, seed=sd)), B)


def build(only=""):
    M = {}
    want = lambda key: only == "" or key == only
    if want("3.1"):
        M["3.1 rolling bearing"] = Machine(std(s31), s31.WANT, {
            "deep_groove_ball": dict(),
            "cylindrical_roller": dict(extra=[X("skidding", "acoustic emission", "db", 6, 18, "roller skidding or smearing",
                                                "roller skidding or smearing (AE {:+.1f} dB): light load - check minimum load, lubricant")]),
            "tapered_roller": dict(extra=[X("preload", "axial end play", "add", 0.05, 0.2, "preload or end-play change",
                                            "preload or end-play change ({:+.2f} mm): re-adjust bearing setting, check wear")]),
            "spherical_roller": dict(),
            "slow_speed": dict(extra=[X("slow_damage", "stress-wave / AE activity", "db", 6, 18, "low-speed bearing damage",
                                        "low-speed bearing damage (stress wave {:+.1f} dB): envelope too weak below about 50 rpm - use AE trend")]),
        })
    if want("3.2"):
        M["3.2 plain bearing"] = Machine(std(t32), t32.WANT, {
            "cylindrical_sleeve": dict(),
            "tilting_pad": dict(drop=["oil_whirl"], extra=[X("pad_spread", "pad temperature spread", "add", 8, 30, "pad temperature spread",
                                "pad temperature spread ({:+.0f} K): pad damage or misalignment - check babbitt")]),
            "thrust_bearing": dict(drop=["oil_whirl", "unbalance"], extra=[X("collar", "axial position", "add", 0.1, 0.4, "thrust collar or pad wear",
                                   "thrust collar or pad wear (axial position {:+.2f} mm): check thrust load and oil")]),
            "grease_bushing": dict(drop=["oil_whirl", "oil_supply"]),
        })
    if want("3.3"):
        M["3.3 gearbox"] = Machine(std(u33), u33.WANT, {
            "helical": dict(),
            "spur": dict(),
            "bevel": dict(extra=[X("bevel_setting", "axial vibration at mesh", "db", 6, 18, "bevel mesh setting",
                                   "bevel mesh setting out (axial mesh vibration {:+.1f} dB): check contact pattern and shims")]),
            "open_girth_gear": dict(drop=["oil_debris"], extra=[X("face_temp", "face temperature spread", "add", 8, 30, "girth gear face temperature",
                                    "girth gear face temperature spread ({:+.0f} K): misalignment or lubricant film - realign, check spray")]),
        })
    if want("3.4"):
        M["3.4 planetary gearbox"] = Machine(std(v34), v34.WANT, {
            "single_stage": dict(),
            "wind_turbine_multistage": dict(extra=[X("particles", "online metal particle count", "pct", 50, 200, "metal particle count",
                                                     "metal particle count up ({:+.0f} %): wear in a planetary stage - oil sample, endoscope")]),
        })
    if want("3.5"):
        M["3.5 worm gearbox"] = Machine(std(w35), w35.WANT, {
            "worm": dict(),
            "cycloidal": dict(drop=["wheel_wear", "wheel_pitting", "worm_scoring"], extra=[X("pins", "disc-pass vibration", "db", 6, 18,
                              "cycloidal disc or pin wear", "cycloidal disc or pin wear (vibration {:+.1f} dB): check backlash, replace pins")]),
        })
    if want("3.6"):
        M["3.6 coupling"] = Machine(std(x36), x36.WANT, {
            "elastomer_jaw": dict(),
            "disc_pack": dict(drop=["insert_wear"], extra=[X("disc_crack", "axial vibration", "db", 6, 18, "disc pack damage",
                              "disc pack damage (axial vibration {:+.1f} dB): inspect discs for cracks, check axial setting")]),
            "gear_coupling": dict(drop=["insert_wear"], extra=[X("lockup", "axial 1x/2x vibration", "db", 6, 18, "gear coupling lock-up",
                                  "gear coupling lock-up or tooth wear (axial vibration {:+.1f} dB): re-grease, check teeth")]),
            "fluid_coupling": dict(drop=["insert_wear"], extra=[X("fill", "coupling slip", "pct", 20, 80, "fluid coupling slip",
                                   "fluid coupling slip up ({:+.0f} %): fill low or fusible plug - check oil fill")]),
        })
    if want("3.7"):
        M["3.7 belt drive"] = Machine(std(y37), y37.WANT, {
            "v_belt": dict(),
            "synchronous_toothed": dict(extra=[X("tooth_wear", "belt-mesh vibration", "db", 6, 18, "timing belt tooth wear",
                                                 "timing belt tooth wear (mesh vibration {:+.1f} dB): check tension and pulley teeth, replace belt")]),
            "flat_belt": dict(),
        })
    if want("3.8"):
        M["3.8 chain drive"] = Machine(std(z38), z38.WANT, {
            "roller_chain": dict(),
            "conveyor_chain": dict(extra=[X("pull", "chain pull (load cell or motor current)", "pct", 15, 60, "chain pull rising",
                                            "chain pull rising ({:+.0f} %): seized rollers or jam - inspect chain and guides")]),
        })
    if want("3.9"):
        M["3.9 spindle"] = Machine(std(z39), z39.WANT, {
            "motor_spindle": dict(),
            "belt_driven": dict(extra=[X("belt_slip", "spindle vs motor speed", "drop", 2, 8, "spindle belt slip",
                                         "spindle belt slip ({:.1f} % below ratio): re-tension or replace belt")]),
            "hydrostatic_grinding": dict(drop=["bearing_damage", "lubrication"], extra=[X("hydrostatic", "pocket pressure", "drop", 10, 40, "hydrostatic bearing pressure low",
                                                  "hydrostatic bearing pressure low ({:.0f} % down): check pump, restrictors, filter")]),
        })
    if want("3.10"):
        # 3.10 base = turbo compressor on active magnetic bearings (2 radial + 1 axial). The other types keep the same
        # base model (one radial plane + axial bearing) and only drop faults they cannot have or add their own signal.
        NO_CTRL = ["sensor_offset", "sensor_noise", "sensor_dead", "cable_connector", "amplifier", "coil_fault",
                   "amp_overheat", "coil_overheat", "cooling_loss", "instability", "ups_fault"]
        M["3.10 magnetic bearing"] = Machine(std(z310), z310.WANT, {
            "amb_turbo_compressor": dict(),
            "amb_turbo_blower": dict(extra=[X("inlet_filter", "inlet filter differential pressure", "pct", 25, 100, "inlet filter blocked",
                                              "inlet filter blocked (filter dp {:+.0f} %): change the filter - a blocked inlet pushes the blower toward surge")]),
            "amb_chiller_compressor": dict(extra=[X("condenser", "condenser approach temperature", "add", 1.0, 4.0, "condenser approach high",
                                                    "condenser approach high ({:+.1f} K): clean condenser tubes, check water flow - higher lift pushes the compressor toward surge")]),
            "amb_turboexpander": dict(extra=[X("shuttling", "axial thrust reversals per hour (axial position and current)", "add", 2, 8, "axial shuttling",
                                               "axial shuttling ({:+.1f} thrust reversals per hour): check thrust balance, seal leakage and the axial control loop")]),
            "amb_canned_pump": dict(drop=["surge"], extra=[X("containment", "containment shell leak detector / secondary casing pressure", "add", 0.2, 1.0, "containment shell leak",
                                                             "containment shell leak (secondary casing {:+.2f} bar): process liquid reaches the motor and bearing space - stop and inspect the can")]),
            "amb_flywheel": dict(drop=["surge", "misalignment"], extra=[X("vacuum", "flywheel housing pressure (vacuum)", "pct", 25, 200, "housing vacuum loss",
                                                                          "housing vacuum loss (housing pressure {:+.0f} %): air drag heats the rotor - check the vacuum pump and seals")]),
            "amb_spindle": dict(drop=["surge", "misalignment"], extra=[X("chatter", "non-synchronous peak in the coil current during the cut", "db", 6, 18, "chatter in the coil current",
                                                                         "chatter in the coil current ({:+.1f} dB, not a tooth-pass multiple): change speed or cut depth - maker limits apply (ISO 14839-2 excludes spindles)")]),
            "hybrid_pm_amb": dict(extra=[X("pm_bias", "bias current needed to hold the rotor", "pct", 10, 40, "permanent-magnet bias loss",
                                           "permanent-magnet bias loss (static current {:+.0f} %): magnets weakening from heat or demagnetisation - check magnet temperature, plan exchange")]),
            "passive_magnetic": dict(drop=NO_CTRL, extra=[X("pm_stiffness", "rotor natural frequency (run-up or tap test)", "drop", 3, 12, "passive bearing stiffness loss",
                                                            "passive bearing stiffness loss (natural frequency {:.1f} % down): magnets weakening or gap grown - the critical speed moves toward running speed")]),
            "bearingless_motor": dict(drop=["surge", "misalignment", "backup_wear", "ups_fault", "thermal_growth"], extra=[X("suspension", "suspension current at the same flow", "pct", 15, 60, "suspension current rise",
                                                    "suspension current rise ({:+.0f} %): deposit on the impeller, gas or solids in the pump, or a side load - clean and check the process")]),
        })
    return M


if __name__ == "__main__":
    only = sys.argv[1] if len(sys.argv) > 1 else ""
    lines = []
    check(build(only), out=lambda s: (lines.append(s), print(s, flush=True)))
    if not only:
        open("family3_types_output.txt", "w", encoding="utf-8").write("\n".join(lines) + "\n")
