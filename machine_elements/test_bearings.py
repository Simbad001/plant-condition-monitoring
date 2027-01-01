"""Bearings: Simbad behaviour, published fault frequencies, ISO 281 hand calculations, shared cases.
Run: python -I test_bearings.py"""
import json
import math
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import bearings as B   # noqa: E402

CASES = json.loads((HERE.parent / "docs" / "shared-cases" / "bearings.json").read_text(encoding="utf-8"))


def close(a, b, rel=1e-9):
    if a is None or b is None:
        return a is None and b is None
    if isinstance(a, dict):
        return set(a) == set(b) and all(close(a[k], b[k], rel) for k in a)
    if isinstance(a, (list, tuple)):
        return len(a) == len(b) and all(close(x, y, rel) for x, y in zip(a, b))
    if isinstance(a, (int, float)) and not isinstance(a, bool):
        return abs(a - b) <= rel * max(1.0, abs(a), abs(b))
    return a == b


def row(**o):
    r = dict(bearing_id="x", designation="6205", base_designation="6205", bearing_type="deep groove ball", d_mm=25, D_mm=52,
             B_mm=15, C_kN=14.8, C0_kN=7.8, z=9, dw_mm=7.94, dm_mm=39.04, contact_angle_deg=0, geometry_kind="published")
    r.update(o)
    return r


class SimbadBehaviour(unittest.TestCase):
    """Values from Simbad's bearing-universal.test.ts and bearing-estimates.test.ts."""

    def test_normalize(self):
        n = B.normalize_designation
        self.assertEqual(n("6205-2RS C3"), "6205")
        self.assertEqual(n("Rillenkugellager 6205.2RS"), "6205")
        self.assertEqual(n("6205ZZ"), "6205")
        self.assertEqual(n("Rillenkugellager 6206 2ZRNR"), "6206")
        self.assertEqual(n("7205 BE"), "7205BE")
        self.assertNotEqual(n("7205 BE"), n("7205AC"))
        self.assertEqual(n("NU 206 E"), "NU206E")
        self.assertEqual(n("60/22"), "60/22")
        self.assertNotEqual(n("60/22"), n("6022"))

    def test_record_kinds(self):
        r = B.bearing_record(row())
        self.assertEqual(r["geometry"]["z"], 9)
        self.assertEqual(r["quality"], "published")
        self.assertAlmostEqual(B.fault_orders(**_g(r))["BPFO"], 3.585, 2)      # CWRU 6205 drive end
        self.assertEqual(B.bearing_record(row(geometry_kind="estimated"))["quality"], "estimated")
        self.assertEqual(B.bearing_record(row(geometry_kind="cross_ref"))["quality"], "cross-referenced")
        self.assertIsNone(B.bearing_record(row(geometry_kind="not_available"))["geometry"])

    def test_factors_reproduced(self):
        r = B.bearing_record(row(geometry_kind="published_factors", z=None, dw_mm=None, dm_mm=None, bpfo=7.2, bpfi=9.8, bsf=3.1))
        o = B.fault_orders(**_g(r))
        self.assertAlmostEqual(o["BPFO"], 7.2, 6)
        self.assertAlmostEqual(o["BPFI"], 9.8, 6)
        self.assertAlmostEqual(o["BSF"], 3.1, 6)
        self.assertIn("equivalent geometry", r["note"])
        g = B.geometry_from_factors(3.585, 5.415)
        self.assertFalse(g["bsf_verified"])
        o = B.fault_orders(g["z"], g["dw"], g["dm"], g["alpha"])
        self.assertAlmostEqual(o["BPFO"], 3.585, 6)
        self.assertAlmostEqual(o["BPFI"], 5.415, 6)
        r = B.bearing_record(row(geometry_kind="published_factors", d_mm=None, D_mm=None, z=None, dw_mm=None, dm_mm=None, bpfo=7, bpfi=9))
        self.assertIn("verify", r["note"])

    def test_best_match(self):
        rows = [row(bearing_id="e", geometry_kind="estimated"), row(bearing_id="p"), row(bearing_id="w", d_mm=22)]
        self.assertEqual(B.best_match("6205-2RS C3", rows, 25)["bearing_id"], "p")
        self.assertIsNone(B.best_match("6205", [row(d_mm=22)], 25))

    def test_estimates(self):
        self.assertEqual(B.contact_angle_from_designation("7000 C/UL"), 15)
        self.assertEqual(B.contact_angle_from_designation("B7005-E-T-P4S"), 25)
        self.assertEqual(B.contact_angle_from_designation("HCB7005-C"), 15)
        self.assertEqual(B.contact_angle_from_designation("7205 BE"), 40)
        self.assertEqual(B.contact_angle_from_designation("7206 AC"), 25)
        g = B.estimate_geometry(40, 60, 3, "Thrust needle", None, "Axial-Nadelkranz AXK 4060")
        self.assertEqual(g["dw"], 3)
        self.assertEqual(g["alpha"], 90)
        self.assertEqual(B.estimate_geometry(10, 26, 8, "Angular contact ball", None, "Spindellager 7000 C/UL")["alpha"], 15)
        self.assertEqual(B.estimate_geometry(20, 35, 10, "Thrust ball", None, "51104")["alpha"], 90)
        # hand: dm = 38.5, dw = 0.3 x 27 = 8.1, z = round(pi 38.5 / (1.3 x 8.1)) = round(11.49) = 11
        g = B.estimate_geometry(25, 52, 15, "Deep groove ball")
        self.assertEqual((g["dm"], g["dw"], g["z"], g["quality"]), (38.5, 8.1, 11, "estimated"))

    def test_is_roller(self):
        self.assertTrue(B.is_roller("Zylinderrollenlager"))
        self.assertTrue(B.is_roller("tapered roller"))
        self.assertFalse(B.is_roller("Deep groove ball"))


