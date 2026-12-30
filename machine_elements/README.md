# Machine elements: bearings, fits, oil and fatigue

Started 30 Dec 2026.

## The story

- **Task:** give the plant monitoring work the machine-element numbers it keeps needing: where a bearing's fault lines sit, how long the bearing should last at its duty, how tight its fits are, how thin the oil gets when warm, and how much fatigue life a vibrating part has used up.
- **Problem:** these numbers were spread over the Simbad app, a thesis study and hand notes. The thesis study (Rainflow vs Dirlik, 30 Nov 2026) also found four limits in the fatigue method:
  - The fast spectral method under-predicts damage on spiky signals.
  - Acceleration was used as if it were stress.
  - There was one holder per class.
  - Measurement conditions differed.
- **Solution:** one small Python package with the formulas written out and checked against published values. PlantPulse (TypeScript) has the same code, and both read the same shared cases (`docs/shared-cases/bearings.json`, `fatigue.json`). They agree to 1e-6.

## Files

| file | what |
|---|---|
| `bearings.py` | bearing record and data-quality tag, designation matching, fault frequencies with search band, ISO 281 L10 and Lnm, duty conversion |
| `fits.py` | ISO 286 tolerance grades and fundamental deviations, fits, residual bearing clearance |
| `fluids.py` | oil viscosity against temperature (Walther), water and air properties, unit converter |
| `fatigue.py` | rainflow, S-N with knee, Goodman/Gerber, Miner, PSD and Dirlik, non-Gaussian correction, segments, bootstrap range, live tracker |
| `signals_for_tests.py` | the seeded test signals; PlantPulse builds the same ones |
| `make_shared_cases.py` | writes the two shared-case files |
| `test_bearings.py`, `test_fits_fluids.py`, `test_fatigue.py` | checks; run each with `python -I test_x.py` (the fatigue one takes about 20 s) |

Example bearings are limited to three with public geometry: CWRU 6205 and 6203, and the NASA IMS Rexnord ZA-2115. Their values are written out in `bearings.py` with sources. Maker catalogue banks are not part of this repository.

`sources/sources.md` lists the free pages the numbers were checked against on 30 Dec 2026, and what is still unchecked.

## 1. Bearing record

A catalogue row becomes a record with:
- the geometry: z rolling elements, ball diameter dw, pitch diameter dm, contact angle alpha
- C (dynamic rating) and C0 (static rating)
- a data-quality tag: **published**, **cross-referenced**, **estimated** or **not available**

This follows Simbad's `bearing-universal.ts` and `bearing-db.ts`:
- **Designation matching** strips seal, shield and clearance suffixes only (2RS, ZZ, C3 ...). Suffixes that change the geometry stay (E, AC, B). "60/22" stays apart from "6022".
- **Factor-only rows** (a source that lists BPFO/BPFI/BSF but no geometry) get an *equivalent* geometry that gives the same factors back:
  - N = BPFO + BPFI
  - r = (BPFI - BPFO)/N
  - with BSF: dw/dm = (1 - r²)/(2 BSF) and alpha = acos(r / (dw/dm))
  - without BSF: alpha = 0 and dw/dm = r, and the record says "BSF not verified"
- **Estimates from bore d and outside diameter D** (rough, always tagged):
  - dm = (d + D)/2
  - dw = 0.3 (D - d)
  - z = round(pi dm / (1.3 dw))
  - The contact angle comes from the suffix (C 15°, E/AC 25°, A 30°, B 40°). Thrust bearings get 90°.

## 2. Fault frequencies

All four are multiples of the shaft speed ("orders"), with the outer ring fixed. r = (dw/dm) cos(alpha) is the ball-to-pitch ratio, seen along the contact line.

- BPFO = z/2 (1 - r): balls passing a point on the outer race
- BPFI = z/2 (1 + r): balls passing a point on the inner race
- BSF = dm/(2 dw) (1 - r²): ball spin. Some sources (CWRU) list 2 x BSF, because a spinning ball with a defect hits both races once per turn.
- FTF = (1 - r)/2: the cage

Hz = order x rpm/60. The search band is ±4 % by default (pick 3 to 5 %). It covers the speed error and the slip of the rolling elements.

Checks:
- CWRU 6205 lists BPFI 5.4152, BPFO 3.5848, FTF 0.39828 and 2 x BSF 4.7135. The code gives the same to 4 digits. The CWRU 6203 (4.9469 / 3.0530 / 0.3817 / 3.9874) agrees as well.
- The NASA IMS readme lists 236.4 / 296.9 / 139.9 / 14.8 Hz at 2000 rpm. The code gives the same to 0.1 Hz.

