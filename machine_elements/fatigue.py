"""Fatigue damage from a load or vibration signal.

Time domain: rainflow counting (ASTM E1049, four-point method, residue as half cycles) + Basquin S-N + Miner.
Frequency domain: narrow band and Dirlik from a PSD.
Fixes from the thesis load-data study (Limitations and fixes, 29 Dec 2026):
  - non-Gaussian correction lambda(skewness, kurtosis, m) from Winterstein's Hermite model,
  - automatic switch to rainflow for spiky signals,
  - damage per operating segment, added with Miner's rule,
  - an acceleration -> stress transfer function; without one the result is a relative damage index, not a life,
  - damage ranges from a bootstrap over segments plus the S-N scatter,
  - a live tracker that keeps the damage used up from a running series.

S-N curves are written with stress AMPLITUDE Sa (half the rainflow range).
"""
import math
import numpy as np

RELATIVE_LABEL = "relative damage index (no stress transfer function given; not a life)"
STRESS_LABEL = "fatigue damage (stress from the transfer function)"


# ---------------------------------------------------------------- shared random numbers (same in TypeScript)
class Mulberry32:
    """Small seeded generator, bit for bit the same as the TypeScript version, so bootstrap results agree."""

    def __init__(self, seed):
        self.a = seed & 0xFFFFFFFF

    def random(self):
        M = 0xFFFFFFFF
        self.a = (self.a + 0x6D2B79F5) & M
        a = self.a
        t = ((a ^ (a >> 15)) * (1 | a)) & M
        t = ((t + (((t ^ (t >> 7)) * (61 | t)) & M)) & M) ^ t
        return ((t ^ (t >> 14)) & M) / 4294967296.0

    def normal(self):
        u1 = 1.0 - self.random()
        u2 = self.random()
        return math.sqrt(-2.0 * math.log(u1)) * math.cos(2.0 * math.pi * u2)


def percentile(values, q):
    """Linear interpolation between sorted values (numpy's default)."""
    s = sorted(values)
    pos = q * (len(s) - 1)
    lo = int(math.floor(pos))
    hi = min(lo + 1, len(s) - 1)
    return s[lo] + (s[hi] - s[lo]) * (pos - lo)


# ---------------------------------------------------------------- S-N curve and mean stress
class SNCurve:
    """Basquin S-N curve with an optional knee.
    N = n_ref (sa_ref / Sa)^m above the knee; the knee is at n_knee cycles (amplitude Sa_knee).
    Below the knee: no damage (m2 None, endurance limit) or a second slope m2 (e.g. Haibach 2m - 1)."""

    def __init__(self, m, sa_ref=1.0, n_ref=1.0, n_knee=None, m2=None):
        if not (m > 0 and sa_ref > 0 and n_ref > 0):
            raise ValueError("need m, sa_ref, n_ref > 0")
        self.m, self.sa_ref, self.n_ref, self.n_knee, self.m2 = m, sa_ref, n_ref, n_knee, m2
        self.sa_knee = sa_ref * (n_ref / n_knee) ** (1 / m) if n_knee else 0.0

    @property
    def has_knee(self):
        return bool(self.n_knee)

    def cycles(self, sa):
        """Cycles to failure at amplitude sa (inf when no damage)."""
        if sa <= 0:
            return math.inf
        if not self.n_knee or sa >= self.sa_knee:
            return self.n_ref * (self.sa_ref / sa) ** self.m
        if self.m2 is None:
            return math.inf
        return self.n_knee * (self.sa_knee / sa) ** self.m2

    def damage_per_cycle(self, sa):
        n = self.cycles(sa)
        return 0.0 if math.isinf(n) else 1.0 / n


def goodman(sa, sm, su):
    """Equivalent fully reversed amplitude, Goodman: Sa / (1 - Sm/Su). Compressive mean: no credit (Sa)."""
    if sm <= 0:
        return sa
    if sm >= su:
        return math.inf
    return sa / (1 - sm / su)


def gerber(sa, sm, su):
    """Gerber: Sa / (1 - (Sm/Su)^2). Compressive mean: no credit (Sa)."""
    if sm <= 0:
        return sa
    if sm >= su:
        return math.inf
    return sa / (1 - (sm / su) ** 2)


