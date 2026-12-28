# Combined fix list (27 Dec)

Built from three read-only reviews in this folder: audit-report.md (1.1-9.4, 47 findings), audit-report-part2.md (9.5 and family 10, 21 findings) and coverage-review.md (ISO 14224 failure modes, all 64 modules: 75 % covered, 40 high-priority modes missing). Nothing here is fixed yet unless marked done. Order: safety first, then wrong results, then gaps, then hygiene.

## A. Safety rules (do first)
1. 7.4 crane: brake stopping-distance alert was raised 10 -> 13 mm without a retest note (audit H1, confirmed). Put back to 10 mm, add retest note.
2. Safety notes missing in 1.1-8.4: say in each module and chapter which alerts are safety-related; check whether any other safety alert was raised like 7.4 (audit H2).
3. Retest notes promised in the doc but missing in code: 9.1 acetylene, 9.2 and 9.4 partial discharge, 9.5 runaway and bypass, 9 of 12 checks in 10.3 (part 2, P2-02).
4. 9.5: open battery string (broken connector, open fuse or breaker) not covered (part 2, P2-01).
5. Protective-device tests not linked anywhere: overspeed trip tests (2.5, 2.6, 2.7), boiler safety valve -> 6.4 (4.5), arc-flash relay test (9.2), press safety valve (8.2), hydraulic motor holding brake (2.8), safety scanners and protective stops (7.5a, 7.5b, 7.6) (coverage).
6. "Fail to start / fail on demand" for standby equipment: fire-water and standby pumps (1.1), emergency genset (2.7), auxiliary lube pumps (coverage).
7. 10.3: whole-function SIL wording, PL/PFHd for the machinery type, report more than one finding, add proof-test coverage, valve seat leakage, common cause and deluge failure (part 2 P2-03..P2-06, coverage).

## B. Results honesty
8. Limits tuned in-sample on the same seed blocks: run every module once on a fresh, untouched seed block and report where the zeros do not hold (audit H3).
9. Main-test wording "N/N named correctly" counts undetected mild faults as correct: state both numbers (audit M10).
10. Text-search scoring: messages containing another fault's name (19 found) - make scoring use fault keys (audit M12).

## C. Technical gaps (high priority, by machine)
11. 2.5/2.6 turbines: axial position, expansion (steam), lube oil system, enclosure gas leak, flame-out/ignition (audit H5, coverage).
12. 4.5/4.6 boiler and heater: burner management - flame failure, purge, fuel-valve leak test (audit H6).
13. 1.5 compressor: lube and seal oil system, liquid carry-over (coverage).
14. 6.4 relief valve: closed/not car-sealed isolation, set pressure vs seat leak order (audit M13).
15. 9.1 transformer: FRA, furans, Buchholz rows (audit M13).
16. Smaller high-priority adds: 2.3 stator PD and start torsionals, 1.7 lubricator no-flow, 1.10 inert purge loss, 5.1 low metal temperature, 5.3 thermocouple validity, 6.1 bellows, 8.4 melt overpressure / rupture disc, 8.6 external leakage, 2.5 extraction non-return valve (coverage).
17. 10.1: NE 43 limits 3.6 / 21 mA; range mismatch, impulse-line leak, empty magmeter; use 10.1 checks in other modules (part 2 P2-07, P2-08, P2-11).
18. 10.2: program/firmware change detection, loss of one redundant 24 V supply (part 2 P2-09).
19. 9.5 types: lithium-ion own signals, DC-system charger check (part 2 P2-10).

## D. Documentation and bookkeeping
20. Standards index: add sections for 1.1-3.2 (audit H4).
21. 2.1 Ex motor catalogue row: add action and unit (audit H7).
22. 64 catalogue type rows without alarm limits; about 17 note rows that are not failure modes (audit M11).
23. Small mismatches: 6.1 row count in README, 9.3 sweep size wording, README folder table (05, 08, 09 missing) (audit M15).
24. Hygiene: 24 merged STAGE files, about 22 unnamed scratch files, 7.1 types output not re-run (audit, part 2).

## E. New chapters (to decide)
25. Criticality ranking / FMECA for the whole plant (audit H8).
26. Missing machine classes: generators, chillers, crushers and mills, dryers and kilns, packaging, air-handling units, water treatment, flare, capacitor banks and harmonic filters, earthing and lightning protection, weighing and dosing, fire detection and fire-fighting.
27. Plant-level topics: alarm management, plant-wide data-quality checks, maintenance strategy, spare parts.

## Done already
- 10.1 calibration interval 3.3 -> 3.6 years and sweep count 25,600 -> 26,400 (part 2), corrected 27 Dec in doc, catalogue and verification list.
- Group A (safety), all 27 Dec: A1 7.4 brake alert back to 10 mm with retest note (catalogue row fixed too); A2 safety-alert line in 53 modules + table (safety-alerts-1-8.md, doc); A3 retest notes in 9.1, 9.2, 9.4, 9.5, 10.3 (results identical); A4 9.5 open string; A5/A6 15 catalogue rows for protective tests and fail-to-start; A7 10.3 seat leakage, also-list, PL/PFHd wording, whole-function SIL 2. Open: retest notes in the other safety modules (in progress), 9.5/10.3 wide sweeps.
- Group B done 28 Dec: items 8-10. Fresh seed block 900,001-13,522,800, 335,300 cases, repeat run byte-identical (`machine_guide/fresh_seed_summary.txt`): "0 wrong" does not hold in 39 of 64 modules (75 wrong of 106,800 base cases, 145 of 228,500 type cases). Main tests now print "named N of M faults; K mild faults still rated healthy" (all 64 modules, run twice, identical) and the harness scores by fault key (`_fault_key.py`). README module rows carry the fresh result.
- 28 Dec, follow-up to item 10: the key scorer cut the message at the first " (" but not the fault name, so "bearing current (EDM)" (2.1 VFD type) was scored as the plain bearing fault: 4 false "wrong" in family2_types. Names are now cut the same way in the head pass. Only two names have their own bracket (bearing current (EDM), chopper (IGBT) fault, both in family2_types.py); the 28 Dec fresh report has no such messages, so its numbers stand. The *_types_output.txt files were refreshed to the new wording; 31 of 32 showed wording-only changes or were stale files catching up with earlier code changes (family 1 slightly better; 6.5 mild cases now "unclear" after the 27 Dec duty rule). family2_types is rerun with the fixed scorer.

- 28 Dec: the same name-bracket fix applied to the fresh-seed scorer (not in this repository) (head pass now cuts the fault name at its own bracket). Rescored twice: identical, and the 28 Dec results and key table are byte-for-byte unchanged, so the fresh report stands.
