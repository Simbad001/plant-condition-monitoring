# Plant condition monitoring

Notes and code for monitoring a whole process plant, machine by machine. We started on 26 Dec 2026 with one question: for each machine in a typical plant, what fails, what is the earliest sign, which sensor sees it, and at what level should someone act? The answers went into a failure-mode catalogue and one small Python model per machine that simulates the faults and tries to name them.

63 machines in 10 families, from pumps and motors to transformers and safety systems. Everything runs on simulated data. Limits and machine data are example values unless a comment says otherwise.

## Layout

```
machine_guide/     64 machine modules in modules/family_*, test harness, saved results, machine-catalogue.csv
detection_logic/   how the modules detect and escalate today, and cm_engine, a tested upgrade of that chain
plant_layout/      browser planner: draw the plant, get sensor points, cable estimate, walk route, criticality
audit/             review of the whole guide (findings, coverage against ISO 14224, fix list)
                   "the doc" there is the written guide, which is not part of this repository
docs/              open checks (values still to verify) and the standards index
plan_monitor/      page that monitors on the plan itself, reads CSV data and escalates cases; database for the app
real_data/         module checks on real recordings (data not included)
```

## Running it

Python 3 with numpy and scipy. Nothing to install beyond that.

```
cd machine_guide
python modules/family_01_pumps_compressors/m1_1_centrifugal_pump.py    # one module's main test
python -I _recheck.py 1.1                                               # random re-check of one chapter
```

How the parts work together: `COLLABORATION.md`.

The layout planner is a single HTML file, `plant_layout/platform/index.html`. Open it in a browser; it makes no network calls. Its own README explains the data format and the tests.

`detection_logic/demo.py` compares the current logic with the upgrade on three modules (about 80 s).

## Results

Each module's main test names every fault at severity 0.3 and 1.0. The saved outputs are next to the modules. The random re-check (`machine_guide/recheck_all_modules.txt`) runs 96 more cases per module with other seeds, 6144 in total: 2 were named as the wrong fault, both mild cases (3.4 oil debris read as uneven load sharing, 8.1 tool wear read as thermal drift). Mild faults are often still rated healthy; that is a miss, and the per-chapter numbers are in `machine_guide/README.md`.

The modules also cover machine types (pipe materials, valve designs, conveyor kinds and so on), 287 types over the 10 families, each checked with the same tests. The type outputs are saved as `*_types_output.txt`.

The detection demo is small but clear on two points. A one-day spike raised an alarm in every run with the current logic and in none with the upgrade, and a sensor frozen at a plausible value was read as a machine fault on every sample by the current logic, while the upgrade flagged the sensor after 2 days. See `detection_logic/comparison.md`.

## Limits

All of this is simulation. The models were tuned and tested on data they generated themselves, so the hit rates say the logic is consistent, not that it works on a real plant. Only the bearing and gear parts have been compared with real test-rig data so far, and that work is not in this repository. Some of those bearing and gear rules come from Simbad, a separate vibration diagnostics tool of ours.

Many limits and standard clauses were written from memory. They are collected in `docs/open-checks.md` (about 330 open items) and have not all been checked against the current editions yet. The audit fix list in `audit/fix-list.md` still has open items, mostly on safety wording and missing failure modes.

Safety-related alerts (brakes, relief valves, SIS, partial discharge and similar) were deliberately not raised to hide test scatter. Monitoring of that kind supports, but does not replace, the proof tests and inspections the rules require.

## Standards

Standards are referenced by name, edition and link only. No standard text or preview is included; they are copyrighted and sold by their publishers. The list is in `docs/standards-index.md`.

## Licence

MIT, see `LICENSE`.
