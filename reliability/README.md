# Reliability and system life

Started 30 Dec 2026.

## The story

- **Task:** turn the plant's repair records and component data into answers a maintenance planner needs: how long a part type lasts, how long a whole machine train lasts, how available a machine is, when to replace before failure, how many spares to hold, whether to repair or replace, and which failure modes to tackle first.
- **Problem:** these answers sit in scattered spreadsheets and handbooks, each with its own formula and rounding. The browser app (PlantPulse) and the Python side must give the same number for the same input, or nobody trusts either.
- **Solution:** one plain-Python module (`reliability.py`, standard library only) and a line-by-line TypeScript twin in PlantPulse (`src/monitoring/reliability.ts`). Both are checked against one file of shared cases, `docs/shared-cases/reliability.json`, to 1e-6 relative. Each number in that file is also checked against an independent value (Simbad, a published example, scipy or a hand calculation).

## Files

| file | what |
|---|---|
| `reliability.py` | all the tools below |
| `make_cases.py` | builds `docs/shared-cases/reliability.json`; `--ts PATH` also writes the TypeScript copy for PlantPulse (`src/monitoring/reliability-cases.ts`) |
| `test_reliability.py` | closed forms, hand calculations, scipy cross-checks (26 tests) |
| `sources/` | downloaded reference pages used for the checks, listed in `sources/sources.md` |
| `test_shared_cases.py` | the shared cases, the independent references and the Monte Carlo checks (81 checks) |

Run: `python -I test_reliability.py` and `python -I test_shared_cases.py` (numpy and scipy are used only in the tests). After changing `reliability.py`, run `python -I make_cases.py` and then `python -I make_cases.py --ts <PlantPulse>/src/monitoring/reliability-cases.ts`, and run both test sets in both repos.

## Formulas (every symbol in words)

Time is in whatever unit the caller uses; the examples use hours.

### 1. Weibull life of one part type

- Probability a part still works at time t: **R(t) = exp(-(t/eta)^beta)**. beta (shape) says how failures spread: below 1 early failures, about 1 random, above 1 wear-out. eta (scale) is the time by which 63.2 % have failed.
- **B-life:** the time by which a fraction q has failed, B_q = eta * (-ln(1-q))^(1/beta). B10 means q = 0.1, B50 is the median life.
- **Mean life:** MTTF = eta * Gamma(1 + 1/beta), Gamma being the gamma function.
- **From a B10:** eta = B10 / (-ln 0.9)^(1/beta).
- **Rank regression** (`weibull_rr`), the same as Simbad `src/lib/fleet-life.ts` `weibullFit`: sort all units (failed and still running) by hours. For each failure, the adjusted rank is rank = previous rank + (N + 1 - previous rank) / (1 + units from this one to the end), where N is the number of units. This is Johnson's method; it lets units still running (suspensions) push the life up. The median rank is F = (rank - 0.3) / (N + 0.4) (Bernard). Then fit a straight line y = beta*x + c by least squares, with x = ln t and y = ln(-ln(1-F)). eta = exp(mean x - mean y / beta). R^2 is the squared correlation.
- **Maximum likelihood** (`weibull_mle`): choose beta and eta that make the observed failures and survivals most likely. beta solves sum(t^beta ln t) / sum(t^beta) - 1/beta - (mean of ln t over failures) = 0, with the sums over all units. Then eta = (sum t^beta / r)^(1/beta), r being the number of failures. Bisection on ln beta in [0.01, 100]. Times are divided by the largest one first so t^beta cannot overflow.

### 2. MTBF, MTTR, availability per machine (`machine_stats`)

Input: closed cases {machine, failed_at, restored_at} and a period [start, end]. Times are hours or ISO strings; strings without an offset are read as UTC.
- uptime = period length - downtime inside the period (a repair running past the end is cut at the end)
- **MTBF** (mean time between failures) = uptime / number of failures in the period
- **MTTR** (mean time to repair) = mean of (restored_at - failed_at)
- **failure rate** = 1 / MTBF (failures per hour)
- **availability** = MTBF / (MTBF + MTTR)

