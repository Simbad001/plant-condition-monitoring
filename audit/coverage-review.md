# Failure-mode coverage review

Date: 27 Dec 2026. I only read and reported. No project file or guide text was changed. I ran no module. The tables are in two files in this folder:

- `coverage-gaps.csv`: one row for each machine and each failure mode I expected (797 rows).
- `coverage-summary.csv`: one row for each machine, plus a total row.

## The story in short

- **Task:** check, for all 64 machine modules, whether the failure modes a plant should expect are covered. Use the structure of ISO 14224 as the frame.
- **Problem:** each module was built from the machine outwards ("what can this simulator show?"). Nobody checked it from the other side ("what does a plant actually lose this machine to?"). The first audit (`audit-report.md`) found some gaps by spot checks. Nobody had made a full list.
- **What I did:** I wrote down 8 to 15 reference failure modes per machine, 797 in total. Then I marked each one as covered, partly covered or missing, and named the fault key or catalogue row that covers it. I also marked whether each mode is safety-related and whether condition monitoring can see it early.
- **Result:** overall coverage is **75 %**. If I leave out the modes that only an inspection or a proof test can find, it is **79 %**. Bearings, gears, belts, chains, couplings, heat exchangers, filters and the compressed-air network are well covered (80-95 %). The weak points are not the vibration faults. They are the **support systems and protective functions** around the big machines: lube oil systems, failure to start on demand, overspeed and trip tests, gas leaks in enclosures, and safety devices that are tested, not trended. **40 high-priority modes are missing**. 30 of them were not in the first audit.

## Words, abbreviations and numbers

- **ISO 14224:** the international standard for collecting reliability and maintenance data, first written for oil, gas and petrochemical plants. It sorts equipment into **equipment classes** (pumps, compressors, valves ...), and lists **failure modes** (what you see: "external leakage", "fail to start") and **failure mechanisms** (why it happened: wear, corrosion, fatigue ...).
- **OREDA:** Offshore and Onshore Reliability Data, a handbook of failure rates that uses the same structure.
- **CM:** condition monitoring, which means measuring a machine while it runs to see a fault coming.
- **Reference mode:** a failure mode I expected for that machine.
- **Covered = yes:** a module fault key (the name in the code, for example `cavitation`) or a catalogue row (`machine-catalogue.csv`) handles it directly.
- **Partly:** the module only catches it indirectly, for example "low output" seen only through a wear fault, or another chapter covers it with no link to this one.
- **No:** nothing in the module or the catalogue handles it.
- **Coverage %** = (covered + half of partly) / reference modes. Example: the centrifugal pump has 15 modes, with 8 covered and 3 partly. That gives (8 + 1.5) / 15 = 63 %.
- **Coverage % (CM-detectable only):** the same sum, but without the modes that CM cannot see early, such as proof-test items (`detectable_by_cm = no`). Missing inspection items belong in the inspection plan, not in the module, so this number does not punish the module for them.
- **Priority:** high = safety-related, or common and costly. Medium = common. Low = rare or cosmetic.
- **Known:** the first audit already named it. The finding codes (A05, C02 ...) refer to `audit-findings.csv`.
- **Other abbreviations:** API 670 is the standard for machinery protection systems. BMS = burner management system. BEP = best efficiency point of a pump. NPSH = net positive suction head. PD = partial discharge. FRA = frequency response analysis. DGA = dissolved gas analysis. NRV = non-return valve. MDMT = minimum design metal temperature. ESD = emergency shutdown. AGV = automated guided vehicle. STO = safe torque off. HIPPS = high-integrity pressure protection system. F&G = fire and gas. UPS = uninterruptible power supply. VFD = variable-frequency drive. ATEX = EU rules for explosive atmospheres. LDAR = leak detection and repair. IEC 62443 = security standard for control systems. TSA = time synchronous averaging.

## Important caution about the reference list

ISO 14224 is a paid standard, and I did not read its text. I built the reference list **from general engineering knowledge** of the ISO 14224 / OREDA failure-mode lists and the usual class-specific modes. The equipment-class names in the CSV are my best mapping. I am not sure about some of them: whether gearboxes, filters and vacuum pumps have their own class, and whether the class names are spelled exactly as in the edition you use. **Check the list and the class names against the real ISO 14224 text later.** One line should be added to the open-checks list (`docs/open-checks.md`).

The coverage % also depends on how many modes I listed. It is a guide for comparing machines, not a measured value.

## A. Coverage by family

