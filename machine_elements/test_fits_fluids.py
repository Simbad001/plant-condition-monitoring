"""ISO 286 fits, residual clearance, oil viscosity, water and air, units. Run: python -I test_fits_fluids.py"""
import json
import math
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import fits as FI      # noqa: E402
import fluids as FL    # noqa: E402
from test_bearings import close   # noqa: E402

CASES = json.loads((HERE.parent / "docs" / "shared-cases" / "bearings.json").read_text(encoding="utf-8"))


class Tolerances(unittest.TestCase):
    def test_known_values(self):
        # ISO 286-2 tables: 50 H7 = +25/0, 50 g6 = -9/-25, 50 k6 = +18/+2, 25 p6 = +35/+22, 50 K7 = +7/-18,
        # 50 M7 = 0/-25, 50 N7 = -8/-33, 50 P7 = -17/-42, 50 M8 = +5/-34, 2 K7 = 0/-10
        self.assertEqual(FI.hole_limits("H", 7, 50), (25.0, 0.0))
        self.assertEqual(FI.shaft_limits("g", 6, 50), (-9.0, -25.0))
        self.assertEqual(FI.shaft_limits("k", 6, 50), (18.0, 2.0))
        self.assertEqual(FI.shaft_limits("p", 6, 25), (35.0, 22.0))
        self.assertEqual(FI.hole_limits("K", 7, 50), (7.0, -18.0))
        self.assertEqual(FI.hole_limits("M", 7, 50), (0.0, -25.0))
        self.assertEqual(FI.hole_limits("N", 7, 50), (-8.0, -33.0))
        self.assertEqual(FI.hole_limits("P", 7, 50), (-17.0, -42.0))
        self.assertEqual(FI.hole_limits("M", 8, 50), (5.0, -34.0))
        self.assertEqual(FI.hole_limits("K", 7, 2), (0.0, -10.0))
        self.assertEqual(FI.shaft_limits("f", 7, 30), (-20.0, -41.0))     # 30 f7: -20/-41
        self.assertEqual(FI.hole_limits("G", 7, 100), (47.0, 12.0))      # 100 G7: +47/+12
        self.assertEqual(FI.shaft_limits("js", 6, 80), (9.5, -9.5))

    def test_checked_against_free_sources(self):
        # ISO 286-2 preview table 1 row 30..50 mm: IT5..IT11 = 11 16 25 39 62 100 160; table 3: D EI 80, E EI 50
        self.assertEqual([FI.it_value(50, g)[0] for g in range(5, 12)], [11, 16, 25, 39, 62, 100, 160])
        self.assertEqual(FI.hole_limits("E", 9, 60), (134.0, 60.0))
        # supplier table (sources.md #2), 180..250 mm: g6 -15/-44, k5 +24/+4, K7 +13/-33, N7 -14/-60, P7 -33/-79
        self.assertEqual(FI.shaft_limits("g", 6, 200), (-15.0, -44.0))
        self.assertEqual(FI.shaft_limits("k", 5, 200), (24.0, 4.0))
        self.assertEqual(FI.hole_limits("K", 7, 200), (13.0, -33.0))
        self.assertEqual(FI.hole_limits("N", 7, 200), (-14.0, -60.0))
        self.assertEqual(FI.hole_limits("P", 7, 200), (-33.0, -79.0))

    def test_fit_kinds(self):
        f = FI.fit(50, "H7", "g6")
        self.assertEqual((f["max_clearance"], f["min_clearance"], f["kind"]), (50.0, 9.0, "clearance"))
        self.assertEqual(FI.fit(25, "H7", "p6")["kind"], "interference")
        self.assertEqual(FI.fit(50, "H7", "k6")["kind"], "transition")

    def test_formula_matches_tables(self):
        """Independent check of the typed-in tables: every IT5..IT11 value and every fundamental deviation
        (sizes over 3 mm) lies within 1 um + 3 % of the ISO formula."""
        for g, vals in FI.IT_TABLE.items():
            for k in range(1, len(FI.RANGES)):
                fv = FI.it_formula(FI.RANGES[k][1], g)
                self.assertLessEqual(abs(vals[k] - fv), 1 + 0.03 * fv, (g, FI.RANGES[k]))
        for L in "defgkmn":
            for k in range(1, len(FI.RANGES)):
                sz = FI.RANGES[k][1]
                fv = abs(FI.fd_formula(L, sz, 7))
                self.assertLessEqual(abs(FI.FD_TABLE[L][k] - fv), 1 + 0.03 * fv, (L, FI.RANGES[k]))
        for k in range(1, len(FI.RANGES)):
            d = FI.FD_TABLE["p"][k] - FI.IT_TABLE[7][k]
            self.assertTrue(0 <= d <= 5, FI.RANGES[k])

    def test_i_factor(self):
        # hand: 30..50 mm: D = sqrt(1500) = 38.73; i = 0.45 x 3.3833 + 0.0387 = 1.5612 um; IT7 = 16 i = 24.98
        self.assertAlmostEqual(FI.tolerance_factor(50), 1.5612, 4)
        self.assertAlmostEqual(FI.it_formula(50, 7), 24.98, 2)
        self.assertEqual(FI.it_value(50, 12), (250.0, "table"))           # 10 x IT7 = 250 (ISO 286-1 Table 1)
        # IT12..IT16 = 10 x IT7..IT11; the old rounded formula gave 85 and 540 um at 3 mm
        self.assertEqual([FI.it_value(2, g)[0] for g in range(12, 17)], [100, 140, 250, 400, 600])
        self.assertEqual(FI.it_value(450, 16)[0], 4000)
        # ISO 286-1 Table 3 special cases
        self.assertEqual(FI.hole_limits("M", 6, 280), (-9.0, -41.0))            # M6 250-315 mm: ES = -9 (IT6 = 32)
        with self.assertRaises(ValueError):
            FI.hole_limits("K", 9, 50)                                           # K above IT8 only up to 3 mm
        # raceway estimate (NSK E728 4.5): outer (4D + d)/5 for ball, (3D + d)/4 for roller
        self.assertEqual(FI.raceway_diameters(25, 52), (31.75, 46.6))
        self.assertEqual(FI.raceway_diameters(25, 52, ball=False), (31.75, 45.25))

    def test_range_edges(self):
        self.assertEqual(FI.range_index(50), 5)
        self.assertEqual(FI.range_index(50.001), 6)
        with self.assertRaises(ValueError):
            FI.range_index(600)
        with self.assertRaises(ValueError):
            FI.parse_tolerance("7H")