Open cases (no restored_at) are counted and shown, but left out of the figures.

### 3. Availability blocks

Each value below is the probability that a block is working (an availability, or a reliability at one time).
- **series** (all needed): product of the values
- **parallel** (one is enough): 1 - product of (1 - value)
- **k-of-n, identical units:** sum over i = k..n of C(n,i) a^i (1-a)^(n-i), where a is the availability of one unit and C(n,i) the number of ways to pick i of n
- **k-of-n, different units:** builds the distribution of the number of working units one unit at a time, then adds the cases with k or more
- **standby, constant failure rates** (`standby_exp`): unit 1 runs at failure rate l1. Unit 2 waits and takes over when unit 1 fails, if the changeover works (probability p). While waiting, unit 2 fails at a times its running rate l2: a = 0 cold, between 0 and 1 warm, a = 1 hot. R(t) = e^(-l1 t) + p l1 e^(-l2 t) (1 - e^(-d t)) / d, with d = l1 + a l2 - l2. When d is 0 the last factor becomes t, which gives the textbook cold standby e^(-l t)(1 + p l t).
- **beta-factor common cause** (`beta_factor`): k-of-n identical units, each unavailable with probability q. A fraction beta of q is a common cause that takes out all units at once. The independent part is qi = (1-beta) q and the common part is qc = beta q. Group availability = (1 - qc) * kofn(k, n, 1 - qi).

### 4. Replace before failure (`age_replacement`, Barlow-Proschan)

Replace at age T, or at failure if that comes first. The cost per hour is **C(T) = (Cp R(T) + Cf (1 - R(T))) / integral from 0 to T of R(t) dt**. Here Cp is the cost of a planned replacement and Cf the cost of a failure (Cp < Cf). The tool evaluates C on 400 grid points out to where R drops below 1e-9, then refines between the neighbours of the best point by golden-section search. The integral uses Simpson's rule with t = T u^2, 400 intervals. Running to failure costs Cf / MTTF per hour; saving = 1 - C(T*) / (Cf / MTTF). If the best point is the end of the grid (constant or falling hazard, beta <= 1), the answer is "run to failure" (T* = None).

### 5. Spares (`spares`)

Demand in one lead time is Poisson with mean m = failure rate x installed units x lead time. With S parts on the shelf (one-for-one reordering), the **fill rate** is the share of demands served from stock: P(D <= S - 1). The **no stock-out probability** over one lead time is P(D <= S). **Expected backorders** = sum over d > S of (d - S) P(d). The tool returns the smallest S whose fill rate meets the target. ln(d!) is built by summing logarithms, so a large m does not overflow.

### 6. Repair or replace (`npv`, `repair_or_replace`)

**Present value** of an option = upfront + sum over years y = 1..N of annual_y / (1 + r)^y - salvage / (1 + r)^N. r is the discount rate. annual is one number that grows by `growth` each year, or a list with one value per year. **Equivalent annual cost** = NPV * r / (1 - (1 + r)^-N), or NPV / N when r = 0. The option with the lower present value is cheaper.

### 7. FMEA (`fmea`, `criticality_matrix`)

- S (severity), O (occurrence), D (detection) are whole numbers 1..10.
- RPN = S x O x D.
- Severity 9 or 10 is flagged and listed first whatever its RPN, because a rare but dangerous mode must not hide behind a low product.
- Criticality buckets on S x O are an example policy, to be tuned per site: high if S*O >= 40, or if S >= 9 and O >= 3; medium if S*O >= 15; else low.

### 8. System life from a block tree (`system_life` and friends)

