"""Checks for provenance.py. Run: python -I test_provenance.py"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import provenance as P        # noqa: E402


class Provenance(unittest.TestCase):
    def test_order(self):
        self.assertEqual(P.weakest_tag(["measured", "catalogue"]), "catalogue")
        self.assertEqual(P.weakest_tag(["measured", "user-entered", "catalogue"]), "user-entered")
        self.assertEqual(P.weakest_tag(["estimated", "measured"]), "estimated")
        self.assertEqual(P.weakest_tag(["measured"]), "measured")
        with self.assertRaises(ValueError):
            P.weakest_tag([])
        with self.assertRaises(ValueError):
            P.weakest_tag(["guessed"])

    def test_derive_passes_weakest_and_oldest_date(self):
        rpm = P.sourced("shaft speed", 2950, "measured", "tacho", "2026-12-29")
        d = P.sourced("ball diameter", 0.01905, "catalogue", "catalogue", "2025-03-01")
        D = P.sourced("pitch diameter", 0.08, "catalogue", "catalogue", "2025-03-01")
        n = P.sourced("ball count", 8, "estimated", "estimated from size")
        b = P.derive("BPFO", lambda r, nb, dd, DD: nb * r / 60 / 2 * (1 - dd / DD), [rpm, n, d, D])
        self.assertAlmostEqual(b["value"], 149.8354, places=4)            # PlantPulse bearingFrequencies().bpfo
        self.assertEqual((b["tag"], b["weakest"], b["date"]), ("estimated", "ball count", "2025-03-01"))
        self.assertEqual(P.summary_line(b),
                         "BPFO counts as estimated (weakest input: ball count, estimated; inputs: 1 measured, 2 catalogue, 1 estimated)")
        # a derived value can feed another one
        c = P.derive("BPFO x2", lambda v: 2 * v, [b])
        self.assertEqual(c["tag"], "estimated")

    def test_direct_value_line_and_checks(self):
        v = P.sourced("shaft speed", 2950, "measured", "tacho on the motor", "2026-12-29")
        self.assertEqual(P.summary_line(v), "shaft speed is measured: tacho on the motor, 2026-12-29")
        self.assertEqual(P.summary_line(P.sourced("x", 1, "user-entered", "typed")), "x is user-entered: typed")
        with self.assertRaises(ValueError):
            P.sourced("x", 1, "measured", "  ")
        with self.assertRaises(ValueError):
            P.sourced("x", 1, "guess", "me")
        with self.assertRaises(ValueError):
            P.derive("x", lambda: 1, [])


if __name__ == "__main__":
    unittest.main(verbosity=1)
