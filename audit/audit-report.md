# Audit of the Plant Condition Monitoring project

Date: 27 Dec 2026. Read-only audit. No project file or guide text was changed. All findings are in `audit-findings.csv` in this folder, one row each.

## The story in short

- **Task:** go round the whole project (README, 64 machine modules, saved outputs, catalogue, verification list, standards index, the guide text) and find what is missing, inconsistent or wrong.
- **Problem:** the project grew fast (about 60 chapters in two days). Rules made later, such as "do not raise safety alerts to hide scatter", were not applied back to the early chapters. Some numbers drifted between files.
- **What I did:** I compared every README number with the saved output files, checked every catalogue row, checked every doc chapter for its 8 sections, scanned the code of every module, and compared the failure modes with normal industry practice. I re-ran only three light main tests (6.1, 6.2, 7.1), one at a time, plus a small 96-case re-scoring of six modules.
- **Result:** 47 findings: **8 high, 22 medium, 17 low**. The bookkeeping is in good shape: almost every number matches. The main weak points are safety handling in the early chapters, the way limits were tuned and scored, the missing standards sections for families 1-4, and missing plant-level topics.

## Words and numbers used

- **Main test:** each module's own test: one healthy case plus every fault at severity 0.3 (mild) and 1.0 (strong), random seed 99.
- **Fresh cases:** 48 new random cases per module, severity 0.3 to 1.0 ("strong"). **Mild cases:** 48 cases, severity 0.12 to 0.45.
- **Named / green / unclear / wrong:** named = the right fault was given; green = still rated healthy; unclear = the module asked for an analyst; wrong = a different fault was named.
- **Wide sweep:** 2 x 300 cases per fault, used to tune limits.
- **Seed:** the start number of the random generator. Same seed = same "random" noise.
- **Severity high / medium / low:** high = wrong result, missing safety point or a whole missing item; medium = inconsistency or important technical gap; low = wording or tidiness.
- **API 670:** standard for machinery protection systems (vibration, axial position, trips). **FMECA:** failure modes, effects and criticality analysis. **RCM:** reliability-centred maintenance. **FRA:** frequency response analysis of transformer windings. **ISO 17359 / ISO 13379-1:** general condition monitoring and diagnostics guidelines. **STAGE files:** temporary files written by parallel builds before merging.

## A. Completeness matrix (1.1 to 9.4)

Legend: **Y** = present; **F** = present in the family-level section/file (families 1-5 keep their types in `familyN_types.py` and in "Family N: machine types" in the doc); **P** = partly (only general table rows); **N** = missing.

| Chapter | Module | In _recheck.py | Test output | Types output | README row | README numbers = outputs | Catalogue rows (10 fields) | Verification section | Standards section | Doc: 8 sections | Doc: types + type check |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 1.1, 1.2, 1.5 | Y | Y | Y | F | Y | Y | Y | Y | P (type rows only) | Y | F |
| 1.3, 1.4, 1.7 | Y | Y | Y | F | Y | Y (1.6: fresh not quoted) | Y | Y | P (VDI 3839 sheet) | Y | F |
| 1.6, 1.8, 1.9, 1.10 | Y | Y | Y | F | Y | Y | Y | Y | **N** | Y | F |
| 2.1-2.4 | Y | Y | Y | F | Y | Y | Y | Y | P (VDI 3839-5) | Y | F |
| 2.5-2.8 | Y | Y | Y | F | Y | Y | Y | Y | **N** | Y | F |
| 3.1 | Y | Y | Y | F | Y | Y | Y | Y | P (VDI 3832) | Y | F |
| 3.2 | Y | Y | Y | F | Y | Y | Y | Y | **N** | Y | F |
| 3.3-3.9 | Y | Y | Y | F | Y | Y | Y | Y | P (general table) | Y | F |
| 4.1-4.6 | Y | Y | Y | F | Y | Y | Y | Y | P (general table) | Y | F |
| 5.1-5.4 | Y | Y | Y | F | Y | Y | Y | Y | Y | Y | F |
| 6.1 | Y | Y | Y | Y | Y | catalogue count differs (10 vs 17) | Y | Y | Y | Y | Y |
| 6.2-6.6 | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y |
| 7.1-7.6 (incl. 7.5a, 7.5b) | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y |
| 8.1-8.6 | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y |
| 9.1-9.4 | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y |

- 9.5 is in progress: module, outputs, catalogue (12 rows), verification, standards and doc chapter are already there; the README row is not yet.
- Family 10 (10.1-10.3) is pending by plan. Its first modules, outputs and STAGE files have started to appear; I did not audit them.
- All 751 catalogue rows have exactly 10 fields.
- All 64 modules are registered in `_recheck.py` (line 4 import and `mods[...]`).
- Every doc chapter from 1.1 to 9.5 has all 8 sections.

## B. Consistency

Checked and **matching**:

- Every main-test count in README matches the last line of the saved `*_test_output.txt`.
- Every fresh/mild count in README matches `recheck_all_modules.txt`.
- Every type total in README (main, fresh, wrong) matches the saved types output files.
- Family sums: F2, F5, F6, F7, F8, F1-F5 types, and the doc's family 3, 4 and 9 summaries all add up. For example, F7: 13+13+15+15+15+15+15 = 101 main cases, as stated.
- Chapter numbering: no gaps or duplicates from 1.1 to 9.5 in the README, catalogue, verification list and doc.
- The cross-references in docstrings ("see 9.2" and so on) point to the right chapters. No text copied from another machine was found.