| Family | Machines | Coverage % (all modes) | Comment |
|---|---|---|---|
| 1 Pumps, fans, compressors | 1.1-1.10 | 63-77 | Good vibration faults. Missing: lube and seal oil systems, fail to start, liquid carry-over, inert purge |
| 2 Motors, turbines, engines | 2.1-2.8 | 64-86 | Motors good. Turbines and engines miss protection items (axial position, overspeed test, lube oil, enclosure gas) |
| 3 Bearings and transmission | 3.1-3.9 | 70-93 | Best family |
| 4 Heat transfer and fired | 4.1-4.6 | 70-95 | Exchangers good. Boiler and heater miss BMS and trip tests |
| 5 Vessels, tanks, columns, filters | 5.1-5.4 | 73-91 | Missing: brittle fracture, reactor thermocouple, independent overfill switch |
| 6 Piping and valves | 6.1-6.6 | 59-90 | Relief valve is the weakest machine overall |
| 7 Handling and robots | 7.1-7.6 | 61-83 | Missing: safety functions (switches, scanners, E-stops) and structure cracks |
| 8 Production machines | 8.1-8.6 | 62-85 | Missing: press safety valve, extruder melt overpressure, HPU external leak |
| 9 Electrical | 9.1-9.5 | 61-80 | Transformer is weak (known). Switchgear misses arc protection. UPS misses the load-transfer test |
| 10 Control and safety | 10.1-10.3 | 69-83 | SIS misses common-cause failure and fire-fighting |
| **All** | **64** | **75** (79 CM-detectable only) | 797 modes: 572 covered, 59 partly, 166 missing. 40 missing are high priority |

## B. The 10 weakest machines

| # | Chapter | Machine | Modes | Covered / partly / missing | Missing high | Coverage % | CM-only % | Main missing items |
|---|---|---|---|---|---|---|---|---|
| 1 | 6.4 | Safety relief valve | 11 | 6 / 1 / 4 | 1 | 59 | 81 | Closed isolation valve (known), blocked inlet, stuck open after lift, discharge drain |
| 2 | 7.4 | Overhead crane and hoist | 14 | 8 / 1 / 5 | 1 | 61 | 78 | Girder cracks and wheel/rail wear (known), overload limiter test, sheaves, collector |
| 3 | 9.1 | Power transformer | 14 | 8 / 1 / 5 | 1 | 61 | 65 | Buchholz, FRA, furan (known), **external oil leak, core earth, surge arrester** |
| 4 | 7.1 | Belt conveyor | 13 | 7 / 2 / 4 | 2 | 62 | 67 | Pulley bearings and safety switches (known), **belt fire, blocked chute** |
| 5 | 8.2 | Press | 12 | 7 / 1 / 4 | 1 | 62 | 68 | **Dual safety valve monitoring**, clutch (known), tonnage, frame crack |
| 6 | 1.1 | Centrifugal pump | 15 | 8 / 3 / 4 | 1 | 63 | 63 | **Fail to start (standby pumps)**, check valve passing / reverse rotation, trips, dry running (known) |
| 7 | 2.6 | Gas turbine | 14 | 9 / 0 / 5 | 5 | 64 | 69 | Axial position (known), **lube oil, enclosure gas leak, failed ignition, overspeed test** |
| 8 | 1.6 | Screw compressor | 13 | 8 / 1 / 4 | 0 | 65 | 71 | Oil degradation (known), **discharge temperature / separator fire**, separator vessel link |
| 9 | 1.7 | Reciprocating compressor | 13 | 8 / 1 / 4 | 1 | 65 | 65 | **Cylinder / frame lubrication failure**, jacket cooling, unloader fault |
| 10 | 2.7 | Engine (gas / diesel) | 15 | 10 / 0 / 5 | 3 | 67 | 71 | Oil mist and cooling (known), **emergency genset fails to start, overspeed test, fuel leak** |

Close behind, also at 67 %: 7.5a robot arm, 7.5b inspection robot and 7.6 forklift/AGV. Their gaps are mostly safety functions (protective stop, obstacle and personnel scanners, E-stops).

## C. All 40 missing high-priority modes

**New** = not in the first audit. "CM: no" = only a test or inspection finds it, so it belongs in the inspection plan.

