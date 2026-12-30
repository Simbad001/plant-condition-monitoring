"""Reliability and system-life tools for the plant platform (started 30 Dec 2026).

Plain Python (math only), so that src/monitoring/reliability.ts in PlantPulse can follow it line by line and give
the same numbers. Every function returns plain dicts / numbers; output keys are the same as on the TypeScript side.
See README.md for the formulas and the sources each part was checked against.

Time unit: whatever the caller uses (hours throughout the examples). Weibull: R(t) = exp(-(t/eta)^beta).
"""
import json
import math

LN09 = -math.log(0.9)          # -ln(0.9): turns a B10 life into the Weibull scale eta


# ---------------------------------------------------------------- 1. Weibull: one population

def eta_from_b10(b10, beta):
    """Weibull scale from a B10 life (10 % failed by b10): eta = B10 / (-ln 0.9)^(1/beta)."""
    return b10 / LN09 ** (1.0 / beta)


def reliability(beta, eta, t):
    """Probability of still working at t."""
    return math.exp(-((t / eta) ** beta)) if t > 0 else 1.0


def b_life(beta, eta, q):
    """Time by which the fraction q has failed (q = 0.1 -> B10)."""
    return eta * (-math.log(1.0 - q)) ** (1.0 / beta)


def mttf(beta, eta):
    """Mean time to failure, eta * Gamma(1 + 1/beta)."""
    return eta * math.gamma(1.0 + 1.0 / beta)


def weibull_rr(failures, suspensions=()):
    """Median-rank regression, the same as Simbad src/lib/fleet-life.ts weibullFit: Johnson adjusted ranks for
    suspensions, Bernard median rank F = (rank - 0.3)/(N + 0.4), least squares of y = ln(-ln(1-F)) on x = ln t.
    Returns None for fewer than 2 failures."""
    f = [x for x in failures if x > 0]
    s = [x for x in suspensions if x > 0]
    if len(f) < 2:
        return None
    items = sorted([(t, True) for t in f] + [(t, False) for t in s], key=lambda u: u[0])   # stable, as JS sort
    n_all = len(items)
    prev = 0.0
    xs, ys = [], []
    for i, (t, fail) in enumerate(items):
        if not fail:
            continue
        rank = prev + (n_all + 1 - prev) / (1 + (n_all - i))     # Johnson adjusted rank, reverse rank = N - i
        prev = rank
        F = (rank - 0.3) / (n_all + 0.4)
        xs.append(math.log(t))
        ys.append(math.log(-math.log(1 - F)))
    n = len(xs)
    mx, my = sum(xs) / n, sum(ys) / n
    sxy = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
    sxx = sum((x - mx) ** 2 for x in xs)
    syy = sum((y - my) ** 2 for y in ys)
    if not sxx > 0:
        return None
    beta = sxy / sxx
    eta = math.exp(mx - my / beta)
    return dict(beta=beta, eta=eta, r2=(sxy * sxy) / (sxx * syy) if syy > 0 else 0.0,
                failures=len(f), suspensions=len(s), method="rank regression")


def weibull_mle(failures, suspensions=()):
    """Two-parameter Weibull by maximum likelihood with right-censored units (suspensions).
    beta solves  sum(t^b ln t)/sum(t^b) - 1/b - mean(ln t over failures) = 0  (sums over all units),
    then eta = (sum t^beta / r)^(1/beta), r = number of failures. Times are scaled by the largest one so t^b never
    overflows. Bisection on ln(beta) in [ln 0.01, ln 100]. Returns None if there are fewer than 2 distinct failures."""
    f = [x for x in failures if x > 0]
    s = [x for x in suspensions if x > 0]
    if len(f) < 2 or max(f) == min(f):
        return None
    tmax = max(f + s)
    lf = [math.log(t / tmax) for t in f]
    la = lf + [math.log(t / tmax) for t in s]
    r = len(f)
    mlf = sum(lf) / r

    def g(b):
        w = [math.exp(b * x) for x in la]
        sw = sum(w)
        return sum(wi * x for wi, x in zip(w, la)) / sw - 1.0 / b - mlf

    lo, hi = math.log(0.01), math.log(100.0)
    if g(math.exp(lo)) > 0 or g(math.exp(hi)) < 0:
        return None
    for _ in range(200):
        mid = 0.5 * (lo + hi)
        if g(math.exp(mid)) < 0:
            lo = mid
        else:
            hi = mid
        if hi - lo < 1e-15:
            break
    beta = math.exp(0.5 * (lo + hi))
    eta = tmax * (sum(math.exp(beta * x) for x in la) / r) ** (1.0 / beta)
    # log-likelihood in the caller's units: failures add ln f(t), suspensions ln R(t)
    ll = sum(math.log(beta / eta) + (beta - 1) * math.log(t / eta) for t in f) - sum((t / eta) ** beta for t in f + s)
    return dict(beta=beta, eta=eta, loglik=ll, failures=len(f), suspensions=len(s), method="maximum likelihood")