## 3. ISO 281 life

- **Basic life:** L10 = (C/P)^p million revolutions. p = 3 for ball bearings, 10/3 for roller bearings. In hours: L10h = 1e6/(60 n) L10, with n in rpm. This is Simbad `rul.l10Hours`.
  - Hand check: 14.8 kN, 1 kN, 3000 rpm, ball: 14.8³ = 3241.8 million revolutions → 18,010 h.
- **Modified life:** Lnm = a1 a_ISO L10.
  - **a1** (reliability) comes from the ISO 281:2007 table: 90 % → 1, 95 % → 0.64, 99 % → 0.25, ..., 99.95 % → 0.077. Only the tabulated reliabilities are accepted.
  - **kappa = nu/nu1:**
    - nu is the oil's viscosity at the running temperature.
    - nu1 is the viscosity the bearing needs: below 1000 rpm, nu1 = 45000 n^-0.83 dm^-0.5; from 1000 rpm, nu1 = 4500 n^-0.5 dm^-0.5 (dm in mm). This is the formula form of the ISO 281 / maker chart. The two branches meet within 3 % at 1000 rpm.
  - **a_ISO** = 0.1 [1 - (c1 - c2/kappa^e)^q (eC Cu/P)^w]^v.
    - eC is the contamination factor (ISO 281 table 13, ranges listed in `EC_TABLE`).
    - Cu is the fatigue load limit from the catalogue.
    - Radial ball bearings: c1 = 2.5671, q = 0.83, w = 1/3, v = -9.3, with c2/e = 2.2649/0.054381 (kappa 0.1-0.4), 1.9987/0.19087 (0.4-1) and 1.9987/0.071739 (1-4).
    - Radial roller bearings: c1 = 1.5859, q = 1, w = 0.4, v = -9.185, with c2 = 1.3993 / 1.2348 / 1.2348 and the same e.
    - Thrust bearings use Cu/(3 Pa) for balls and Cu/(2.5 Pa) for rollers.
    - kappa above 4 counts as 4. Below 0.1 the formula is outside ISO 281: 0.1 is used and a note says the value is not reliable.
    - a_ISO is capped at 50.
  - Hand checks:
    - ball, kappa 1, eC 0.5, Cu 0.335, P 1 → 5.109
    - roller, kappa 2, eC 0.5, Cu 4, P 10 → 0.934
    - eC = 0 → 0.1 in every band

## 4. Duty conversion

From Simbad `duty-life.ts`:
- One hour at speed n and load P counts as (n/n0)(P/P0)^p hours at the reference duty (n0, P0). Simbad's check: twice the speed and 1.5 x the load wears a ball bearing 6.75 x faster.
- Equivalent load of a spectrum: P = (sum U_i P_i^p / sum U_i)^(1/p), where U_i is the revolutions in block i.
  - Hand check: 10 h at 1500 rpm and 4 kN, 5 h at 3000 rpm and 2 kN, 1 h at 750 rpm and 8 kN → P = 3.625 kN.
  - The test also shows that the life used up is the same either way: block by block, or at the equivalent load.

## 5. Fits and residual clearance

**ISO 286 tolerance grades:**
- The tolerance factor is i = 0.45 D^(1/3) + 0.001 D in µm. D is the geometric mean of the size range in mm (for 30-50 mm: D = 38.73, i = 1.561).
- IT6 = 10 i, IT7 = 16 i, IT8 = 25 i, and so on.
- The standard rounds these values by hand in places, for example 3-6 mm IT6 = 8 (the formula gives 7.3). So the ISO table is typed in for IT5-IT11 up to 500 mm and used directly. IT12-IT16 come from the formula.

**Fundamental deviations:**
- Typed in from the tables for d, e, f, g (upper deviation, negative) and k, m, n, p (lower deviation).
- Formulas, as an independent check of the typed-in values:
  - d: -16 D^0.44; e: -11 D^0.41; f: -5.5 D^0.41; g: -2.5 D^0.34
  - k: 0.6 D^(1/3) for IT4-IT7
  - m: IT7 - IT6; n: 5 D^0.34; p: IT7 + 0 to 5
- A test checks that every typed-in value lies within 1 µm + 3 % of its formula, for sizes over 3 mm.

**Hole deviations:**
- D to H: EI = -es of the same shaft letter.
- JS and js: ±IT/2.
- K, M, N (up to IT8) and P (up to IT7): ES = -ei + delta, where delta = IT(n) - IT(n-1). There is no delta up to 3 mm.

