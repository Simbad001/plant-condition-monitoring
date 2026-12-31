# Plant condition monitoring

Notes and code for monitoring a whole process plant, machine by machine. We started on 26 Dec 2026 with one question: for each machine in a typical plant, what fails, what is the earliest sign, which sensor sees it, and at what level should someone act? The answers went into a failure-mode catalogue and one small Python model per machine that simulates the faults and tries to name them.

63 machines in 10 families, from pumps and motors to transformers and safety systems. Everything runs on simulated data. Limits and machine data are example values unless a comment says otherwise.

## Layout

```
machine_guide/     65 machine modules in modules/family_*, test harness, saved results, machine-catalogue.csv
detection_logic/   how the modules detect and escalate today, and cm_engine, a tested upgrade of that chain
plant_layout/      browser planner: draw the plant, get sensor points, cable estimate, walk route, criticality,
                   P&ID layer, labels, and a live health table fed from the edge boxes over MQTT
edge_monitoring/   one edge box per machine: keeps its normal reference, judges each reading on the spot,
                   sends only the condition, and keeps the latest condition on the machine's NFC tag
audit/             review of the whole guide (findings, coverage against ISO 14224, fix list)
                   "the doc" there is the written guide, which is not part of this repository
docs/              open checks (values still to verify) and the standards index
plan_monitor/      page that monitors on the plan itself, reads CSV data and escalates cases; database for the app
real_data/         module checks on real recordings (data not included)
```

## Running it

The machine guide needs Python 3 with numpy and scipy, nothing else.

```
cd machine_guide
python modules/family_01_pumps_compressors/m1_1_centrifugal_pump.py    # one module's main test
python -I _recheck.py 1.1                                               # random re-check of one chapter
```

How the parts work together: `COLLABORATION.md`.

The layout planner is `plant_layout/platform/index.html` with its scripts in `modules/` and `lib/`. Open it in a browser; it makes no network calls, except to an MQTT broker you enter yourself for the live health table. Its own README explains the data format and the tests (node, and Python for the cross-checks; set `PYTHON` if `python` is not on the path).

Edge monitoring needs numpy and scipy as above, paho-mqtt for the broker link and pymodbus for the Modbus reader:

```
cd edge_monitoring
python -I test_edge.py       # 24 tests of the edge box, tag, outbox and server
python -I test_inputs.py     # 18 tests of the Modbus and phone inputs
python -I scenario.py        # the 72-hour plant story, writes scenario-report.md
```

`detection_logic/demo.py` compares the current logic with the upgrade on three modules (about 80 s).

## Results

Each module's main test names every fault at severity 1.0 and raises no false alarm on the healthy run; the faults it misses are mild ones (severity 0.3) still rated healthy, 192 of 1,002 over the first 64 modules (3.10, added on 30 Dec, misses 3 of 36). Since 28 Dec the test prints both numbers and the harnesses score by fault key, so a message that names another fault first no longer counts as right. The saved outputs are next to the modules. The random re-check (`machine_guide/recheck_all_modules.txt`) runs 96 more cases per module with other seeds, 6144 in total: 2 were named as the wrong fault, both mild cases (3.4 oil debris read as uneven load sharing, 8.1 tool wear read as thermal drift). Mild faults are often still rated healthy; that is a miss, and the per-chapter numbers are in `machine_guide/README.md`.

Those re-check seeds are close to the ones the limits were tuned on. On 28 Dec all modules and types were run on a new block of seeds with nothing tuned, 335,300 cases (`machine_guide/fresh_seed_summary.txt`). Strong faults were named in 94 % of the base-machine cases and 97 % of the type cases, mild faults in 54 % and 59 %. The "0 wrong" result does not hold there: 38 of 64 modules named a wrong fault at least once, 75 times in 106,800 base-machine cases (7 false alarms on 6,400 healthy runs) and 145 times in 228,500 type cases (13 false alarms on 14,500 healthy runs). The per-chapter numbers are in `machine_guide/README.md`.

The modules also cover machine types (pipe materials, valve designs, conveyor kinds and so on), 297 types over the 10 families (10 of them added with chapter 3.10 on 30 Dec), each checked with the same tests. The type outputs are saved as `*_types_output.txt`. The failure-mode catalogue, `machine_guide/machine-catalogue.csv`, now has 889 rows.

The detection demo is small but clear on two points. A one-day spike raised an alarm in every run with the current logic and in none with the upgrade, and a sensor frozen at a plausible value was read as a machine fault on every sample by the current logic, while the upgrade flagged the sensor after 2 days. See `detection_logic/comparison.md`.

The edge monitoring story (`edge_monitoring/scenario-report.md`) runs five machines for 72 hours with a 10-hour network outage, a 4-hour server outage, a dead edge box and sensor faults: 0 messages lost, 0 false alarms in 280 healthy readings, and 110 kB of condition messages sent instead of 97 MB of raw signals. A gearbox pitting fault that starts at hour 12 raises its first alert at hour 16. The broker link was also tested against a real Mosquitto broker, and the planner's live table against the same broker from node and headless Chrome.

## Limits

All of this is simulation. The models were tuned and tested on data they generated themselves, so the hit rates say the logic is consistent, not that it works on a real plant. Only the bearing and gear parts have been compared with real test-rig data so far, and that work is not in this repository. Some of those bearing and gear rules come from Simbad, a separate vibration diagnostics tool of ours.

Many limits and standard clauses were written from memory. They are collected in `docs/open-checks.md` (about 330 open items) and have not all been checked against the current editions yet. The audit fix list in `audit/fix-list.md` still has open items, mostly on safety wording and missing failure modes.

Safety-related alerts (brakes, relief valves, SIS, partial discharge and similar) were deliberately not raised to hide test scatter. Monitoring of that kind supports, but does not replace, the proof tests and inspections the rules require.

## Standards

Standards are referenced by name, edition and link only. No standard text or preview is included; they are copyrighted and sold by their publishers. The list is in `docs/standards-index.md`.

## Licence

MIT, see `LICENSE`.