A tree in JSON:
```
{"type": "weibull", "name": "seal", "beta": 1.2, "b10": 15000}      (or "eta" instead of "b10")
{"type": "series" | "parallel", "children": [...]}
{"type": "kofn", "k": 2, "children": [...]}
{"type": "standby", "switch": 0.95, "dormant": 0.0, "children": [primary, spare]}
```
- **R_sys(t)** follows the block rules above, applied to the children's R(t).
- **Standby with any lives:** R(t) = R1(t) + p * integral from 0 to t of R2(t - (1-a) x) dF1(x). F1 = 1 - R1 is the primary's failure probability. The spare starts when the primary fails at x, and by then it has already aged a*x. This gives the exponential formula above when the lives are exponential, and hot standby R1 + p (1 - R1) R2 when a = 1. The integral uses the midpoint rule on 256 slices of F1.
- **System B10 / B50:** root of R_sys(t) = 1 - q. The bracket doubles from t = 1, then bisection to 1e-13 relative.
- **System MTTF** = integral of R_sys(t) from 0 to where R_sys < 1e-12. Simpson's rule, 2000 intervals, with t = T u^2 so that points crowd near 0, where R falls fastest when beta < 1.
- **Hazard share at time t:** how much of the system's failure risk at t comes from each block. For each block, take the Birnbaum importance (R_sys with the block forced working minus R_sys with it forced failed), multiply by the block's failure density at t, and divide by the total of these over all blocks. In a series system this is h_i / sum h, where h_i = (beta/eta)(t/eta)^(beta-1) is the block's hazard rate. Standby nodes are counted as one block. Shares are also added up by block name, so four leaves called "bearing" give one bearing share.
- **Redundancy gain:** the same tree without redundancy (parallel becomes its first branch, k-of-n becomes its first k children in series, standby becomes the primary only). Gain = B10 with redundancy / B10 without, and the same for MTTF.
- **Monte Carlo check** (`monte_carlo`): at most 20,000 simulated systems with a fixed seed. Each leaf life is eta (-ln(1-u))^(1/beta). Series takes the shortest life, parallel the longest, k-of-n the k-th longest. Standby gives the primary's life plus the spare's life minus the age a x t1 the spare built up while waiting; that is zero if the switch failed or the spare died while waiting. The generator is Mulberry32, and the Python and TypeScript versions give the same numbers bit for bit.

### 9. Live update

- **Conditional reliability:** a unit that has survived to age a survives another t with probability R(a+t) / R(a).
- **Remaining life at age a:** mean = integral from a on of R / R(a); median and B10 of the remaining time come from the roots of R(a+x)/R(a) = 0.5 and 0.9.
- **Trend remaining life** (`trend_rul`): a straight-line fit of a health value against hours, extended to a limit. This is the linear branch of Simbad `rul.ts` (`fitOnce`/`trendRul`). With x = hours since the first point, hit = (limit - intercept) / slope and remaining = hit - last x. A crossing before the last point gives 0 if the last value is already past the limit, otherwise no answer. A flat or wrong-way slope gives no answer. Range: the same with the slope one standard error steeper or flatter (sqrt(SSE / (n-2) / Sxx)); the flatter slope may never reach the limit. `direction="falling"` is for a health score that drops towards a lower limit. Simbad also tries an exponential fit and keeps the better R^2; this tool is linear only, so the two agree where Simbad picks the linear fit (checked in the shared cases).

## Worked example (from the task) recomputed

Train: 4 bearings (B10 20,000 h, beta 1.5), 1 gear (B10 40,000 h, beta 2.5), 1 seal (B10 15,000 h, beta 1.2), all in series.

| quantity | task said | this tool | independent check |
|---|---|---|---|
| system B10 | about 6,004 h | 6,004.25 h | scipy brentq 6,004.25 |
| system B50 | about 22,365 h | 22,364.93 h | scipy brentq 22,364.93 |
| system MTTF | about 25,736 h | 25,735.65 h | mpmath.quad with break points 25,735.6478 |
| hazard share at B10: bearings / seal / gear | ~70 % / ~28 % / ~1.5 % | 70.06 % / 28.39 % / 1.55 % | h_i / sum h by hand |
| two trains in parallel, B10 | about 14,784 h | 14,783.85 h | scipy brentq |
| R(15,000)/R(10,000) | about 0.843 | 0.8427 | numpy |
| "0.922 new" | | 0.9218 = R(5,000) of a new train | it is the same 5,000 h window for a new train, so the worn train (0.843) is clearly worse than a new one (0.922) |