def _g(r):
    g = r["geometry"]
    return dict(z=g["z"], dw=g["dw"], dm=g["dm"], alpha_deg=g["alpha"])


class FaultFrequencies(unittest.TestCase):
    def test_cwru_published_factors(self):
        # CWRU bearing data centre lists 6205-2RS: BPFI 5.4152, BPFO 3.5848, FTF 0.39828, BSF 4.7135 (= 2 x ball spin)
        o = B.fault_orders(9, 0.3126 * 25.4, 1.537 * 25.4, 0)
        self.assertAlmostEqual(o["BPFI"], 5.4152, 3)
        self.assertAlmostEqual(o["BPFO"], 3.5848, 3)
        self.assertAlmostEqual(o["FTF"], 0.39828, 4)
        self.assertAlmostEqual(2 * o["BSF"], 4.7135, 3)

    def test_cwru_6203_published_factors(self):
        # CWRU fan end 6203-2RS: BPFI 4.9469, BPFO 3.0530, FTF 0.3817, rolling element 3.9874 (= 2 x BSF)
        o = B.fault_orders(8, 0.2656 * 25.4, 1.122 * 25.4, 0)
        self.assertAlmostEqual(o["BPFI"], 4.9469, 3)
        self.assertAlmostEqual(o["BPFO"], 3.0530, 3)
        self.assertAlmostEqual(o["FTF"], 0.3817, 3)
        self.assertAlmostEqual(2 * o["BSF"], 3.9874, 3)

    def test_ims_published_hz(self):
        # NASA IMS readme: at 2000 rpm BPFO 236.4, BPFI 296.9, BSF 139.9, FTF 14.8 Hz
        f = B.fault_frequencies(16, 0.331 * 25.4, 2.815 * 25.4, 15.17, 2000, 3)
        self.assertAlmostEqual(f["BPFO"]["hz"], 236.4, 1)
        self.assertAlmostEqual(f["BPFI"]["hz"], 296.9, 1)
        self.assertAlmostEqual(f["BSF"]["hz"], 139.9, 1)
        self.assertAlmostEqual(f["FTF"]["hz"], 14.8, 1)
        self.assertAlmostEqual(f["BPFO"]["lo"], 0.97 * f["BPFO"]["hz"], 9)
        self.assertAlmostEqual(f["BPFO"]["hi"], 1.03 * f["BPFO"]["hz"], 9)

    def test_bad_inputs(self):
        with self.assertRaises(ValueError):
            B.fault_orders(9, 40, 39, 0)
        with self.assertRaises(ValueError):
            B.fault_frequencies(9, 7.94, 39.04, 0, 1800, 60)

    def test_examples_consistent(self):
        for e in B.EXAMPLE_BEARINGS:
            o = B.fault_orders(e["z"], e["dw"], e["dm"], e["alpha"])
            self.assertAlmostEqual(o["BPFO"] + o["BPFI"], e["z"], 9)