# ---------------------------------------------------------------- rainflow (ASTM E1049-85, four-point method)
def turning_points(x):
    """Peaks and valleys; plateaus collapsed; first and last points kept."""
    x = np.asarray(x, dtype=float)
    if len(x) == 0:
        return []
    x = x[np.r_[True, np.diff(x) != 0]]
    if len(x) < 3:
        return x.tolist()
    d = np.diff(x)
    return x[np.r_[True, d[1:] * d[:-1] < 0, True]].tolist()


def _four_point(stack, cycles):
    """Close every full cycle the stack allows: inner range <= both neighbouring ranges."""
    while len(stack) >= 4:
        a, b, c, d = stack[-4], stack[-3], stack[-2], stack[-1]
        x = abs(c - b)
        if x <= abs(b - a) and x <= abs(d - c):
            cycles.append((x, (b + c) / 2, 1.0))
            del stack[-3:-1]
        else:
            break


def _residue(stack):
    return [(abs(b - a), (a + b) / 2, 0.5) for a, b in zip(stack[:-1], stack[1:])]


def rainflow(x):
    """List of cycles (range, mean, count): count 1 for full cycles, 0.5 for the half cycles of the residue."""
    stack, cycles = [], []
    for p in turning_points(x):
        stack.append(p)
        _four_point(stack, cycles)
    return cycles + _residue(stack)


def miner(cycles, sn, mean_correction=None, su=None, gain=1.0):
    """Palmgren-Miner sum D = sum n_i / N_i. gain converts signal units to stress (MPa per unit).
    mean_correction: None, 'goodman' or 'gerber' (needs su, same unit as the stress)."""
    D = 0.0
    for r, mean, n in cycles:
        sa, sm = abs(gain) * r / 2, gain * mean
        if mean_correction == "goodman":
            sa = goodman(sa, sm, su)
        elif mean_correction == "gerber":
            sa = gerber(sa, sm, su)
        elif mean_correction is not None:
            raise ValueError("mean_correction must be None, 'goodman' or 'gerber'")
        if math.isinf(sa):
            return math.inf
        D += n * sn.damage_per_cycle(sa)
    return D


# ---------------------------------------------------------------- signal statistics
def moments_stats(x):
    """Mean, standard deviation, skewness and kurtosis (population; Gaussian kurtosis = 3)."""
    x = np.asarray(x, dtype=float)
    mu = float(np.mean(x))
    d = x - mu
    m2 = float(np.mean(d ** 2))
    if m2 <= 0:
        return dict(mean=mu, std=0.0, skew=0.0, kurt=3.0)
    return dict(mean=mu, std=math.sqrt(m2), skew=float(np.mean(d ** 3)) / m2 ** 1.5, kurt=float(np.mean(d ** 4)) / m2 ** 2)


