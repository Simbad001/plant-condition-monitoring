"""Writes docs/shared-cases/signal.json. Run: python -I make_shared_cases.py
With --ts <path> it also writes the same values as a TypeScript module (PlantPulse src/monitoring/signal-cases.ts).

The signals are defined by formula (spectrum.synth), so the JSON stays small and both tools build the same samples.
The spectrum slices under 'numpy' come straight from numpy.fft.rfft, not from spectrum.py, so the TypeScript side is
checked against numpy itself. Everything else is the Python result, which test_spectrum.py checks against scipy and
against hand values.
"""
import json
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import spectrum as S          # noqa: E402
import baseline as B          # noqa: E402
import provenance as P        # noqa: E402
import evidence as E          # noqa: E402

BPFO, BPFI, SHAFT = 149.8354, 243.4979, 49.1667      # 6206-size bearing at 2950 rpm (PlantPulse bearingFrequencies())

SIGNALS = [
    dict(name="sine on a bin, Hann", fs=8192, n=8192, window="hann",
         parts=[dict(type="sine", amp=2.5, hz=100.0, phase=0.3)],
         hand=dict(peak_hz=100.0, amplitude=2.5, band_rms=2.5 / 2 ** 0.5),
         bands=[dict(name="50-150 Hz", lo=50, hi=150), dict(name="10-1000 Hz velocity", lo=10, hi=1000, integrate=True, scale=1000)],
         slice=[96, 105]),
    dict(name="sine between bins, flat-top", fs=8192, n=8192, window="flattop",
         parts=[dict(type="sine", amp=1.7, hz=123.4)],
         hand=dict(peak_hz=123.4, amplitude=1.7),
         bands=[dict(name="100-150 Hz", lo=100, hi=150)], slice=[118, 129]),
    dict(name="1000 samples (padded to 1024) with noise", fs=1000, n=1000, window="hann",
         parts=[dict(type="sine", amp=1.0, hz=50.0), dict(type="noise", amp=0.2, seed=11)],
         bands=[dict(name="0-500 Hz", lo=0, hi=500)], slice=[0, 128]),
    dict(name="amplitude-modulated carrier", fs=8192, n=8192, window="hann",
         parts=[dict(type="am", amp=1.0, depth=0.5, mod_hz=64.0, carrier_hz=2048.0)],
         hand=dict(envelope_hz=64.0, envelope_amplitude=0.5),
         envelope=dict(lo=1500, hi=2600), bands=[dict(name="1-4 kHz", lo=1000, hi=4000)], slice=[2040, 2057]),
    dict(name="outer-race impacts at BPFO", fs=16384, n=16384, window="hann",
         parts=[dict(type="impulses", amp=1.0, rate_hz=BPFO, ring_hz=3000.0, tau=0.0008, depth=0.4, mod_hz=SHAFT),
                dict(type="sine", amp=0.3, hz=SHAFT), dict(type="noise", amp=0.6, seed=7)],
         envelope=dict(lo=2000, hi=4000),
         marks=dict(targets=S.harmonics("BPFO", BPFO, 3) + [dict(name="BPFI x1", hz=BPFI)], tol_pct=2.0, floor_pct=10.0, min_ratio=3.0),
         hand=dict(matched=["BPFO x1", "BPFO x2", "BPFO x3"], not_matched=["BPFI x1"]),
         bands=[dict(name="2-4 kHz", lo=2000, hi=4000), dict(name="0-1 kHz", lo=0, hi=1000)], slice=[145, 155]),
]


def numpy_slice(x, fs, win, a, b):
    n = len(x)
    nfft = S.next_pow2(n)
    w = S.window(win, n)
    X = np.fft.rfft((np.asarray(x) - np.mean(x)) * w, nfft)
    amp = 2 * np.abs(X) / w.sum()
    amp[0] /= 2
    return dict(from_bin=a, amp=amp[a:b].tolist())