class Clearance(unittest.TestCase):
    def test_hand(self):
        # 6205 (d 25, D 52), C0 20 um, shaft interference 10 um, inner ring 10 K warmer.
        # F = (75 + 52)/4 = 31.75; dF = 10 x 25/31.75 = 7.874; temperature 12e-6 x 10 x 38.5 mm = 4.62 um
        # residual = 20 - 7.874 - 4.62 = 7.506 um
        r = FI.residual_clearance(20, 25, 52, shaft_interference_um=10, dT_inner_outer=10)
        self.assertAlmostEqual(r["inner_fit"], 7.874, 3)
        self.assertAlmostEqual(r["temperature"], 4.62, 9)
        self.assertAlmostEqual(r["residual"], 7.506, 3)
        self.assertFalse(r["preloaded"])
        self.assertTrue(FI.residual_clearance(5, 25, 52, shaft_interference_um=10)["preloaded"])

    def test_hollow_and_housing(self):
        # hollow shaft lowers the raceway growth; a thin housing lowers the outer ring shrink
        solid = FI.residual_clearance(35, 50, 90, 20, 8, 0, 60.0, 80.0)
        hollow = FI.residual_clearance(35, 50, 90, 20, 8, 0, 60.0, 80.0, d_bore_shaft=20, D_housing_outer=130)
        self.assertAlmostEqual(solid["inner_fit"], 20 * 50 / 60, 9)
        self.assertAlmostEqual(solid["outer_fit"], 8 * 80 / 90, 9)
        self.assertAlmostEqual(hollow["inner_fit"], 20 * 50 / 60 * (1 - 0.16) / (1 - (20 / 60) ** 2), 9)
        self.assertLess(hollow["outer_fit"], solid["outer_fit"])