def weibull_summary(beta, eta):
    """B10, B50 and MTTF of one Weibull."""
    return dict(b10=b_life(beta, eta, 0.1), b50=b_life(beta, eta, 0.5), mttf=mttf(beta, eta))


# ---------------------------------------------------------------- 2. MTBF / MTTR from closed cases

def _hours(x):
    """A time as hours: numbers are taken as hours already, ISO strings are converted (UTC if no offset)."""
    if isinstance(x, (int, float)):
        return float(x)
    from datetime import datetime, timezone
    d = datetime.fromisoformat(str(x).replace("Z", "+00:00"))
    if d.tzinfo is None:
        d = d.replace(tzinfo=timezone.utc)
    return d.timestamp() / 3600.0


def machine_stats(cases, start, end):
    """MTBF, MTTR, failure rate and availability per machine over the period [start, end].
    cases: [{machine, failed_at, restored_at}] (hours or ISO times). Only closed cases (restored_at set) whose failure
    lies in the period count. Uptime = period length - downtime inside the period; MTBF = uptime / failures;
    MTTR = mean of restored_at - failed_at; failure rate = 1 / MTBF; availability = MTBF / (MTBF + MTTR)."""
    t0, t1 = _hours(start), _hours(end)
    if not t1 > t0:
        raise ValueError("period end must be after its start")
    per = {}
    for c in cases:
        if c.get("restored_at") is None:
            per.setdefault(c["machine"], {"n": 0, "down": 0.0, "repair": 0.0, "open": 0})["open"] += 1
            continue
        a, b = _hours(c["failed_at"]), _hours(c["restored_at"])
        if b < a:
            raise ValueError(f"restored before failed on {c['machine']}")
        m = per.setdefault(c["machine"], {"n": 0, "down": 0.0, "repair": 0.0, "open": 0})
        if a < t0 or a > t1:
            continue
        m["n"] += 1
        m["repair"] += b - a
        m["down"] += min(b, t1) - a
    out = []
    for name in sorted(per):
        m = per[name]
        up = (t1 - t0) - m["down"]
        if m["n"] == 0:
            out.append(dict(machine=name, failures=0, openCases=m["open"], uptime=up, mtbf=None, mttr=None,
                            failureRate=None, availability=None))
            continue
        mtbf = up / m["n"]
        mttr = m["repair"] / m["n"]
        out.append(dict(machine=name, failures=m["n"], openCases=m["open"], uptime=up, mtbf=mtbf, mttr=mttr,
                        failureRate=1.0 / mtbf, availability=mtbf / (mtbf + mttr)))
    return out


# ---------------------------------------------------------------- 3. Availability / reliability blocks

def series(values):
    """All must work: product."""
    p = 1.0
    for v in values:
        p *= v
    return p


def parallel(values):
    """One of them is enough: 1 - product of (1 - value)."""
    q = 1.0
    for v in values:
        q *= 1.0 - v
    return 1.0 - q


def k_of_n_identical(k, n, a):
    """At least k of n identical units work: sum over i = k..n of C(n,i) a^i (1-a)^(n-i)."""
    return sum(math.comb(n, i) * a ** i * (1 - a) ** (n - i) for i in range(k, n + 1))