def signal_cases():
    out = []
    for c in SIGNALS:
        x = S.synth(c)
        spec = S.amplitude_spectrum(x, c["fs"], c["window"])
        k = int(np.argmax(spec["amp"]))
        sm = B.summarize(x, c["fs"], c["bands"], c["name"], "2026-12-30T00:00:00Z", c["window"])
        e = dict(nfft=spec["nfft"], df=spec["df"], peak_bin=k, peak_hz=spec["freq"][k], peak_amp=spec["amp"][k],
                 numpy=numpy_slice(x, c["fs"], c["window"], *c["slice"]),
                 summary={kk: sm[kk] for kk in ("overall_rms", "peak", "crest", "kurtosis")},
                 bands=[dict(name=b["name"], rms=b["rms"]) for b in sm["bands"]])
        if "envelope" in c:
            es = S.envelope_spectrum(x, c["fs"], c["envelope"]["lo"], c["envelope"]["hi"])
            j = 1 + int(np.argmax(es["amp"][1:]))
            e["envelope"] = dict(peak_bin=j, peak_hz=es["freq"][j], peak_amp=es["amp"][j])
            if "marks" in c:
                m = c["marks"]
                e["marks"] = S.fault_marks(es, m["targets"], m["tol_pct"], m["floor_pct"], m["min_ratio"])
        d = {k2: v for k2, v in c.items() if k2 != "slice"}
        d["slice"] = c["slice"]
        d["expected"] = e
        out.append(d)
    return out


def baseline_cases():
    base = dict(label="commissioning", taken_at="2026-11-02T08:00:00Z", overall_rms=1.2, crest=3.1, kurtosis=3.0, bands=[
        dict(name="1x", rms=2.0), dict(name="bearing", rms=0.05), dict(name="high", rms=0.4), dict(name="new", rms=0.0)])
    now = dict(label="=weekly, 12 Dec", taken_at="2026-12-12T08:00:00Z", overall_rms=1.31, crest=4.6, kurtosis=5.25, bands=[
        dict(name="1x", rms=2.2), dict(name="bearing", rms=0.21), dict(name="high", rms=0.19), dict(name="new", rms=0.01)])
    return dict(base=base, now=now, change_db=6.0, expected=B.compare(base, now, 6.0),
                csv=B.trend_csv([base, now]),
                hand=dict(bearing_ratio=4.2, bearing_db=12.4650, high_db=-6.4661))


def provenance_cases():
    rpm = P.sourced("shaft speed", 2950, "measured", "tacho on the motor", "2026-12-29")
    pitch = P.sourced("pitch diameter", 0.08, "catalogue", "maker's catalogue, 6206", "2025-03-01")
    ball = P.sourced("ball diameter", 0.01905, "catalogue", "maker's catalogue, 6206", "2025-03-01")
    n = P.sourced("ball count", 8, "estimated", "estimated from the bearing size")
    bpfo = P.derive("BPFO", lambda r, nb, d, D: nb * r / 60 / 2 * (1 - d / D), [rpm, n, ball, pitch])
    nameplate = P.sourced("rated power", 75, "user-entered", "typed from the nameplate photo", "2026-12-30")
    p2 = P.derive("load share", lambda a, b: a / b, [nameplate, rpm])
    return [
        dict(inputs=[rpm, pitch, ball, n], expected=bpfo, line=P.summary_line(bpfo)),
        dict(inputs=[nameplate, rpm], expected=p2, line=P.summary_line(p2)),
        dict(inputs=[rpm], expected=rpm, line=P.summary_line(rpm)),
    ], dict(tags=list(P.TAGS))