class Fluids(unittest.TestCase):
    def test_walther_hand(self):
        # VG 46 (46 / 6.8 mm2/s): y40 = log log 46.7 = log 1.66932 = 0.22254; y100 = log log 7.5 = log 0.87506 = -0.05795
        # B = 0.28049 / (2.57189 - 2.49575) = 3.6838; at 70 C: y = 0.22254 - 3.6838 x (2.53548 - 2.49575) = 0.07618
        # nu = 10^(10^0.07618) - 0.7 = 10^1.19156 - 0.7 = 15.55 - 0.7 = 14.85
        self.assertAlmostEqual(FL.oil_viscosity(46, 6.8, 70), 14.85, 1)
        self.assertAlmostEqual(FL.oil_viscosity(46, 6.8, 40), 46, 9)
        self.assertAlmostEqual(FL.oil_viscosity(46, 6.8, 100), 6.8, 9)
        t = FL.oil_temperature_for(46, 6.8, 20)
        self.assertAlmostEqual(FL.oil_viscosity(46, 6.8, t), 20, 9)
        self.assertEqual(FL.vg_limits(68), (0.9 * 68, 1.1 * 68))

    def test_water_air(self):
        # reference values: water 20 C 998.21 kg/m3 (Tanaka), 1.0016 mPa s; 4 C 999.97; air 20 C 1.204 kg/m3,
        # 18.1 uPa s, 343 m/s
        self.assertAlmostEqual(FL.water_density(20), 998.207, 2)
        self.assertAlmostEqual(FL.water_density(4), 999.975, 2)
        self.assertAlmostEqual(FL.water_viscosity(20) * 1000, 1.0016, 2)
        self.assertAlmostEqual(FL.air_density(20), 1.204, 3)
        self.assertAlmostEqual(FL.air_viscosity(20) * 1e6, 18.13, 1)
        self.assertAlmostEqual(FL.air_sound_speed(20), 343.2, 1)

    def test_units(self):
        self.assertAlmostEqual(FL.convert(25.4, "mm/s", "in/s"), 1.0, 12)
        self.assertAlmostEqual(FL.convert(1, "g", "m/s2"), 9.80665, 12)
        self.assertAlmostEqual(FL.convert(3000, "rpm", "Hz"), 50, 12)
        self.assertAlmostEqual(FL.convert(1, "lbf", "N"), 4.4482216152605, 12)
        self.assertAlmostEqual(FL.convert(1, "hp", "kW"), 0.745699872, 9)
        self.assertAlmostEqual(FL.convert(100, "C", "F"), 212, 12)
        self.assertAlmostEqual(FL.convert(-40, "F", "C"), -40, 12)
        self.assertAlmostEqual(FL.convert(1, "bar", "psi"), 14.5037738, 6)
        with self.assertRaises(ValueError):
            FL.convert(1, "bar", "Hz")


class SharedCases(unittest.TestCase):
    def test_all(self):
        c = CASES
        for k in c["it"]:
            self.assertEqual(FI.it_value(k["size"], k["grade"])[0], k["value"])
            self.assertTrue(close(FI.it_formula(k["size"], k["grade"]), k["formula"]))
        for k in c["fits"]:
            self.assertTrue(close(FI.fit(k["size"], k["hole"], k["shaft"]), k["out"]), k)
        for k in c["clearance"]:
            args = {a: b for a, b in k.items() if a != "out"}
            self.assertTrue(close(FI.residual_clearance(**args), k["out"]))
        for k in c["viscosity"]:
            self.assertTrue(close(FL.oil_viscosity(k["nu40"], k["nu100"], k["t"]), k["nu"]))
        for k in c["viscosity_inverse"]:
            self.assertTrue(close(FL.oil_temperature_for(k["nu40"], k["nu100"], k["nu"]), k["t"]))
        for k in c["water"]:
            self.assertTrue(close(FL.water_density(k["t"]), k["rho"]) and close(FL.water_viscosity(k["t"]), k["mu"]))
        for k in c["air"]:
            self.assertTrue(close(FL.air_density(k["t"], k["p"]), k["rho"]) and close(FL.air_sound_speed(k["t"]), k["c"]))
        for k in c["units"]:
            self.assertTrue(close(FL.convert(k["v"], k["frm"], k["to"]), k["out"]))


if __name__ == "__main__":
    unittest.main(verbosity=1)
