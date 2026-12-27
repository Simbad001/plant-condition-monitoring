# Machine guide modules

One Python file per machine. `simulate()` makes the signals or readings for a healthy machine or a chosen fault at a severity from 0 to 1. `features()` turns them into the numbers a monitoring system would trend. `detect()` compares them with a healthy reference and returns a health value from 0 to 1 and a fault message. From 1.7 on, `baseline()` builds that reference; in 1.1 to 1.6 the caller averages a few healthy runs. Running a file on its own runs its main test.

A few modules work at signal level, for example 1.1 (pump), 3.1 (rolling bearing), 3.3 and 3.4 (gearboxes): they make a waveform and compute spectra and envelopes from it. Most of the others work at feature level and simulate the trended values directly. 7.5 is split in two files, a jointed robot arm (7.5a) and a wheeled inspection robot (7.5b), so there are 64 files for 63 chapters.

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

The main test runs the healthy case and every fault at severity 0.3 and 1.0 with a fixed seed. A mild fault (0.3) that is still rated healthy counts as correct there.

`_recheck.py` then runs 48 "fresh" cases at random severity 0.3 to 1.0 and 48 "mild" cases at 0.12 to 0.45, with other seeds than the main test. Each case ends as named (right fault), still green (no alarm), unclear, or wrong (a different fault named). Green on a mild fault is a miss, not an error; wrong is what we try to keep at zero.

Saved results sit next to each module (`*_test_output.txt`, `*_types_output.txt`) and in `recheck_all_modules.txt`. Over all 64 modules the last full re-check gave 2 wrong out of 6144 cases: one mild oil-debris case on 3.4 read as uneven load sharing, and one mild tool-wear case on 8.1 read as thermal drift.

## Machine types

From 6.1 on each module carries its own types (pipe materials, valve designs, conveyor kinds and so on). Families 1 to 5 got their types afterwards through `plant_types.py` and the `familyN_types.py` scripts, 142 types in total. A type drops the faults it cannot have and may add its own sensor and fault.

## Catalogue

`machine-catalogue.csv` has one row per failure mode, 808 rows: early sign, sensor, example alert and alarm limits, action, standard and notes. The layout planner in `../plant_layout/platform` reads it.

## Chapters

Main = main test, fresh and mild = named out of 48 in the last re-check, wrong = fresh + mild wrong.

