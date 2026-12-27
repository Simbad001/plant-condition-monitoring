# Audit part 2: machines 9.5, 10.1, 10.2, 10.3 and the Family 9 and 10 summaries

Date: 27 Dec 2026. Read-only audit. No project file and no guide text was changed. Every finding has one row in `audit-findings-part2.csv` in this folder (ids P2-01, P2-02, ...). The checklist, severity scale and words are the same as in `audit-report.md` (part 1). I do not repeat its project-wide findings unless they apply differently here.

## The story in short

- **Task:** check the last four machines (UPS and battery bank, sensors and transmitters, PLC and DCS hardware, safety instrumented system) and the two family summaries.
- **Problem:** these chapters were built quickly. Two of them were built separately and merged afterwards. Family 10 is about instruments and safety, so wrong statements matter more here.
- **What I did:** I compared every README and doc number with the saved outputs. I recomputed every worked example by hand. I compared the STAGE drafts with what was merged. I read all four modules line by line. Then I compared the failure modes with normal industry practice. I re-ran the four main tests, one at a time.
- **Result:** 21 findings: **1 high, 10 medium, 10 low**. The paperwork is very clean. All numbers match. Every worked example is right, apart from two small points. The gaps are technical: one missing UPS failure mode, some unclear safety wording in 10.3, and retest notes that the doc promises but the code does not always give.

## Words and numbers used

- **UPS:** uninterruptible power supply. **VRLA:** valve-regulated lead-acid battery. **BMS:** battery management system (lithium-ion).
- **PLC / DCS:** programmable logic controller / distributed control system. **I/O:** input/output cards.
- **SIS:** safety instrumented system. **SIF:** one safety function inside it. **SIL 1-4:** safety integrity level; a higher number means a more reliable function. **PFD / PFDavg:** probability that the function fails when it is needed (average over the test interval). **PFH / PFHd:** the same idea per hour, used for high-demand and machine functions. **PL:** performance level (EN ISO 13849, machines).
- **lambda_DU:** rate of dangerous failures that are not detected. **TI:** proof test interval. **beta (β):** share of failures with a common cause. **1oo2 / 2oo3:** one-out-of-two / two-out-of-three voting.
- **NAMUR NE 43:** signal levels for 4-20 mA transmitters. **NE 107:** device self-diagnosis status. **HART:** digital data carried on the 4-20 mA loop. **IEPE:** the usual type of vibration accelerometer, powered with a bias voltage.
- **Main test / fresh / mild / wide sweep / STAGE file:** as in part 1 (main = healthy case plus every fault at 0.3 and 1.0; fresh = 48 strong random cases; mild = 48 cases at 0.12-0.45; wide sweep = 2 x 300 cases per fault).
- **Severity:** high = wrong result, missing safety point or a whole missing item. Medium = an inconsistency or an important technical gap. Low = wording or tidiness.

## A. Completeness

| Chapter | Module | In _recheck.py | Test output | Types output | README row | Catalogue rows (10 fields) | Verification section | Standards section | Doc: 8 sections | Doc: types + type check |
|---|---|---|---|---|---|---|---|---|---|---|
| 9.5 | Y | Y | Y | Y | Y | Y (12) | Y (6 items) | Y | Y | Y |
| 10.1 | Y | Y | Y | Y | Y | Y (12) | Y (5 items) | Y | Y | Y |
| 10.2 | Y | Y | Y | Y | Y | Y (12) | Y (6 items) | Y | Y | Y |
| 10.3 | Y | Y | Y | Y | Y | Y (13) | Y (6 items) | Y | Y | Y |
| F9, F10 summaries | - | - | - | - | Y | - | "# Family 10" header Y | - | Y | - |

- The catalogue now has 789 lines (header included). Every line has exactly 10 fields.
- All four modules are imported in `_recheck.py` line 4 and registered with their own baseline (lines 137-144).
- 10.3 has 13 catalogue rows: the 12 fault rows plus a "Proof test (inspection)" row. This is good practice.

