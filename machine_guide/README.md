# Machine guide modules

One Python file per machine. `simulate()` makes the signals or readings for a healthy machine or a chosen fault at a severity from 0 to 1. `features()` turns them into the numbers a monitoring system would trend. `detect()` compares them with a healthy reference and returns a health value from 0 to 1 and a fault message. From 1.7 on, `baseline()` builds that reference; in 1.1 to 1.6 the caller averages a few healthy runs. Running a file on its own runs its main test.

A few modules work at signal level, for example 1.1 (pump), 3.1 (rolling bearing), 3.3 and 3.4 (gearboxes): they make a waveform and compute spectra and envelopes from it. Most of the others work at feature level and simulate the trended values directly. 7.5 is split in two files, a jointed robot arm (7.5a) and a wheeled inspection robot (7.5b). Chapter 3.10 (magnetic bearings and bearingless drives) was added on 30 Dec, so there are 65 files for 64 chapters.

All limits and machine data in the modules are example values unless a comment says otherwise. Anything quoted from memory is listed in `../docs/open-checks.md`.

## Running

Python 3 with numpy and scipy. From this folder:

```
python modules/family_03_bearings_gears_drives/m3_3_gearbox.py     # main test of one module
python -I _recheck.py 3.3                                          # fresh + mild random cases, one chapter
python -I _recheck.py                                              # all chapters, a few minutes
python -I _variant_check.py m6_1_process_piping PIPES pipe         # every type of one module
python -I family1_types.py                                         # types of family 1 (also 2-5)
```

`_recheck.py`, `_variant_check.py` and the `familyN_types.py` scripts add the `modules/family_*` folders to the import path themselves, so they work with `python -I`. The family scripts write their `familyN_types_output.txt` into the current folder.

## What the tests count

The main test runs the healthy case and every fault at severity 0.3 and 1.0 with a fixed seed. It prints two numbers: faults named, and mild faults still rated healthy (a miss, not an error). Since 28 Dec the harnesses score by fault key (`_fault_key.py`): the fault named at the start of the message has to be the expected one, so a message that names another fault first is no longer counted as right. The saved `*_test_output.txt` files mostly still end with the older summary line ("N/N cases named correctly", where a mild fault rated healthy counted as correct); the case lines above it are unchanged.

`_recheck.py` then runs 48 "fresh" cases at random severity 0.3 to 1.0 and 48 "mild" cases at 0.12 to 0.45, with other seeds than the main test. Each case ends as named (right fault), still green (no alarm), unclear, or wrong (a different fault named). Green on a mild fault is a miss, not an error; wrong is what we try to keep at zero.

Saved results sit next to each module (`*_test_output.txt`, `*_types_output.txt`) and in `recheck_all_modules.txt`. Over the 64 modules that existed then, the last full re-check gave 2 wrong out of 6144 cases: one mild oil-debris case on 3.4 read as uneven load sharing, and one mild tool-wear case on 8.1 read as thermal drift.

## New seeds (28 Dec)

The limits were tuned on seeds below about 20,000, so the results above are in-sample. `fresh_seed_summary.txt` has the result on a new block of seeds from 900,000 up, with nothing tuned: 335,300 cases, 100 per fault and band for every base machine and every type. Strong faults (severity 0.3 to 1.0) were named in 94 % of the base-machine cases and 97 % of the type cases, mild faults (0.12 to 0.45) in 54 % and 59 %. 38 of the 64 modules (39 when scored by fault key) named a wrong fault at least once: 75 wrong in 106,800 base-machine cases (7 of them false alarms on 6,400 healthy runs) and 145 in 228,500 type cases (13 false alarms on 14,500 healthy runs). The scoring there is the older text search; scored by fault key, 6 more cases count as wrong and 245 as unclear, almost all in 6.5 (steam trap).

## Machine types

From 6.1 on each module carries its own types (pipe materials, valve designs, conveyor kinds and so on). Families 1 to 5 got their types afterwards through `plant_types.py` and the `familyN_types.py` scripts, 142 types in total; chapter 3.10 adds 10 more in `family3_types.py`. A type drops the faults it cannot have and may add its own sensor and fault.

