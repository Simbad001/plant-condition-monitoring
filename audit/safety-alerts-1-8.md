# Safety-related alerts, modules 1.1-8.4 (27 Dec, fix-list item A2)

What this is: for every module from 1.1 to 8.4, which alerts protect people, plant or environment (fire, explosion, loss of containment, uncontrolled motion, pressure parts, overspeed, loss of protection). These alerts must never be raised to hide false alarms. Each module now carries one docstring line saying this (docstring only - no code changed; every main test output stayed identical). 7.4 was edited separately.

The judgement is for a generic plant and still has to be checked against the standards (open-checks list).

Columns: raised = was an alert constant raised after a sweep; retest note = does the code add a "near the alert: retest" note for its safety alerts ("-" = no safety alerts).

| Chapter | Machine | Safety-related alerts | Raised? | Retest note in code |
| --- | --- | --- | --- | --- |
| 1.1 | centrifugal pump | none | no | - |
| 1.2 | pd pump | packing wear / plunger leak (loss of containment at high pressure) | no | no |
| 1.3 | fan | none | no | - |
| 1.4 | axial fan | blade resonance (blade failure, thrown parts) | no | no |
| 1.5 | centrifugal compressor | thrust wear, surge, rub | no | no |
| 1.6 | screw compressor | cooler fouling, thermostat stuck open (high discharge temperature - oil fire risk), separator (oil carry-over) | no | no |
| 1.7 | recip compressor | liquid carry-over, packing leak (gas release), crosshead, frame | no | no |
| 1.8 | vacuum pump | none | no | - |
| 1.9 | agitator | seal leak, blade loss (loss of mixing in reactive batches) | no | no |
| 1.10 | decanter | unbalance, main bearing (high-speed bowl) | no | no |
| 2.1 | induction motor | turn short (fire), cooling fault (overheating; Ex surface temperature) | no | no |
| 2.2 | mv motor | partial discharge (local and contamination), stator hot spot | no | no |
| 2.3 | synchronous motor | shorted turns, rotor ground fault | no | no |
| 2.4 | dc motor | field short / field loss (overspeed risk), insulation | no | no |
| 2.5 | steam turbine | blade loss, water induction, governor fault (overspeed), rub | no | no |
| 2.6 | gas turbine | hot section, combustion dynamics, compressor stall, fuel nozzle | no | no |
| 2.7 | engine | knock, bearing wear (crankcase explosion risk), torsional damper | no | no |
| 2.8 | hydraulic motor | internal leakage (loss of load holding on winches and cranes), case drain restricted (shaft seal blow-out) | no | no |
| 3.1 | rolling bearing | none | no | - |
| 3.2 | plain bearing | none | no | - |
| 3.3 | gearbox | none | no | - |
| 3.4 | planetary | none | no | - |
| 3.5 | worm gearbox | none | no | - |
| 3.6 | coupling | none | no | - |
| 3.7 | belt drive | none | no | - |
| 3.8 | chain drive | none | no | - |
| 3.9 | spindle | clamping fault (drawbar / taper - tool can be ejected), crash damage | no | no |
| 4.1 | shell tube hx | tube leak (mixing of the two fluids) | no | no |
| 4.2 | plate hx | internal leak (mixing of the two fluids), external gasket leak | no | no |
| 4.3 | air cooler | none | no | - |
| 4.4 | cooling tower | biological growth (Legionella health risk) | no | no |
| 4.5 | boiler | tube leak, water-side scale (tube overheating), incomplete combustion (CO, explosion risk), blowdown failure | no | no |
| 4.6 | fired heater | coking (tube rupture), pass flow imbalance, flame impingement, loss of draft, incomplete combustion | no | no |
| 5.1 | pressure vessel | general corrosion, pitting, cracking, corrosion under insulation, pressure cycling fatigue, relief device leak, flange leak | no | no |
| 5.2 | storage tank | bottom leak, floor and shell corrosion, vent blocked (over/under-pressure), level gauge drift (overfill), rim seal damage (fire) | no | no |
| 5.3 | column reactor | cooling loss (reactor runaway), bed plugging (pressure rise) | no | no |
| 5.4 | filter strainer | none | no | - |
| 6.1 | process piping | general corrosion, erosion, vibration fatigue, water hammer, support failure, corrosion under insulation, leak | no | no |
| 6.2 | control valve | packing leak (emissions, fire), cavitation (erosion through the body) | no | no |
| 6.3 | onoff valve | seat passing (isolation lost), slow stroke, sticking, limit switch fault, packing leak | no | no |
| 6.4 | safety relief valve | seat leak, set pressure high, set pressure low, chatter, back pressure | no | yes |
| 6.5 | steam trap | blocked trap (water hammer) | no | no |
| 6.6 | compressed air | oil carry-over (where air is breathed or near oxygen) | no | no |
| 7.1 | belt conveyor | idler bearing failure, high running resistance (belt fire risk), mistracking (spillage) | no | no |
| 7.2 | screw conveyor | plugging / choke (overload, dust release), end seal leak (dust) | no | no |
| 7.3 | bucket elevator | belt slip, belt misalignment / rubbing, bearing wear (ignition sources for dust explosions), boot choke | no | no |
| 7.4 | crane hoist | rope wear, brake wear, hook deformation, overload use, limit switch fault | yes - STOP_ALERT 10 -> 13 mm, safety; reverted to 10 mm (27 Dec) | yes |
| 7.5 | robot arm | brake wear (axis can drop on power loss), collisions | no | no |
| 7.5b | inspection robot | gas sensor drift (missed gas leak), thermal camera drift (missed hot spot) | yes - DRIVE_ALERT 8 -> 9 % (drive wear, not safety-related) | no |
| 7.6 | forklift agv | brake wear, lift-chain wear, hydraulic drift (load lowering), fork wear, impacts | no | no |
| 8.1 | cnc machine | tool breakage (fragments - the enclosure must hold) | yes - POWER_ALERT 6 -> 7 % (tool wear, not safety-related) | no |
| 8.2 | press | brake wear (stopping time and safety distance) | no | yes |
| 8.3 | injection moulding | oil overheating (hydraulic oil fire), nozzle leak (hot melt spray) | yes - HEAT_ALERT 4 -> 5 K (barrel zone deviation; judged not safety-related, borderline for heat-sensitive polymers) | no |
| 8.4 | extruder | melt overheating (decomposition, overpressure), screen clogging (melt pressure rise) | no | no |

## Summary
- Modules with safety-related alerts: 41 of 54; none: 13.
- Alert constants raised after sweeps: 7.4 STOP_ALERT (safety - reverted), 7.5b DRIVE_ALERT, 8.1 POWER_ALERT, 8.3 HEAT_ALERT (all three judged not safety-related; 8.3 borderline). 1.2 and 1.9 thresholds were changed on 26 Dec but made MORE sensitive, not raised. Hints (7.2 PLUG_HINT, 7.3 BOOT_HINT, AMPS_SPLIT) change naming, not alert levels.
- Retest notes exist in code only for 6.4, 7.4 and 8.2. All other modules with safety alerts have none yet (fix-list item A3 extension).
