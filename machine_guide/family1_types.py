"""Family 1 machine types (retrofit, 26 Dec).  Base models are the unchanged chapter modules; each type drops the
faults it cannot have and adds its own sensor + fault (see plant_types.py).  All values are *example* values.

Run:  python -I family1_types.py  [machine prefix, e.g. 1.1]   -> family1_types_output.txt
"""
import sys
import os, glob
_here = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [_here] + sorted(glob.glob(os.path.join(_here, 'modules', 'family_*')))
import numpy as np
from plant_types import Machine, check
import m1_1_centrifugal_pump as a, m1_2_pd_pump as b, m1_3_fan as c, m1_4_axial_fan as d, \
    m1_5_centrifugal_compressor as e, m1_6_screw_compressor as f6, m1_7_recip_compressor as g7, \
    m1_8_vacuum_pump as h8, m1_9_agitator as i9, m1_10_decanter as j10


def base_of(feats):
    return {k: np.mean([r[k] for r in feats], axis=0) for k in feats[0]}


def X(fault, feat, mode, alert, step, name, text):
    return dict(fault=fault, feat=feat, mode=mode, alert=alert, step=step, name=name, text=text)


ROTARY_PD = ["suction_valve", "discharge_valve", "packing_wear", "knock"]


def build(only=""):
    M = {}
    if "1.1".startswith(only) or only == "":
        W1 = {"healthy": "none", "unbalance": "unbalance", "misalignment": "misalignment", "looseness": "looseness",
              "outer_race": "outer race", "inner_race": "inner race", "rolling_element": "rolling element", "cavitation": "cavitation"}
        B1 = base_of([a.features(a.simulate("healthy", seed=x)[1], 25600) for x in range(5)])
        M["1.1 centrifugal pump"] = Machine(lambda f, s, sd: a.detect(a.simulate(f, s, seed=sd)[1], 25600, B1), W1, {
            "end_suction": dict(),
            "between_bearings": dict(extra=[X("thrust_bearing", "thrust pad temperature", "add", 8, 30, "thrust bearing wear",
                                              "thrust bearing wear (pad temperature {:+.0f} K): check balance line, axial position, oil")]),
            "vertical_turbine": dict(extra=[X("line_shaft_bearing", "motor-top vibration", "db", 6, 18, "line-shaft bearing wear",
                                              "line-shaft bearing wear (motor-top vibration {:+.1f} dB): check column bearings; bump test for resonance")]),
            "multistage": dict(extra=[X("balance_drum", "balance leak-off flow", "pct", 30, 100, "balance drum wear",
                                        "balance drum wear (leak-off flow {:+.0f} %): internal clearances worn - plan overhaul")]),
            "magnetic_drive": dict(extra=[X("dry_run", "containment shell temperature", "add", 10, 40, "dry running or decoupling",
                                            "dry running or decoupling (containment shell {:+.0f} K): stop - check suction and magnet coupling")]),
            "canned_motor": dict(drop=["misalignment"], extra=[X("canned_bearing", "rotor position monitor", "add", 0.2, 0.8, "canned bearing wear",
                                                                  "canned bearing wear (rotor position {:+.2f} mm): plan bearing change")]),
            "slurry": dict(extra=[X("impeller_wear", "head at same flow", "drop", 5, 20, "impeller and liner wear",
                                    "impeller and liner wear (head {:.0f} % down at same flow): adjust clearance or replace")]),
        })
    if "1.2".startswith(only) or only == "":
        W2 = {"healthy": "none", "suction_valve": "suction valve", "discharge_valve": "discharge valve",
              "packing_wear": "uniform flow loss", "cavitation": "cavitation", "knock": "knock"}
        B2 = base_of([b.features(*b.simulate("healthy", seed=x)) for x in range(5)])
        run2 = lambda f, s, sd: b.detect(b.features(*b.simulate(f, s, sd % 3, seed=sd)), B2)
        slip = lambda part: X(part.split()[0] + "_slip", "volumetric efficiency", "drop", 5, 25, f"{part} wear",
                              f"{part} wear (volumetric efficiency {{:.0f}} % down): internal slip - check clearances and viscosity")
        M["1.2 PD pump"] = Machine(run2, W2, {
            "triplex_plunger": dict(),
            "diaphragm_metering": dict(drop=["packing_wear"], extra=[X("diaphragm_rupture", "pressure between double diaphragms", "add", 0.5, 3,
                                       "diaphragm rupture", "diaphragm rupture (pressure between double diaphragms {:+.1f} bar): replace diaphragm")]),
            "gear": dict(drop=ROTARY_PD, extra=[slip("gear and side-plate")]),
            "screw": dict(drop=ROTARY_PD, extra=[slip("screw and liner")]),
            "progressing_cavity": dict(drop=ROTARY_PD, extra=[X("stator_wear", "flow at same speed", "drop", 5, 25, "stator wear",
                                                                 "stator wear (flow {:.0f} % down at same speed): replace stator; check for dry running")]),
            "lobe": dict(drop=ROTARY_PD, extra=[X("timing_gear", "lobe contact vibration", "db", 6, 18, "timing gear wear",
                                                  "timing gear wear (vibration {:+.1f} dB): check timing gear backlash and lobe clearance")]),
            "peristaltic": dict(drop=ROTARY_PD, extra=[X("hose_failure", "hose leak detector", "add", 50, 300, "hose failure",
                                                         "hose failure (leak detector {:+.0f}): replace hose; set change interval by revolutions")]),
        })
    for key, m, mname, types in (
        ("1.3", c, "1.3 fan", {
            "belt_drive": dict(),
            "direct_drive": dict(drop=["belt"]),
            "damper_controlled": dict(extra=[X("damper", "flow vs damper curve", "pct", 10, 40, "damper or inlet-vane fault",
                                               "damper or inlet-vane fault (flow {:+.0f} % off the damper curve): check linkage and actuator")]),
            "induced_draft": dict(extra=[X("blade_erosion", "fan pressure at same speed", "drop", 5, 20, "blade erosion or build-up",
                                           "blade erosion or build-up (fan pressure {:.0f} % down): inspect, clean or repair blades")]),
        }),
        ("1.4", d, "1.4 axial fan", {
            "gear_drive": dict(),
            "variable_pitch": dict(extra=[X("pitch", "blade pitch vs setpoint", "add", 1, 5, "pitch control fault",
                                            "pitch control fault (pitch {:+.1f} deg from setpoint): check actuator, linkage, feedback")]),
            "direct_drive": dict(drop=["bevel_pinion", "helical_wheel"]),
            "belt_drive": dict(drop=["bevel_pinion", "helical_wheel"], extra=[X("belt_slip", "fan speed vs motor ratio", "drop", 2, 8, "belt slip",
                                                                                 "belt slip (fan speed {:.1f} % below ratio): re-tension or replace belts")]),
        }),
        ("1.6", f6, "1.6 screw compressor", {
            "oil_injected_screw": dict(),
            "oil_free_screw": dict(drop=["separator", "thermostat_open"], extra=[X("timing_gear", "timing gear mesh vibration", "db", 6, 18,
                                   "timing gear wear", "timing gear wear (mesh vibration {:+.1f} dB): rotors may touch - plan overhaul")]),
            "scroll": dict(drop=["rotor_contact", "separator", "thermostat_open", "internal_wear"], extra=[X("tip_seal", "capacity at same pressure",
                           "drop", 5, 25, "tip seal wear", "tip seal wear (capacity {:.0f} % down): replace tip seals")]),
            "rotary_vane": dict(drop=["rotor_contact", "internal_wear"], extra=[X("vane_wear", "capacity at same pressure", "drop", 5, 25,
                                "vane wear", "vane wear (capacity {:.0f} % down): replace vanes, check oil")]),
        }),
    ):
        if key.startswith(only) or only == "":
            B = base_of([m.features(*m.simulate("healthy", seed=x)) for x in range(5)])
            M[mname] = Machine(lambda f, s, sd, m=m, B=B: m.detect(m.features(*m.simulate(f, s, seed=sd)), B), m.WANT, types)
    if "1.5".startswith(only) or only == "":
        Be = base_of([e.features(e.simulate("healthy", seed=x)) for x in range(5)])
        # gap fix 27 Dec: the base machine has oil film seals; dry gas seal, integrally geared and plant air types have no seal oil
        M["1.5 centrifugal compressor"] = Machine(lambda f, s, sd: e.detect(e.features(e.simulate(f, s, seed=sd)), Be), e.WANT, {
            "inline_multistage": dict(),
            "integrally_geared": dict(drop=["seal_oil"], extra=[X("gear_mesh", "gear-mesh vibration", "db", 6, 18, "gear mesh wear",
                                               "gear mesh wear (mesh vibration {:+.1f} dB): check bull gear, pinion and pinion bearings")]),
            "dry_gas_seal": dict(drop=["seal_oil"], extra=[X("gas_seal", "primary vent flow", "pct", 50, 200, "dry gas seal wear",
                                          "dry gas seal wear (primary vent flow {:+.0f} %): check seal gas filtration; plan seal change")]),
            "plant_air_intercooled": dict(drop=["seal_oil"], extra=[X("intercooler", "stage inlet minus cooling water", "add", 5, 20, "intercooler fouling",
                                                   "intercooler fouling (stage inlet {:+.0f} K): clean intercooler, check water flow")]),
        })
    if "1.7".startswith(only) or only == "":
        B7 = g7.baseline()
        M["1.7 recip compressor"] = Machine(lambda f, s, sd: g7.detect(g7.features(g7.simulate(f, s, sd % 2, seed=sd)), B7), g7.WANT, {
            "double_acting_process": dict(),
            "single_acting_air": dict(drop=["crosshead", "packing", "rider_band"]),
            "diaphragm": dict(drop=["rings", "rider_band", "packing", "crosshead"], extra=[X("diaphragm_rupture", "leak detection pressure",
                              "add", 0.5, 3, "diaphragm rupture", "diaphragm rupture (leak detection {:+.1f} bar): stop, replace diaphragm set")]),
            "labyrinth_piston": dict(drop=["rings", "rider_band"]),
        })
    if "1.8".startswith(only) or only == "":
        B8 = h8.baseline()
        liquid = ["hot_seal_water", "low_seal_flow", "too_deep", "scale"]
        M["1.8 vacuum pump"] = Machine(lambda f, s, sd: h8.detect(h8.features(h8.simulate(f, s, seed=sd)), B8), h8.WANT, {
            "liquid_ring": dict(),
            "dry_screw": dict(drop=liquid, extra=[X("rotor_fouling", "motor current", "pct", 10, 40, "rotor fouling",
                                                    "rotor fouling by process deposits (motor current {:+.0f} %): flush or clean, check purge gas")]),
            "rotary_vane": dict(drop=liquid, extra=[X("exhaust_filter", "exhaust back pressure", "pct", 30, 100, "exhaust filter clogged",
                                                      "exhaust filter clogged (back pressure {:+.0f} %): change filter, check oil")]),
            "steam_ejector": dict(drop=liquid + ["internal_wear", "bearing", "misalignment"], extra=[X("motive_steam", "motive steam pressure",
                                  "drop", 5, 20, "motive steam low", "motive steam low ({:.0f} % down): check steam supply and nozzle wear")]),
        })
    if "1.9".startswith(only) or only == "":
        B9 = i9.baseline()
        M["1.9 agitator"] = Machine(lambda f, s, sd: i9.detect(i9.features(i9.simulate(f, s, seed=sd)), B9), i9.WANT, {
            "top_entry_gearbox": dict(),
            "side_entry": dict(drop=["steady_bearing"]),
            "magnetic_bottom": dict(drop=["seal", "steady_bearing", "misalignment"], extra=[X("mag_slip", "impeller vs drive speed", "drop", 2, 10,
                                    "magnetic coupling slip", "magnetic coupling slip (speed {:.1f} % below drive): check coupling and bearings")]),
            "direct_drive": dict(drop=["gear_tooth", "gear_wear"]),
        })
    if "1.10".startswith(only) or only == "":
        B10 = j10.baseline()
        M["1.10 decanter centrifuge"] = Machine(lambda f, s, sd: j10.detect(j10.features(j10.simulate(f, s, seed=sd)), B10), j10.WANT, {
            "decanter": dict(),
            "disc_stack_separator": dict(drop=["scroll_wear"], extra=[X("discharge", "sludge space fill after discharge", "pct", 20, 80,
                                         "bowl discharge incomplete", "bowl discharge incomplete (sludge space {:+.0f} %): check operating water and piston")]),
            "basket_peeler": dict(drop=["scroll_wear", "gearbox"]),
            # gap fix 27 Dec (audit item 16): gas-tight decanter for solvents, inerted with nitrogen (safety-related: the
            # 1 % O2 alert is not raised to hide scatter; the message carries the retest note)
            "gas_tight_inerted": dict(extra=[X("inert_purge", "oxygen in the casing", "add", 1.0, 6.0, "inert purge loss",
                                               "inert purge loss (oxygen in the casing {:+.1f} % points): check nitrogen supply, purge flow and "
                                               "seals - stop the feed before the oxygen limit (explosion risk); near the alert repeat the O2 reading at once to confirm")]),
        })
    return M


if __name__ == "__main__":
    only = sys.argv[1] if len(sys.argv) > 1 else ""
    lines = []
    check(build(only), out=lambda s: (lines.append(s), print(s, flush=True)))
    if not only:
        open("family1_types_output.txt", "w", encoding="utf-8").write("\n".join(lines) + "\n")
