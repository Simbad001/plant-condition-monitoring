"""Writes docs/shared-cases/reliability.json: inputs, the numbers reliability.py gives for them, and independent
reference values (Simbad, published examples, hand calculations) with their tolerances and sources.
Run: python -I make_cases.py            (rewrites the JSON)
     python -I make_cases.py --ts PATH  (also writes the TypeScript copy for PlantPulse, src/monitoring/reliability-cases.ts)
The "expect" numbers are a lock: both languages must give them to 1e-6 relative. The "references" are the real check."""
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import reliability as R                               # noqa: E402

OUT = HERE.parent / "docs" / "shared-cases" / "reliability.json"

# camelCase name used in the JSON (and in TypeScript) -> Python function
FN = {
    "weibullRr": R.weibull_rr, "weibullMle": R.weibull_mle, "weibullSummary": R.weibull_summary,
    "etaFromB10": R.eta_from_b10, "machineStats": R.machine_stats,
    "series": R.series, "parallel": R.parallel, "kOfNIdentical": R.k_of_n_identical, "kOfN": R.k_of_n,
    "standbyExp": R.standby_exp, "betaFactor": R.beta_factor,
    "rel": R.rel, "bLifeNode": R.b_life_node, "mttfNode": R.mttf_node, "systemLife": R.system_life,
    "hazardShares": R.hazard_shares, "redundancyGain": R.redundancy_gain,
    "conditional": R.conditional, "remainingLife": R.remaining_life, "trendRul": R.trend_rul,
    "ageReplacement": R.age_replacement, "spares": R.spares, "npv": R.npv, "repairOrReplace": R.repair_or_replace,
    "fmea": R.fmea, "criticalityMatrix": R.criticality_matrix, "monteCarlo": R.monte_carlo,
}


def wb(name, beta, **kw):
    return dict(type="weibull", name=name, beta=beta, **kw)


BEARING = wb("bearing", 1.5, b10=20000)
TRAIN = {"type": "series", "children": [dict(BEARING) for _ in range(4)] + [wb("gear", 2.5, b10=40000), wb("seal", 1.2, b10=15000)]}
TWO = {"type": "parallel", "children": [TRAIN, TRAIN]}
LZ = [17.88, 28.92, 33.00, 41.52, 42.12, 45.60, 48.48, 51.84, 51.96, 54.12, 55.56, 67.80, 68.64, 68.64, 68.88,
      84.12, 93.12, 98.64, 105.12, 105.84, 127.92, 128.04, 173.40]
F5, S3 = [4000, 6000, 7000, 9000, 12000], [15000, 15000, 15000]
NIST_F, NIST_S = [54, 187, 216, 240, 244, 335, 361, 373, 375, 386], [500] * 10
F6, S6 = [1500, 2300, 3100, 4800, 6200, 8000], [2000, 5000, 7000]
Q12 = [10000 * (-__import__("math").log(1 - (i + 0.7) / 12.4)) ** 0.5 for i in range(12)]
COLD = {"type": "standby", "switch": 0.9, "dormant": 0.0, "children": [wb("pump A", 1.0, eta=1000), wb("pump B", 1.0, eta=1000)]}
WARM = {"type": "standby", "switch": 0.95, "dormant": 0.3, "children": [wb("motor A", 2.0, eta=8000), wb("motor B", 2.0, eta=8000)]}
PLANT = {"type": "series", "children": [
    {"type": "kofn", "k": 2, "children": [wb("fan 1", 1.8, eta=30000), wb("fan 2", 1.8, eta=30000), wb("fan 3", 1.8, eta=30000)]},
    wb("drive", 3.0, eta=50000)]}