class Life(unittest.TestCase):
    def test_l10_hand(self):
        # 14.8^3 = 3241.792 million rev; x 1e6 / (60 x 3000) = 18009.96 h
        self.assertAlmostEqual(B.l10_hours(14.8, 1.0, 3000, False), 3241.792 * 1e6 / 180000, 6)
        # Simbad duty-life test: C 20, P 2, 6000 rpm, ball: 1e6/(60 x 6000) x 10^3
        self.assertAlmostEqual(B.l10_hours(20, 2, 6000, False), 1e6 / 360000 * 1000, 6)
        self.assertAlmostEqual(B.l10_hours(50, 5, 1500, True), 1e6 / 90000 * 10 ** (10 / 3), 6)
        self.assertIsNone(B.l10_hours(14.8, 0, 3000, False))
        self.assertAlmostEqual(B.l10_revolutions(14.8, 1.0, False), 3241.792, 6)

    def test_a1(self):
        self.assertEqual(B.a1_factor(90), 1.0)
        self.assertEqual(B.a1_factor(99), 0.25)
        self.assertEqual(B.a1_factor(99.95), 0.077)
        with self.assertRaises(ValueError):
            B.a1_factor(93)

    def test_nu1(self):
        # hand: 4500 x 3000^-0.5 x 38.5^-0.5 = 4500 / 54.772 / 6.2048 = 13.241
        self.assertAlmostEqual(B.rated_viscosity(3000, 38.5), 13.241, 3)
        # hand: 45000 x 500^-0.83 x 100^-0.5: 500^0.83 = 173.5 -> 25.94
        self.assertAlmostEqual(B.rated_viscosity(500, 100), 45000 / 500 ** 0.83 / 10, 9)
        # the two branches nearly meet at 1000 rpm (14.56 against 14.23)
        self.assertLess(abs(B.rated_viscosity(999.999, 100) / B.rated_viscosity(1000, 100) - 1), 0.03)

    def test_a_iso_hand(self):
        # radial ball, kappa 1, eC 0.5, Cu 0.335, P 1: x = 0.1675; (2.5671 - 1.9987)^0.83 = 0.62566;
        # x^(1/3) = 0.55124; 1 - 0.34489 = 0.65511; ^-9.3 = 51.09; x 0.1 = 5.109
        v, notes = B.a_iso("radial ball", 1.0, 0.5, 0.335, 1.0)
        self.assertAlmostEqual(v, 5.109, 2)
        self.assertEqual(notes, [])
        # no load margin (eC = 0) -> 0.1 for every kappa band
        for k in (0.2, 0.5, 2):
            self.assertAlmostEqual(B.a_iso("radial ball", k, 0.0, 0.335, 1.0)[0], 0.1, 12)
            self.assertAlmostEqual(B.a_iso("radial roller", k, 0.0, 4, 10)[0], 0.1, 12)
        # cap and kappa clamp
        v, notes = B.a_iso("radial ball", 4.0, 1.0, 0.335, 0.2)
        self.assertEqual(v, 50.0)
        self.assertTrue(notes)
        self.assertEqual(B.a_iso("radial ball", 6.0, 0.5, 0.335, 1.0)[0], B.a_iso("radial ball", 4.0, 0.5, 0.335, 1.0)[0])
        self.assertIn("below 0.1", B.a_iso("radial ball", 0.05, 0.5, 0.335, 1.0)[1][0])
        # below kappa 0.1 the ISO 281 calculation is not valid: no value, and no modified life
        self.assertIsNone(B.a_iso("radial ball", 0.05, 0.5, 0.335, 1.0)[0])
        # more viscosity, cleaner oil, lighter load -> higher a_ISO
        self.assertLess(B.a_iso("radial ball", 0.5, 0.5, 0.335, 1)[0], B.a_iso("radial ball", 2, 0.5, 0.335, 1)[0])
        self.assertLess(B.a_iso("radial ball", 1, 0.3, 0.335, 1)[0], B.a_iso("radial ball", 1, 0.8, 0.335, 1)[0])
        # roller hand value: kappa 2, x = 0.5 x 4 / 10 = 0.2; 2^0.071739 = 1.050983; 1.5859 - 1.2348/1.050983 = 0.41100;
        # x^0.4 = 0.525306; 1 - 0.215901 = 0.784099; ^-9.185 = 9.3386; x 0.1 = 0.934
        self.assertAlmostEqual(B.a_iso("radial roller", 2.0, 0.5, 4.0, 10.0)[0], 0.934, 3)

    def test_modified_life(self):
        r = B.modified_life_hours(14.8, 1.0, 3000, False, 99, nu=20, dm=38.5, ec=0.5, cu=0.335)
        self.assertAlmostEqual(r["kappa"], 20 / 13.241, 3)
        self.assertAlmostEqual(r["Lnmh"], 0.25 * r["a_iso"] * r["L10h"], 9)
        r = B.modified_life_hours(14.8, 1.0, 3000, False, 95)
        self.assertEqual(r["a_iso"], 1.0)
        self.assertAlmostEqual(r["Lnmh"], 0.64 * r["L10h"], 9)