## Catalogue

`machine-catalogue.csv` has one row per failure mode, 889 rows (28 of them for 3.10): early sign, sensor, example alert and alarm limits, action, standard and notes. The layout planner in `../plant_layout/platform` reads it.

## Chapters

Main test = faults named out of the faults in the main test (fixed seed, severity 0.3 and 1.0), and how many mild ones were still rated healthy. Re-check = named out of 48 strong and 48 mild cases in the last `_recheck.py` run, and wrong for both together. New seeds = the 28 Dec check on seeds no limit was tuned on (`fresh_seed_summary.txt`, base machine only; the types are in the same file).

| Chapter | Machine | File (under modules/) | Main test | Re-check strong | Re-check mild | Re-check wrong | New seeds strong | New seeds mild | New seeds wrong |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1.1 | Centrifugal pump | `family_01_pumps_compressors/m1_1_centrifugal_pump.py` | 14 of 14 | 48/48 | 40/48 | 0 | 700/700 | 639/700 | 0 |
| 1.2 | Positive displacement pump | `family_01_pumps_compressors/m1_2_pd_pump.py` | 14 of 14 | 48/48 | 30/48 | 0 | 500/500 | 386/500 | 3 |
| 1.3 | Centrifugal fan and blower | `family_01_pumps_compressors/m1_3_fan.py` | 13 of 14, 1 mild still healthy | 48/48 | 40/48 | 0 | 689/700 | 585/700 | 0 |
| 1.4 | Axial fan | `family_01_pumps_compressors/m1_4_axial_fan.py` | 12 of 14, 2 mild still healthy | 45/48 | 39/48 | 0 | 658/700 | 564/700 | 0 |
| 1.5 | Centrifugal compressor | `family_01_pumps_compressors/m1_5_centrifugal_compressor.py` | 20 of 22, 2 mild still healthy | 48/48 | 31/48 | 0 | 1062/1100 | 721/1100 | 0 |
| 1.6 | Screw compressor (+ scroll, vane, liquid ring) | `family_01_pumps_compressors/m1_6_screw_compressor.py` | 10 of 14, 4 mild still healthy | 47/48 | 21/48 | 0 | 668/700 | 382/700 | 0 |
| 1.7 | Reciprocating compressor (piston, diaphragm) | `family_01_pumps_compressors/m1_7_recip_compressor.py` | 12 of 18, 6 mild still healthy | 45/48 | 18/48 | 1 | 825/900 | 330/900 | 8 |
| 1.8 | Vacuum pump | `family_01_pumps_compressors/m1_8_vacuum_pump.py` | 14 of 16, 2 mild still healthy | 47/48 | 25/48 | 0 | 776/800 | 496/800 | 1 |
| 1.9 | Agitator and mixer | `family_01_pumps_compressors/m1_9_agitator.py` | 15 of 18, 3 mild still healthy | 48/48 | 29/48 | 0 | 886/900 | 625/900 | 6 |
| 1.10 | Centrifuge and separator | `family_01_pumps_compressors/m1_10_decanter.py` | 10 of 14, 4 mild still healthy | 44/48 | 21/48 | 0 | 647/700 | 336/700 | 0 |
| 2.1 | Induction motor (low voltage) | `family_02_motors_turbines_engines/m2_1_induction_motor.py` | 15 of 18, 3 mild still healthy | 47/48 | 29/48 | 0 | 882/900 | 588/900 | 4 |
| 2.2 | Medium-voltage motor | `family_02_motors_turbines_engines/m2_2_mv_motor.py` | 14 of 18, 4 mild still healthy | 44/48 | 20/48 | 0 | 844/900 | 417/900 | 0 |
| 2.3 | Synchronous and permanent-magnet motor | `family_02_motors_turbines_engines/m2_3_synchronous_motor.py` | 13 of 18, 5 mild still healthy | 41/48 | 14/48 | 0 | 822/900 | 363/900 | 0 |
| 2.4 | DC motor | `family_02_motors_turbines_engines/m2_4_dc_motor.py` | 15 of 18, 3 mild still healthy | 48/48 | 26/48 | 0 | 875/900 | 522/900 | 0 |
| 2.5 | Steam turbine | `family_02_motors_turbines_engines/m2_5_steam_turbine.py` | 21 of 26, 5 mild still healthy | 48/48 | 25/48 | 0 | 1250/1300 | 762/1300 | 0 |
| 2.6 | Gas turbine | `family_02_motors_turbines_engines/m2_6_gas_turbine.py` | 21 of 28, 7 mild still healthy | 44/48 | 13/48 | 0 | 1240/1400 | 553/1400 | 2 |
| 2.7 | Diesel and gas engine | `family_02_motors_turbines_engines/m2_7_engine.py` | 10 of 16, 6 mild still healthy | 41/48 | 12/48 | 0 | 681/800 | 229/800 | 1 (1 false alarm) |
| 2.8 | Hydraulic motor | `family_02_motors_turbines_engines/m2_8_hydraulic_motor.py` | 17 of 18, 1 mild still healthy | 47/48 | 28/48 | 0 | 886/900 | 626/900 | 1 (1 false alarm) |
| 3.1 | Rolling-element bearing | `family_03_bearings_gears_drives/m3_1_rolling_bearing.py` | 12 of 14, 2 mild still healthy | 48/48 | 25/48 | 0 | 685/700 | 433/700 | 3 |
| 3.2 | Plain (journal) bearing | `family_03_bearings_gears_drives/m3_2_plain_bearing.py` | 13 of 16, 3 mild still healthy | 44/48 | 22/48 | 0 | 726/800 | 387/800 | 0 |
| 3.3 | Parallel-shaft gearbox | `family_03_bearings_gears_drives/m3_3_gearbox.py` | 13 of 16, 3 mild still healthy | 43/48 | 24/48 | 0 | 744/800 | 429/800 | 3 |
| 3.4 | Planetary gearbox | `family_03_bearings_gears_drives/m3_4_planetary.py` | 10 of 12, 2 mild still healthy | 46/48 | 26/48 | 1 | 557/600 | 369/600 | 10 (3 false alarms) |
| 3.5 | Worm gearbox | `family_03_bearings_gears_drives/m3_5_worm_gearbox.py` | 11 of 16, 5 mild still healthy | 44/48 | 16/48 | 0 | 736/800 | 303/800 | 0 |
| 3.6 | Coupling | `family_03_bearings_gears_drives/m3_6_coupling.py` | 7 of 10, 3 mild still healthy | 45/48 | 16/48 | 0 | 461/500 | 196/500 | 0 |
| 3.7 | Belt drive | `family_03_bearings_gears_drives/m3_7_belt_drive.py` | 7 of 12, 5 mild still healthy | 47/48 | 12/48 | 0 | 532/600 | 165/600 | 0 |
| 3.8 | Chain drive | `family_03_bearings_gears_drives/m3_8_chain_drive.py` | 9 of 12, 3 mild still healthy | 47/48 | 18/48 | 0 | 582/600 | 227/600 | 0 |
| 3.9 | Machine tool spindle | `family_03_bearings_gears_drives/m3_9_spindle.py` | 9 of 12, 3 mild still healthy | 45/48 | 18/48 | 0 | 528/600 | 268/600 | 0 |
| 3.10 | Magnetic bearings and bearingless drives | `family_03_bearings_gears_drives/m3_10_magnetic_bearing.py` | 33 of 36, 3 mild still healthy | 48/48 | 36/48 (1 unclear) | 0 | not run | not run | not run |
| 4.1 | Shell-and-tube heat exchanger | `family_04_heat_transfer/m4_1_shell_tube_hx.py` | 9 of 14, 5 mild still healthy | 42/48 | 15/48 | 0 | 623/700 | 270/700 | 1 |
| 4.2 | Plate heat exchanger | `family_04_heat_transfer/m4_2_plate_hx.py` | 9 of 12, 3 mild still healthy | 47/48 | 22/48 | 0 | 555/600 | 318/600 | 0 |
| 4.3 | Air cooler (fin-fan) | `family_04_heat_transfer/m4_3_air_cooler.py` | 9 of 14, 5 mild still healthy | 43/48 | 12/48 | 0 | 630/700 | 261/700 | 1 |
| 4.4 | Cooling tower | `family_04_heat_transfer/m4_4_cooling_tower.py` | 6 of 12, 6 mild still healthy | 40/48 | 9/48 | 0 | 453/600 | 125/600 | 0 |
| 4.5 | Boiler | `family_04_heat_transfer/m4_5_boiler.py` | 15 of 20, 5 mild still healthy | 41/48 | 18/48 | 0 | 879/1000 | 435/1000 | 0 |
| 4.6 | Furnace and fired heater | `family_04_heat_transfer/m4_6_fired_heater.py` | 16 of 24, 8 mild still healthy | 45/48 | 26/48 | 0 | 1128/1200 | 567/1200 | 0 |
| 5.1 | Pressure vessel | `family_05_static_equipment/m5_1_pressure_vessel.py` | 12 of 16, 4 mild still healthy | 46/48 | 21/48 | 0 | 764/800 | 389/800 | 1 |
| 5.2 | Storage tank | `family_05_static_equipment/m5_2_storage_tank.py` | 11 of 14, 3 mild still healthy | 48/48 | 19/48 | 0 | 671/700 | 331/700 | 0 |
| 5.3 | Column and reactor | `family_05_static_equipment/m5_3_column_reactor.py` | 12 of 18, 6 mild still healthy | 44/48 | 11/48 | 0 | 825/900 | 335/900 | 1 |
| 5.4 | Filter and strainer | `family_05_static_equipment/m5_4_filter_strainer.py` | 8 of 12, 4 mild still healthy | 43/48 | 15/48 | 0 | 507/600 | 227/600 | 0 |
| 6.1 | Process piping | `family_06_piping_valves/m6_1_process_piping.py` | 12 of 16, 4 mild still healthy | 46/48 | 25/48 | 0 | 778/800 | 441/800 | 0 |
| 6.2 | Control valve | `family_06_piping_valves/m6_2_control_valve.py` | 12 of 14, 2 mild still healthy | 46/48 | 23/48 | 0 | 681/700 | 431/700 | 0 |
| 6.3 | On/off and isolation valve | `family_06_piping_valves/m6_3_onoff_valve.py` | 10 of 12, 2 mild still healthy | 47/48 | 24/48 | 0 | 593/600 | 331/600 | 0 |
| 6.4 | Safety relief valve | `family_06_piping_valves/m6_4_safety_relief_valve.py` | 9 of 12, 3 mild still healthy | 48/48 | 26/48 | 0 | 581/600 | 376/600 | 5 (2 false alarms) |
| 6.5 | Steam trap | `family_06_piping_valves/m6_5_steam_trap.py` | 9 of 10, 1 mild still healthy | 44/48 | 23/48 | 0 | 446/500 | 307/500 | 5 |
| 6.6 | Compressed-air network | `family_06_piping_valves/m6_6_compressed_air.py` | 13 of 14, 1 mild still healthy | 48/48 | 19/48 | 0 | 678/700 | 393/700 | 1 |
| 7.1 | Belt conveyor | `family_07_material_handling/m7_1_belt_conveyor.py` | 11 of 12, 1 mild still healthy | 47/48 | 22/48 | 0 | 591/600 | 381/600 | 2 |
| 7.2 | Screw conveyor | `family_07_material_handling/m7_2_screw_conveyor.py` | 10 of 12, 2 mild still healthy | 46/48 | 19/48 | 0 | 563/600 | 277/600 | 5 |
| 7.3 | Bucket elevator | `family_07_material_handling/m7_3_bucket_elevator.py` | 12 of 14, 2 mild still healthy | 47/48 | 19/48 | 0 | 682/700 | 384/700 | 0 |
| 7.4 | Overhead crane and hoist | `family_07_material_handling/m7_4_crane_hoist.py` | 13 of 14, 1 mild still healthy | 48/48 | 22/48 | 0 | 686/700 | 412/700 | 4 |
| 7.5a | Industrial robot arm (jointed, no make assumed) | `family_07_material_handling/m7_5_robot_arm.py` | 12 of 14, 2 mild still healthy | 47/48 | 19/48 | 0 | 673/700 | 318/700 | 2 |
| 7.5b | Inspection robot (wheeled patrol robot, no model assumed) | `family_07_material_handling/m7_5b_inspection_robot.py` | 9 of 14, 5 mild still healthy | 43/48 | 12/48 | 0 | 637/700 | 245/700 | 1 |
| 7.6 | Forklift and AGV | `family_07_material_handling/m7_6_forklift_agv.py` | 11 of 14, 3 mild still healthy | 47/48 | 21/48 | 0 | 682/700 | 359/700 | 0 |
| 8.1 | CNC machine tool | `family_08_production_machines/m8_1_cnc_machine.py` | 13 of 16, 3 mild still healthy | 47/48 | 17/48 | 1 | 766/800 | 392/800 | 2 |
| 8.2 | Press (mechanical, hydraulic) | `family_08_production_machines/m8_2_press.py` | 9 of 12, 3 mild still healthy | 47/48 | 15/48 | 0 | 554/600 | 247/600 | 0 |
| 8.3 | Injection moulding machine | `family_08_production_machines/m8_3_injection_moulding.py` | 12 of 16, 4 mild still healthy | 45/48 | 20/48 | 0 | 775/800 | 363/800 | 0 |
| 8.4 | Extruder | `family_08_production_machines/m8_4_extruder.py` | 15 of 16, 1 mild still healthy | 47/48 | 23/48 | 0 | 783/800 | 482/800 | 0 |
| 8.5 | Paper and printing rolls | `family_08_production_machines/m8_5_rolls.py` | 9 of 14, 5 mild still healthy | 47/48 | 14/48 | 0 | 664/700 | 297/700 | 1 |
| 8.6 | Hydraulic power unit | `family_08_production_machines/m8_6_hydraulic_unit.py` | 14 of 18, 4 mild still healthy | 43/48 | 18/48 | 0 | 849/900 | 454/900 | 1 |
| 9.1 | Power transformer | `family_09_electrical/m9_1_power_transformer.py` | 19 of 20, 1 mild still healthy | 48/48 | 27/48 | 0 | 994/1000 | 752/1000 | 0 |
| 9.2 | Switchgear and circuit breaker | `family_09_electrical/m9_2_switchgear.py` | 14 of 16, 2 mild still healthy | 47/48 | 31/48 | 0 | 792/800 | 560/800 | 0 |
| 9.3 | Variable-frequency drive | `family_09_electrical/m9_3_vfd.py` | 14 of 16, 2 mild still healthy | 47/48 | 26/48 | 0 | 781/800 | 526/800 | 0 |
| 9.4 | Cables and busbars | `family_09_electrical/m9_4_cables.py` | 12 of 12 | 48/48 | 22/48 | 0 | 591/600 | 399/600 | 0 |
| 9.5 | UPS and battery bank | `family_09_electrical/m9_5_ups_battery.py` | 20 of 20 | 41/48 | 23/48 | 0 | 991/1200 | 673/1200 | 0 |
| 10.1 | Sensors and transmitters | `family_10_instrumentation_control/m10_1_sensors.py` | 21 of 22, 1 mild still healthy | 43/48 | 32/48 | 0 | 1085/1200 | 872/1200 | 0 |
| 10.2 | PLC and DCS hardware | `family_10_instrumentation_control/m10_2_plc_dcs.py` | 19 of 20, 1 mild still healthy | 48/48 | 28/48 | 0 | 992/1000 | 708/1000 | 0 |
| 10.3 | Safety instrumented system | `family_10_instrumentation_control/m10_3_sis.py` | 18 of 18 | 48/48 | 39/48 | 0 | 900/900 | 788/900 | 0 |

3.10 (added 30 Dec): the re-check columns come from the base type `amb_turbo_compressor` in `family3_types.py` (48 strong and 48 mild cases, the `plant_types.check` protocol), not from a `_recheck.py` run; the new-seed check has not been run. The module works from what an AMB controller already gives: rotor orbit and coil currents at 10 kHz, plus its counters, temperatures and built-in tests. Simulator and detector share the same assumptions and no real magnetic-bearing data was tested, so the score checks the code, not field performance. Types and their results: `m3_10_types_output.txt` next to the module.
