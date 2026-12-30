r"""Tests for reliability.py: closed forms, hand calculations and scipy cross-checks (30 Dec 2026).
Run: python -I test_reliability.py   -> one line per test and "N passed, M failed"."""
import math
import sys
from pathlib import Path

import numpy as np
from scipy import integrate, optimize, stats

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import reliability as R                               # noqa: E402

PASS, FAIL = [], []


def test(name):
    def deco(fn):
        try:
            fn()
            PASS.append(name); print(f"ok    {name}")
        except AssertionError as e:
            FAIL.append(name); print(f"FAIL  {name}: {e}")
        except Exception as e:                       # a crash is a failed test, not the end of the run
            FAIL.append(name); print(f"FAIL  {name}: crashed with {type(e).__name__}: {e}")
        return fn
    return deco


def close(a, b, rel=1e-6, msg=""):
    assert abs(a - b) <= rel * abs(b) + 1e-12, f"{msg} {a!r} vs {b!r}"


def wb(beta, eta, name="x"):
    return dict(type="weibull", name=name, beta=beta, eta=eta)


# ---- 1. Weibull
@test("MTTF and B-lives of one Weibull leaf by integration / root finding equal the closed forms")
def _():
    for beta in (0.5, 1.0, 1.5, 3.5):
        n = wb(beta, 1000.0)
        close(R.mttf_node(n), R.mttf(beta, 1000.0), 1e-6, f"MTTF beta {beta}")
        for q in (0.1, 0.5):
            close(R.b_life_node(n, q), R.b_life(beta, 1000.0, q), 1e-9, f"B{q} beta {beta}")


@test("eta from B10 round-trips")
def _():
    close(R.b_life(1.5, R.eta_from_b10(20000, 1.5), 0.1), 20000, 1e-12)


@test("rank regression needs 2 failures; suspensions only push eta up")
def _():
    assert R.weibull_rr([5000]) is None
    assert R.weibull_rr([5000], [8000, 9000]) is None
    f = [4000, 6000, 7000, 9000, 12000]
    assert R.weibull_rr(f, [15000] * 3)["eta"] > R.weibull_rr(f)["eta"]


@test("MLE agrees with scipy on a censored sample (60 units, 20 % suspended)")
def _():
    rng = np.random.default_rng(4)
    life = 5000 * rng.weibull(1.7, 60)
    stop = rng.uniform(2000, 12000, 60)
    f = [float(x) for x, s in zip(life, stop) if x <= s]
    s = [float(st) for x, st in zip(life, stop) if x > st]
    m = R.weibull_mle(f, s)

    def nll(p):
        b, e = np.exp(p)
        fa, sa = np.array(f), np.array(s)
        return -(np.sum(np.log(b / e) + (b - 1) * np.log(fa / e) - (fa / e) ** b) - np.sum((sa / e) ** b))
    r = optimize.minimize(nll, [0.0, math.log(5000)], method="Nelder-Mead", options=dict(xatol=1e-12, fatol=1e-13, maxiter=20000))
    close(m["beta"], math.exp(r.x[0]), 1e-6, "beta")
    close(m["eta"], math.exp(r.x[1]), 1e-6, "eta")
    close(m["loglik"], -r.fun, 1e-9, "log-likelihood")


@test("MLE refuses identical failure times and single failures")
def _():
    assert R.weibull_mle([100, 100, 100]) is None
    assert R.weibull_mle([100], [200, 300]) is None


