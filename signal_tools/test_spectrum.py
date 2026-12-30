"""Checks for spectrum.py. Run: python -I test_spectrum.py"""
import math
import sys
import unittest
from pathlib import Path

import numpy as np
from scipy import signal as sps

sys.path.insert(0, str(Path(__file__).resolve().parent))
import spectrum as S          # noqa: E402

BPFO, BPFI, SHAFT = 149.8354, 243.4979, 49.1667


def sine(fs, n, amp, hz, phase=0.0):
    return S.synth(dict(fs=fs, n=n, parts=[dict(type="sine", amp=amp, hz=hz, phase=phase)]))


class Spectrum(unittest.TestCase):
    def test_sine_on_bin_reads_back(self):
        s = S.amplitude_spectrum(sine(8192, 8192, 2.5, 100.0, 0.3), 8192)
        k = int(np.argmax(s["amp"]))
        self.assertEqual(s["freq"][k], 100.0)
        self.assertLess(abs(s["amp"][k] - 2.5) / 2.5, 0.01)             # task: within 1 %
        self.assertAlmostEqual(s["amp"][k], 2.5, places=9)               # on a bin Hann is exact

    def test_flattop_reads_any_frequency_within_1pct(self):
        for hz in (123.4, 200.5, 777.77):
            s = S.amplitude_spectrum(sine(8192, 8192, 1.7, hz), 8192, "flattop")
            self.assertLess(abs(max(s["amp"]) - 1.7) / 1.7, 0.01, hz)

    def test_hann_half_bin_loss_matches_heinzel(self):
        # Heinzel et al. (2002), Table 2, Hanning flatness -1.4236 dB: a sine half a bin off reads 10^(-1.4236/20) = 0.84883
        s = S.amplitude_spectrum(sine(8192, 8192, 1.0, 100.5), 8192)
        self.assertAlmostEqual(max(s["amp"]), 10 ** (-1.4236 / 20), delta=1e-4)

    def test_against_numpy_and_scipy_windows(self):
        x = np.array(S.synth(dict(fs=1000, n=1000, parts=[dict(type="sine", amp=1.0, hz=50.0), dict(type="noise", amp=0.2, seed=11)])))
        for name, w in (("hann", sps.windows.hann(1000, sym=False)), ("flattop", sps.windows.flattop(1000, sym=False))):
            s = S.amplitude_spectrum(x, 1000, name)
            X = np.fft.rfft((x - x.mean()) * w, 1024)
            ref = 2 * np.abs(X) / w.sum()
            ref[0] /= 2
            ref[-1] /= 2
            self.assertEqual(s["nfft"], 1024)
            np.testing.assert_allclose(s["amp"], ref, rtol=1e-9, atol=1e-15)

    def test_band_rms_against_scipy_periodogram(self):
        x = S.synth(dict(fs=4096, n=4096, parts=[dict(type="sine", amp=1.0, hz=60.0), dict(type="sine", amp=0.4, hz=310.0),
                                                 dict(type="noise", amp=0.3, seed=3)]))
        s = S.amplitude_spectrum(x, 4096)
        f, p = sps.periodogram(x, 4096, window=("hann"), detrend="constant", scaling="density")   # scipy uses periodic Hann here
        df = f[1] - f[0]
        for lo, hi in ((0, 2048), (40, 80), (300, 320)):
            ref = math.sqrt(sum(pp * df for ff, pp in zip(f, p) if lo <= ff <= hi))
            self.assertAlmostEqual(S.band_rms(s, lo, hi), ref, delta=1e-12 + 1e-9 * ref)

    def test_band_rms_rect_window_equals_time_rms(self):
        x = np.array(S.synth(dict(fs=2048, n=2048, parts=[dict(type="noise", amp=1.0, seed=5), dict(type="sine", amp=0.7, hz=33.0)])))
        s = S.amplitude_spectrum(x, 2048, "rect")
        self.assertAlmostEqual(S.band_rms(s, 0, 1024), float(np.std(x)), places=12)   # Parseval

    def test_sine_band_rms_and_velocity(self):
        s = S.amplitude_spectrum(sine(8192, 8192, 2.5, 100.0), 8192)
        self.assertAlmostEqual(S.band_rms(s, 50, 150), 2.5 / math.sqrt(2), places=6)
        # 2.5 m/s^2 peak at 100 Hz -> velocity peak 2.5 / (2 pi 100) m/s -> RMS 2.8135 mm/s. The Hann window spreads the
        # line over bins 99..101, which are divided by 2 pi 99 and 2 pi 101, so the result is 5e-5 high; allow 1e-4.
        v = 2.5 / (2 * math.pi * 100) / math.sqrt(2) * 1000
        self.assertLess(abs(S.band_rms(s, 10, 1000, integrate=True, scale=1000) - v) / v, 1e-4)
        self.assertLess(S.band_rms(s, 200, 300), 1e-6)

    def test_bad_inputs(self):
        with self.assertRaises(ValueError):
            S.amplitude_spectrum([1, 2, 3], 100)
        with self.assertRaises(ValueError):
            S.amplitude_spectrum([0.0] * 7 + [float("nan")] * 2, 100)
        with self.assertRaises(ValueError):
            S.amplitude_spectrum([0.0] * 16, 0)
        with self.assertRaises(ValueError):
            S.band_rms(S.amplitude_spectrum([0.0] * 16, 10), 5, 2)
        with self.assertRaises(ValueError):
            S.window("hamming", 8)