CASES_IN = [
    {"machine": "P-101", "failed_at": "2026-01-10T06:00:00Z", "restored_at": "2026-01-10T14:00:00Z"},
    {"machine": "P-101", "failed_at": "2026-03-01T00:00:00Z", "restored_at": "2026-03-02T00:00:00Z"},
    {"machine": "P-101", "failed_at": "2026-06-15T12:00:00Z", "restored_at": "2026-06-15T16:00:00Z"},
    {"machine": "K-201", "failed_at": "2026-02-01T00:00:00Z", "restored_at": "2026-02-03T00:00:00Z"},
    {"machine": "K-201", "failed_at": "2026-12-31T20:00:00Z", "restored_at": "2027-01-01T08:00:00Z"},
    {"machine": "K-201", "failed_at": "2026-11-01T00:00:00Z", "restored_at": None},
]
H = 1.0
SIMBAD_PTS = [{"t": h, "v": 0.2 + 0.01 * h + e} for h, e in zip([0, 10, 20, 30, 40, 50], [0.003, -0.002, 0.004, -0.001, 0.0, 0.002])]
HEALTH_PTS = [{"t": 0, "v": 0.95}, {"t": 100, "v": 0.93}, {"t": 200, "v": 0.88}, {"t": 300, "v": 0.86}, {"t": 400, "v": 0.81}, {"t": 500, "v": 0.79}]
FMEA_ROWS = [
    {"mode": "bearing outer race spall", "s": 7, "o": 5, "d": 3},
    {"mode": "seal leak, toxic gas", "s": 10, "o": 2, "d": 2},
    {"mode": "coupling misalignment", "s": 5, "o": 6, "d": 4},
    {"mode": "motor winding insulation", "s": 8, "o": 3, "d": 6},
    {"mode": "loose guard bolt", "s": 3, "o": 4, "d": 2},
]
REPAIR = {"upfront": 18000, "annual": 6000, "growth": 0.08}
REPLACE = {"upfront": 60000, "annual": 1500, "salvage": 8000}

# (fn, args, why)
CALLS = [
    ("weibullRr", [F5, []], "Simbad duty-life test set, no suspensions"),
    ("weibullRr", [F5, S3], "same with three holders still running at 15,000 h"),
    ("weibullRr", [F6, S6], "mixed failures and suspensions"),
    ("weibullRr", [Q12, []], "lives placed exactly on Bernard ranks of beta 2, eta 10,000"),
    ("weibullMle", [LZ, []], "Lieblein-Zelen 23 ball bearings (millions of revolutions)"),
    ("weibullMle", [F5, S3], "MLE with suspensions"),
    ("weibullMle", [F6, S6], "MLE with suspensions"),
    ("weibullMle", [NIST_F, NIST_S], "NIST e-Handbook 8.4.1.3: 10 failures, 10 removed at 500 h"),
    ("weibullSummary", [1.5, 89600.0], "B10, B50, MTTF of one Weibull"),
    ("etaFromB10", [20000, 1.5], "bearing B10 20,000 h, beta 1.5"),
    ("machineStats", [CASES_IN, "2026-01-01T00:00:00Z", "2027-01-01T00:00:00Z"], "year 2026, one open case, one repair past the year end"),
    ("series", [[0.99, 0.98, 0.995]], "series"),
    ("parallel", [[0.9, 0.8]], "parallel"),
    ("kOfNIdentical", [2, 3, 0.9], "2 out of 3"),
    ("kOfN", [2, [0.9, 0.8, 0.95]], "2 out of 3, different units"),
    ("standbyExp", [0.001, 0.001, 1000, 0.9, 0.0], "cold standby, equal rates"),
    ("standbyExp", [0.001, 0.002, 700, 0.9, 0.3], "warm standby"),
    ("standbyExp", [0.001, 0.002, 700, 0.9, 1.0], "hot standby"),
    ("betaFactor", [1, 2, 0.01, 0.1], "1oo2 with 10 % common cause"),
    ("betaFactor", [2, 3, 0.02, 0.05], "2oo3 with 5 % common cause"),
    ("systemLife", [TRAIN], "worked example: 4 bearings + gear + seal in series"),
    ("bLifeNode", [TWO, 0.1], "two trains in parallel, B10"),
    ("redundancyGain", [TWO], "two trains vs one"),
    ("rel", [TRAIN, 5000], "new train survives 5,000 h"),
    ("conditional", [TRAIN, 10000, 5000], "train at 10,000 h survives 5,000 h more"),
    ("remainingLife", [TRAIN, 10000], "remaining life of a train at 10,000 h"),
    ("rel", [COLD, 1000], "cold standby of two exponential pumps"),
    ("rel", [WARM, 6000], "warm standby, Weibull motors"),
    ("systemLife", [PLANT], "2-of-3 fans in series with a drive"),
    ("hazardShares", [PLANT, 20000], "hazard shares in a 2-of-3 + series tree"),
    ("trendRul", [SIMBAD_PTS, 1.0], "Simbad trendRul linear case"),
    ("trendRul", [HEALTH_PTS, 0.4, "falling"], "health score falling to 0.4"),
    ("ageReplacement", [wb("bearing", 2.5, eta=1000), 1, 10], "age replacement, beta 2.5"),
    ("ageReplacement", [wb("bearing", 1.0, eta=1000), 1, 10], "constant hazard: no planned replacement"),
    ("spares", [1e-4, 20, 2000, 0.95], "20 installed, lead time 2,000 h"),
    ("spares", [2e-5, 50, 720, 0.99], "50 installed, one month lead time"),
    ("npv", [REPAIR, 10, 0.06], "repair stream"),
    ("repairOrReplace", [REPAIR, REPLACE, 10, 0.06], "repair vs replace over 10 years at 6 %"),
    ("fmea", [FMEA_ROWS], "FMEA ranking"),
    ("criticalityMatrix", [FMEA_ROWS], "criticality matrix"),
]