def k_of_n(k, values):
    """At least k of the given (different) units work. dist[j] = probability that exactly j work, built unit by unit."""
    dist = [1.0]
    for v in values:
        nd = [0.0] * (len(dist) + 1)
        for j, p in enumerate(dist):
            nd[j] += p * (1 - v)
            nd[j + 1] += p * v
        dist = nd
    return sum(dist[k:])


def standby_exp(rate1, rate2, t, switch=1.0, dormant=0.0):
    """Two units, the second waits in standby; exponential lives (constant failure rates rate1, rate2).
    dormant = fraction of rate2 the waiting unit has while it waits: 0 cold, between 0 and 1 warm, 1 hot.
    switch = probability the changeover works. R(t) = e^(-l1 t) + p l1 e^(-l2 t) (1 - e^(-d t)) / d, d = l1 + a l2 - l2;
    d -> 0 gives the cold equal-rate case e^(-l t)(1 + p l t)."""
    d = rate1 + dormant * rate2 - rate2
    frac = t if abs(d * t) < 1e-12 else -math.expm1(-d * t) / d
    return math.exp(-rate1 * t) + switch * rate1 * math.exp(-rate2 * t) * frac


def beta_factor(k, n, q, beta):
    """k-out-of-n group of identical units, each unavailable with probability q; a fraction beta of q is a common
    cause that takes out all units at once. Independent part qi = (1-beta) q, common part qc = beta q.
    Group availability = (1 - qc) * kofn(k, n, 1 - qi)."""
    qi, qc = (1 - beta) * q, beta * q
    a = (1 - qc) * k_of_n_identical(k, n, 1 - qi)
    return dict(availability=a, unavailability=1 - a, independentOnly=1 - k_of_n_identical(k, n, 1 - q))


# ---------------------------------------------------------------- 8. Block tree (system life)
# Node JSON: {"type": "weibull", "name", "beta", "eta" or "b10"} | {"type": "series" | "parallel", "children"} |
# {"type": "kofn", "k", "children"} | {"type": "standby", "switch", "dormant", "children": [primary, spare]}.
# Standby: the spare starts when the primary fails (if the switch works, probability "switch"). While waiting it ages at
# "dormant" times the running rate (0 cold, 1 hot). R = R1(t) + p * integral_0^t R2(t - (1-a) x) dF1(x).

STANDBY_STEPS = 256      # midpoint Stieltjes steps for the standby integral
SIMPSON_STEPS = 2000     # Simpson intervals for integrals of R


def _eta(node):
    return node["eta"] if "eta" in node else eta_from_b10(node["b10"], node["beta"])


def rel(node, t, override=None):
    """System reliability of a node at time t. override: {id(node): value} forces a block's reliability (used for
    importance measures)."""
    if override and id(node) in override:
        return override[id(node)]
    if t <= 0:
        return 1.0
    ty = node["type"]
    if ty == "weibull":
        return math.exp(-((t / _eta(node)) ** node["beta"]))
    ch = node["children"]
    if ty == "series":
        return series([rel(c, t, override) for c in ch])
    if ty == "parallel":
        return parallel([rel(c, t, override) for c in ch])
    if ty == "kofn":
        return k_of_n(node["k"], [rel(c, t, override) for c in ch])
    if ty == "standby":
        p1, p2 = ch
        p = node.get("switch", 1.0)
        a = node.get("dormant", 0.0)
        r1 = rel(p1, t, override)
        if a >= 1.0:
            return r1 + p * (1 - r1) * rel(p2, t, override)
        m = STANDBY_STEPS
        acc = 0.0
        f_prev = 0.0
        for i in range(1, m + 1):
            x = t * i / m
            f_now = 1.0 - rel(p1, x, override)
            xm = t * (i - 0.5) / m
            acc += (f_now - f_prev) * rel(p2, t - (1 - a) * xm, override)
            f_prev = f_now
        return r1 + p * acc
    raise ValueError(f"unknown node type {ty}")


