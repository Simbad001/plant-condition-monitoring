"""Building blocks: robust baseline, sensor-validity gate, persistence with hysteresis, trend (EWMA, CUSUM,
time to a level), diagnosis confidence.  All limits are *example* values for simulated data."""
import math
from collections import deque

import numpy as np


# ---------- robust baseline (ISO 13374 "data manipulation"; median and MAD instead of mean of 5) ----------
def robust_baseline(adapter, n=30, seed0=10_000):
    runs = [adapter.simulate("healthy", 1.0, seed0 + i) for i in range(n)]
    med = {k: float(np.median([r[k] for r in runs])) for k in runs[0]}
    mad = {k: 1.4826 * float(np.median([abs(r[k] - med[k]) for r in runs])) for k in runs[0]}
    mad = {k: max(v, 1e-9) for k, v in mad.items()}
    return med, mad


# ---------- sensor-validity gate (link to 10.1; NAMUR NE 43 style out-of-range, flat-line) ----------
class ValidityGate:
    def __init__(self, base, scale, alert, flat_n=3, r_max=15.0):
        self.base, self.scale, self.alert = base, scale, alert
        self.flat_n, self.r_max = flat_n, r_max
        self.hist = {k: deque(maxlen=flat_n) for k in base}

    def check(self, sig, external=()):
        bad = {}
        for k, x in sig.items():
            if x is None or not math.isfinite(x):
                bad[k] = "no value"
                continue
            h = self.hist.setdefault(k, deque(maxlen=self.flat_n))
            h.append(x)
            a = min(self.alert[k].values()) if k in self.alert else 50 * self.scale.get(k, 1.0)
            if abs(x - self.base.get(k, x)) / a > self.r_max:
                bad[k] = f"out of range (change > {self.r_max:.0f} x alert)"
            elif len(h) == self.flat_n and max(h) - min(h) <= 1e-9 * max(self.scale.get(k, 1.0), 1e-12):
                bad[k] = f"flat-line: {self.flat_n} identical readings (stuck)"
            if k in external:
                bad[k] = "sensor diagnostics (10.1) flag it"
        return bad


# ---------- persistence filter with hysteresis (ISA-18.2 on-delay / deadband idea) ----------
class Persistence:
    def __init__(self, k=3, n=5, clear_health=0.8, clear_n=3):
        self.k, self.win = k, deque(maxlen=n)
        self.clear_health, self.clear_n = clear_health, clear_n
        self.active, self.ok_run = False, 0

    def update(self, raw_alert, health):
        self.win.append(bool(raw_alert))
        event = None
        if not self.active and sum(self.win) >= self.k:
            self.active, self.ok_run, event = True, 0, "raised"
        elif self.active:
            self.ok_run = self.ok_run + 1 if health >= self.clear_health else 0
            if self.ok_run >= self.clear_n:
                self.active, event = False, "cleared"
                self.win.clear()
        return event

    def force(self):
        self.active, self.ok_run = True, 0


# ---------- trend: EWMA, one-sided CUSUM, linear time-to-level with an 80 % band ----------
class Trend:
    def __init__(self, lam=0.2, k=0.5, h=8.0, window=20):
        self.lam, self.k, self.h = lam, k, h
        self.ewma, self.cusum, self.onset = None, 0.0, None
        self.r = deque(maxlen=window)
        self.n = 0

    def update(self, r, z):
        self.n += 1
        self.ewma = r if self.ewma is None else self.lam * r + (1 - self.lam) * self.ewma
        self.cusum = max(0.0, self.cusum + z - self.k)
        if self.cusum > self.h and self.onset is None:
            self.onset = self.n
        if self.cusum == 0.0:
            self.onset = None
        self.r.append(r)

    def fit(self):
        n = len(self.r)
        if n < 8:
            return None
        x = np.arange(n, dtype=float); y = np.asarray(self.r, dtype=float)
        xm, ym = x.mean(), y.mean()
        sxx = float(((x - xm) ** 2).sum())
        b = float(((x - xm) * (y - ym)).sum() / sxx)
        a = ym - b * xm
        res = y - (a + b * x)
        s = math.sqrt(float((res ** 2).sum()) / (n - 2)) if n > 2 else 0.0
        se = s / math.sqrt(sxx) if sxx > 0 else float("inf")
        now = a + b * (n - 1)
        return dict(slope=b, se=se, t=(b / se if se > 0 else 0.0), now=now)

    def time_to(self, level, t_min=3.0):
        f = self.fit()
        if not f or f["slope"] <= 0 or f["t"] < t_min:
            return None
        if f["now"] >= level:
            return dict(mid=0.0, low=0.0, high=0.0, slope=f["slope"], t=f["t"])
        gap = level - f["now"]
        fast, slow = f["slope"] + 1.28 * f["se"], max(f["slope"] - 1.28 * f["se"], 1e-12)
        return dict(mid=gap / f["slope"], low=gap / fast, high=gap / slow, slope=f["slope"], t=f["t"])


# ---------- diagnosis confidence (ISO 13379-1 confidence-factor idea, simplified) ----------
def confidence(name, health, feat_name, name_hist, invalid, extra_agree=0, k=3):
    own = [health[k] for k in health if feat_name.get(k) == name]
    others = {k: health[k] for k in health if feat_name.get(k) not in (name, None)}
    h1 = min(own) if own else min(health.values())
    k2 = min(others, key=others.get) if others else None
    h2 = others[k2] if k2 else 1.0
    margin = float(np.clip((h2 - h1) / 0.3, 0, 1))
    alarmed = [x for x in name_hist if x != "none"]
    agree = sum(1 for x in alarmed if x == name) + extra_agree       # a confirming safety retest counts once
    consistency = agree / (len(alarmed) + extra_agree) if (alarmed or extra_agree) else 0.0
    evidence = min(1.0, agree / k)                                   # k agreeing readings = full evidence
    persist = consistency * evidence
    c = persist * (0.4 + 0.6 * margin)
    if invalid:
        c *= 0.8
    band = "high" if c >= 0.75 else "medium" if c >= 0.5 else "low"
    return dict(value=round(c, 2), band=band, margin=round(margin, 2), persistence=round(persist, 2),
                second=(feat_name.get(k2) if k2 and h2 < 0.85 else None))
