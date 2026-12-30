"""Deterministic test signals, built the same way in the PlantPulse tests (TypeScript), so both sides count the
same series. A signal spec: n samples at fs, sines [(amplitude, Hz, phase rad)], Gaussian noise sigma from
Mulberry32(seed), and optional spikes (probability per sample, height) with random sign."""
import math
from fatigue import Mulberry32


def make_signal(spec):
    rng = Mulberry32(spec["seed"])
    fs = spec["fs"]
    out = []
    for i in range(spec["n"]):
        t = i / fs
        v = sum(a * math.sin(2 * math.pi * f * t + ph) for a, f, ph in spec.get("sines", []))
        v += spec.get("noise", 0.0) * rng.normal()
        sp = spec.get("spike_p", 0.0)
        if sp > 0:
            if rng.random() < sp:
                v += spec["spike_h"] * (1 if rng.random() < 0.5 else -1)
        out.append(v)
    return out


def make_series(parts):
    """Several specs one after the other (operating segments)."""
    out = []
    for p in parts:
        out += make_signal(p)
    return out