**Not matching** (details in the CSV):

- README says "0 wrong and 0 unclear in every module". Today the file shows 3.4 with 1 wrong, 7.3 with 3 unclear and 8.1 with 1 wrong, all mild and explained elsewhere (B01).
- 6.1: README says 10 catalogue rows; the catalogue has 17 (B06).
- 9.3: README says "of ~54,000" sweep cases; the doc says "of about 27,000" (B07).
- The main test line says "N/N named correctly", but 184 of the 931 counted cases are mild faults that were **not** detected. Missed mild faults count as passes (B02).
- Machine names differ slightly between files (D07).

## C. Technical gaps (the most useful part)

Coverage is good overall. Oil analysis, thermography, ultrasound, motor current analysis and process performance all appear where they belong. The important gaps:

1. **Turbines without axial position** (2.5, 2.6). Thrust position is a core API 670 trip measurement. Steam turbines also miss differential and casing expansion.
2. **Fired equipment without burner management faults** (4.5, 4.6): flame failure, purge, fuel-valve leak test.
3. **Ex motor surface temperature row** has no action and no unit (2.1 type row).
4. **Relief valves** (6.4): no check of closed or not car-sealed isolation valves. A dangerous "set high" reading can appear only as a second sentence after "seat leak".
5. **Transformer** (9.1): no FRA after short circuits, no furan test for paper ageing, no Buchholz event row.
6. **Crane** (7.4): no wheel/rail wear and no girder crack inspection. **Conveyor** (7.1): no safety-switch function tests and no pulley bearings. **Engine** (2.7): no crankcase oil-mist detector and no cooling-system faults. **Battery room** (9.5): hydrogen/ventilation loss is calculated but not monitored. **Screw compressor** (1.6): no oil degradation.
7. **Missing machines**: generators, chillers/refrigeration, crushers and mills, dryers/kilns, packaging lines. Decide whether each is a new chapter, a type, or out of scope.
8. **Plant level**: missing are criticality ranking / FMECA (ISO 13379-1's monitoring priority number), alarm management (IEC 62682 / ISA-18.2 / EEMUA 191), plant-wide sensor and data-quality checks (part of 10.1, pending), maintenance strategy and spare parts (RCM), and briefly cybersecurity (IEC 62443), the ISO 14224 data taxonomy and programme KPIs.
9. **Method**: every result is on the project's own simulators. "Fresh" means new seeds of the same simulator. Limits were raised on the same seeds that then show "0 wrong", several times because of one healthy random case. Operating-state changes (load, speed) are mostly not tested. None of the 105 open datasets has been run yet, except the Simbad comparison in family 3.

## D. Code-level checks

- **Fault keys with "valve":** none, except 1.7 `suction_valve` / `discharge_valve`, which the harness handles on purpose (it checks the cylinder end).
- **WANT_ALL names in EXTRA texts:** correct in every module that has types (6.1 to 9.5).
- **Type tables:** every type's "drop" and "extra" keys exist.
- **Safety alerts documented as not raised:** only 8.5 and 9.1-9.5. The **7.4 brake alert was raised** from 10 to 13 mm (A01, high). The rule is missing in families 1-7 (A02).
- **Scoring by text:** in 19 messages the name of another fault appears (for example "unbalance" inside "supply voltage unbalance", "ring" inside "bearing"). Messages starting with "unclear:" can still count as named. I re-scored 2.1, 2.7, 4.6, 7.1, 7.3 and 9.1 (96 cases each) and found **no miscount today**, so this is a hidden risk, not a current error (B05).
- **Constants with their sweep result:** documented in the code from 7.2 on (for example 7.4 line 23). For 1.1-6.6 the reasons for the limits are in the doc and README, not next to the constants.

## E. Project hygiene

- **Outputs older than their module:** 6.1 and 6.2 test outputs (by 10-12 min) and 7.1 test and types outputs (by 45-49 min). I re-ran the 6.1, 6.2 and 7.1 main tests: the outputs are identical. The 7.1 types output was not re-run.
- **Stray STAGE files** (merged, all their catalogue rows found in the catalogue): m8_5_STAGE_* (4), m8_6_STAGE_* (4), m9_2_STAGE_* (4), m9_4_STAGE_* (4). The m10_2 and m10_3 STAGE files belong to family 10, in progress.
- **Scratch files** not named anywhere: r63_a ... r72_a, v63_a ... v72_a, run1*.txt, run2*.txt.
- `recheck_all_modules.txt` holds older duplicate lines for 4.5, 6.2 and 7.2.
- The README folder table misses 05 Standards and 08 Open data.
- No file named in the README is missing.

## What I could not check

- I did not verify any limit or standard edition against the real standards . Those checks are in the open-checks list, docs/open-checks.md (306 open items).
- I did not run `_recheck.py`, the type checks or the wide sweeps (to keep CPU low). Their numbers are compared as saved, not reproduced. Exception: the three main tests and the small re-scoring above.
- The guide text was read in pages. A few table rows where pages joined were skipped. All headings and section checks are complete, but I did not compare every number inside every doc table with the outputs; I checked the family summaries and the chapters' test sentences.
- I did not audit the 02 Simulator (index.html), the 01 Write-up beyond a keyword search, the 07 Ideas folder, the content of the 105 open-data rows, or family 10.
- 9.5 was changing while I worked. Its findings reflect the state at about 09:30 on 27 Dec.