| Chapter | Machine | Missing mode | Suggested addition | New? | CM |
|---|---|---|---|---|---|
| 2.6 | Gas turbine | Lube oil system failure | Oil pressure / temperature / filter dp / auxiliary pump auto-start row | New | yes |
| 2.6 | Gas turbine | Fuel gas leak in enclosure / ventilation loss | Enclosure gas detection and ventilation flow row | New | yes |
| 2.6 | Gas turbine | Flame-out / failed ignition | Flame detector status + start reliability log | New | yes |
| 2.6 | Gas turbine | Overspeed trip test | Overspeed trip test record (2.5 has one) | New | no |
| 2.6 | Gas turbine | Axial position / thrust | Axial position probes, API 670 | Known A05 | yes |
| 1.5 | Centrifugal compressor | Lube / seal oil system failure | Header pressure, filter dp, standby pump auto-start test, oil analysis | New | yes |
| 1.5 | Centrifugal compressor | Liquid carry-over into suction | Scrubber level high + vibration spike row (link 5.1) | New | partly |
| 2.5 | Steam turbine | Extraction NRV failure (overspeed by back-flow) | NRV free-movement test in the trip test plan | New | no |
| 2.5 | Steam turbine | Axial position / thrust | API 670 axial position | Known A05 | yes |
| 2.7 | Engine | Emergency genset fails to start | Start battery / starting-air pressure + weekly start-test log | New | partly |
| 2.7 | Engine | Overspeed trip test | Overspeed trip test record | New | no |
| 2.7 | Engine | Crankcase oil mist | Oil-mist detector | Known C07 | yes |
| 2.3 | Synchronous motor | Stator insulation PD (6.6 kV) | Reuse the 2.2 PD fault | New | yes |
| 2.3 | Synchronous motor | Torsional oscillation at start | Start event log + torsional check of coupling and shaft | New | partly |
| 2.8 | Hydraulic motor | Holding brake failure (winch / crane drives) | Brake release pressure + holding test row | New | partly |
| 1.1 | Centrifugal pump | Fail to start on demand (standby / fire-water) | Start-test log: start current, time to pressure | New | partly |
| 1.2 | PD pump | Overpressure with relief not lifting | Discharge pressure high trip + link to 6.4 test | New | partly |
| 1.7 | Recip compressor | Cylinder / frame lubrication failure | Lubricator no-flow switch, frame oil pressure | New | yes |
| 1.10 | Decanter | Overspeed / bowl fatigue | Speed limit vs bowl rating, bowl NDT interval log | New | partly |
| 1.10 | Decanter | Inert gas purge loss (solvent service) | N2 purge pressure / O2 row | New | yes |
| 4.5 | Boiler | Boiler safety valve not in scope | Link to 6.4 and its test interval | New | no |
| 4.5 | Boiler | Flame failure / purge / valve proving | BMS field device rows | Known A07 | yes |
| 4.6 | Fired heater | Flame failure / purge / valve proving | BMS field device rows | Known A07 | yes |
| 5.1 | Pressure vessel | Brittle fracture below MDMT (auto-refrigeration) | Metal temperature vs MDMT row during depressurising | New | partly |
| 5.3 | Column / reactor | Reactor thermocouple failure (hot spot missed) | Redundant-point validity check (link 10.1) | New | yes |
| 6.1 | Piping | Expansion joint / bellows failure | Bellows movement, squirm, cycle count, inspection | New | partly |
| 6.4 | Relief valve | Isolation valve closed / not car-sealed | Car-seal register check | Known C08 | no |
| 7.1 | Belt conveyor | Pulley bearing damage | Pulley bearing row | Known C06 | yes |
| 7.1 | Belt conveyor | Safety switches not working | Function test record | Known C06 | no |
| 7.4 | Crane | Girder / end carriage cracks | Weld crack inspection | Known C05 | no |
| 7.5a | Robot arm | Safety functions (safe zone / speed, protective stop) | Safety function test record (ISO 10218-2) | New | no |
| 7.5b | Inspection robot | Obstacle detection fault (lidar, bumper) | Daily self-test row | New | partly |
| 7.6 | Forklift / AGV | AGV personnel-detection scanner fault | Scanner self-test and field check | New | partly |
| 8.2 | Press | Dual safety valve monitoring fault | Crossover / monitoring fault log | New | partly |
| 8.4 | Extruder | Melt overpressure / rupture disc burst | Melt pressure trip test + rupture disc row | New | yes |
| 8.6 | Hydraulic power unit | External leakage / low tank level | Tank level + top-up rate (fire, environment) | New | yes |
| 9.1 | Transformer | Buchholz gas / trip event | Buchholz row | Known C02 | yes |
| 9.2 | Switchgear | Internal arc protection not working | Arc detection relay test record | New | no |
| 10.3 | SIS | Common-cause failure | Same-time drift / same test failures across redundant channels | New | partly |
| 10.3 | SIS | Deluge / fire-water fails to work | Fire-fighting test record (no chapter exists) | New | no |

There are also **21 high-priority modes marked "partly"**. The most important: 1.9/5.3 loss of agitation during an exothermic batch (no safety link), 4.5 low-water cut-out device test, 4.6 low pass-flow trip test, 5.2 independent high-level switch, 6.2 fail-safe position on air loss, 6.4 blocked inlet, 7.1 belt fire (CO only for underground type), 7.4 overload limiter test, 9.2 trip circuit supervision, 9.5 inverter takes load on mains loss, 1.6 discharge temperature / separator fire, 1.5 anti-surge valve response, 2.4 field loss leading to overspeed.

## D. Patterns behind the gaps (new findings)