# ---------------------------------------------------------------- spectra
def welch_psd(x, fs, nperseg=1024):
    """One-sided PSD (unit^2/Hz), periodic Hann window, 50 % overlap, mean removed per segment
    (the same recipe as scipy.signal.welch defaults). The segment length is the largest power of two not above
    min(nperseg, len(x)), so PlantPulse can use a radix-2 FFT and give the same numbers."""
    x = np.asarray(x, dtype=float)
    n = min(nperseg, len(x))
    if n < 8:
        raise ValueError("need at least 8 samples")
    n = 1 << (int(n).bit_length() - 1)
    w = 0.5 - 0.5 * np.cos(2 * np.pi * np.arange(n) / n)
    scale = 1.0 / (fs * np.sum(w ** 2))
    acc = np.zeros(n // 2 + 1)
    k = 0
    for s in range(0, len(x) - n + 1, n // 2):
        seg = x[s:s + n]
        X = np.fft.rfft((seg - seg.mean()) * w)
        acc += np.abs(X) ** 2
        k += 1
    G = acc * scale / k
    if n % 2 == 0:
        G[1:-1] *= 2
    else:
        G[1:] *= 2
    return np.arange(n // 2 + 1) * fs / n, G


def spectral_moments(f, G):
    """m_k = integral f^k G(f) df (trapezoid), k = 0, 1, 2, 4, and the derived rates and bandwidths."""
    f = np.asarray(f, dtype=float)
    G = np.asarray(G, dtype=float)

    def trap(y):
        return float(np.sum((y[1:] + y[:-1]) * np.diff(f)) / 2)

    m0, m1, m2, m4 = trap(G), trap(f * G), trap(f ** 2 * G), trap(f ** 4 * G)
    if not (m0 > 0 and m2 > 0 and m4 > 0):
        raise ValueError("PSD has no energy")
    return dict(m0=m0, m1=m1, m2=m2, m4=m4, nu0=math.sqrt(m2 / m0), nup=math.sqrt(m4 / m2),
                alpha1=m1 / math.sqrt(m0 * m2), alpha2=m2 / math.sqrt(m0 * m4))


def dirlik_coefficients(p):
    """Dirlik (1985) coefficients from the spectral moments."""
    m0, m1, m2, m4 = p["m0"], p["m1"], p["m2"], p["m4"]
    g = p["alpha2"]
    xm = (m1 / m0) * math.sqrt(m2 / m4)
    D1 = 2 * (xm - g * g) / (1 + g * g)
    R = (g - xm - D1 * D1) / (1 - g - D1 + D1 * D1)
    D2 = (1 - g - D1 + D1 * D1) / (1 - R)
    D3 = 1 - D1 - D2
    Q = 1.25 * (g - D3 - D2 * R) / D1
    return D1, D2, D3, Q, R


def dirlik_pdf(S, p):
    """Probability density of rainflow RANGES S (Dirlik)."""
    D1, D2, D3, Q, R = dirlik_coefficients(p)
    s = 2 * math.sqrt(p["m0"])
    Z = np.asarray(S, dtype=float) / s
    return (D1 / Q * np.exp(-Z / Q) + D2 * Z / R ** 2 * np.exp(-Z ** 2 / (2 * R ** 2)) + D3 * Z * np.exp(-Z ** 2 / 2)) / s


def _sn_k(sn):
    return sn.n_ref * sn.sa_ref ** sn.m


def damage_narrowband(p, sn, T):
    """Narrow band (Rayleigh amplitudes): D = nu0 T (sqrt(2 m0))^m Gamma(1 + m/2) / (n_ref sa_ref^m). No knee."""
    if sn.has_knee:
        raise ValueError("closed form needs an S-N curve without knee")
    return p["nu0"] * T * math.sqrt(2 * p["m0"]) ** sn.m * math.gamma(1 + sn.m / 2) / _sn_k(sn)


def damage_dirlik(p, sn, T, grid=20001):
    """Dirlik damage over duration T (s). Closed form without knee; with a knee, the density is integrated
    numerically (trapezoid over ranges 0 .. zmax x 2 sqrt(m0))."""
    D1, D2, D3, Q, R = dirlik_coefficients(p)
    s = 2 * math.sqrt(p["m0"])
    m = sn.m
    if not sn.has_knee:
        ESm = s ** m * (D1 * Q ** m * math.gamma(1 + m) + math.sqrt(2) ** m * math.gamma(1 + m / 2) * (D2 * abs(R) ** m + D3))
        return p["nup"] * T * ESm / (2 ** m * _sn_k(sn))
    zmax = max(40.0, 60.0 * Q)
    S = np.linspace(0.0, zmax * s, grid)
    sa = S / 2
    with np.errstate(divide="ignore"):
        above = sn.n_ref * (sn.sa_ref / sa) ** m
        below = np.inf if sn.m2 is None else sn.n_knee * (sn.sa_knee / sa) ** sn.m2
        N = np.where(sa >= sn.sa_knee, above, below)
    dpc = np.where(np.isfinite(N) & (sa > 0), 1.0 / N, 0.0)
    y = dirlik_pdf(S, p) * dpc
    return p["nup"] * T * float(np.sum((y[1:] + y[:-1]) * np.diff(S)) / 2)


# ---------------------------------------------------------------- non-Gaussian correction (Winterstein Hermite model)
def hermite_moments(h3, h4):
    """Skewness and kurtosis of x = kappa (u + h3 (u^2 - 1) + h4 (u^3 - 3u)), u standard normal
    (Winterstein 1988), kappa = 1 / sqrt(1 + 2 h3^2 + 6 h4^2) so that x has unit variance."""
    k = 1 / math.sqrt(1 + 2 * h3 * h3 + 6 * h4 * h4)
    a3 = k ** 3 * (8 * h3 ** 3 + 108 * h3 * h4 ** 2 + 36 * h3 * h4 + 6 * h3)
    a4 = k ** 4 * (60 * h3 ** 4 + 3348 * h4 ** 4 + 2232 * h3 ** 2 * h4 ** 2 + 60 * h3 ** 2 + 252 * h4 ** 2
                   + 1296 * h4 ** 3 + 576 * h3 ** 2 * h4 + 24 * h4 + 3)
    return a3, a4


def hermite_coefficients(skew, kurt):
    """Hermite model coefficients (h3, h4, kappa) for a softening process (kurtosis > 3).
    Start: Winterstein's (1988) closed form h4 = (sqrt(1 + 1.5 (kurt - 3)) - 1) / 18,
    h3 = skew / (4 + 2 sqrt(1 + 1.5 (kurt - 3))). That form under-shoots the kurtosis, so Newton's method then
    matches skewness and kurtosis exactly with hermite_moments. Returns None for kurtosis <= 3; raises when the
    moments cannot be matched by a monotone transform (h3^2 < 3 h4 (1 - 3 h4) is needed)."""
    if kurt <= 3:
        return None
    r = math.sqrt(1 + 1.5 * (kurt - 3))
    h = [skew / (4 + 2 * r), (r - 1) / 18]
    for _ in range(60):
        a3, a4 = hermite_moments(h[0], h[1])
        f = [a3 - skew, a4 - kurt]
        if abs(f[0]) < 1e-12 and abs(f[1]) < 1e-10:
            break
        e = 1e-7
        b3, b4 = hermite_moments(h[0] + e, h[1])
        c3, c4 = hermite_moments(h[0], h[1] + e)
        J = [[(b3 - a3) / e, (c3 - a3) / e], [(b4 - a4) / e, (c4 - a4) / e]]
        det = J[0][0] * J[1][1] - J[0][1] * J[1][0]
        if det == 0:
            break
        d0 = (f[0] * J[1][1] - f[1] * J[0][1]) / det
        d1 = (J[0][0] * f[1] - J[1][0] * f[0]) / det
        h = [h[0] - d0, max(1e-9, h[1] - d1)]
    a3, a4 = hermite_moments(h[0], h[1])
    if abs(a3 - skew) > 1e-6 or abs(a4 - kurt) > 1e-6 or not (h[0] ** 2 < 3 * h[1] * (1 - 3 * h[1])):
        raise ValueError(f"skewness {skew} and kurtosis {kurt} are outside the Hermite model; use rainflow")
    return h[0], h[1], 1 / math.sqrt(1 + 2 * h[0] ** 2 + 6 * h[1] ** 2)


def nongaussian_lambda(skew, kurt, m, grid=6001):
    """Damage ratio non-Gaussian / Gaussian (same standard deviation) for a narrow-band process
    under the Hermite model (Winterstein 1988). A cycle of the Gaussian process with amplitude A (Rayleigh)
    maps to the range 2 kappa A (1 + h4 (A^2 - 3)) (the h3 terms cancel between peak and valley), so
    lambda = kappa^m E[(A (1 + h4 (A^2 - 3)))^m] / E[A^m], E[A^m] = 2^(m/2) Gamma(1 + m/2),
    integrated with Simpson's rule over A = 0..15. Kurtosis <= 3: lambda = 1 (no correction)."""
    c = hermite_coefficients(skew, kurt)
    if c is None:
        return 1.0
    h3, h4, kap = c
    A = np.linspace(0.0, 15.0, grid)
    g = A * (1 + h4 * (A ** 2 - 3))
    y = np.abs(g) ** m * A * np.exp(-A ** 2 / 2)
    h = A[1] - A[0]
    integral = h / 3 * (y[0] + y[-1] + 4 * np.sum(y[1:-1:2]) + 2 * np.sum(y[2:-1:2]))
    return float(kap ** m * integral / (2 ** (m / 2) * math.gamma(1 + m / 2)))


def choose_method(skew, kurt, kurt_limit=3.5, skew_limit=0.5):
    """'rainflow' for spiky or lopsided signals, else 'dirlik'."""
    return "rainflow" if (kurt > kurt_limit or abs(skew) > skew_limit) else "dirlik"


# ---------------------------------------------------------------- acceleration -> stress
def stress_psd(f, G_acc, h_freq, h_mag):
    """Stress PSD = |H(f)|^2 G_acc(f); |H| (stress per unit acceleration, e.g. MPa/g) interpolated linearly
    in the table (h_freq, h_mag); outside the table H = 0. Returns (G_stress, share of the input area dropped)."""
    f = np.asarray(f, dtype=float)
    G = np.asarray(G_acc, dtype=float)
    H = np.interp(f, h_freq, h_mag, left=0.0, right=0.0)
    inside = (f >= h_freq[0]) & (f <= h_freq[-1])
    tot = float(np.sum((G[1:] + G[:-1]) * np.diff(f)) / 2)
    Gi = np.where(inside, G, 0.0)
    kept = float(np.sum((Gi[1:] + Gi[:-1]) * np.diff(f)) / 2)
    return H ** 2 * G, (1 - kept / tot) if tot > 0 else 0.0


def stress_series(x, fs, h_freq, h_mag):
    """Time series through |H(f)| (zero phase): FFT, multiply by the interpolated gain, inverse FFT."""
    x = np.asarray(x, dtype=float)
    X = np.fft.rfft(x)
    f = np.fft.rfftfreq(len(x), 1 / fs)
    H = np.interp(f, h_freq, h_mag, left=0.0, right=0.0)
    return np.fft.irfft(X * H, n=len(x))


# ---------------------------------------------------------------- segments
def segment_signal(x, fs, window_s=1.0, rms_ratio=1.5, kurt_jump=1.0):
    """Split into operating segments: fixed windows; a new segment starts when a window's RMS differs from the
    segment's first window by more than rms_ratio (either way) or its kurtosis by more than kurt_jump.
    Returns [(start, end), ...] sample indices; a short tail joins the last segment."""
    n = len(x)
    w = max(16, int(math.floor(window_s * fs + 0.5)))
    if n < 2 * w:
        return [(0, n)]
    segs, start, ref = [], 0, None
    for s in range(0, n - w + 1, w):
        st = moments_stats(x[s:s + w])
        if ref is None:
            ref = st
            continue
        ratio = st["std"] / ref["std"] if ref["std"] > 0 else 1.0
        if ratio > rms_ratio or ratio < 1 / rms_ratio or abs(st["kurt"] - ref["kurt"]) > kurt_jump:
            segs.append((start, s))
            start, ref = s, st
    segs.append((start, n))
    return segs


def segment_damage(x, fs, sn, gain=None, method="auto", nperseg=1024, kurt_limit=3.5, skew_limit=0.5):
    """Damage of one stationary piece. gain: stress per signal unit (None -> relative index with gain 1).
    method 'auto' picks rainflow for non-Gaussian pieces, Dirlik otherwise; 'dirlik+lambda' applies the
    Hermite correction to Dirlik."""
    g = 1.0 if gain is None else gain
    st = moments_stats(x)
    T = len(x) / fs
    use = choose_method(st["skew"], st["kurt"], kurt_limit, skew_limit) if method == "auto" else method
    lam = 1.0
    if use == "rainflow":
        D = miner(rainflow(np.asarray(x) * g), sn)
    else:
        f, G = welch_psd(np.asarray(x) * g, fs, nperseg)
        D = damage_dirlik(spectral_moments(f, G), sn, T)
        if use == "dirlik+lambda":
            lam = nongaussian_lambda(st["skew"], st["kurt"], sn.m)
            D *= lam
        elif use != "dirlik":
            raise ValueError("method must be auto, rainflow, dirlik or dirlik+lambda")
    return dict(method=use, damage=D, duration=T, skew=st["skew"], kurt=st["kurt"], lam=lam)


def damage_by_segments(x, fs, sn, gain=None, segments=None, **kw):
    """Segment-wise Miner: damage per operating segment, summed."""
    segs = segments or segment_signal(x, fs)
    parts = []
    for a, b in segs:
        r = segment_damage(np.asarray(x[a:b]), fs, sn, gain, **kw)
        r.update(start=a, end=b)
        parts.append(r)
    return dict(total=sum(p["damage"] for p in parts), segments=parts,
                label=RELATIVE_LABEL if gain is None else STRESS_LABEL)


def damage_range(seg_damages, seg_durations, sn_scatter_log10=0.0, n_boot=2000, seed=1, horizon=None,
                 qs=(0.05, 0.5, 0.95)):
    """Range of the damage over 'horizon' seconds (default: the observed time).
    Each trial draws the segments again with replacement (bootstrap), scales to the horizon, and multiplies by
    10^(s z): the S-N scatter, log10 N normal with standard deviation s. Returns the quantiles qs."""
    if not seg_damages or len(seg_damages) != len(seg_durations):
        raise ValueError("need one duration per segment damage")
    if n_boot > 20000:
        raise ValueError("at most 20,000 trials")
    rng = Mulberry32(seed)
    k = len(seg_damages)
    H = horizon if horizon is not None else sum(seg_durations)
    out = []
    for _ in range(n_boot):
        d = t = 0.0
        for _ in range(k):
            i = min(k - 1, int(rng.random() * k))
            d += seg_damages[i]
            t += seg_durations[i]
        z = rng.normal() if sn_scatter_log10 > 0 else 0.0
        out.append(d * H / t * 10 ** (sn_scatter_log10 * z))
    return {q: percentile(out, q) for q in qs}


# ---------------------------------------------------------------- live tracker
class FatigueTracker:
    """Damage used up from a running series. Feed samples as they arrive; full cycles are closed with the
    four-point rule and kept; the open residue is counted as half cycles each time the state is read, so the
    figure at the end equals the batch rainflow + Miner result on the whole series.
    gain: stress per signal unit; None -> relative damage index. design_damage: Miner limit (often 1, some
    codes use 0.5 or less)."""

    def __init__(self, sn, gain=None, design_damage=1.0):
        self.sn, self.gain, self.design = sn, gain, design_damage
        self.stack, self.closed, self.n_closed = [], 0.0, 0
        self.cand = None        # latest extreme, not yet confirmed
        self.dir = 0
        self.samples = 0

    def _push(self, p):
        self.stack.append(p)
        cyc = []
        _four_point(self.stack, cyc)
        g = 1.0 if self.gain is None else self.gain
        for r, _, n in cyc:
            self.closed += n * self.sn.damage_per_cycle(abs(g) * r / 2)
            self.n_closed += 1

    def feed(self, samples):
        for v in samples:
            v = float(v)
            self.samples += 1
            if self.cand is None:
                self.cand = v                      # first point: a turning point once the direction is known
                continue
            if v == self.cand:
                continue
            d = 1 if v > self.cand else -1
            if self.dir == 0:
                self._push(self.cand)
                self.dir, self.cand = d, v
            elif d == self.dir:
                self.cand = v
            else:
                self._push(self.cand)
                self.dir, self.cand = d, v
        return self.state()

    def state(self):
        g = 1.0 if self.gain is None else self.gain
        st = list(self.stack)
        cyc = []
        if self.cand is not None:
            st.append(self.cand)                   # the last point counts as a turning point for now
            _four_point(st, cyc)
        open_d = sum(n * self.sn.damage_per_cycle(abs(g) * r / 2) for r, _, n in cyc + _residue(st))
        D = self.closed + open_d
        return dict(damage=D, closed=self.closed, full_cycles=self.n_closed, used=D / self.design,
                    samples=self.samples, label=RELATIVE_LABEL if self.gain is None else STRESS_LABEL)
