"""Fatigue: ASTM rainflow example, hand values, Dirlik checks, non-Gaussian correction against simulation,
segments, bootstrap, live tracker, shared cases. Run: python -I test_fatigue.py  (about 10 s)"""
import json
import math
import sys
import unittest
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import fatigue as F                        # noqa: E402
from signals_for_tests import make_series, make_signal   # noqa: E402
from test_bearings import close            # noqa: E402

CASES = json.loads((HERE.parent / "docs" / "shared-cases" / "fatigue.json").read_text(encoding="utf-8"))


def gaussian(n, fs, lo, hi, seed):
    """Unit-variance Gaussian signal with a flat spectrum between lo and hi Hz (numpy generator, test only)."""
    rng = np.random.default_rng(seed)
    X = np.fft.rfft(rng.standard_normal(n))
    f = np.fft.rfftfreq(n, 1 / fs)
    X[(f < lo) | (f > hi)] = 0
    u = np.fft.irfft(X, n)
    return u / u.std()


def hermite(u, skew, kurt):
    h3, h4, k = F.hermite_coefficients(skew, kurt)
    return k * (u + h3 * (u ** 2 - 1) + h4 * (u ** 3 - 3 * u))


class Rainflow(unittest.TestCase):
    def test_astm_example(self):
        # ASTM E1049-85 fig. 6 series -2 1 -3 5 -1 3 -4 4 -2: ranges 3 (0.5), 4 (1.5), 6 (0.5), 8 (1.0), 9 (0.5)
        got = {}
        for r, _, n in F.rainflow([-2, 1, -3, 5, -1, 3, -4, 4, -2]):
            got[r] = got.get(r, 0) + n
        self.assertEqual(got, {3: 0.5, 4: 1.5, 6: 0.5, 8: 1.0, 9: 0.5})

    def test_astm_example_published_table(self):
        # the same sequence in MathWorks' rainflow documentation (cites ASTM E1049-85(2017)): count, range, mean
        published = sorted([(3, -0.5, 0.5), (4, -1, 0.5), (4, 1, 1.0), (8, 1, 0.5), (9, 0.5, 0.5), (8, 0, 0.5), (6, 1, 0.5)])
        self.assertEqual(sorted(F.rainflow([-2, 1, -3, 5, -1, 3, -4, 4, -2])), published)

    def test_tie_closes_cycle(self):
        # four-point rule with equal ranges: 0 2 0 2 closes the inner 2..0 as a full cycle (inner <= both neighbours)
        self.assertEqual(F.rainflow([0, 2, 0, 2]), [(2.0, 1.0, 1.0), (2.0, 1.0, 0.5)])

    def test_turning_points(self):
        self.assertEqual(F.turning_points([0, 1, 1, 2, 1, 1, 0, 3]), [0, 2, 0, 3])
        self.assertEqual(F.turning_points([5, 5, 5]), [5])

    def test_against_three_point_count(self):
        """The four-point method gives the same cycles as the ASTM three-point method (independent
        implementation from the thesis study, scripts/fatigue_methods.py, repeated here in short form)."""
        def three_point(x):
            out, st = [], []
            for p in F.turning_points(x):
                st.append(p)
                while len(st) >= 3:
                    X, Y = abs(st[-1] - st[-2]), abs(st[-2] - st[-3])
                    if X < Y:
                        break
                    if len(st) == 3:
                        out.append((Y, 0.5))
                        st.pop(0)
                    else:
                        out.append((Y, 1.0))
                        last = st.pop()
                        st.pop()
                        st.pop()
                        st.append(last)
            return out + [(abs(b - a), 0.5) for a, b in zip(st[:-1], st[1:])]
        x = make_signal(dict(seed=3, n=5000, fs=1000, sines=[[1, 20, 0], [0.6, 97, 0.4]], noise=0.8))
        for m in (3, 5, 8):
            d4 = F.miner(F.rainflow(x), F.SNCurve(m))
            d3 = sum(n * (r / 2) ** m for r, n in three_point(x))
            self.assertAlmostEqual(d4 / d3, 1.0, 9)

    def test_miner_hand(self):
        # S-N: N = 1e6 (100/Sa)^5. Cycles: range 200 (Sa 100) once -> 1e-6; range 400 (Sa 200) half -> 0.5 / 31250
        sn = F.SNCurve(5, 100, 1e6)
        D = F.miner([(200, 0, 1.0), (400, 0, 0.5)], sn)
        self.assertAlmostEqual(D, 1e-6 + 0.5 / (1e6 / 32), 15)
        # gain 2 doubles the stress: damage x 2^5
        self.assertAlmostEqual(F.miner([(100, 0, 1.0)], sn, gain=2.0), F.miner([(200, 0, 1.0)], sn), 15)


