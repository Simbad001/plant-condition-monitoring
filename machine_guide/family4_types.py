"""Family 4 machine types (retrofit, 26 Dec).  Base models are the unchanged chapter modules; each type drops
the faults it cannot have and adds its own sensor + fault (see plant_types.py).  All values are *example* values.

Run:  python -I family4_types.py  [machine prefix, e.g. 4.1]   -> family4_types_output.txt (full run only)
"""
import sys
import os, glob
_here = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [_here] + sorted(glob.glob(os.path.join(_here, 'modules', 'family_*')))
from plant_types import Machine, check
import m4_1_shell_tube_hx as hx41, m4_2_plate_hx as hx42, m4_3_air_cooler as hx43, m4_4_cooling_tower as ct44, m4_5_boiler as bo45, m4_6_fired_heater as fh46


def X(fault, feat, mode, alert, step, name, text):
    return dict(fault=fault, feat=feat, mode=mode, alert=alert, step=step, name=name, text=text)


def std(m):
    B = m.baseline()
    return lambda f, s, sd: m.detect(m.features(m.simulate(f, s, seed=sd)), B)


WATER_SIDE = ["fill_fouling", "nozzle_clog", "blowdown_failure", "bio_growth", "basin_leak"]


def build(only=""):
    M = {}
    want = lambda key: only == "" or key == only
    if want("4.1"):
        M["4.1 shell-and-tube heat exchanger"] = Machine(std(hx41), hx41.WANT, {
            "fixed_tubesheet": dict(),
            "u_tube": dict(),
            "kettle_reboiler": dict(drop=["bypass", "tube_vibration"], extra=[X("kettle_level", "kettle liquid level", "drop", 10, 40,
                                    "kettle level low", "kettle level low ({:.0f} % down): tubes uncovered - check level control and feed")]),
            "surface_condenser": dict(extra=[X("air_inleak", "air ejector / vacuum pump flow", "pct", 50, 200, "air in-leakage",
                                      "air in-leakage ({:+.0f} % air flow): helium or SF6 leak test, check glands and joints")]),
        })
    if want("4.2"):
        M["4.2 plate heat exchanger"] = Machine(std(hx42), hx42.WANT, {
            "gasketed": dict(),
            "brazed_or_welded": dict(drop=["gasket_leak"]),
        })
    if want("4.3"):
        M["4.3 air cooler"] = Machine(std(hx43), hx43.WANT, {
            "forced_draft": dict(),
            "induced_draft": dict(extra=[X("drive_temp", "fan drive temperature (in hot plume)", "add", 10, 40, "fan drive overheating",
                                           "fan drive overheating ({:+.0f} K, hot plume): check bearing grease and motor cooling")]),
            "auto_variable_pitch": dict(extra=[X("pitch_act", "hub pitch vs signal", "add", 1, 5, "pitch actuator fault",
                                                 "pitch actuator fault (pitch {:+.1f} deg from signal): check diaphragm and air supply")]),
        })
    if want("4.4"):
        M["4.4 cooling tower"] = Machine(std(ct44), ct44.WANT, {
            "counterflow": dict(),
            "crossflow": dict(),
            "closed_circuit": dict(extra=[X("coil", "process outlet minus spray water", "add", 2, 8, "coil fouling",
                                            "coil fouling ({:+.1f} K approach): clean coil, check water treatment")]),
            "dry_cooler": dict(drop=WATER_SIDE, extra=[X("dry_fin", "process outlet minus ambient", "add", 2, 8, "fin fouling",
                               "fin fouling ({:+.1f} K approach): clean fins")]),
        })
    if want("4.5"):
        # gap fix 27 Dec: types without a burner drop the burner management faults
        M["4.5 boiler"] = Machine(std(bo45), bo45.WANT, {
            "fire_tube": dict(),
            "water_tube": dict(extra=[X("drum_level", "drum level swing", "add", 30, 120, "drum level swing",
                                        "drum level swing ({:+.0f} mm): check level control, feedwater, carry-over")]),
            "hrsg_unfired": dict(drop=["excess_air", "incomplete_combustion", "fuel_tightness", "purge_flow", "flame_signal"], extra=[X("pinch", "pinch-point approach", "add", 5, 20,
                                 "pinch fouling", "HRSG pinch fouling ({:+.0f} K approach): clean evaporator, check gas bypass")]),
            "thermal_oil_heater": dict(drop=["scale", "blowdown_failure", "softener"], extra=[X("oil_age", "thermal oil flash point",
                                       "drop", 10, 40, "thermal oil degradation", "thermal oil degradation (flash point {:.0f} % down): sample oil, vent low boilers")]),
            "electrode_boiler": dict(drop=["soot", "excess_air", "incomplete_combustion", "fuel_tightness", "purge_flow", "flame_signal"], extra=[X("electrode", "electrode current at same water",
                                     "drop", 10, 40, "electrode wear", "electrode wear ({:.0f} % current down): inspect electrodes, check conductivity")]),
        })
    if want("4.6"):
        M["4.6 fired heater"] = Machine(std(fh46), fh46.WANT, {
            "box_cabin": dict(),
            "vertical_cylindrical": dict(),
            "steam_reformer": dict(extra=[X("creep", "tube diameter growth", "add", 0.5, 2, "reformer tube creep",
                                            "reformer tube creep ({:+.1f} % diameter growth): plan tube replacement (API 579 Part 10)")]),
            "cracking_furnace": dict(extra=[X("tle", "transfer line exchanger outlet temperature", "add", 10, 40, "transfer line exchanger fouling",
                                              "transfer line exchanger fouling ({:+.0f} K): plan decoke / TLE cleaning")]),
        })
    return M


if __name__ == "__main__":
    only = sys.argv[1] if len(sys.argv) > 1 else ""
    lines = []
    check(build(only), out=lambda s: (lines.append(s), print(s, flush=True)))
    if not only:
        open("family4_types_output.txt", "w", encoding="utf-8").write("\n".join(lines) + "\n")
