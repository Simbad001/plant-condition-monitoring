"""Waveform -> amplitude spectrum, band RMS, envelope spectrum and fault-frequency marks.

Same rules as PlantPulse src/monitoring/spectrum.ts; docs/shared-cases/signal.json checks that both give the same numbers.
Every function takes plain lists or numpy arrays and returns plain Python values, so results can go straight into JSON.
"""
import math
import re

import numpy as np

# Flat-top window coefficients (the same set as scipy.signal.windows.flattop and Matlab flattopwin).
FLATTOP = (0.21557895, 0.41663158, 0.277263158, 0.083578947, 0.006947368)


def next_pow2(n):
    p = 1
    while p < n:
        p *= 2
    return p


def window(name, n):
    """Periodic window of length n (periodic = the one meant for spectra; it repeats cleanly every n samples)."""
    i = np.arange(n)
    x = 2 * math.pi * i / n
    if name == "hann":
        return 0.5 - 0.5 * np.cos(x)
    if name == "flattop":
        a = FLATTOP
        return a[0] - a[1] * np.cos(x) + a[2] * np.cos(2 * x) - a[3] * np.cos(3 * x) + a[4] * np.cos(4 * x)
    if name == "rect":
        return np.ones(n)
    raise ValueError(f"unknown window '{name}' (use hann, flattop or rect)")


def _check(x, fs):
    x = np.asarray(x, dtype=float)
    if x.ndim != 1 or len(x) < 8:
        raise ValueError("need a waveform of at least 8 samples")
    if not np.all(np.isfinite(x)):
        raise ValueError("waveform holds a value that is not a number")
    if not (isinstance(fs, (int, float)) and math.isfinite(fs) and fs > 0):
        raise ValueError("sample rate must be a positive number")
    return x


def amplitude_spectrum(x, fs, win="hann"):
    """One-sided amplitude spectrum.

    amp[k] = 2 |X[k]| / S1 reads a sine of amplitude A as A when the sine sits on bin k (Hann) or anywhere (flat-top).
    ms[k]  = 2 |X[k]|^2 / (nfft * S2) is the mean square that bin k carries; summing ms over a band gives the band RMS
             squared (Parseval). DC and the Nyquist bin are counted once, not twice.
    X = FFT of (x - mean) * w, zero padded to nfft (next power of two); S1 = sum of w, S2 = sum of w squared.
    """
    x = _check(x, fs)
    n = len(x)
    nfft = next_pow2(n)
    w = window(win, n)
    s1, s2 = float(w.sum()), float((w * w).sum())
    X = np.fft.rfft((x - x.mean()) * w, nfft)
    mag = np.abs(X)
    one = np.full(len(X), 2.0)
    one[0] = 1.0
    one[-1] = 1.0                                    # Nyquist bin (nfft is even)
    amp = one * mag / s1
    ms = one * mag * mag / (nfft * s2)
    df = fs / nfft
    return dict(fs=float(fs), n=n, nfft=nfft, df=df, window=win,
                freq=[k * df for k in range(len(X))], amp=amp.tolist(), ms=ms.tolist())


def band_rms(spec, lo, hi, integrate=False, scale=1.0):
    """RMS of the part of the signal between lo and hi Hz (both ends included), from the spectrum.

    integrate=True turns acceleration into velocity: each bin is divided by (2 pi f) before summing, so m/s^2 in gives
    m/s out (scale=1000 then gives mm/s). Bins at 0 Hz are skipped when integrating.
    """
    if not (math.isfinite(lo) and math.isfinite(hi) and 0 <= lo < hi):
        raise ValueError("band needs 0 <= low < high")
    tot = 0.0
    for f, m in zip(spec["freq"], spec["ms"]):
        if f < lo or f > hi:
            continue
        if integrate:
            if f <= 0:
                continue
            m = m / (2 * math.pi * f) ** 2
        tot += m
    return math.sqrt(tot) * scale