class SNAndMeanStress(unittest.TestCase):
    def test_knee(self):
        sn = F.SNCurve(5, 200, 2e6, n_knee=1e7)
        # knee amplitude: 200 x (2e6/1e7)^(1/5) = 200 x 0.72478 = 144.96
        self.assertAlmostEqual(sn.sa_knee, 200 * 0.2 ** 0.2, 9)
        self.assertAlmostEqual(sn.cycles(100 * 2), 2e6, 6)
        self.assertTrue(math.isinf(sn.cycles(100)))
        sn2 = F.SNCurve(5, 200, 2e6, n_knee=1e7, m2=9)
        self.assertAlmostEqual(sn2.cycles(sn2.sa_knee * 0.5), 1e7 * 2 ** 9, 0)

    def test_goodman_gerber_hand(self):
        self.assertAlmostEqual(F.goodman(100, 150, 600), 100 / 0.75, 12)
        self.assertAlmostEqual(F.gerber(100, 150, 600), 100 / (1 - 0.0625), 12)
        self.assertEqual(F.goodman(100, -100, 600), 100)
        self.assertTrue(math.isinf(F.goodman(100, 600, 600)))
        self.assertLess(F.gerber(100, 300, 600), F.goodman(100, 300, 600))


class Spectral(unittest.TestCase):
    f = list(range(0, 501))
    G = [(1.0 if 40 <= v <= 60 else 0.0) + (0.2 if 200 <= v <= 260 else 0.0) for v in range(0, 501)]

    def test_moments_hand(self):
        # trapezoid on a 1 Hz grid: band 40..60 at 1 -> area 21 (20 plus two half steps); band 200..260 at 0.2 -> 12.2
        p = F.spectral_moments(self.f, self.G)
        self.assertAlmostEqual(p["m0"], 33.2, 9)
        self.assertAlmostEqual(p["nu0"], math.sqrt(p["m2"] / p["m0"]), 12)

    def test_dirlik_pdf_and_closed_form(self):
        p = F.spectral_moments(self.f, self.G)
        S = np.linspace(0, 60 * math.sqrt(p["m0"]), 200001)
        y = F.dirlik_pdf(S, p)
        self.assertAlmostEqual(float(np.sum((y[1:] + y[:-1]) * np.diff(S)) / 2), 1.0, 6)
        for m in (3, 5, 8):
            closed = F.damage_dirlik(p, F.SNCurve(m, 10, 1e6), 3600)
            numeric = F.damage_dirlik(p, F.SNCurve(m, 10, 1e6, n_knee=1e30, m2=m), 3600)
            self.assertAlmostEqual(numeric / closed, 1.0, 5)

    def test_narrow_band_limit(self):
        # one narrow band: Dirlik and the Rayleigh (narrow band) formula agree within a few %
        f = np.arange(0, 400, 0.5)
        G = np.where((f >= 99) & (f <= 101), 1.0, 0.0)
        p = F.spectral_moments(f, G)
        sn = F.SNCurve(4)
        self.assertAlmostEqual(F.damage_dirlik(p, sn, 100) / F.damage_narrowband(p, sn, 100), 1.0, 1)

    def test_dirlik_against_rainflow_gaussian(self):
        # literature and the thesis check: Dirlik within about 10-20 % of rainflow on Gaussian signals
        fs, n = 2048, 2 ** 15
        u = gaussian(n, fs, 20, 400, 1)
        f, G = F.welch_psd(u, fs, 1024)
        p = F.spectral_moments(f, G)
        for m in (3, 5):
            sn = F.SNCurve(m)
            r = F.damage_dirlik(p, sn, n / fs) / F.miner(F.rainflow(u), sn)
            self.assertLess(abs(r - 1), 0.15, (m, r))

    def test_welch_scipy(self):
        try:
            from scipy.signal import welch
        except ImportError:
            self.skipTest("scipy not installed")
        x = make_signal(dict(seed=4, n=3000, fs=500, sines=[[1, 30, 0]], noise=0.5))
        f1, G1 = F.welch_psd(x, 500, 256)
        f2, G2 = welch(np.asarray(x), 500, nperseg=256)
        self.assertLess(float(np.max(np.abs(G1 - G2))) / float(np.max(G2)), 1e-12)