# Independent references: (fn, args, key path, value, relative tolerance, source)
REFS = [
    ("weibullRr", [F5, []], "beta", 2.4859780541411527, 1e-9, "Simbad fleet-life.ts weibullFit (run 30 Dec 2026)"),
    ("weibullRr", [F5, []], "eta", 8659.711028907608, 1e-9, "Simbad weibullFit"),
    ("weibullRr", [F5, []], "r2", 0.9896148675526538, 1e-9, "Simbad weibullFit"),
    ("weibullRr", [F5, S3], "beta", 2.085701840389281, 1e-9, "Simbad weibullFit"),
    ("weibullRr", [F5, S3], "eta", 12181.56868210379, 1e-9, "Simbad weibullFit"),
    ("weibullRr", [F6, S6], "beta", 1.6860787299746087, 1e-9, "Simbad weibullFit"),
    ("weibullRr", [F6, S6], "eta", 6220.113641838659, 1e-9, "Simbad weibullFit"),
    ("weibullRr", [Q12, []], "beta", 2.0, 1e-9, "Simbad duty-life test: lives on Bernard ranks give beta 2 exactly"),
    ("weibullRr", [Q12, []], "eta", 10000.0, 1e-9, "same"),
    ("weibullMle", [LZ, []], "beta", 2.102, 5e-4, "Lawless, Statistical Models and Methods for Lifetime Data: b = 0.476 -> beta 2.10; scipy weibull_min.fit 2.10206"),
    ("weibullMle", [LZ, []], "eta", 81.88, 5e-4, "Lawless: u = 4.405 -> eta 81.9; scipy weibull_min.fit 81.8783"),
    ("weibullMle", [NIST_F, NIST_S], "beta", 1.7208, 5e-5, "NIST/SEMATECH e-Handbook 8.4.1.3 (sources/), shape 1.7208"),
    ("weibullMle", [NIST_F, NIST_S], "eta", 606.5280, 5e-6, "NIST e-Handbook 8.4.1.3, characteristic life 606.5280 h"),
    ("weibullMle", [NIST_F, NIST_S], "loglik", -75.135, 1e-5, "NIST e-Handbook 8.4.1.3, log-likelihood -75.135"),
    ("weibullMle", [F5, S3], "beta", 1.78084544, 1e-6, "scipy Nelder-Mead on the censored log-likelihood"),
    ("weibullMle", [F5, S3], "eta", 14353.4417, 1e-6, "scipy Nelder-Mead on the censored log-likelihood"),
    ("systemLife", [TRAIN], "b10", 6004, 1e-4, "task worked example (about 6,004 h); scipy brentq 6004.25"),
    ("systemLife", [TRAIN], "b50", 22365, 1e-4, "task worked example (about 22,365 h); scipy brentq 22364.93"),
    ("systemLife", [TRAIN], "mttf", 25735.6477550884, 1e-8, "mpmath.quad with break points; task said about 25,736"),
    ("systemLife", [TRAIN], "shares.groups.bearing", 0.70059, 1e-4, "h_i / sum h at B10 by hand (numpy); task ~70 %"),
    ("systemLife", [TRAIN], "shares.groups.seal", 0.28392, 1e-4, "same; task ~28 %"),
    ("systemLife", [TRAIN], "shares.groups.gear", 0.015492, 1e-4, "same; task ~1.5 %"),
    ("bLifeNode", [TWO, 0.1], "", 14784, 1e-4, "task worked example (about 14,784 h); scipy brentq 14783.85"),
    ("conditional", [TRAIN, 10000, 5000], "", 0.842734, 1e-5, "task (about 0.843); numpy R(15000)/R(10000)"),
    ("rel", [TRAIN, 5000], "", 0.921774, 1e-5, "task's 0.922 is R(5000) of a new train"),
    ("standbyExp", [0.001, 0.001, 1000, 0.9, 0.0], "", 0.69897093822574, 1e-12, "hand: e^-1 (1 + 0.9)"),
    ("rel", [COLD, 1000], "", 0.69897093822574, 1e-6, "hand: e^-1 (1 + 0.9), by the numeric standby integral"),
    ("kOfNIdentical", [2, 3, 0.9], "", 0.972, 1e-12, "hand: 3 x 0.81 x 0.1 + 0.729"),
    ("kOfN", [2, [0.9, 0.8, 0.95]], "", 0.967, 1e-12, "hand: 0.9*0.8 + 0.9*0.95 + 0.8*0.95 - 2*0.9*0.8*0.95"),
    ("betaFactor", [1, 2, 0.01, 0.1], "unavailability", 0.001080919, 1e-9, "hand: 1 - (1 - 0.001)(1 - 0.009^2)"),
    ("trendRul", [SIMBAD_PTS, 1.0], "rul", 29.962814645308924, 1e-9, "Simbad rul.ts trendRul (linear branch chosen)"),
    ("trendRul", [SIMBAD_PTS, 1.0], "r2", 0.9998409680659949, 1e-9, "Simbad rul.ts trendRul"),
    ("ageReplacement", [wb("bearing", 2.5, eta=1000), 1, 10], "tStar", 354.574, 1e-5, "scipy minimize_scalar on C(T) with quad"),
    ("spares", [1e-4, 20, 2000, 0.95], "stock", 9, 0, "scipy.stats.poisson(4): fill rate = cdf(S - 1); cdf(7) = 0.949 < 0.95 <= cdf(8) = 0.979, so S - 1 = 8"),
    ("npv", [{"upfront": 1000, "annual": 100}, 3, 0.1], "npv", 1248.6851990984222, 1e-12, "hand: 1000 + 100 (1/1.1 + 1/1.21 + 1/1.331)"),
]