# ---- 2. MTBF / MTTR
@test("machine stats by hand: P-101 three repairs in 2026, K-201 one repair clipped at the year end, open case left out")
def _():
    cases = [
        {"machine": "P-101", "failed_at": "2026-01-10T06:00:00Z", "restored_at": "2026-01-10T14:00:00Z"},
        {"machine": "P-101", "failed_at": "2026-03-01T00:00:00Z", "restored_at": "2026-03-02T00:00:00Z"},
        {"machine": "P-101", "failed_at": "2026-06-15T12:00:00Z", "restored_at": "2026-06-15T16:00:00Z"},
        {"machine": "K-201", "failed_at": "2026-02-01T00:00:00Z", "restored_at": "2026-02-03T00:00:00Z"},
        {"machine": "K-201", "failed_at": "2026-12-31T20:00:00Z", "restored_at": "2027-01-01T08:00:00Z"},
        {"machine": "K-201", "failed_at": "2026-11-01T00:00:00Z", "restored_at": None},
    ]
    out = {m["machine"]: m for m in R.machine_stats(cases, "2026-01-01T00:00:00Z", "2027-01-01T00:00:00Z")}
    p = out["P-101"]
    close(p["uptime"], 8760 - 36); close(p["mtbf"], 8724 / 3); close(p["mttr"], 12)
    close(p["availability"], 2908 / 2920); close(p["failureRate"], 3 / 8724)
    k = out["K-201"]
    assert k["failures"] == 2 and k["openCases"] == 1
    close(k["uptime"], 8760 - 52); close(k["mtbf"], 4354); close(k["mttr"], 30)


@test("machine stats accept plain hours and report no MTBF without failures")
def _():
    out = R.machine_stats([{"machine": "A", "failed_at": 2000, "restored_at": None}], 0, 1000)
    assert out[0]["mtbf"] is None and out[0]["uptime"] == 1000


# ---- 3. Blocks
@test("k-of-n: 1-of-n is parallel, n-of-n is series, identical == different with equal values")
def _():
    v = [0.9, 0.8, 0.95]
    close(R.k_of_n(1, v), R.parallel(v), 1e-12)
    close(R.k_of_n(3, v), R.series(v), 1e-12)
    close(R.k_of_n(2, [0.9] * 4), R.k_of_n_identical(2, 4, 0.9), 1e-12)


@test("standby (exponential): hot = R1 + p (1-R1) R2, and the equal-rate cold limit is continuous")
def _():
    r1, r2 = math.exp(-0.7), math.exp(-1.4)
    close(R.standby_exp(0.001, 0.002, 700, 0.9, 1.0), r1 + 0.9 * (1 - r1) * r2, 1e-12)
    close(R.standby_exp(0.001, 0.001 * (1 + 1e-7), 1000, 0.9, 0.0), R.standby_exp(0.001, 0.001, 1000, 0.9, 0.0), 1e-6)


@test("beta factor 0 gives the independent result; a common cause lowers availability")
def _():
    b0 = R.beta_factor(1, 2, 0.01, 0.0)
    close(b0["availability"], 1 - 0.01 ** 2, 1e-12)
    assert R.beta_factor(1, 2, 0.01, 0.1)["availability"] < b0["availability"]


# ---- 8. Tree
@test("numeric standby integral equals the exponential closed form (warm, a = 0.3)")
def _():
    t = {"type": "standby", "switch": 0.9, "dormant": 0.3, "children": [wb(1, 1000), wb(1, 500)]}
    close(R.rel(t, 700), R.standby_exp(1 / 1000, 1 / 500, 700, 0.9, 0.3), 1e-6)


@test("cold standby MTTF = MTTF1 + p MTTF2 (exponential, 1900 h)")
def _():
    t = {"type": "standby", "switch": 0.9, "dormant": 0.0, "children": [wb(1, 1000), wb(1, 1000)]}
    close(R.mttf_node(t), 1900, 1e-5)


@test("hazard shares: series = h_i / sum h and they add up to 1 in a k-of-n tree")
def _():
    tr = {"type": "series", "children": [wb(1.5, 1000, "a"), wb(3.0, 2000, "b")]}
    h = [1.5 / 1000 * (0.8) ** 0.5, 3.0 / 2000 * (0.4) ** 2]
    sh = R.hazard_shares(tr, 800)["groups"]
    close(sh["a"], h[0] / sum(h), 1e-9)
    tree = {"type": "series", "children": [{"type": "kofn", "k": 2, "children": [wb(1.8, 3e4, "f"), wb(1.8, 3e4, "f"), wb(1.8, 3e4, "f")]}, wb(3, 5e4, "d")]}
    close(sum(u["share"] for u in R.hazard_shares(tree, 20000)["units"]), 1.0, 1e-9)