The only difference is the MTTF: 25,735.65 h here, against "about 25,736". scipy `quad` from 0 to infinity gives 25,736.44 h, but with a "roundoff error" warning. Splitting the range, or using mpmath, gives 25,735.6478, which matches this tool to 1e-10. So 25,736 is the rounded value of a slightly inaccurate quad result; the correct figure is 25,735.6 h. Monte Carlo (20,000 lives, seed 1): B10 6,060, B50 22,379, mean 25,754; all within 1 % of the exact values.

Redundancy: two trains in parallel raise B10 by x2.46 but MTTF only by x1.37 (35,379 h). Redundancy helps the early part of life most.

## Sources and checks

- Rank regression: Simbad `src/lib/fleet-life.ts` `weibullFit`, run on 30 Dec 2026 on four data sets. The shared cases hold its beta, eta and R^2 to 1e-9. Lives placed exactly on Bernard ranks of beta 2 / eta 10,000 give back beta 2 and eta 10,000 (the Simbad duty-life test).
- Maximum likelihood with suspensions: NIST/SEMATECH e-Handbook of Statistical Methods, section 8.4.1.3 "A Weibull maximum likelihood estimation example" (https://itl.nist.gov/div898/handbook/apr/section4/apr413.htm, saved in `sources/`, see `sources/sources.md`). The data are 10 failures (54 to 386 h) and 10 units removed at 500 h. NIST gives shape 1.7208, characteristic life 606.5280 h and log-likelihood -75.135; this tool gives 1.720797, 606.5276 and -75.1346. This is a shared reference case.
- Maximum likelihood, no suspensions: Lieblein and Zelen's 23 ball-bearing lives (millions of revolutions), the classic example in Lawless, *Statistical Models and Methods for Lifetime Data* (Wiley), give beta 2.102 and eta 81.88. The Lawless figures are quoted from memory and were not re-read for this work, but scipy `weibull_min.fit(floc=0)` gives the same (2.10206, 81.8783). With suspensions, the tool was checked against scipy Nelder-Mead on the censored log-likelihood (two data sets, 1e-6).
- Standby, k-of-n and beta-factor: hand calculations in the tests and references, for example 2-of-3 at 0.9 = 0.972, cold standby e^-1 (1 + 0.9) = 0.69897, and 1oo2 with 10 % common cause = 0.001080919.
- Age replacement: scipy `minimize_scalar` on C(T) with `quad` (T* = 354.574 for beta 2.5, eta 1000, Cp 1, Cf 10), and the optimality condition h(T) * integral R - F(T) = Cp / (Cf - Cp).
- Spares: scipy.stats.poisson cdf and pmf.
- NPV: a hand sum (1000 + 100 (1/1.1 + 1/1.21 + 1/1.331) = 1248.685).
- Trend: Simbad `rul.ts` `trendRul` on a linear case (remaining time 29.9628 h, R^2 0.99984).

## Limits

- Independence: every block rule assumes that blocks fail independently. Use the beta-factor block or a separate common-cause leaf for shared causes such as the same oil or the same power feed.
- Few failures: a Weibull fit from 5 failures has wide confidence bounds (not computed here). Treat B10 from such a fit as a rough figure.
- Standby: one spare per standby node (nest nodes for more), and the switch is tried once. A spare that fails while waiting is not noticed until it is needed.
- Hazard shares treat a standby node as one block.
- The FMEA buckets and the 0.95 fill rate are example policies, not values from a standard.
- MTBF from a short period with few failures is uncertain; no confidence interval is given.