MONTE_CARLO = [
    dict(args=[TRAIN, 20000, 1, 10000], compare=dict(b10=["systemLife", [TRAIN], "b10"], b50=["systemLife", [TRAIN], "b50"],
                                                      mttf=["systemLife", [TRAIN], "mttf"], r=["rel", [TRAIN, 10000], ""]),
         tol=0.03, why="20,000 simulated trains, seed 1"),
    dict(args=[WARM, 20000, 7, 6000], compare=dict(r=["rel", [WARM, 6000], ""], mttf=["mttfNode", [WARM], ""]),
         tol=0.03, why="warm standby by simulation"),
]


def get(obj, path):
    for k in [p for p in path.split(".") if p]:
        obj = obj[k]
    return obj


def build():
    cases = [dict(fn=fn, args=args, expect=FN[fn](*args), why=why) for fn, args, why in CALLS]
    refs = [dict(fn=fn, args=args, path=p, value=v, tol=t, source=s) for fn, args, p, v, t, s in REFS]
    return dict(about="Reliability tools: shared cases for reliability/reliability.py and PlantPulse src/monitoring/reliability.ts. "
                      "'cases' must match to 1e-6 relative in both languages; 'references' are independent values with their tolerance and source; "
                      "'monteCarlo' must land within tol (relative) of the analytic value.",
                cases=cases, references=refs, monteCarlo=MONTE_CARLO)


def write_ts(data, path):
    body = json.dumps(data, indent=1)
    Path(path).write_text(
        "// Generated from docs/shared-cases/reliability.json in Simbad001/plant-condition-monitoring "
        "(reliability/make_cases.py --ts). Do not edit by hand.\n"
        "// The same cases are checked on the Python side by reliability/test_shared_cases.py.\n"
        "export type SharedCase = { fn: string; args: unknown[]; expect: unknown; why: string };\n"
        "export type SharedRef = { fn: string; args: unknown[]; path: string; value: number; tol: number; source: string };\n"
        "export type SharedMc = { args: unknown[]; compare: Record<string, [string, unknown[], string]>; tol: number; why: string };\n"
        "export const reliabilityCases: { about: string; cases: SharedCase[]; references: SharedRef[]; monteCarlo: SharedMc[] } =\n"
        f"{body};\n", encoding="utf-8", newline="\n")


if __name__ == "__main__":
    if "--ts" in sys.argv and Path(OUT).exists() and "--rebuild" not in sys.argv:
        data = json.loads(OUT.read_text(encoding="utf-8"))
    else:
        data = build()
        OUT.write_text(json.dumps(data, indent=1) + "\n", encoding="utf-8", newline="\n")
        print(f"wrote {OUT} ({len(data['cases'])} cases, {len(data['references'])} references)")
    if "--ts" in sys.argv:
        p = sys.argv[sys.argv.index("--ts") + 1]
        write_ts(data, p)
        print(f"wrote {p}")