## B. Consistency

**Everything I compared matches:**

- README main-test counts match the last line of each test output: 17/17 for all four.
- README fresh and mild counts match `recheck_all_modules.txt`: 9.5 48 and 30, 10.1 45 and 29, 10.2 48 and 28, 10.3 48 and 38.
- Type totals (README, doc and types outputs agree): 9.5 77/77, 238/240, 137/240. 10.1 83/83, 225/240, 138/240. 10.2 85/85, 240/240, 138/240. 10.3 89/89, 240/240, 188/240. All 0 wrong. I also compared each per-type row in the doc tables: all match.
- **F9 sums** (9.1 to 9.5): main 17+17+17+13+17 = 81. Fresh 47+47+47+48+48 = 237 of 240. Mild 32+31+26+22+30 = 141 of 240. Types 5+6+5+5+5 = 26. Type main 75+106+87+51+77 = 396. Type fresh 235+284+235+236+238 = 1228 of 1248 (4 x 240 + 288). Type mild 152+161+124+122+137 = 696. **All correct.**
- **F10 sums** (10.1 to 10.3): main 3 x 17 = 51. Fresh 45+48+48 = 141 of 144. Mild 29+28+38 = 95 of 144. Type main 83+85+89 = 257. Type fresh 225+240+240 = 705 of 720. Type mild 138+138+188 = 464 of 720. **All correct.**
- STAGE drafts against the merged files: all 12 (10.2) and 13 (10.3) catalogue rows are in the catalogue word for word. The standards and verification texts are identical. The README rows are the STAGE rows plus the re-check numbers.
- The doc's diagnosis order matches the code's if/elif order in all four chapters. The doc limits match the code's ALERT values.
- Cross-references are right: 9.5 to 9.1/9.2/9.4/1.3/3.1; 10.1 to 10.2/10.3; 10.2 to 10.1/10.3/9.5; 10.3 to 10.1/10.2/6.3 (on/off valve)/6.4 (relief valve). I found no text copied from another machine.
- The 9.3 "~54,000 vs ~27,000" difference is still in README (part 1, B07). The F9 row uses ~27,000, as the doc does.

### Worked examples: recomputed by hand