def _validate(node):
    ty = node.get("type")
    if ty == "weibull":
        if not (node.get("beta", 0) > 0 and (node.get("eta", 0) > 0 or node.get("b10", 0) > 0)):
            raise ValueError(f"Weibull leaf {node.get('name')} needs beta > 0 and eta or b10 > 0")
        return
    if ty not in ("series", "parallel", "kofn", "standby"):
        raise ValueError(f"unknown node type {ty}")
    ch = node.get("children") or []
    if not ch:
        raise ValueError(f"{ty} node needs children")
    if ty == "kofn" and not (1 <= node.get("k", 0) <= len(ch)):
        raise ValueError("kofn needs 1 <= k <= number of children")
    if ty == "standby":
        if len(ch) != 2:
            raise ValueError("standby needs exactly two children: primary and spare (nest for more spares)")
        if not (0 <= node.get("switch", 1.0) <= 1 and 0 <= node.get("dormant", 0.0) <= 1):
            raise ValueError("standby switch and dormant must be between 0 and 1")
    for c in ch:
        _validate(c)


def _horizon(fn, level=1e-12):
    """A time by which fn(t) has dropped below level (doubling from 1)."""
    t = 1.0
    for _ in range(200):
        if fn(t) < level:
            return t
        t *= 2.0
    return t


def _simpson_r(fn, a, b, n=SIMPSON_STEPS):
    """Integral of fn from a to b with t = a + (b-a) u^2 (puts points near a, where R falls fastest for beta < 1),
    composite Simpson on u in [0, 1]."""
    if b <= a:
        return 0.0
    span = b - a
    h = 1.0 / n
    acc = 0.0
    for i in range(n + 1):
        u = i * h
        w = 1 if i in (0, n) else (4 if i % 2 else 2)
        acc += w * fn(a + span * u * u) * 2 * span * u
    return acc * h / 3.0


def _root(fn, target, lo=0.0):
    """Smallest t > lo with fn(t) = target, fn falling: doubling bracket then bisection to 1e-13 relative."""
    hi = max(lo, 0.0) + 1.0
    for _ in range(200):
        if fn(hi) <= target:
            break
        lo, hi = hi, hi * 2.0
    else:
        return None
    for _ in range(300):
        mid = 0.5 * (lo + hi)
        if fn(mid) > target:
            lo = mid
        else:
            hi = mid
        if hi - lo <= 1e-13 * hi:
            break
    return 0.5 * (lo + hi)


def b_life_node(node, q):
    return _root(lambda t: rel(node, t), 1.0 - q)


def mttf_node(node):
    f = lambda t: rel(node, t)
    return _simpson_r(f, 0.0, _horizon(f))


def _units(node, out=None):
    """Blocks whose hazard is reported: Weibull leaves, and standby nodes taken whole."""
    if out is None:
        out = []
    if node["type"] in ("weibull", "standby"):
        out.append(node)
    else:
        for c in node["children"]:
            _units(c, out)
    return out


def _density(node, t):
    if node["type"] == "weibull":
        e, b = _eta(node), node["beta"]
        return b / e * (t / e) ** (b - 1) * math.exp(-((t / e) ** b))
    h = 1e-4 * t
    return (rel(node, t - h) - rel(node, t + h)) / (2 * h)


def hazard_shares(tree, t):
    """Share of the system's failure density at t from each block: Birnbaum importance (R_sys with the block forced
    working minus forced failed) times the block's failure density, normalised. For a series system this is
    h_i / sum h. Grouped by block name as well."""
    tree = json.loads(json.dumps(tree))      # own copy: a block listed twice must still count as two blocks
    units = _units(tree)
    raw = []
    for u in units:
        ib = rel(tree, t, {id(u): 1.0}) - rel(tree, t, {id(u): 0.0})
        raw.append(ib * _density(u, t))
    tot = sum(raw)
    shares = [dict(name=u.get("name", u["type"]), share=r / tot if tot > 0 else 0.0) for u, r in zip(units, raw)]
    groups = {}
    for s in shares:
        groups[s["name"]] = groups.get(s["name"], 0.0) + s["share"]
    return dict(t=t, units=shares, groups=groups)


def _strip(node):
    """The same tree with no redundancy: parallel -> first child, k-of-n -> first k children in series,
    standby -> primary only."""
    ty = node["type"]
    if ty == "weibull":
        return node
    ch = node["children"]
    if ty == "parallel" or ty == "standby":
        return _strip(ch[0])
    if ty == "kofn":
        return {"type": "series", "children": [_strip(c) for c in ch[:node["k"]]]}
    return {"type": "series", "children": [_strip(c) for c in ch]}