1. **ISO "fail to start / fail to function on demand" is almost absent.** ISO 14224 treats this as a main failure mode for standby equipment. The modules only look at machines that are already running. This affects standby and fire-water pumps (1.1), emergency gensets (2.7), gas turbines (2.6), UPS transfer (9.5) and relief valves (6.4). A simple start-test or demand log per machine would close most of it.
2. **Lube and seal oil systems of big machines are missing.** 1.5, 1.7, 2.5 (only varnish) and 2.6 have no row for header pressure, auxiliary pump auto-start or filter dp. In OREDA-type data, these are among the most common causes of trips on turbomachinery.
3. **Protective function tests are not linked.** Overspeed tests (2.6, 2.7), boiler safety valves (4.5), separator and receiver vessels (1.6, 6.6 to 5.1/6.4), vibration cut-out switches (1.4, 4.3, 1.10) and interlocks (8.1, 8.3, 9.2) are all tests, not trends. Each machine could carry a short "protective devices and their test" list that points to 10.3 / 6.4 / 5.1.
4. **"External leakage of utility medium" (oil) is rarely a row.** HPU (8.6), transformer (9.1), screw compressor (1.6) and gearboxes (3.3, 1.4) have no oil-loss / top-up row. ISO 14224 lists external leakage separately for process medium and utility medium.
5. **Spurious stop / trip is rarely tracked.** It is an ISO 14224 failure mode. A trip log with cause codes per machine (linked to 10.3 spurious trips) would cover it cheaply.
6. **Missing cross-links between chapters.** 2.3 does not reuse the 2.2 PD logic. 8.3 does not point to 8.6 (hydraulics), 8.4 does not point to 3.3 (gearbox), 5.3 has no safety link to 1.9 (agitation), and 6.5 has no link to 6.1 (water hammer). These are cheap fixes.
7. **Mobile and robot safety sensors.** For 7.5a, 7.5b and 7.6 the people-protection sensors (scanners, protective stop, E-stop) are not rows. They are the main safety risk of these machines.

## E. Equipment classes with no module

ISO 14224 classes that a typical process plant has, but the project does not:

| Class (ISO 14224, from memory, verify) | Why it matters | Suggestion |
|---|---|---|
| **Electric generators** | On-site power and gensets. Stator / rotor faults, excitation, protection | New chapter (known C03) |
| **Fire and gas detectors** | Only gas-detector drift, as a 10.3 type | Own chapter, or widen 10.3 to flame / heat / smoke detectors |
| **Fire-fighting equipment** (fire-water pumps, deluge valves, sprinklers, foam) | Safety-critical, test-based | New chapter (mostly test records) |
| **Turboexpanders** | Gas plants, air separation | Type under 1.5, or out of scope |
| **Heaters (electric process heaters)** | Element failure, sheath temperature | Type under 4.6 or 4.5 |
| **Nozzles** (deluge / spray) | Plugging | With fire-fighting |
| **Winches** | Ports, marine, maintenance | Type under 7.4 |
| **Telecommunications / emergency communication** (PA, alarm horns) | Safety | Out of scope, or under 10.2 |
| **Inert-gas / nitrogen generation** | Blanketing, purge | Type under 6.6 |

Common plant machines that are not ISO 14224 classes, also without a module: chillers and refrigeration (known), crushers and mills (known), dryers and kilns (known), packaging lines (known). Not in the first audit: HVAC air-handling units, water treatment (clarifiers, reverse osmosis; only the membrane filter type in 5.4), flare system (flare tip, knock-out drum, ignition), capacitor banks and harmonic filters, earthing and lightning protection, and weighing / dosing systems (only the screw feeder type in 7.2).

Offshore and drilling classes (lifeboats, swivels, turrets, subsea) are rightly out of scope.

## F. What I could not check

- **The real ISO 14224 text** (paid). The reference modes and class names are from general knowledge and must be verified.
- **The guide text "2. Failure modes" tables.** I used the modules and `machine-catalogue.csv` as the source and did not read the doc. A mode written only in the doc text would be marked "no" here.
- **Module code in depth.** For 1.1-1.6 there is no `FAULTS` list, so I read the fault names from the test `want` / `WANT` dictionaries and the `simulate()` branches. For the other modules I read `FAULTS`, the type tables (`VALVES`, `EXTRA`) and the docstring headers. I did not trace every message text. The family 1-5 type files (`familyN_types.py`) were covered through their catalogue type rows, not read line by line.
- **Detection quality.** "Covered" means a fault key or catalogue row exists. It does not mean the detector works well on real data (see the first audit, C14).
- **Judgement.** Priority, "safety-related" and "detectable by CM" are my engineering judgement for a generic plant. Your plant's criticality ranking (first audit, A08) should replace them later.
- I ran nothing heavy. The only thing I ran was a small script that turned my notes into the two CSV files.