class NonGaussian(unittest.TestCase):
    def test_hermite_moments_quadrature(self):
        x, w = np.polynomial.hermite_e.hermegauss(80)
        w = w / w.sum()
        for h3, h4 in [(0, 0.05), (0.1, 0.08), (-0.05, 0.02)]:
            k = 1 / math.sqrt(1 + 2 * h3 * h3 + 6 * h4 * h4)
            y = k * (x + h3 * (x ** 2 - 1) + h4 * (x ** 3 - 3 * x))
            a3, a4 = F.hermite_moments(h3, h4)
            self.assertAlmostEqual(float((w * y * y).sum()), 1.0, 12)
            self.assertAlmostEqual(float((w * y ** 3).sum()), a3, 10)
            self.assertAlmostEqual(float((w * y ** 4).sum()), a4, 10)

    def test_coefficients_match_moments(self):
        for sk, ku in [(0, 4), (0.5, 5), (-0.3, 4.5), (0, 10)]:
            h3, h4, _ = F.hermite_coefficients(sk, ku)
            a3, a4 = F.hermite_moments(h3, h4)
            self.assertAlmostEqual(a3, sk, 9)
            self.assertAlmostEqual(a4, ku, 9)
        self.assertIsNone(F.hermite_coefficients(0, 2.5))
        self.assertEqual(F.nongaussian_lambda(0, 2.5, 5), 1.0)
        with self.assertRaises(ValueError):
            F.hermite_coefficients(3.0, 3.5)          # far too lopsided for the model

    def test_lambda_against_simulation(self):
        """Narrow-band Gaussian signal through the Hermite transform: rainflow damage ratio against the
        Gaussian signal, compared with lambda from the measured skewness and kurtosis."""
        fs, n = 2048, 2 ** 15
        u = gaussian(n, fs, 95, 105, 7)
        for sk, ku in [(0, 4), (0.4, 5)]:
            x = hermite(u, sk, ku)
            st = F.moments_stats(x)
            lam = F.nongaussian_lambda(st["skew"], st["kurt"], 3)
            sim = F.miner(F.rainflow(x), F.SNCurve(3)) / F.miner(F.rainflow(u), F.SNCurve(3))
            self.assertLess(abs(lam / sim - 1), 0.12, (sk, ku, lam, sim))

    def test_correction_improves_dirlik(self):
        """The thesis finding: Dirlik under-predicts on spiky signals; lambda x Dirlik is closer to rainflow."""
        fs, n = 2048, 2 ** 15
        x = hermite(gaussian(n, fs, 20, 400, 2), 0.0, 6.0)
        st = F.moments_stats(x)
        f, G = F.welch_psd(x, fs, 1024)
        p = F.spectral_moments(f, G)
        sn = F.SNCurve(5)
        rf = F.miner(F.rainflow(x), sn)
        d = F.damage_dirlik(p, sn, n / fs)
        lam = F.nongaussian_lambda(st["skew"], st["kurt"], 5)
        self.assertLess(d / rf, 0.5)                           # plain Dirlik far too low
        self.assertLess(abs(math.log(lam * d / rf)), abs(math.log(d / rf)))
        self.assertEqual(F.choose_method(st["skew"], st["kurt"]), "rainflow")
        self.assertEqual(F.choose_method(0.1, 3.1), "dirlik")
        self.assertEqual(F.choose_method(0.8, 3.0), "rainflow")


class TransferAndSegments(unittest.TestCase):
    def test_stress_psd(self):
        f = np.arange(0, 101.0)
        G = np.ones_like(f)
        Gs, dropped = F.stress_psd(f, G, [10.0, 50.0], [2.0, 2.0])
        self.assertEqual(float(Gs[30]), 4.0)
        self.assertEqual(float(Gs[80]), 0.0)
        self.assertAlmostEqual(dropped, 1 - 41 / 100, 12)    # trapezoid: 40 inside plus two half steps at the edges

    def test_stress_series_constant_gain(self):
        x = make_signal(dict(seed=1, n=1024, fs=1024, sines=[[1, 50, 0]], noise=0.1))
        y = F.stress_series(x, 1024, [0.0, 512.0], [3.0, 3.0])
        self.assertLess(float(np.max(np.abs(y - 3 * np.asarray(x)))), 1e-9)

    def test_segments_found(self):
        parts = [dict(seed=1, n=4096, fs=1024, sines=[[1, 50, 0]], noise=0.2),
                 dict(seed=2, n=4096, fs=1024, sines=[[3, 50, 0]], noise=0.6)]
        x = make_series(parts)
        self.assertEqual(F.segment_signal(x, 1024), [(0, 4096), (4096, 8192)])
        r = F.damage_by_segments(x, 1024, F.SNCurve(3))
        self.assertAlmostEqual(r["total"], sum(s["damage"] for s in r["segments"]), 12)
        self.assertEqual(r["label"], F.RELATIVE_LABEL)
        self.assertEqual(F.damage_by_segments(x, 1024, F.SNCurve(3), gain=10.0)["label"], F.STRESS_LABEL)
        # the louder piece (3x amplitude) does about 3^3 = 27x the damage at m = 3
        ratio = r["segments"][1]["damage"] / r["segments"][0]["damage"]
        self.assertTrue(20 < ratio < 35, ratio)

    def test_damage_range(self):
        q = F.damage_range([2.0, 2.0, 2.0], [1.0, 1.0, 1.0], 0.0, 200, 1)
        self.assertTrue(all(abs(v - 6.0) < 1e-12 for v in q.values()))
        q = F.damage_range([1.0, 5.0, 2.0, 8.0], [1.0, 1.0, 1.0, 1.0], 0.3, 2000, 1, horizon=3600)
        self.assertLess(q[0.05], q[0.5])
        self.assertLess(q[0.5], q[0.95])
        self.assertTrue(3600 * 1.0 < q[0.5] < 3600 * 8.0)
        with self.assertRaises(ValueError):
            F.damage_range([1.0], [1.0], 0, 20001)