def envelope(x, fs, lo, hi):
    """Envelope of the band lo..hi Hz: band-pass and Hilbert transform done together in the frequency domain.

    X = FFT of (x - mean), zero padded to nfft. Keep bins with lo <= f <= hi, double the positive ones (0 < k < nfft/2),
    zero every negative-frequency bin; the inverse FFT is the analytic signal of the band, and its magnitude is the
    envelope. Only the first n samples are returned.
    """
    x = _check(x, fs)
    if not (math.isfinite(lo) and math.isfinite(hi) and 0 <= lo < hi):
        raise ValueError("band needs 0 <= low < high")
    n = len(x)
    nfft = next_pow2(n)
    X = np.fft.fft(x - x.mean(), nfft)
    h = np.zeros(nfft)
    for k in range(nfft // 2 + 1):
        f = k * fs / nfft
        if lo <= f <= hi:
            h[k] = 1.0 if k in (0, nfft // 2) else 2.0
    a = np.fft.ifft(X * h)
    return np.abs(a[:n]).tolist()


def envelope_spectrum(x, fs, lo, hi, win="hann"):
    """Amplitude spectrum of the envelope. A carrier of amplitude A modulated by (1 + m cos(2 pi fm t)) shows A*m at fm."""
    return amplitude_spectrum(envelope(x, fs, lo, hi), fs, win)


def harmonics(name, hz, count):
    """[{name: 'BPFO x1', hz}, {name: 'BPFO x2', hz: 2 hz}, ...]."""
    return [dict(name=f"{name} x{k}", hz=k * hz) for k in range(1, count + 1)]


def median(v):
    s = sorted(v)
    m = len(s)
    if m == 0:
        return None
    return s[m // 2] if m % 2 else (s[m // 2 - 1] + s[m // 2]) / 2


def fault_marks(spec, targets, tol_pct=2.0, floor_pct=10.0, min_ratio=3.0):
    """For each {name, hz}: highest bin within hz +/- tol_pct %, and its ratio to the local noise floor.

    search half-width  = max(tol_pct % of hz, 1 bin)
    floor half-width   = max(floor_pct % of hz, search half-width + 10 bins)
    noise floor        = median amplitude of the bins inside the floor window but outside the search window
    matched            = ratio >= min_ratio (3 = about 9.5 dB above the floor)
    """
    df = spec["df"]
    freq, amp = spec["freq"], spec["amp"]
    out = []
    for t in targets:
        hz = float(t["hz"])
        if not (math.isfinite(hz) and hz > 0):
            raise ValueError(f"mark '{t.get('name')}' needs a positive frequency")
        half = max(hz * tol_pct / 100, df)
        fhalf = max(hz * floor_pct / 100, half + 10 * df)
        best_k, floor_v = None, []
        for k, f in enumerate(freq):
            d = abs(f - hz)
            if d <= half:
                if best_k is None or amp[k] > amp[best_k]:
                    best_k = k
            elif d <= fhalf:
                floor_v.append(amp[k])
        if best_k is None:
            out.append(dict(name=t["name"], hz=hz, found_hz=None, amplitude=None, floor=median(floor_v), ratio=None,
                            matched=False, offset_pct=None))
            continue
        a = amp[best_k]
        fl = median(floor_v)
        ratio = (a / fl) if fl else None
        matched = (ratio >= min_ratio) if ratio is not None else a > 0
        out.append(dict(name=t["name"], hz=hz, found_hz=freq[best_k], amplitude=a, floor=fl, ratio=ratio,
                        matched=bool(matched), offset_pct=(freq[best_k] - hz) / hz * 100))
    return out


# ---------------------------------------------------------------- pasted text / CSV column
_NUM = re.compile(r"^[+-]?(\d+\.?\d*|\.\d+)([eE][+-]?\d+)?$")


def _num(s, dec_comma):
    s = s.strip()
    if dec_comma:
        s = s.replace(",", ".")
    return float(s) if _NUM.match(s) else None


def parse_column(text, column=None):
    """Numbers from a pasted column or CSV.

    Delimiter: ';' if any line has one (then a comma is a decimal comma, as German Excel writes it), else tab, else ',',
    else spaces. Lines that are empty or start with '#' are ignored; other lines without a number in the chosen column
    are skipped and counted. With no column given: if the first column rises in equal steps (within 1 %) and there is a
    second column, the first is taken as time in seconds, fs = 1 / median step, and the values come from the second.
    Returns dict(values, fs (None if unknown), column, skipped, decimal_comma).
    """
    lines = [ln.strip() for ln in str(text).replace("\r\n", "\n").replace("\r", "\n").split("\n")]
    lines = [ln for ln in lines if ln and not ln.startswith("#")]
    if any(";" in ln for ln in lines):
        sep, dec = ";", True
    elif any("\t" in ln for ln in lines):
        sep, dec = "\t", False
    elif any("," in ln for ln in lines):
        sep, dec = ",", False
    else:
        sep, dec = None, False
    rows = [[_num(f, dec) for f in (ln.split(sep) if sep else ln.split())] for ln in lines]
    fs = None
    if column is None:
        column = 0
        two = [r for r in rows if len(r) >= 2 and r[0] is not None and r[1] is not None]
        if len(two) >= 3:
            t = [r[0] for r in two]
            dt = [b - a for a, b in zip(t, t[1:])]
            md = median(dt)
            if md and md > 0 and all(abs(d - md) <= 0.01 * md for d in dt):
                column, fs = 1, 1 / md
    vals, skipped = [], 0
    for r in rows:
        v = r[column] if column < len(r) else None
        if v is None or not math.isfinite(v):
            skipped += 1
        else:
            vals.append(v)
    return dict(values=vals, fs=fs, column=column, skipped=skipped, decimal_comma=dec)


# ---------------------------------------------------------------- synthetic signals (the shared-case formulas)
def lcg_noise(n, amp, seed):
    """Uniform noise in [-amp/2, amp/2) from the generator seed = (1664525 seed + 1013904223) mod 2^32, so Python and
    TypeScript make exactly the same samples."""
    out = []
    s = seed % 2 ** 32
    for _ in range(n):
        s = (1664525 * s + 1013904223) % 2 ** 32
        out.append((s / 4294967296 - 0.5) * amp)
    return out


def synth(case):
    """Builds a waveform from a shared-case definition: fs, n and a list of parts.

    sine:     amp sin(2 pi hz t + phase)
    am:       amp (1 + depth cos(2 pi mod_hz t)) sin(2 pi carrier_hz t)
    impulses: at t_k = k / rate_hz (k = 0, 1, ...) a decaying ring a_k exp(-(t - t_k)/tau) sin(2 pi ring_hz (t - t_k)),
              a_k = amp (1 + depth cos(2 pi mod_hz t_k)), each ring cut off after 10 tau
    noise:    lcg_noise(n, amp, seed)
    """
    fs, n = float(case["fs"]), int(case["n"])
    x = [0.0] * n
    for p in case["parts"]:
        kind = p["type"]
        if kind == "sine":
            for i in range(n):
                x[i] += p["amp"] * math.sin(2 * math.pi * p["hz"] * i / fs + p.get("phase", 0.0))
        elif kind == "am":
            for i in range(n):
                t = i / fs
                x[i] += p["amp"] * (1 + p["depth"] * math.cos(2 * math.pi * p["mod_hz"] * t)) * math.sin(2 * math.pi * p["carrier_hz"] * t)
        elif kind == "impulses":
            k = 0
            while True:
                tk = k / p["rate_hz"]
                i0 = math.ceil(tk * fs)
                if i0 >= n:
                    break
                ak = p["amp"] * (1 + p["depth"] * math.cos(2 * math.pi * p["mod_hz"] * tk))
                i = i0
                while i < n and (i / fs - tk) < 10 * p["tau"]:
                    d = i / fs - tk
                    x[i] += ak * math.exp(-d / p["tau"]) * math.sin(2 * math.pi * p["ring_hz"] * d)
                    i += 1
                k += 1
        elif kind == "noise":
            for i, v in enumerate(lcg_noise(n, p["amp"], p["seed"])):
                x[i] += v
        else:
            raise ValueError(f"unknown signal part '{kind}'")
    return x
