"""Checks for baseline.py. Run: python -I test_baseline.py"""
import math
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import baseline as B          # noqa: E402
import spectrum as S          # noqa: E402

BANDS = [dict(name="low", lo=10, hi=200), dict(name="high", lo=1000, hi=3000)]


def band(name, rms):
    return dict(name=name, rms=rms)


class Baseline(unittest.TestCase):
    def test_sine_summary_hand_values(self):
        x = S.synth(dict(fs=8192, n=8192, parts=[dict(type="sine", amp=2.0, hz=64.0)]))
        s = B.summarize(x, 8192, BANDS, "commissioning", "2026-11-02")
        self.assertAlmostEqual(s["overall_rms"], 2 / math.sqrt(2), places=9)     # sine RMS = A / sqrt 2
        self.assertAlmostEqual(s["crest"], math.sqrt(2), places=6)               # sine crest = sqrt 2
        self.assertAlmostEqual(s["kurtosis"], 1.5, places=6)                     # sine kurtosis = 3/2
        self.assertAlmostEqual(s["bands"][0]["rms"], 2 / math.sqrt(2), places=6)
        self.assertLess(s["bands"][1]["rms"], 1e-6)

    def test_compare_hand_values(self):
        base = dict(bands=[band("a", 2.0), band("b", 0.05), band("c", 0.4), band("d", 0.0), band("e", 1.0)])
        now = dict(bands=[band("a", 2.2), band("b", 0.21), band("c", 0.19), band("d", 0.01), band("e", 1.0)])
        c = B.compare(base, now)
        r = {x["name"]: x for x in c["rows"]}
        self.assertAlmostEqual(r["b"]["ratio"], 4.2, places=12)
        self.assertAlmostEqual(r["b"]["db"], 12.4650, places=4)        # 20 log10 4.2 by hand: 20 x 0.623249 = 12.4650
        self.assertAlmostEqual(r["c"]["db"], -6.4661, places=4)        # 20 log10 0.475 = 20 x (-0.323306)
        self.assertFalse(r["a"]["changed"])                            # +0.83 dB
        self.assertIsNone(r["d"]["ratio"])
        self.assertTrue(r["d"]["changed"])
        self.assertEqual(r["e"]["direction"], "same")
        self.assertEqual(c["changed"], ["b", "c", "d"])
        self.assertAlmostEqual(c["worst_db"], 12.4650, places=4)
        self.assertEqual(c["summary"], "3 of 5 bands changed by 6 dB or more: b up, c down, d up")

    def test_exactly_6db_counts(self):
        c = B.compare(dict(bands=[band("a", 1.0)]), dict(bands=[band("a", 10 ** (6 / 20))]))
        self.assertTrue(c["rows"][0]["changed"])

    def test_band_mismatch_is_an_error(self):
        with self.assertRaises(ValueError):
            B.compare(dict(bands=[band("a", 1)]), dict(bands=[band("b", 1)]))
        with self.assertRaises(ValueError):
            B.summarize([0.0] * 64, 64, [dict(name="x", lo=1, hi=2), dict(name="x", lo=3, hi=4)])

    def test_trend_csv(self):
        a = dict(label="base", taken_at="2026-11-02", overall_rms=1.0 / 3, crest=None, kurtosis=3.0, bands=[band("low", 0.000012345678)])
        b = dict(label='say "hi", =1', taken_at="2026-12-02", overall_rms=2.0, crest=4.5, kurtosis=1e-7, bands=[band("low", 1e21)])
        self.assertEqual(B.trend_csv([a, b]),
                         "taken_at,label,overall_rms,crest,kurtosis,low\n"
                         "2026-11-02,base,0.333333,,3,0.0000123457\n"
                         '2026-12-02,"say ""hi"", =1",2,4.5,1e-7,1e+21\n')
        self.assertEqual(B._cell("=SUM(A1)"), "'=SUM(A1)")
        self.assertEqual(B._fmt(1234565), "1234570")              # tie goes up, as (1234565).toPrecision(6) in JavaScript
        self.assertEqual(B._fmt(-1234565), "-1234570")
        self.assertEqual(B._fmt(0.1 + 0.2), "0.3")
        with self.assertRaises(ValueError):
            B.trend_csv([a, dict(b, bands=[band("other", 1)])])


if __name__ == "__main__":
    unittest.main(verbosity=1)