def redundancy_gain(tree):
    base = _strip(tree)
    w = dict(b10=b_life_node(tree, 0.1), mttf=mttf_node(tree))
    wo = dict(b10=b_life_node(base, 0.1), mttf=mttf_node(base))
    return dict(withRedundancy=w, withoutRedundancy=wo, b10Gain=w["b10"] / wo["b10"], mttfGain=w["mttf"] / wo["mttf"])


def system_life(tree, t=None):
    """R(t), B10, B50, MTTF and hazard shares (at t, or at B10 if no t given)."""
    _validate(tree)
    b10, b50 = b_life_node(tree, 0.1), b_life_node(tree, 0.5)
    at = t if t is not None else b10
    return dict(b10=b10, b50=b50, mttf=mttf_node(tree), t=at, r=rel(tree, at), shares=hazard_shares(tree, at))


# ---------------------------------------------------------------- Monte Carlo cross-check

class Mulberry32:
    """Small seeded generator, bit-for-bit the same as the TypeScript one."""

    def __init__(self, seed):
        self.a = seed & 0xFFFFFFFF

    def __call__(self):
        M = 0xFFFFFFFF
        self.a = (self.a + 0x6D2B79F5) & M
        t = self.a
        t = ((t ^ (t >> 15)) * (t | 1)) & M
        t = (t ^ ((t + (((t ^ (t >> 7)) * (t | 61)) & M)) & M)) & M
        return ((t ^ (t >> 14)) & M) / 4294967296.0


def _sample(node, rnd):
    ty = node["type"]
    if ty == "weibull":
        return _eta(node) * (-math.log(1.0 - rnd())) ** (1.0 / node["beta"])
    if ty == "standby":
        t1 = _sample(node["children"][0], rnd)
        life2 = _sample(node["children"][1], rnd)
        ok = rnd() < node.get("switch", 1.0)
        a = node.get("dormant", 0.0)
        if not ok or a * t1 >= life2:
            return t1
        return t1 + (life2 - a * t1)
    lives = [_sample(c, rnd) for c in node["children"]]
    if ty == "series":
        return min(lives)
    if ty == "parallel":
        return max(lives)
    k = node["k"]
    return sorted(lives, reverse=True)[k - 1]


def monte_carlo(tree, n=20000, seed=1, t=None):
    """Simulated system lives (n <= 20,000): B10, B50, mean and, if t is given, the fraction still working at t."""
    _validate(tree)
    if n > 20000:
        raise ValueError("at most 20,000 trials")
    rnd = Mulberry32(seed)
    lives = sorted(_sample(tree, rnd) for _ in range(n))
    out = dict(n=n, b10=lives[int(0.1 * n)], b50=lives[int(0.5 * n)], mttf=sum(lives) / n)
    if t is not None:
        out["r"] = sum(1 for x in lives if x > t) / n
    return out


# ---------------------------------------------------------------- 9. Live update at age a

def conditional(tree, age, t):
    """Probability that a unit which has survived to age also survives the next t: R(age + t) / R(age)."""
    ra = rel(tree, age)
    return rel(tree, age + t) / ra if ra > 0 else 0.0


def remaining_life(tree, age):
    """Remaining life of a unit that is still working at age: mean (integral of R from age on / R(age)), median and
    B10 of the remaining time."""
    ra = rel(tree, age)
    if not ra > 0:
        return None
    f = lambda t: rel(tree, t)
    end = _horizon(lambda t: rel(tree, age + t) / ra) + age
    mean = _simpson_r(f, age, end) / ra
    cond = lambda x: rel(tree, age + x) / ra
    return dict(age=age, mean=mean, median=_root(cond, 0.5), b10=_root(cond, 0.9))


