"""Checks for evidence.py. Run: python -I test_evidence.py"""
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import evidence as E          # noqa: E402

BASE = dict(label="base", taken_at="2026-11-02", overall_rms=1.0, crest=3.0, kurtosis=3.0, bands=[dict(name="b", rms=0.05)])
NOW = dict(label="now", taken_at="2026-12-02", overall_rms=1.1, crest=4.0, kurtosis=5.0, bands=[dict(name="b", rms=0.21)])


def case(**kw):
    a = dict(case_id="C-1", machine="P-101A", created_at="2026-12-30T09:00:00Z",
             decision=dict(status="Warning", diagnosis="outer race <BPFO> & sidebands"), readings=[NOW], baseline=BASE,
             thresholds=dict(change_db=6.0), edge_messages=[dict(machine="P-101A", point="DE-H", seq=42)],
             photos=[E.photo_entry("p.jpg", b"x")])
    a.update(kw)
    return E.build_evidence(**a)


class Canonical(unittest.TestCase):
    def test_numbers_as_javascript_writes_them(self):
        # expected strings are what node prints for String(x), checked by hand against ECMA-262 Number::toString
        for v, s in ((1.0, "1"), (0.1, "0.1"), (1e-7, "1e-7"), (0.000001, "0.000001"), (1e21, "1e+21"), (1e20, "100000000000000000000"),
                     (-0.0, "0"), (-2.5, "-2.5"), (123.456, "123.456"), (5e-324, "5e-324"), (1.5e16, "15000000000000000"),
                     (1.7976931348623157e308, "1.7976931348623157e+308"), (0.1 + 0.2, "0.30000000000000004"), (3, "3")):
            self.assertEqual(E.es_number(v), s, v)
        with self.assertRaises(ValueError):
            E.es_number(float("nan"))
        with self.assertRaises(ValueError):
            E.canonical({"a": float("inf")})

    def test_key_order_and_escaping(self):
        self.assertEqual(E.canonical({"b": 1, "a": [True, None, "x\"\n\u0001"]}), '{"a":[true,null,"x\\"\\n\\u0001"],"b":1}')
        # UTF-16 order: U+1D11E (surrogates D834 DD1E) sorts before U+FF5E, the other way round from code points
        self.assertEqual(E.canonical({"～": 1, "\U0001D11E": 2}), '{"\U0001D11E":2,"～":1}')
        with self.assertRaises(ValueError):
            E.canonical({1: 2})
        with self.assertRaises(ValueError):
            E.canonical(2 ** 60)

    def test_sha256_known_value(self):
        # FIPS 180-2, appendix B.1: sha256("abc")
        self.assertEqual(E.sha256_hex("abc"), "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad")


class Evidence(unittest.TestCase):
    def test_seal_and_verify(self):
        ev = E.seal(case())
        self.assertTrue(E.verify(ev)["ok"])
        self.assertEqual(ev["comparison"]["changed"], ["b"])
        bad = dict(ev, decision=dict(ev["decision"], status="Normal"))
        self.assertFalse(E.verify(bad)["ok"])
        self.assertEqual(E.seal(ev)["sha256"], ev["sha256"])             # sealing again gives the same hash

    def test_hash_does_not_depend_on_key_order(self):
        ev = case()
        rev = dict(reversed(list(ev.items())))
        self.assertEqual(E.seal(ev)["sha256"], E.seal(rev)["sha256"])

    def test_checks(self):
        with self.assertRaises(ValueError):
            case(edge_messages=[dict(machine="P", point="x", seq=0)])
        with self.assertRaises(ValueError):
            case(photos=[dict(name="p.jpg", sha256="ABC")])
        with self.assertRaises(ValueError):
            case(decision=dict())
        with self.assertRaises(ValueError):
            case(thresholds=dict(x=float("nan")))

    def test_reports(self):
        ev = E.seal(case(decision=dict(status="Warning", diagnosis="a | b <script>")))
        md = E.report_markdown(ev)
        self.assertIn("&lt;script&gt;", md)
        self.assertNotIn("<script>", md)
        self.assertIn("a \\| b", md)
        self.assertIn(ev["sha256"], md)
        self.assertIn("| b | 0.05 | 0.21 | 4.2 | 12.5 | yes |", md)
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "case.pdf"
            E.report_pdf(ev, p)
            self.assertEqual(p.read_bytes()[:5], b"%PDF-")


if __name__ == "__main__":
    unittest.main(verbosity=1)
