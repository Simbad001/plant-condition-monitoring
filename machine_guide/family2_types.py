"""Family 2 machine types (retrofit, 26 Dec).  Base models are the unchanged chapter modules; each type drops the
faults it cannot have and adds its own sensor + fault (see plant_types.py).  All values are *example* values.

Run:  python -I family2_types.py  [machine prefix, e.g. 2.1]   -> family2_types_output.txt (full run only)
"""
import sys, re
import os, glob
_here = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [_here] + sorted(glob.glob(os.path.join(_here, 'modules', 'family_*')))
from plant_types import Machine, check
import m2_1_induction_motor as k21, m2_2_mv_motor as l22, m2_3_synchronous_motor as m23, m2_4_dc_motor as n24, \
    m2_5_steam_turbine as o25, m2_6_gas_turbine as p26, m2_7_engine as q27, m2_8_hydraulic_motor as r28


def X(fault, feat, mode, alert, step, name, text):
    return dict(fault=fault, feat=feat, mode=mode, alert=alert, step=step, name=name, text=text)


def std(m):
    B = m.baseline()
    return lambda f, s, sd: m.detect(m.features(m.simulate(f, s, seed=sd)), B)


def build(only=""):
    M = {}
    want = lambda key: only == "" or key == only
    if want("2.1"):
        M["2.1 induction motor"] = Machine(std(k21), k21.WANT, {
            "tefc_squirrel_cage": dict(),
            "vfd_fed": dict(extra=[X("bearing_current", "shaft-voltage discharge activity", "db", 6, 18, "bearing current (EDM)",
                                     "bearing current (EDM) (discharge activity {:+.1f} dB): fit shaft grounding ring / insulated bearing, check cable and filter")]),
            "wound_rotor": dict(drop=["broken_bar"], extra=[X("slip_ring", "slip-ring / brush temperature", "add", 10, 40, "slip ring or brush wear",
                                "slip ring or brush wear (temperature {:+.0f} K): check brushes, ring surface, spring pressure")]),
            "ex_protected": dict(extra=[X("surface_temp", "frame surface temperature", "add", 5, 20, "surface temperature",
                                         "surface temperature rise ({:+.0f} K) - Ex temperature-class margin shrinking: check cooling and load")]),
            "submersible": dict(drop=["soft_foot", "misalignment"], extra=[X("moisture", "insulation resistance", "drop", 50, 90, "moisture ingress",
                                "moisture ingress (insulation resistance {:.0f} % down): seal failure - pull motor, check oil chamber probe")]),
        })
    if want("2.2"):
        M["2.2 MV motor"] = Machine(std(l22), l22.WANT, {
            "caca_sleeve": dict(),
            "cacw_water_cooled": dict(extra=[X("cooler_leak", "cooler leak detector", "add", 50, 300, "cooler water leak",
                                               "cooler water leak (leak detector {:+.0f}): isolate cooler - water near the winding")]),
            "rolling_bearing": dict(drop=["oil_whirl"], extra=[X("rolling_bearing", "bearing envelope", "db", 6, 18, "rolling bearing defect",
                                    "rolling bearing defect (envelope {:+.1f} dB): check bearing lines, lubrication, bearing currents")]),
            "ex_p_pressurised": dict(extra=[X("purge", "enclosure purge pressure", "drop", 20, 80, "purge pressure low",
                                              "purge pressure low ({:.0f} % down): Ex p protection at risk - check air supply and enclosure leaks")]),
        })
    if want("2.3"):
        M["2.3 synchronous motor"] = Machine(std(m23), m23.WANT, {
            "brushless_synchronous": dict(drop=["pm_demag"]),
            "slip_ring_synchronous": dict(drop=["pm_demag", "exciter_diode"], extra=[X("slip_ring", "slip-ring temperature", "add", 10, 40,
                                          "slip ring or brush wear", "slip ring or brush wear (temperature {:+.0f} K): check brushes and ring")]),
            # gap fix 27 Dec: PM motor on a drive (low voltage, soft start): no stator PD check and no synchronous-start torsionals
            "permanent_magnet": dict(drop=["exciter_diode", "rotor_ground", "shorted_turns", "damper_crack", "stator_pd",
                                           "start_torsional"], extra=[X("encoder",
                                     "rotor position error", "add", 2, 10, "position encoder fault",
                                     "position encoder fault (position error {:+.1f} deg): check encoder / resolver and cable")]),
        })
    if want("2.4"):
        M["2.4 DC motor"] = Machine(std(n24), n24.WANT, {
            "thyristor_fed": dict(),
            "chopper_fed": dict(drop=["scr_misfire"], extra=[X("chopper", "current ripple at chopper frequency", "db", 6, 18,
                                "chopper (IGBT) fault", "chopper (IGBT) fault (ripple {:+.1f} dB): check power stage and gate drive")]),
            "brushless_ec": dict(drop=["scr_misfire", "out_of_round", "high_bar", "brush_wear", "field_short"], extra=[X("hall",
                                 "commutation timing error", "add", 2, 10, "commutation sensor fault",
                                 "commutation sensor fault (timing error {:+.1f} deg): check Hall sensors / encoder")]),
        })
    if want("2.5"):
        M["2.5 steam turbine"] = Machine(std(o25), o25.WANT, {
            "condensing": dict(extra=[X("vacuum", "condenser pressure", "add", 10, 40, "condenser vacuum loss",
                                        "condenser vacuum loss ({:+.0f} mbar): air in-leakage, ejector, cooling water - see 4.1")]),
            "back_pressure": dict(),
            # gap fix 27 Dec: small single-stage drivers are usually ring-oiled with one short casing (example): no pressurised
            # lube system and no differential expansion monitoring
            "mechanical_drive_single_stage": dict(drop=["lube_header", "oil_filter", "expansion"], extra=[X("trip_test", "overspeed trip response time", "pct", 20, 80, "trip response slow",
                                                       "trip response slow (trip time {:+.0f} %): test and overhaul trip system before restart")]),
        })
    if want("2.6"):
        M["2.6 gas turbine"] = Machine(std(p26), p26.WANT, {
            "heavy_duty": dict(),
            "aeroderivative": dict(extra=[X("chip", "chip detector count", "add", 1, 4, "chip detector",
                                            "chip detector alarm ({:+.1f} counts): rolling bearing or gear distress - oil analysis, borescope")]),
            # gap fix 27 Dec: microturbine taken as air-bearing type (example; oil-lubricated ones keep these faults)
            "microturbine": dict(drop=["lube_header", "oil_filter", "thrust_wear"], extra=[X("recuperator", "recuperator approach temperature", "add", 10, 40, "recuperator fouling",
                                          "recuperator fouling or leak (approach {:+.0f} K): clean or repair recuperator")]),
        })
    if want("2.7"):
        B27 = q27.baseline()

        def run27(f, s, sd):
            sig = q27.simulate(f, s, seed=sd)
            r = q27.detect(q27.features(sig), B27)
            if f in ("misfire", "injector", "knock") and q27.WANT[f] in r["fault"] and not re.search(rf"cylinder {sig['k'] + 1}\b", r["fault"]):
                r["fault"] = "wrong cylinder: " + r["fault"].replace(q27.WANT[f], "X")
            return r
        M["2.7 engine"] = Machine(run27, q27.WANT, {
            "diesel_turbocharged": dict(),
            "gas_engine_spark": dict(extra=[X("spark_plug", "ignition voltage demand", "pct", 15, 60, "spark plug wear",
                                              "spark plug wear (ignition voltage {:+.0f} %): replace plugs, check ignition coil")]),
            "small_genset": dict(drop=["turbo", "damper"]),
        })
    if want("2.8"):
        M["2.8 hydraulic motor"] = Machine(std(r28), r28.WANT, {
            "axial_piston": dict(),
            "radial_piston": dict(extra=[X("cam_ring", "cam-ring vibration", "db", 6, 18, "cam ring wear",
                                          "cam ring wear (vibration {:+.1f} dB): inspect cam ring and rollers")]),
            "gear_motor": dict(drop=["port_plate", "piston_damage"]),
            "orbital": dict(drop=["port_plate", "piston_damage"]),
        })
    return M


if __name__ == "__main__":
    only = sys.argv[1] if len(sys.argv) > 1 else ""
    lines = []
    check(build(only), out=lambda s: (lines.append(s), print(s, flush=True)))
    if not only:
        open("family2_types_output.txt", "w", encoding="utf-8").write("\n".join(lines) + "\n")