**Known values that the tests check:**
- 50 H7 = +25/0, 50 g6 = -9/-25, 50 k6 = +18/+2, 25 p6 = +35/+22
- 50 K7 = +7/-18, 50 M7 = 0/-25, 50 N7 = -8/-33, 50 P7 = -17/-42, 50 M8 = +5/-34
- 30 f7 = -20/-41, 100 G7 = +47/+12

**Residual clearance** = unmounted clearance - inner fit - outer fit - temperature term. This assumes thick-walled rings, the same steel for ring, shaft and housing, elastic behaviour and no rotation.
- Inner fit: the raceway diameter grows by I (d/F) (1 - (d0/d)²)/(1 - (d0/F)²). I is the effective interference, F the inner raceway diameter, d0 the bore of a hollow shaft.
- Outer fit: the raceway shrinks by I (E/D) (1 - (D/DH)²)/(1 - (E/DH)²). E is the outer raceway diameter, DH the housing's outside diameter. For a stiff, thick housing this is I E/D.
- Temperature term: 12e-6 x dT x dm, where dT is how much warmer the inner ring is than the outer ring.
- Raceway diameters, when unknown: F ≈ (3d + D)/4 and E ≈ (d + 3D)/4. This costs a few %.
- Not for light-alloy housings or very thin rings.
- Hand check: 6205, 20 µm unmounted, 10 µm interference, 10 K warmer → 20 - 7.874 - 4.62 = 7.51 µm.

## 6. Oil, water, air, units

- **Walther / ASTM D341:** log10(log10(nu + 0.7)) = A - B log10(T), with T in kelvin. It is fitted through the 40 °C and 100 °C values.
  - Hand check: VG 46 (46 / 6.8 mm²/s) at 70 °C → 14.85 mm²/s.
  - Good above about 2 mm²/s (no low-viscosity terms).
  - ISO VG grades are ±10 % around the grade number at 40 °C.
- **Water density** (Tanaka et al. 2001, 0-40 °C): 998.21 kg/m³ at 20 °C.
- **Water viscosity:** mu = 2.414e-5 x 10^(247.8/(T - 140)) Pa s: 1.0017 mPa s at 20 °C, about ±2.5 % over 0-100 °C.
- **Air:** ideal gas with R = 287.05 J/(kg K); Sutherland viscosity; speed of sound sqrt(1.4 R T). At 20 °C: 1.204 kg/m³, 18.1 µPa s, 343 m/s.
- **Units:** mm/s-in/s, g-m/s², rpm-Hz, N-lbf, kN-lbf, Nm-lbf ft, kW-hp (mechanical hp), bar-psi, MPa-psi, °C-°F-K. Exact definitions: g = 9.80665 m/s², 1 in = 25.4 mm, 1 lbf = 4.4482216152605 N.

## 7. Fatigue

**Rainflow** (ASTM E1049-85, four-point method):
- Take the turning points. Close a full cycle whenever the inner range of four consecutive points is no larger than both neighbouring ranges. The points left over (the residue) count as half cycles.
- Check: the ASTM example -2 1 -3 5 -1 3 -4 4 -2 gives ranges 3 (½), 4 (1½), 6 (½), 8 (1), 9 (½). That is cycle for cycle, range and mean included, the table in MathWorks' rainflow documentation, which cites ASTM E1049-85(2017).
- It gives the same damage as the three-point method and as the `rainflow` package (ratio 1 - 8e-16; the package is only used for that one-off check).

**S-N and Miner:**
- S-N curve: N = n_ref (Sa_ref/Sa)^m in stress amplitude Sa, with an optional knee at n_knee. Below the knee there is no damage, or a second slope m2 (Haibach uses 2m - 1).
- Mean stress: Goodman Sa/(1 - Sm/Su), Gerber Sa/(1 - (Sm/Su)²). A compressive mean gets no credit.
- Miner: D = sum n_i/N_i.

**Spectral methods:**
- Spectral moments m_k = integral f^k G(f) df (trapezoid), for k = 0, 1, 2, 4.
- Narrow band (Rayleigh): D = nu0 T (sqrt(2 m0))^m Gamma(1 + m/2) / K. nu0 = sqrt(m2/m0) is the zero up-crossing rate, T the duration, K = n_ref Sa_ref^m.
- Dirlik (1985): a range density built from m0, m1, m2, m4. Closed form without a knee; with a knee it is integrated numerically. A test checks that the two agree to 1e-5.
- Welch PSD: periodic Hann window, 50 % overlap, the same as scipy's defaults. The segment length is a power of two. It matches scipy to 1e-15.

