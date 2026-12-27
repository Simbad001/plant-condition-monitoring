"""Family 5 machine types (retrofit, 26 Dec).  Base models are the unchanged chapter modules; each type drops
the faults it cannot have and adds its own sensor + fault (see plant_types.py).  All values are *example* values.

Run:  python -I family5_types.py  [machine prefix, e.g. 5.1]   -> family5_types_output.txt (full run only)
"""
import sys
import os, glob
_here = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [_here] + sorted(glob.glob(os.path.join(_here, 'modules', 'family_*')))
from plant_types import Machine, check
import m5_1_pressure_vessel as pv51, m5_2_storage_tank as st52, m5_3_column_reactor as cr53, m5_4_filter_strainer as fs54


def X(fault, feat, mode, alert, step, name, text):
    return dict(fault=fault, feat=feat, mode=mode, alert=alert, step=step, name=name, text=text)


def std(m):
    B = m.baseline()
    return lambda f, s, sd: m.detect(m.features(m.simulate(f, s, seed=sd)), B)



COLUMN = ["tray_flooding", "tray_fouling", "tray_damage", "reboiler_fouling"]   # reactor-only types have no trays or reboiler


def build(only=""):
    M = {}
    want = lambda key: only == "" or key == only
    if want("5.1"):
        M["5.1 pressure vessel"] = Machine(std(pv51), pv51.WANT, {
            "carbon_steel": dict(),
            "stainless": dict(extra=[X("scc", "AE / PAUT crack index", "db", 6, 24, "stress corrosion cracking",
                                       "stress corrosion cracking (crack index {:+.0f} dB): chloride SCC - PAUT/ECT, check chlorides and temperature")]),
            "clad_or_lined": dict(drop=["general_corrosion"], extra=[X("liner", "weep-hole / leak detector", "add", 50, 300, "liner breach",
                                  "liner breach (leak detector {:+.0f}): cladding or lining failed - inspect before the base metal corrodes")]),
            "hydrogen_service": dict(extra=[X("htha", "advanced UT indications", "db", 6, 24, "high-temperature hydrogen attack",
                                              "high-temperature hydrogen attack risk (UT indications {:+.0f} dB): check Nelson curve margin (API 941)")]),
            "quick_opening_closure": dict(extra=[X("door", "closure seal / interlock check", "add", 1, 4, "closure fault",
                                                   "closure fault (seal or interlock deviation {:+.1f}): stop - check locking ring and interlock")]),
        })
    if want("5.2"):
        M["5.2 storage tank"] = Machine(std(st52), st52.WANT, {
            "internal_floating_roof": dict(),
            "fixed_roof": dict(drop=["seal_damage"]),
            "external_floating_roof": dict(extra=[X("roof_tilt", "roof level difference", "add", 50, 200, "floating roof tilt or drain blocked",
                                                    "floating roof tilt or drain blocked ({:+.0f} mm): check pontoons, roof drain, rain load")]),
            "lng_cryogenic": dict(drop=["floor_corrosion", "shell_corrosion"], extra=[X("strat", "density difference top-bottom", "add", 2, 8,
                                  "stratification", "stratification ({:+.1f} kg/m3): rollover risk - mix or recirculate")]),
            "underground_double_wall": dict(drop=["settlement", "seal_damage"], extra=[X("interstitial", "interstitial monitor", "add", 50, 300,
                                            "interstitial leak", "interstitial leak ({:+.0f}): inner or outer wall leaking - EN 13160 alarm")]),
        })
    if want("5.3"):
        M["5.3 column and reactor"] = Machine(std(cr53), cr53.WANT, {
            "tray_column_fixed_bed": dict(),
            "packed_column": dict(),
            "stirred_tank_reactor": dict(drop=COLUMN + ["bed_plugging", "maldistribution"], extra=[X("jacket", "jacket U", "drop", 15, 60, "jacket fouling",
                                         "jacket fouling (U {:.0f} % down): clean jacket - cooling margin falls (see Semenov)")]),
            "fluidised_bed": dict(drop=COLUMN + ["maldistribution"], extra=[X("defluid", "bed dp vs bed weight", "drop", 10, 40, "defluidisation",
                                  "defluidisation (bed dp {:.0f} % below bed weight): agglomeration - check gas flow and temperature")]),
        })
    if want("5.4"):
        M["5.4 filter and strainer"] = Machine(std(fs54), fs54.WANT, {
            "duplex_cartridge": dict(),
            "manual_basket_strainer": dict(drop=["backwash_failure"]),
            "dust_bag_filter": dict(drop=["backwash_failure", "seal_bypass"], extra=[X("bag_leak", "triboelectric dust probe", "db", 6, 24,
                                    "bag leak", "bag leak (dust probe {:+.0f} dB): find broken bag (row-by-row), check pulse cleaning")]),
            "membrane_ro": dict(drop=["debris_slug", "backwash_failure"], extra=[X("membrane", "normalised permeate flow", "drop", 10, 40,
                                "membrane fouling", "membrane fouling (normalised permeate {:.0f} % down): clean in place, check pretreatment")]),
        })
    return M


if __name__ == "__main__":
    only = sys.argv[1] if len(sys.argv) > 1 else ""
    lines = []
    check(build(only), out=lambda s: (lines.append(s), print(s, flush=True)))
    if not only:
        open("family5_types_output.txt", "w", encoding="utf-8").write("\n".join(lines) + "\n")