def trend_rul(points, threshold, direction="rising"):
    """Remaining time until a health series reaches a threshold, by a straight-line fit (the linear branch of Simbad
    rul.ts fitOnce): x = hours since the first point, hit = (threshold - a) / b, remaining = hit - last x; a hit before
    the last point counts as 0 if the last value is already past the threshold, else no answer. Range: the same with
    the slope one standard error steeper / flatter (flatter may never hit: None). direction "falling" for a health
    score that drops towards a lower limit. points: [{t (hours), v}]."""
    pts = sorted([p for p in points if isinstance(p["v"], (int, float)) and math.isfinite(p["v"])], key=lambda p: p["t"])
    if len(pts) < 3:
        return None
    sgn = 1.0 if direction == "rising" else -1.0
    t0 = pts[0]["t"]
    x = [p["t"] - t0 for p in pts]
    y = [sgn * p["v"] for p in pts]
    thr = sgn * threshold
    n = len(x)
    mx, my = sum(x) / n, sum(y) / n
    sxy = sum((xi - mx) * (yi - my) for xi, yi in zip(x, y))
    sxx = sum((xi - mx) ** 2 for xi in x)
    syy = sum((yi - my) ** 2 for yi in y)
    b = sxy / sxx if sxx > 0 else 0.0
    a = my - b * mx
    r2 = (sxy * sxy) / (sxx * syy) if syy > 0 else 0.0
    last = x[-1]
    sse = sum((yi - a - b * xi) ** 2 for xi, yi in zip(x, y))
    se = math.sqrt(sse / (n - 2) / sxx) if n > 2 and sxx > 0 else 0.0

    def hit(slope):
        if not slope > 0:
            return None
        icpt = my - slope * mx                      # line through the centroid
        h = (thr - icpt) / slope
        if h < last:
            return 0.0 if y[-1] >= thr else None
        return h - last

    rul = hit(b)
    lo, hi = hit(b + se), hit(b - se)
    return dict(slope=sgn * b, r2=r2, rul=rul, rulLow=lo if rul is not None else None,
                rulHigh=hi if rul is not None else None, slopeStdErr=se)


# ---------------------------------------------------------------- 4. Age replacement (Barlow-Proschan)

def age_replacement(node, cp, cf, grid=400):
    """Replace at age T or at failure, whichever comes first. Cost per unit time
    C(T) = (cp R(T) + cf (1 - R(T))) / integral_0^T R(t) dt. Coarse grid on (0, horizon] for the lowest C, then golden
    section between the neighbours. Run to failure costs cf / MTTF. If the best T is at the end of the grid (constant or
    falling hazard), planned replacement does not pay: T* = None."""
    if not (0 < cp < cf):
        raise ValueError("need 0 < planned cost < failure cost")
    f = lambda t: rel(node, t)
    horizon = _horizon(f, 1e-9)
    mt = mttf_node(node)
    c_rtf = cf / mt

    def cost(T):
        r = f(T)
        return (cp * r + cf * (1 - r)) / _simpson_r(f, 0.0, T, 400)

    ts = [horizon * (i / grid) ** 2 for i in range(1, grid + 1)]
    cs = [cost(T) for T in ts]
    i = min(range(grid), key=lambda j: cs[j])
    if i >= grid - 1 or cs[i] >= c_rtf:
        return dict(tStar=None, costRate=c_rtf, runToFailureRate=c_rtf, saving=0.0, mttf=mt)
    lo = ts[i - 1] if i > 0 else 0.0
    hi = ts[i + 1]
    g = (math.sqrt(5) - 1) / 2
    x1, x2 = hi - g * (hi - lo), lo + g * (hi - lo)
    f1, f2 = cost(x1), cost(x2)
    for _ in range(200):
        if f1 < f2:
            hi, x2, f2 = x2, x1, f1
            x1 = hi - g * (hi - lo)
            f1 = cost(x1)
        else:
            lo, x1, f1 = x1, x2, f2
            x2 = lo + g * (hi - lo)
            f2 = cost(x2)
        if hi - lo <= 1e-10 * hi:
            break
    T = 0.5 * (lo + hi)
    c = cost(T)
    return dict(tStar=T, costRate=c, runToFailureRate=c_rtf, saving=1 - c / c_rtf, mttf=mt)


# ---------------------------------------------------------------- 5. Spares (Poisson)