class Envelope(unittest.TestCase):
    def test_am_depth_reads_back(self):
        x = S.synth(dict(fs=8192, n=8192, parts=[dict(type="am", amp=1.0, depth=0.5, mod_hz=64.0, carrier_hz=2048.0)]))
        e = S.envelope_spectrum(x, 8192, 1500, 2600)
        self.assertAlmostEqual(e["amp"][64], 0.5, places=9)
        self.assertLess(e["amp"][128], 1e-9)

    def test_envelope_against_scipy_hilbert(self):
        x = np.array(S.synth(dict(fs=4096, n=4096, parts=[dict(type="am", amp=1.0, depth=0.3, mod_hz=20.0, carrier_hz=1000.0),
                                                          dict(type="noise", amp=0.5, seed=9)])))
        X = np.fft.fft(x - x.mean())
        f = np.abs(np.fft.fftfreq(4096, 1 / 4096))
        X[(f < 800) | (f > 1200)] = 0
        X[2048] = 0
        bp = np.real(np.fft.ifft(X))
        ref = np.abs(sps.hilbert(bp))
        np.testing.assert_allclose(S.envelope(x, 4096, 800, 1200), ref, rtol=1e-9, atol=1e-12)

    def test_bpfo_shows_in_envelope(self):
        c = dict(fs=16384, n=16384, parts=[dict(type="impulses", amp=1.0, rate_hz=BPFO, ring_hz=3000.0, tau=0.0008, depth=0.4, mod_hz=SHAFT),
                                           dict(type="sine", amp=0.3, hz=SHAFT), dict(type="noise", amp=0.6, seed=7)])
        x = S.synth(c)
        targets = S.harmonics("BPFO", BPFO, 3) + [dict(name="BPFI x1", hz=BPFI)]
        env = S.fault_marks(S.envelope_spectrum(x, 16384, 2000, 4000), targets)
        raw = S.fault_marks(S.amplitude_spectrum(x, 16384), targets)
        self.assertEqual([m["matched"] for m in env], [True, True, True, False])
        self.assertTrue(all(abs(m["offset_pct"]) < 0.5 for m in env[:3]))
        self.assertGreater(env[0]["ratio"], 3 * raw[0]["ratio"])        # the envelope lifts BPFO well above the raw spectrum

    def test_marks_edge_cases(self):
        s = S.amplitude_spectrum(sine(1024, 1024, 1.0, 100.0), 1024)
        m = S.fault_marks(s, [dict(name="x", hz=100.0), dict(name="far", hz=5000.0)])
        self.assertTrue(m[0]["matched"])
        self.assertEqual(m[0]["found_hz"], 100.0)
        self.assertFalse(m[1]["matched"])
        self.assertIsNone(m[1]["amplitude"])
        with self.assertRaises(ValueError):
            S.fault_marks(s, [dict(name="bad", hz=0)])
        self.assertEqual(S.harmonics("BPFO", 10.0, 2), [dict(name="BPFO x1", hz=10.0), dict(name="BPFO x2", hz=20.0)])
        self.assertEqual(S.median([3, 1, 2]), 2)
        self.assertEqual(S.median([4, 1, 2, 3]), 2.5)


class Parse(unittest.TestCase):
    def test_plain_column(self):
        r = S.parse_column("1\n2.5\n-3e-1\n\n# note\n")
        self.assertEqual(r["values"], [1.0, 2.5, -0.3])
        self.assertIsNone(r["fs"])

    def test_german_excel_with_header_and_time(self):
        r = S.parse_column("Zeit;Beschleunigung\n0,000;0,5\n0,001;-0,25\n0,002;1,0\n0,003;oops\n")
        self.assertTrue(r["decimal_comma"])
        self.assertEqual(r["column"], 1)
        self.assertAlmostEqual(r["fs"], 1000.0, places=6)
        self.assertEqual(r["values"], [0.5, -0.25, 1.0])
        self.assertEqual(r["skipped"], 2)                         # the header and 'oops'

    def test_csv_column_choice_and_spaces(self):
        r = S.parse_column("a,b,c\n1,2,3\n4,5,6\n7,8,9\n", column=2)
        self.assertEqual(r["values"], [3.0, 6.0, 9.0])
        r = S.parse_column("0.1  5\n0.3 6\n0.2 7\n")              # first column does not rise evenly -> not time
        self.assertEqual((r["column"], r["values"]), (0, [0.1, 0.3, 0.2]))


if __name__ == "__main__":
    unittest.main(verbosity=1)