| Chapter | Claim | My result | Verdict |
|---|---|---|---|
| 9.5 | 200 kVA x 0.8 / 0.95 = 168.4 kW; per cell 702 W | 168.4 kW; 168,421 / 240 = 702 W | correct |
| 9.5 | 420 A at 1.67 V/cell (400.8 V); 351 A at 480 V | 420.2 A; 350.9 A | correct |
| 9.5 | Life 10 y at 20 C: 7.1 / 5 / 3.5 y at 25 / 30 / 35 C | 10 / 2^0.5 = 7.07; 5.0; 3.54 | correct |
| 9.5 | H2 ventilation 0.05 x 240 x 1 x 200 x 1e-3 = 2.4 m3/h | 2.4 m3/h | correct |
| 9.5 | 100 micro-ohm at 420 A = 17.7 W | 420.2^2 x 1e-4 = 17.66 W | correct |
| 9.5 | Sweep "of about 24,600 mild cases" | 41 type-fault combinations x 600 = 24,600 | correct |
| 10.1 | 12 mA = 8 bar; 0.5 % span = 0.08 bar | yes; yes | correct |
| 10.1 | TPE = 0.17 % of span | RSS of 0.075, 0.1, 0.05, 0.1 = 0.168 % | correct |
| 10.1 | Calibration interval (0.5 - 0.17) / 0.1 = 3.3 y | arithmetic right, but one year of drift is counted twice (3.6 y without it) | **P2-14 (low)** |
| 10.1 | First-order lag at 0.5 Hz: 85 % vs 10 %, 88 % less | 0.847; 0.099; 88.3 % | correct |
| 10.1 | Type K: 41 microvolt/K, 1 mV = 24 K | 24.4 K | correct |
| 10.1 | Sweep "of about 25,600 strong cases" | 44 combinations x 600 = 26,400 | **P2-12 (low)** |
| 10.2 | 450 W / (5.5 x 4.5) = 18.2 K, 53 C inside | 18.18 K | correct |
| 10.2 | Fan: walls 124 W, fan 326 W, 202 m3/h (f = 3.1) or 195 m3/h | 123.75 W; 326.25 W; 202.3 and 195 m3/h | correct |
| 10.2 | Capacitor life 160,000 h (40 C cabinet), 64,000 h (53 C) | 160,000 h; 65,000 h (5000 x 2^3.7) | **P2-13 (low)** |
| 10.2 | Unavailability 8 / 200,008 = 4.0e-5 = 21 min/yr; pair 1.6e-9 = 0.05 s/yr | 21.0 min; 0.050 s | correct |
| 10.2 | Profinet 32 x 112 bytes / 2 ms = 14.3 Mbit/s | 14.34 Mbit/s | correct |
| 10.3 | 1oo1 PFDavg = 2e-6 x 8760 / 2 = 8.76e-3, SIL 2 | 8.76e-3, in 1e-3 to 1e-2 | correct |
| 10.3 | 1oo1 at 1.5 y = 1.31e-2 (SIL 1); at 2 y = 1.75e-2 (SIL 1) | 1.314e-2; 1.752e-2 | correct |
| 10.3 | 1oo2 = ((1-β)λT)^2 / 3 + βλT / 2 = 9.59e-4 | 8.29e-5 + 8.76e-4 = 9.59e-4 | correct |
| 10.3 | 2oo3 = ((1-β)λT)^2 + βλT / 2 = 1.12e-3 | 2.49e-4 + 8.76e-4 = 1.12e-3 | correct |
| 10.3 | Spurious trips 0.088 / 0.175 / 0.0088 per year | 0.0876; 0.175; 0.0088 | correct |
| 10.3 | Hazard rate 0.2 x 8.76e-3 = 1.75e-3; doubled 3.50e-3 | yes | correct |
| 10.3 | SIL bands and the low-demand border of 1 demand/yr | match IEC 61508 / 61511 as generally known | correct (still on the Verification list) |

The PFD formulas are the usual simplified IEC 61508-6 forms (no diagnostics, no repair time, perfect proof test), and the doc says so. Two things are missing: what proof test coverage does (P2-06), and how subsystem PFDs add up to the PFD of the whole function (P2-04).

## C. Technical gaps (the most useful part)

1. **9.5: no "open battery string" failure mode (high, P2-01).** This is the classic UPS failure. A broken connector, an open fuse or an open breaker leaves the UPS with no battery, and nobody sees it until the grid fails.
2. **Retest notes (P2-02).** The doc promises them for "every" safety alert in 10.3 and for runaway, bypass, acetylene and partial discharge in Family 9. The code gives them only for 3 of the 12 checks in 10.3 and only for the connector in 9.5.
3. **10.3 machinery type (P2-03).** It reuses low-demand words ("PFD above design", "SIL calculation no longer valid"). Machine safety under EN ISO 13849 is high-demand and is rated by PL and PFHd. In the fire and gas type, deluge valves are final elements, but the type drops the final-element check.
4. **10.3 SIL wording (P2-04).** SIL bands are given for single subsystems. The SIL of a function comes from the sum of its subsystem PFDs (here about 2.1e-3, so SIL 2) plus fault tolerance and systematic capability. "A 1oo2 valve pair reaches the SIL 3 band" can be misread.
5. **10.3 shows one message only (P2-05).** A bypass left on while the proof test is overdue would show only the first finding in the check order.
6. **10.3 proof test coverage and valve seat leakage (P2-06)** are missing.
7. **10.1 NAMUR NE 43 bands (P2-07).** The module treats 3.8 / 20.5 mA as the wiring-fault limit. NE 43 failure signals are at 3.6 mA or below and 21 mA or above. A transmitter that reports its own fault would be named "wiring fault".
8. **10.1 missing instrument faults (P2-08):** configuration or range mismatch with the DCS, impulse-line leak, magmeter empty pipe, both redundant sensors drifting together, slow thermowell response.
9. **10.2 (P2-09):** no check for program or firmware changes, CPU stop, loss of one redundant 24 V supply, or 24 V earth fault. IEC 62443 is listed but no check uses it.
10. **9.5 lithium-ion and DC system types (P2-10).** The lithium-ion type uses lead-acid signals (float current, block voltage spread). The DC system type has no charger check.
11. **First audit C11 (P2-11).** 10.1 is now built, but it works on its own. No other module uses it as a sensor-quality check.

