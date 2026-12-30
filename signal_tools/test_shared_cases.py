"""Recomputes docs/shared-cases/signal.json with signal_tools. PlantPulse runs the same file in
src/monitoring/signal-cases.test.ts. Run: python -I test_shared_cases.py"""
import json
import math
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import spectrum as S          # noqa: E402
import baseline as B          # noqa: E402
import provenance as P        # noqa: E402
import evidence as E          # noqa: E402

DOC = json.loads((HERE.parent / "docs" / "shared-cases" / "signal.json").read_text(encoding="utf-8"))
REL = 1e-6


def close(a, b, scale=0.0):
    if a is None or b is None:
        return a is b
    return abs(a - b) <= REL * abs(b) + 1e-12 * scale


class Signals(unittest.TestCase):
    def test_signals(self):
        for c in DOC["signals"]:
            e = c["expected"]
            x = S.synth(c)
            s = S.amplitude_spectrum(x, c["fs"], c["window"])
            peak = max(s["amp"])
            self.assertEqual(s["nfft"], e["nfft"])
            self.assertTrue(close(s["amp"][e["peak_bin"]], e["peak_amp"]), c["name"])
            a0 = e["numpy"]["from_bin"]
            for i, v in enumerate(e["numpy"]["amp"]):
                self.assertTrue(close(s["amp"][a0 + i], v, peak), (c["name"], a0 + i))
            sm = B.summarize(x, c["fs"], c["bands"], c["name"], "", c["window"])
            for k, v in e["summary"].items():
                self.assertTrue(close(sm[k], v), (c["name"], k))
            for got, want in zip(sm["bands"], e["bands"]):
                self.assertTrue(close(got["rms"], want["rms"]), (c["name"], want["name"]))
            h = c.get("hand", {})
            if "amplitude" in h:
                self.assertLess(abs(e["peak_amp"] - h["amplitude"]) / h["amplitude"], 0.01)
            if "band_rms" in h:
                self.assertLess(abs(e["bands"][0]["rms"] - h["band_rms"]) / h["band_rms"], 0.01)
            if "envelope" in c:
                es = S.envelope_spectrum(x, c["fs"], c["envelope"]["lo"], c["envelope"]["hi"])
                self.assertTrue(close(es["amp"][e["envelope"]["peak_bin"]], e["envelope"]["peak_amp"]))
                if "envelope_amplitude" in h:
                    self.assertAlmostEqual(e["envelope"]["peak_amp"], h["envelope_amplitude"], places=6)
                if "marks" in c:
                    m = c["marks"]
                    got = S.fault_marks(es, m["targets"], m["tol_pct"], m["floor_pct"], m["min_ratio"])
                    for g, w in zip(got, e["marks"]):
                        self.assertEqual(g["matched"], w["matched"])
                        for k in ("found_hz", "amplitude", "floor", "ratio"):
                            self.assertTrue(close(g[k], w[k]), (w["name"], k))
                    self.assertEqual([g["name"] for g in got if g["matched"]], h["matched"])


class Rest(unittest.TestCase):
    def test_baseline(self):
        b = DOC["baseline"]
        c = B.compare(b["base"], b["now"], b["change_db"])
        self.assertEqual(c["changed"], b["expected"]["changed"])
        self.assertEqual(c["summary"], b["expected"]["summary"])
        for g, w in zip(c["rows"], b["expected"]["rows"]):
            self.assertTrue(close(g["db"], w["db"]) and close(g["ratio"], w["ratio"]), w["name"])
        r = {x["name"]: x for x in c["rows"]}
        self.assertAlmostEqual(r["bearing"]["db"], b["hand"]["bearing_db"], places=4)
        self.assertAlmostEqual(r["high"]["db"], b["hand"]["high_db"], places=4)
        self.assertEqual(B.trend_csv([b["base"], b["now"]]), b["csv"])

    def test_provenance(self):
        for c in DOC["provenance"]["cases"]:
            w = c["expected"]
            if "basis" in w:
                fake = P.derive(w["name"], lambda *a: None, c["inputs"])
                self.assertEqual((fake["tag"], fake["weakest"], fake.get("date")), (w["tag"], w["weakest"], w.get("date")))
                self.assertEqual(P.summary_line(fake), c["line"])
            else:
                self.assertEqual(P.summary_line(w), c["line"])
        self.assertEqual(list(P.TAGS), DOC["provenance"]["tags"])

    def test_evidence(self):
        for h in DOC["evidence"]["hashes"]:
            self.assertEqual(E.canonical(h["value"]), h["canonical"])
            self.assertEqual(E.sha256_hex(h["canonical"]), h["sha256"])
        b = DOC["evidence"]["build"]
        ev = E.seal(E.build_evidence(**b["inputs"]))
        self.assertEqual(ev["sha256"], b["sha256"])
        self.assertTrue(E.verify(b["sealed"])["ok"])
        p = DOC["evidence"]["photo"]
        self.assertEqual(E.sha256_hex(p["bytes_utf8"]), p["sha256"])


if __name__ == "__main__":
    unittest.main(verbosity=1)