@test("hazard shares of a k-of-n tree match a finite-difference split of the system density")
def _():
    fans = [wb(1.8, 3e4, "f1"), wb(1.8, 3e4, "f2"), wb(1.8, 3e4, "f3")]
    tree = {"type": "series", "children": [{"type": "kofn", "k": 2, "children": fans}, wb(3, 5e4, "d")]}
    t, dt = 20000.0, 1e-3
    fsys = (R.rel(tree, t - dt) - R.rel(tree, t + dt)) / (2 * dt)
    rd = math.exp(-(t / 5e4) ** 3)
    fd = 3 / 5e4 * (t / 5e4) ** 2 * rd
    rf = math.exp(-(t / 3e4) ** 1.8)
    close(R.hazard_shares(tree, t)["groups"]["d"], R.k_of_n_identical(2, 3, rf) * fd / fsys, 1e-6)


@test("redundancy gain: 2-of-3 is compared with 2 units in series")
def _():
    k = {"type": "kofn", "k": 2, "children": [wb(2, 1000)] * 3}
    g = R.redundancy_gain(k)
    close(g["withoutRedundancy"]["b10"], R.b_life_node({"type": "series", "children": [wb(2, 1000)] * 2}, 0.1), 1e-9)
    assert g["b10Gain"] > 1


@test("bad trees are refused")
def _():
    for bad in ({"type": "kofn", "k": 4, "children": [wb(1, 1)] * 3}, {"type": "gearbox"},
                {"type": "standby", "children": [wb(1, 1)]}, {"type": "weibull", "beta": 0, "eta": 1}):
        try:
            R.system_life(bad)
        except ValueError:
            continue
        raise AssertionError(f"accepted {bad}")


@test("Monte Carlo: same seed same answer, more than 20,000 trials refused")
def _():
    t = {"type": "parallel", "children": [wb(2, 1000), wb(1, 800)]}
    assert R.monte_carlo(t, 2000, 3) == R.monte_carlo(t, 2000, 3)
    try:
        R.monte_carlo(t, 20001)
        raise AssertionError("accepted 20,001")
    except ValueError:
        pass


@test("Mulberry32 first numbers for seed 1 (the TypeScript test checks the same)")
def _():
    g = R.Mulberry32(1)
    close(g(), 0.6270739405881613, 1e-15)
    close(g(), 0.002735721180215478, 1e-12)


# ---- 9. Live update
@test("conditional reliability at age 0 is R(t); exponential remaining life does not depend on age")
def _():
    n = wb(1.7, 5000)
    close(R.conditional(n, 0, 3000), R.rel(n, 3000), 1e-12)
    e = wb(1.0, 4000)
    close(R.remaining_life(e, 7000)["mean"], 4000, 1e-6)
    close(R.remaining_life(e, 7000)["median"], 4000 * math.log(2), 1e-9)
    close(R.remaining_life(n, 0)["mean"], R.mttf(1.7, 5000), 1e-6)


@test("remaining life of a worn Weibull (beta 2) by scipy quad")
def _():
    n = wb(2.0, 5000)
    ra = math.exp(-(3000 / 5000) ** 2)
    ref = integrate.quad(lambda t: math.exp(-(t / 5000) ** 2), 3000, 60000, epsabs=1e-12)[0] / ra
    close(R.remaining_life(n, 3000)["mean"], ref, 1e-6)