def evidence_cases():
    vals = [
        {"b": 1, "a": [1.0, 0.1, 1e-7, 1e21, 1e20, -0.0, 5e-324, 1.7976931348623157e308, 0.000001, 123.456, 1.5e16, -2.5]},
        {"text": "Grüße \"quoted\" back\\slash\nnew line\ttab \u0001   \U0001D11E", "\U0001D11E": 1, "～": 2, "": None, "Z": True, "a": False},
        {"nested": {"z": [], "y": {}, "x": [{"b": 2, "a": 1}]}},
    ]
    hashes = [dict(value=v, canonical=E.canonical(v), sha256=E.sha256_hex(E.canonical(v))) for v in vals]
    sigs = signal_cases()
    bc = baseline_cases()
    prov, _ = provenance_cases()
    bear = sigs[4]
    inputs = dict(case_id="C-2026-0412", machine="P-101A", point="DE-H", created_at="2026-12-30T09:15:00Z",
                  decision=dict(status="Warning", diagnosis="outer race defect (BPFO)", decided_by="M. Engineer",
                                note="Plan a bearing change at the next stop; <b>not</b> urgent & keep monitoring."),
                  readings=[bc["now"]], baseline=bc["base"], marks=bear["expected"]["marks"],
                  thresholds=dict(change_db=6.0, min_ratio=3.0, tol_pct=2.0, alert_health=0.7),
                  provenance=[p["expected"] for p in prov[:2]],
                  edge_messages=[dict(machine="P-101A", point="DE-H", seq=41, time="2026-12-30T08:00:00Z"),
                                 dict(machine="P-101A", point="DE-H", seq=42, time="2026-12-30T09:00:00Z")],
                  photos=[E.photo_entry("bearing-housing.jpg", b"photo bytes stand-in")])
    ev = E.seal(E.build_evidence(**inputs))
    return dict(hashes=hashes, build=dict(inputs=inputs, sealed=ev, sha256=ev["sha256"]),
                photo=dict(bytes_utf8="photo bytes stand-in", sha256=E.sha256_hex(b"photo bytes stand-in")))


def main():
    prov, tags = provenance_cases()
    doc = dict(
        about="Signal analysis, baseline, provenance and evidence cases shared by signal_tools (Python) and PlantPulse "
              "src/monitoring (spectrum.ts, baseline.ts, provenance.ts, evidence.ts). Signals are defined by formula "
              "(see signal_tools/spectrum.py synth). Deterministic numbers must agree to 1e-6 relative; hashes exactly. "
              "Made by signal_tools/make_shared_cases.py.",
        signals=signal_cases(), baseline=baseline_cases(), provenance=dict(cases=prov, **tags), evidence=evidence_cases())
    path = HERE.parent / "docs" / "shared-cases" / "signal.json"
    path.write_text(json.dumps(doc, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"wrote {path}")
    if "--ts" in sys.argv:
        ts = Path(sys.argv[sys.argv.index("--ts") + 1])
        ts.write_text(TS_HEAD + "export const signalDoc: SignalDoc = " + json.dumps(doc, indent=1, ensure_ascii=True) + ";\n",
                      encoding="utf-8")
        print(f"wrote {ts}")


TS_HEAD = """// Generated from docs/shared-cases/signal.json in Simbad001/plant-condition-monitoring by
// signal_tools/make_shared_cases.py --ts. Do not edit by hand.
// The same cases are checked on the Python side by signal_tools/test_shared_cases.py.
import type { BandDef, Comparison, Summary } from './baseline';
import type { Evidence, EvidenceInput } from './evidence';
import type { Sourced } from './provenance';
import type { FaultMark, FaultTarget, SignalPart, WindowName } from './spectrum';

export type SignalCase = {
  name: string; fs: number; n: number; window: WindowName; parts: SignalPart[]; bands: BandDef[]; slice: number[];
  hand?: { peak_hz?: number; amplitude?: number; band_rms?: number; envelope_hz?: number; envelope_amplitude?: number; matched?: string[]; not_matched?: string[] };
  envelope?: { lo: number; hi: number };
  marks?: { targets: FaultTarget[]; tol_pct: number; floor_pct: number; min_ratio: number };
  expected: {
    nfft: number; df: number; peak_bin: number; peak_hz: number; peak_amp: number;
    numpy: { from_bin: number; amp: number[] };
    summary: { overall_rms: number; peak: number; crest: number | null; kurtosis: number | null };
    bands: { name: string; rms: number }[];
    envelope?: { peak_bin: number; peak_hz: number; peak_amp: number };
    marks?: FaultMark[];
  };
};
export type SignalDoc = {
  about: string;
  signals: SignalCase[];
  baseline: { base: Summary; now: Summary; change_db: number; expected: Comparison; csv: string; hand: Record<string, number> };
  provenance: { cases: { inputs: Sourced[]; expected: Sourced; line: string }[]; tags: string[] };
  evidence: {
    hashes: { value: unknown; canonical: string; sha256: string }[];
    build: { inputs: EvidenceInput; sealed: Evidence; sha256: string };
    photo: { bytes_utf8: string; sha256: string };
  };
};

"""


if __name__ == "__main__":
    main()