| Chapter | Machine | File (under modules/) | Main | Fresh | Mild | Wrong |
| --- | --- | --- | --- | --- | --- | --- |
| 1.1 | Centrifugal pump | `family_01_pumps_compressors/m1_1_centrifugal_pump.py` | 13/13 | 48/48 | 40/48 | 0 |
| 1.2 | Positive displacement pump | `family_01_pumps_compressors/m1_2_pd_pump.py` | 15/15 | 48/48 | 30/48 | 0 |
| 1.3 | Centrifugal fan and blower | `family_01_pumps_compressors/m1_3_fan.py` | 15/15 | 48/48 | 40/48 | 0 |
| 1.4 | Axial fan | `family_01_pumps_compressors/m1_4_axial_fan.py` | 15/15 | 45/48 | 39/48 | 0 |
| 1.5 | Centrifugal compressor | `family_01_pumps_compressors/m1_5_centrifugal_compressor.py` | 15/15 | 46/48 | 32/48 | 0 |
| 1.6 | Screw compressor (+ scroll, vane, liquid ring) | `family_01_pumps_compressors/m1_6_screw_compressor.py` | 15/15 | 47/48 | 21/48 | 0 |
| 1.7 | Reciprocating compressor (piston, diaphragm) | `family_01_pumps_compressors/m1_7_recip_compressor.py` | 17/17 | 44/48 | 13/48 | 0 |
| 1.8 | Vacuum pump | `family_01_pumps_compressors/m1_8_vacuum_pump.py` | 17/17 | 47/48 | 25/48 | 0 |
| 1.9 | Agitator and mixer | `family_01_pumps_compressors/m1_9_agitator.py` | 19/19 | 48/48 | 29/48 | 0 |
| 1.10 | Centrifuge and separator | `family_01_pumps_compressors/m1_10_decanter.py` | 15/15 | 44/48 | 21/48 | 0 |
| 2.1 | Induction motor (low voltage) | `family_02_motors_turbines_engines/m2_1_induction_motor.py` | 19/19 | 47/48 | 29/48 | 0 |
| 2.2 | Medium-voltage motor | `family_02_motors_turbines_engines/m2_2_mv_motor.py` | 19/19 | 44/48 | 20/48 | 0 |
| 2.3 | Synchronous and permanent-magnet motor | `family_02_motors_turbines_engines/m2_3_synchronous_motor.py` | 15/15 | 42/48 | 11/48 | 0 |
| 2.4 | DC motor | `family_02_motors_turbines_engines/m2_4_dc_motor.py` | 19/19 | 48/48 | 26/48 | 0 |
| 2.5 | Steam turbine | `family_02_motors_turbines_engines/m2_5_steam_turbine.py` | 19/19 | 46/48 | 24/48 | 0 |
| 2.6 | Gas turbine | `family_02_motors_turbines_engines/m2_6_gas_turbine.py` | 17/17 | 40/48 | 4/48 | 0 |
| 2.7 | Diesel and gas engine | `family_02_motors_turbines_engines/m2_7_engine.py` | 17/17 | 41/48 | 12/48 | 0 |
| 2.8 | Hydraulic motor | `family_02_motors_turbines_engines/m2_8_hydraulic_motor.py` | 19/19 | 47/48 | 28/48 | 0 |
| 3.1 | Rolling-element bearing | `family_03_bearings_gears_drives/m3_1_rolling_bearing.py` | 15/15 | 48/48 | 25/48 | 0 |
| 3.2 | Plain (journal) bearing | `family_03_bearings_gears_drives/m3_2_plain_bearing.py` | 17/17 | 44/48 | 22/48 | 0 |
| 3.3 | Parallel-shaft gearbox | `family_03_bearings_gears_drives/m3_3_gearbox.py` | 17/17 | 43/48 | 24/48 | 0 |
| 3.4 | Planetary gearbox | `family_03_bearings_gears_drives/m3_4_planetary.py` | 13/13 | 46/48 | 26/48 | 1 |
| 3.5 | Worm gearbox | `family_03_bearings_gears_drives/m3_5_worm_gearbox.py` | 17/17 | 44/48 | 16/48 | 0 |
| 3.6 | Coupling | `family_03_bearings_gears_drives/m3_6_coupling.py` | 11/11 | 45/48 | 16/48 | 0 |
| 3.7 | Belt drive | `family_03_bearings_gears_drives/m3_7_belt_drive.py` | 13/13 | 47/48 | 12/48 | 0 |
| 3.8 | Chain drive | `family_03_bearings_gears_drives/m3_8_chain_drive.py` | 13/13 | 47/48 | 18/48 | 0 |
| 3.9 | Machine tool spindle | `family_03_bearings_gears_drives/m3_9_spindle.py` | 13/13 | 45/48 | 18/48 | 0 |
| 4.1 | Shell-and-tube heat exchanger | `family_04_heat_transfer/m4_1_shell_tube_hx.py` | 15/15 | 42/48 | 15/48 | 0 |
| 4.2 | Plate heat exchanger | `family_04_heat_transfer/m4_2_plate_hx.py` | 13/13 | 47/48 | 22/48 | 0 |
| 4.3 | Air cooler (fin-fan) | `family_04_heat_transfer/m4_3_air_cooler.py` | 15/15 | 43/48 | 12/48 | 0 |
| 4.4 | Cooling tower | `family_04_heat_transfer/m4_4_cooling_tower.py` | 13/13 | 40/48 | 9/48 | 0 |
| 4.5 | Boiler | `family_04_heat_transfer/m4_5_boiler.py` | 15/15 | 43/48 | 17/48 | 0 |
| 4.6 | Furnace and fired heater | `family_04_heat_transfer/m4_6_fired_heater.py` | 15/15 | 45/48 | 16/48 | 0 |
| 5.1 | Pressure vessel | `family_05_static_equipment/m5_1_pressure_vessel.py` | 15/15 | 47/48 | 15/48 | 0 |
| 5.2 | Storage tank | `family_05_static_equipment/m5_2_storage_tank.py` | 15/15 | 48/48 | 19/48 | 0 |
| 5.3 | Column and reactor | `family_05_static_equipment/m5_3_column_reactor.py` | 17/17 | 43/48 | 15/48 | 0 |
| 5.4 | Filter and strainer | `family_05_static_equipment/m5_4_filter_strainer.py` | 13/13 | 43/48 | 15/48 | 0 |
| 6.1 | Process piping | `family_06_piping_valves/m6_1_process_piping.py` | 15/15 | 48/48 | 21/48 | 0 |
| 6.2 | Control valve | `family_06_piping_valves/m6_2_control_valve.py` | 15/15 | 46/48 | 23/48 | 0 |
| 6.3 | On/off and isolation valve | `family_06_piping_valves/m6_3_onoff_valve.py` | 13/13 | 47/48 | 24/48 | 0 |
| 6.4 | Safety relief valve | `family_06_piping_valves/m6_4_safety_relief_valve.py` | 11/11 | 47/48 | 21/48 | 0 |
| 6.5 | Steam trap | `family_06_piping_valves/m6_5_steam_trap.py` | 11/11 | 44/48 | 23/48 | 0 |
| 6.6 | Compressed-air network | `family_06_piping_valves/m6_6_compressed_air.py` | 15/15 | 48/48 | 19/48 | 0 |
| 7.1 | Belt conveyor | `family_07_material_handling/m7_1_belt_conveyor.py` | 13/13 | 47/48 | 22/48 | 0 |
| 7.2 | Screw conveyor | `family_07_material_handling/m7_2_screw_conveyor.py` | 13/13 | 46/48 | 19/48 | 0 |
| 7.3 | Bucket elevator | `family_07_material_handling/m7_3_bucket_elevator.py` | 15/15 | 47/48 | 19/48 | 0 |
| 7.4 | Overhead crane and hoist | `family_07_material_handling/m7_4_crane_hoist.py` | 15/15 | 48/48 | 22/48 | 0 |
| 7.5a | Industrial robot arm (jointed, no make assumed) | `family_07_material_handling/m7_5_robot_arm.py` | 15/15 | 47/48 | 19/48 | 0 |
| 7.5b | Inspection robot (wheeled patrol robot, no model assumed) | `family_07_material_handling/m7_5b_inspection_robot.py` | 15/15 | 43/48 | 12/48 | 0 |
| 7.6 | Forklift and AGV | `family_07_material_handling/m7_6_forklift_agv.py` | 15/15 | 47/48 | 21/48 | 0 |
| 8.1 | CNC machine tool | `family_08_production_machines/m8_1_cnc_machine.py` | 17/17 | 47/48 | 17/48 | 1 |
| 8.2 | Press (mechanical, hydraulic) | `family_08_production_machines/m8_2_press.py` | 13/13 | 47/48 | 15/48 | 0 |
| 8.3 | Injection moulding machine | `family_08_production_machines/m8_3_injection_moulding.py` | 17/17 | 45/48 | 20/48 | 0 |
| 8.4 | Extruder | `family_08_production_machines/m8_4_extruder.py` | 15/15 | 48/48 | 25/48 | 0 |
| 8.5 | Paper and printing rolls | `family_08_production_machines/m8_5_rolls.py` | 15/15 | 47/48 | 14/48 | 0 |
| 8.6 | Hydraulic power unit | `family_08_production_machines/m8_6_hydraulic_unit.py` | 17/17 | 43/48 | 21/48 | 0 |
| 9.1 | Power transformer | `family_09_electrical/m9_1_power_transformer.py` | 17/17 | 47/48 | 32/48 | 0 |
| 9.2 | Switchgear and circuit breaker | `family_09_electrical/m9_2_switchgear.py` | 17/17 | 47/48 | 31/48 | 0 |
| 9.3 | Variable-frequency drive | `family_09_electrical/m9_3_vfd.py` | 17/17 | 47/48 | 26/48 | 0 |
| 9.4 | Cables and busbars | `family_09_electrical/m9_4_cables.py` | 13/13 | 48/48 | 22/48 | 0 |
| 9.5 | UPS and battery bank | `family_09_electrical/m9_5_ups_battery.py` | 19/19 | 47/48 | 31/48 | 0 |
| 10.1 | Sensors and transmitters | `family_10_instrumentation_control/m10_1_sensors.py` | 17/17 | 45/48 | 29/48 | 0 |
| 10.2 | PLC and DCS hardware | `family_10_instrumentation_control/m10_2_plc_dcs.py` | 17/17 | 48/48 | 28/48 | 0 |
| 10.3 | Safety instrumented system | `family_10_instrumentation_control/m10_3_sis.py` | 19/19 | 48/48 | 39/48 | 0 |