@test("trend remaining life: falling is the mirror of rising; past the limit is 0; flat or 2 points is no answer")
def _():
    pts = [{"t": t, "v": 1 - 0.001 * t + e} for t, e in zip(range(0, 600, 100), [0, .01, -.01, .005, 0, -.005])]
    a = R.trend_rul(pts, 0.4, "falling")
    b = R.trend_rul([{"t": p["t"], "v": -p["v"]} for p in pts], -0.4)
    close(a["rul"], b["rul"], 1e-12)
    assert a["rulLow"] <= a["rul"] <= a["rulHigh"]
    assert R.trend_rul(pts[:2], 0.4, "falling") is None
    assert R.trend_rul([{"t": t, "v": 0.5} for t in range(5)], 0.9)["rul"] is None
    assert R.trend_rul([{"t": t, "v": 0.1 * t} for t in range(5)], 0.2)["rul"] == 0.0


# ---- 4. Age replacement
@test("age replacement optimum meets h(T) * integral_0^T R - F(T) = cp / (cf - cp)")
def _():
    beta, eta, cp, cf = 2.5, 1000.0, 1.0, 10.0
    T = R.age_replacement(wb(beta, eta), cp, cf)["tStar"]
    h = beta / eta * (T / eta) ** (beta - 1)
    I = integrate.quad(lambda t: math.exp(-(t / eta) ** beta), 0, T, epsabs=1e-13)[0]
    close(h * I - (1 - math.exp(-(T / eta) ** beta)), cp / (cf - cp), 1e-5)


@test("constant or falling hazard: no planned replacement, saving 0")
def _():
    for beta in (1.0, 0.7):
        r = R.age_replacement(wb(beta, 1000), 1, 10)
        assert r["tStar"] is None and r["saving"] == 0.0


# ---- 5. Spares
@test("spares agree with scipy Poisson (stock, fill rate, backorders)")
def _():
    for rate, n, L, tgt in ((1e-4, 20, 2000, 0.95), (2e-5, 50, 720, 0.99), (5e-4, 200, 1000, 0.9)):
        r = R.spares(rate, n, L, tgt)
        P = stats.poisson(rate * n * L)
        s = r["stock"]
        assert P.cdf(s - 1) >= tgt and (s == 0 or P.cdf(s - 2) < tgt), f"stock {s}"
        close(r["fillRate"], P.cdf(s - 1), 1e-9)
        close(r["noStockout"], P.cdf(s), 1e-9)
        d = np.arange(s + 1, s + 400)
        close(r["backorders"], float(np.sum((d - s) * P.pmf(d))), 1e-6)


# ---- 6. NPV
@test("NPV: zero rate is a plain sum; a list of annual costs is used year by year")
def _():
    close(R.npv({"upfront": 100, "annual": 10}, 5, 0.0)["npv"], 150, 1e-12)
    close(R.npv({"upfront": 100, "annual": 10}, 5, 0.0)["eac"], 30, 1e-12)
    close(R.npv({"annual": [110, 121]}, 2, 0.1)["npv"], 200, 1e-12)
    close(R.npv({"upfront": 1000, "annual": 0, "salvage": 1210}, 2, 0.1)["npv"], 0, 1e-12)


# ---- 7. FMEA
@test("FMEA: severity 9+ goes first whatever the RPN, then RPN; bad scores refused")
def _():
    rows = [{"mode": "a", "s": 5, "o": 8, "d": 8}, {"mode": "b", "s": 9, "o": 1, "d": 1}, {"mode": "c", "s": 6, "o": 6, "d": 6}]
    out = R.fmea(rows)
    assert [r["mode"] for r in out] == ["b", "a", "c"], out
    assert out[0]["severityFlag"] and out[0]["rpn"] == 9
    try:
        R.fmea([{"mode": "x", "s": 11, "o": 1, "d": 1}])
        raise AssertionError("accepted S = 11")
    except ValueError:
        pass
    assert R.criticality(9, 3) == "high" and R.criticality(9, 2) == "medium" and R.criticality(2, 2) == "low"


print(f"\n{len(PASS)} passed, {len(FAIL)} failed")
sys.exit(1 if FAIL else 0)