class Live(unittest.TestCase):
    def test_tracker_equals_batch(self):
        x = make_signal(dict(seed=8, n=6000, fs=1000, sines=[[1, 13, 0], [0.5, 71, 0]], noise=0.4))
        sn = F.SNCurve(4, 50, 1e6, 1e7, 7)
        batch = F.miner(F.rainflow([v * 20 for v in x]), sn)
        for chunk in (1, 97, 6000):
            t = F.FatigueTracker(sn, gain=20.0, design_damage=0.5)
            for k in range(0, len(x), chunk):
                s = t.feed(x[k:k + chunk])
            self.assertAlmostEqual(s["damage"] / batch, 1.0, 12)
            self.assertAlmostEqual(s["used"], s["damage"] / 0.5, 15)
        self.assertEqual(F.FatigueTracker(sn).state()["label"], F.RELATIVE_LABEL)

    def test_tracker_grows(self):
        t = F.FatigueTracker(F.SNCurve(3))
        a = t.feed([0, 1, -1, 1, -1])["damage"]
        b = t.feed([2, -2, 2, -2])["damage"]
        self.assertGreater(b, a)


class SharedCases(unittest.TestCase):
    def test_all(self):
        c = CASES
        r = F.Mulberry32(c["mulberry32"]["seed"])
        self.assertTrue(close([r.random() for _ in range(5)], c["mulberry32"]["random"], 1e-15))
        self.assertTrue(close([r.normal() for _ in range(3)], c["mulberry32"]["normal"], 1e-12))
        self.assertTrue(close([list(x) for x in F.rainflow(c["astm"]["series"])], c["astm"]["cycles"]))
        s = c["signal"]
        x = make_signal(s["spec"])
        rf = F.rainflow(x)
        self.assertEqual(len(rf), s["cycles"])
        self.assertTrue(close(F.miner(rf, F.SNCurve(5)), s["damage_m5"]))
        self.assertTrue(close(F.miner(rf, F.SNCurve(5, 100.0, 1e6), "goodman", 400.0, 50.0), s["damage_goodman"]))
        for k in c["sn"]:
            sn = F.SNCurve(k["m"], k["sa_ref"], k["n_ref"], k["n_knee"], k["m2"])
            self.assertTrue(close([None if math.isinf(sn.cycles(a)) else sn.cycles(a) for a in k["sa"]], k["N"]))
        sp = c["spectral"]
        p = F.spectral_moments(sp["f"], sp["G"])
        self.assertTrue(close(p, sp["moments"]))
        for d in sp["damage"]:
            sn = F.SNCurve(d["m"], d["sa_ref"], d["n_ref"], d["n_knee"], d["m2"])
            self.assertTrue(close(F.damage_dirlik(p, sn, sp["T"]), d["dirlik"]))
        for h in c["hermite"]:
            for m, v in h["lam"].items():
                self.assertTrue(close(F.nongaussian_lambda(h["skew"], h["kurt"], int(m)), v, 1e-8))
        w = c["welch"]
        wf, wG = F.welch_psd(make_signal(w["signal"]), w["signal"]["fs"], w["nperseg"])
        self.assertTrue(close([float(wG[i]) for i in w["idx"]], w["G"]))
        sg = c["segments"]
        series = make_series(sg["parts"])
        segs = F.segment_signal(series, 1024, sg["window_s"], sg["rms_ratio"], sg["kurt_jump"])
        self.assertEqual([list(v) for v in segs], sg["bounds"])
        self.assertTrue(close(F.damage_by_segments(series, 1024, F.SNCurve(5), None, segs)["total"], sg["relative"]["total"]))
        for k in c["damage_range"]:
            q = F.damage_range(k["damages"], k["durations"], k["s"], k["n_boot"], k["seed"], k["horizon"])
            self.assertTrue(close([q[0.05], q[0.5], q[0.95]], [k["q"]["0.05"], k["q"]["0.5"], k["q"]["0.95"]]))


if __name__ == "__main__":
    unittest.main(verbosity=1)