## 8. The fixes from "Limitations and fixes" (29 Dec 2026)

| limitation | fix here |
|---|---|
| Dirlik under-predicts on spiky signals (thesis: 0.57-0.80 of rainflow at m = 5, worse at m = 8) | `nongaussian_lambda(skew, kurt, m)`: Winterstein's Hermite model, plus an automatic switch to rainflow when kurtosis > 3.5 or abs(skewness) > 0.5 (`choose_method`) |
| non-stationary records | `segment_signal` splits by RMS or kurtosis change; `damage_by_segments` adds the segments with Miner's rule |
| acceleration used as load | `stress_psd` / `stress_series` apply a transfer function H(f) (stress per g). Without one, every result carries the label "relative damage index ... not a life" |
| one holder per class | `damage_range`: bootstrap over segments times 10^(s z) for the S-N scatter (log10 N normal, standard deviation s); 5/50/95 % values; at most 20,000 trials, fixed seed |
| (new) live view | `FatigueTracker`: feed samples as they come; full cycles are kept, the open residue is counted each time; at any moment it equals the batch result (tested to 1e-12) |

**The non-Gaussian correction:**
- A spiky signal is modelled as a Hermite transform of a Gaussian one: x = kappa (u + h3 (u² - 1) + h4 (u³ - 3u)). This is from Winterstein, S.R. (1988), "Nonlinear vibration models for extremes and fatigue", J. Eng. Mech. 114(10).
- Winterstein's closed form for h3 and h4 under-shoots the kurtosis (asked 6, got 7.1 in simulation). So it is only the start, and Newton's method then matches skewness and kurtosis exactly. The moment formulas were checked against 80-point Gauss-Hermite quadrature.
- A narrow-band cycle of amplitude A becomes the range 2 kappa A (1 + h4 (A² - 3)). So lambda = kappa^m E[(A(1 + h4(A² - 3)))^m] / E[A^m], with A Rayleigh. It is integrated with Simpson's rule.
- The cruder approximation kappa^m (1 + m(m - 1) h4) is far off at m = 5 to 8, so it is not used.

**What the checks showed** (seeded simulations, 2^15-2^16 samples):
- Narrow band, lambda from the measured moments against the simulated damage ratio: within 5 % at m = 3 (the test allows 12 %).
- On a broad-band Hermite signal with kurtosis about 6:
  - Dirlik alone gives 0.29 of rainflow at m = 5.
  - lambda x Dirlik gives 1.36 (1.11 at m = 3, where Dirlik alone gives 0.71).
  - That is closer, but still not good enough. This is why spiky pieces go to rainflow, and lambda is only offered when no time series exists.
- At m = 8 lambda is very sensitive to the tail. Treat it as an order of magnitude.

## Limits

- Checked against free sources (see `sources/sources.md`): the a1 and eC tables, the a_ISO cap and kappa clamp (Schaeffler); nu1 (NSK); all ISO 286 IT5-IT11 values and the d and e deviations (ISO 286-2 preview); f, g, k, m, n, p and K, M, N, P in five size ranges (supplier table); 6205 C and C0.
- Still on the verification list: the a_ISO equation constants (the ISO text is paywalled and makers show only charts), the remaining shaft deviations, ISO 3448, Pu and the 6203 ratings, and the IMS roller geometry.
- The residual-clearance formula is for steel on steel and gives no hoop stress from rotation.
- Fatigue damage without a measured or FE transfer function is a relative index for comparing like with like, never hours.

## Sources

- ISO 281:2007, *Rolling bearings - Dynamic load ratings and rating life* (a1, a_ISO, eC)
- ISO 286-1/-2:2010, *Geometrical product specifications - ISO code system for tolerances on linear sizes*
- ISO 3448, *Industrial liquid lubricants - ISO viscosity classification*
- ASTM D341, viscosity-temperature charts; ASTM E1049-85, cycle counting in fatigue analysis
- CWRU Bearing Data Center (6205 and 6203 geometry and fault factors); NASA IMS bearing data readme (Qiu, Lee, Lin, Yu 2006)
- SKF rolling bearings catalogue (6205, 6203: C, C0, Pu)
- Dirlik, T. (1985), *Application of computers in fatigue analysis*, PhD thesis, University of Warwick
- Winterstein, S.R. (1988), J. Eng. Mech. 114(10), 1772-1790
- Tanaka, M. et al. (2001), Metrologia 38, 301-309
- The user's study "Rainflow vs Dirlik on the thesis load data" (30 Nov 2026) and its "Limitations and fixes" (29 Dec 2026)