class Duty(unittest.TestCase):
    def test_simbad_factor(self):
        # Simbad duty-life scenario: twice the speed and 1.5 x load wears a ball bearing 6.75 x faster
        self.assertAlmostEqual(B.acceleration_factor(12000, 1.5, 6000, 1.0, 3), 6.75, 9)
        self.assertAlmostEqual(B.life_exponent(True), 10 / 3, 12)

    def test_equivalent_load_hand(self):
        # 10 h at 1500 rpm 4 kN, 5 h at 3000 rpm 2 kN, 1 h at 750 rpm 8 kN, p = 3
        # revolutions per minute-hours: 15000, 15000, 750; sum U P^3 = 15000x64 + 15000x8 + 750x512 = 1,464,000
        # P = (1,464,000 / 30,750)^(1/3) = 47.61^(1/3) = 3.6247 kN
        e = B.equivalent_load([(10, 1500, 4.0), (5, 3000, 2.0), (1, 750, 8.0)], 3)
        self.assertAlmostEqual(e["P"], (1464000 / 30750) ** (1 / 3), 9)
        self.assertAlmostEqual(e["P"], 3.6247, 3)
        self.assertAlmostEqual(e["rpm_mean"], 30750 / 16, 9)
        # same life either way: L10 revolutions at P equals the Miner sum of the blocks
        C = 30.0
        blocks = [(10, 1500, 4.0), (5, 3000, 2.0), (1, 750, 8.0)]
        used = sum(h * n * 60 / (B.l10_revolutions(C, P, False) * 1e6) for h, n, P in blocks)
        self.assertAlmostEqual(used, e["revolutions"] / (B.l10_revolutions(C, e["P"], False) * 1e6), 12)
        # reference hours: 10 x 1 + 5 x 2 x (1/2)^3 + 1 x 0.5 x 8 = 10 + 1.25 + 4 = 15.25
        self.assertAlmostEqual(B.equivalent_reference_hours(blocks, 1500, 4.0, 3), 15.25, 12)


class SharedCases(unittest.TestCase):
    def test_all(self):
        c = CASES
        for k in c["normalize"]:
            self.assertEqual(B.normalize_designation(k["name"]), k["out"], k["name"])
        for k in c["factors"]:
            self.assertTrue(close(B.geometry_from_factors(k["bpfo"], k["bpfi"], k["bsf"], k["bore"], k["od"]), k["out"]))
        for k in c["records"]:
            self.assertTrue(close(B.bearing_record(k["row"]), k["out"]))
        for k in c["best_match"]:
            m = B.best_match(k["name"], k["rows"], k["bore"])
            self.assertEqual(m["bearing_id"] if m else None, k["id"])
        for k in c["fault"]:
            self.assertTrue(close(B.fault_frequencies(k["z"], k["dw"], k["dm"], k["alpha"], k["rpm"], k["band"]), k["out"]))
        for k in c["estimate"]:
            self.assertTrue(close(B.estimate_geometry(k["d"], k["D"], k["width"], k["type"], k["alpha"], k["designation"]), k["out"]))
        for k in c["contact_angle"]:
            self.assertEqual(B.contact_angle_from_designation(k["name"]), k["out"])
        for k in c["ratings"]:
            self.assertTrue(close(B.estimate_ratings(k["z"], k["dw"], k["dm"], k["d"], k["D"], k["alpha"], k["type"], k["designation"], k["width"]), k["out"]))
        for k in c["l10"]:
            self.assertTrue(close(B.l10_hours(k["C"], k["P"], k["rpm"], k["roller"]), k["hours"]))
        for k in c["a1"]:
            self.assertEqual(B.a1_factor(k["reliability"]), k["a1"])
        for k in c["nu1"]:
            self.assertTrue(close(B.rated_viscosity(k["rpm"], k["dm"]), k["nu1"]))
        for k in c["a_iso"]:
            v, n = B.a_iso(k["kind"], k["kappa"], k["ec"], k["cu"], k["P"])
            self.assertTrue(close(v, k["a_iso"]) and len(n) == k["notes"], k)
        for k in c["modified"]:
            r = B.modified_life_hours(k["C"], k["P"], k["rpm"], k["roller"], k["reliability"], k["nu"], k["dm"], k["ec"], k["cu"])
            self.assertTrue(close(r["Lnmh"], k["Lnmh"]) and close(r["a_iso"], k["a_iso"]))
        d = c["duty"]
        self.assertTrue(close(B.equivalent_reference_hours(d["blocks"], d["ref"]["rpm"], d["ref"]["load"], d["p"]), d["equivalent_hours"]))
        self.assertTrue(close(B.equivalent_load(d["blocks"], d["p"]), d["equivalent_load"]))


if __name__ == "__main__":
    unittest.main(verbosity=1)