def spares(rate, installed, lead_time, target):
    """Stock level S for a fill-rate target. Demand in one lead time is Poisson with mean m = rate * installed * lead
    time. Fill rate (share of demands served from the shelf, base-stock policy) = P(D <= S - 1); the stock-out free
    probability over a lead time = P(D <= S); expected backorders = sum over d > S of (d - S) P(d)."""
    if not (0 < target < 1):
        raise ValueError("target fill rate must be between 0 and 1")
    m = rate * installed * lead_time
    if not m > 0:
        return dict(mean=0.0, stock=0, fillRate=1.0, noStockout=1.0, backorders=0.0)
    cap = int(m + 20 * math.sqrt(m) + 20)
    lf = 0.0                                    # ln(d!) built by summing logs
    pmf = []
    for d in range(cap + 1):
        if d > 0:
            lf += math.log(d)
        pmf.append(math.exp(d * math.log(m) - m - lf))
    cdf = []
    acc = 0.0
    for p in pmf:
        acc += p
        cdf.append(acc)
    s = 0
    while s < cap and (cdf[s - 1] if s > 0 else 0.0) < target:
        s += 1
    ebo = sum((d - s) * pmf[d] for d in range(s + 1, cap + 1))
    return dict(mean=m, stock=s, fillRate=cdf[s - 1] if s > 0 else 0.0, noStockout=cdf[s], backorders=ebo)


# ---------------------------------------------------------------- 6. Repair or replace (NPV)

def npv(option, years, rate):
    """Present value of an option's costs: upfront + sum over y = 1..N of annual_y / (1+r)^y - salvage / (1+r)^N.
    annual: one number (grows by 'growth' per year from year 1) or a list per year. Also the equivalent annual cost
    EAC = NPV * r / (1 - (1+r)^-N)."""
    ann = option.get("annual", 0.0)
    g = option.get("growth", 0.0)
    total = option.get("upfront", 0.0)
    for y in range(1, years + 1):
        c = ann[y - 1] if isinstance(ann, list) else ann * (1 + g) ** (y - 1)
        total += c / (1 + rate) ** y
    total -= option.get("salvage", 0.0) / (1 + rate) ** years
    eac = total / years if rate == 0 else total * rate / (1 - (1 + rate) ** -years)
    return dict(npv=total, eac=eac)


def repair_or_replace(repair, replace, years, rate):
    a, b = npv(repair, years, rate), npv(replace, years, rate)
    return dict(repair=a, replace=b, cheaper="repair" if a["npv"] <= b["npv"] else "replace",
                difference=abs(a["npv"] - b["npv"]))


# ---------------------------------------------------------------- 7. FMEA

def criticality(s, o):
    """Example criticality buckets on severity x occurrence (tune per site): high if S*O >= 40 or (S >= 9 and O >= 3),
    medium if S*O >= 15, else low."""
    if s * o >= 40 or (s >= 9 and o >= 3):
        return "high"
    return "medium" if s * o >= 15 else "low"


def fmea(rows):
    """rows: [{mode, s, o, d}] with whole numbers 1..10. RPN = S*O*D; severity 9 or 10 is flagged whatever the RPN.
    Sorted: flagged first, then by RPN, then by severity."""
    out = []
    for r in rows:
        for k in ("s", "o", "d"):
            v = r[k]
            if not (isinstance(v, int) and 1 <= v <= 10):
                raise ValueError(f"{r.get('mode')}: {k} must be a whole number 1..10")
        out.append(dict(mode=r["mode"], s=r["s"], o=r["o"], d=r["d"], rpn=r["s"] * r["o"] * r["d"],
                        severityFlag=r["s"] >= 9, criticality=criticality(r["s"], r["o"])))
    out.sort(key=lambda x: (not x["severityFlag"], -x["rpn"], -x["s"]))
    return out


def criticality_matrix(rows):
    """Count of failure modes in each severity x occurrence cell, keyed "S,O", with the bucket of the cell."""
    cells = {}
    for r in rows:
        key = f"{r['s']},{r['o']}"
        c = cells.setdefault(key, dict(s=r["s"], o=r["o"], count=0, bucket=criticality(r["s"], r["o"])))
        c["count"] += 1
    return [cells[k] for k in sorted(cells, key=lambda k: (-cells[k]["s"], -cells[k]["o"]))]