What is good: 10.3 says plainly, in the code, doc, catalogue and README, that monitoring **supports but never replaces** proof tests. It also has a separate proof-test catalogue row. The partial stroke test is never sold as a full test. **No safety alert was raised.** The 10.3 alerts in the code, the STAGE catalogue and the final catalogue are the same, and its sweep changed no rule. The 9.5 runaway, connector and transfer alerts stayed low. The only rule changes (9.5 weak-cell hint, 10.1 drift-vs-temperature ranking) are documented next to their constants with the sweep result.

## D. Code-level checks

- **Fault keys with "valve":** none in the four modules.
- **WANT_ALL names in EXTRA texts:** all present. Each test prints "type names missing: none".
- **Other faults' names inside messages (text-search risk):** I checked every message against every expected name in all four modules and found none. For example, 10.3 "spurious trips" mentions "solenoid" but not "solenoid fault".
- **Diagnosis order:** sensible in all four (runaway before room temperature; humidity before I/O and comms; solenoid before partial stroke; extra type signal first). One detail: in 10.3, proof test overdue is only 6th (see P2-05).
- **Copy-paste leftovers (low):** the 10.3 solenoid message talks about partial stroke for types without it (P2-15). The 10.1 IEPE type still runs the 4-20 mA wiring check (P2-16). The 9.5 "plan string replacement" message already appears at a 5 % capacity drop (P2-17).
- **Constants with their sweep result:** WEAK_HINT (9.5) and RANK_TEMP (10.1) are documented next to the constant. 10.2 and 10.3 changed nothing. No wide-sweep output file is saved for any of the four (P2-12).

## E. Project hygiene

- **Timestamps:** every output is newer than its module (9.5 module 09:23:58, outputs 09:24; 10.1 09:42:46 / 09:42:50 and 09:43; 10.2 09:29 / 09:38; 10.3 09:31 / 09:34).
- **Main tests re-run (one at a time):** 9.5, 10.1, 10.2 and 10.3 each gave output **identical** to the saved file.
- **STAGE files:** m10_2_STAGE_* (4) and m10_3_STAGE_* (4) are merged correctly and can be removed (P2-19).
- Small catalogue point: the 9.5 flywheel row cites the withdrawn ISO 10816-3 (P2-18). The Family 10 standards sections add no new free document and do not name the VDI/VDE 2180 contents files that are already in the folder (P2-20).

## What I could not check

- I did not run `_recheck.py`, the type checks or the wide sweeps, to keep the CPU load low. Their numbers are compared as saved, not reproduced. No sweep result file exists, so the sweep claims ("0 wrong", "12 -> 0", "5 -> 0") cannot be checked at all.
- I did not check any limit or standard edition against the real standards text (paid). The technical points in section C come from general knowledge of IEC 62040, IEEE 1188/450, EN IEC 62485-2, NAMUR NE 43/107, IEC 61131, IEC 62443, IEC 61511/61508 and EN ISO 13849, and they should go on the Verification list.
- I could not prove that the 10.3 alerts were never raised during the build. I can only say that the code, the STAGE draft, the catalogue and the doc all show the same values, and that the doc says no rule was changed.
- The guide text was read in full from 9.5 to the end of Part 2 (revision 27). Nothing in it was changed.
- I did not audit the 01 Write-up, the 02 Simulator or 08 Open data for these chapters.
