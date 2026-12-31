# Plant plan monitor

One page for a whole plant: draw, import or generate a 2D plan, then monitor on the same plan, from plant to system, machine and part. Working title, no build step.

It is a prototype. Limits, speed and load effects and fault patterns are example values. It was tested on simulated and public data, not in a plant, and it must not control or trip machines.

## Run it

Open `app/index.html`. PDF import needs a small server: `cd app && python3 -m http.server 8000`, then http://localhost:8000.

## How it works with the rest of this repository

| From here | Used in the plan monitor |
|---|---|
| `plant_layout` project file (.json) | Edit plan, "Import planner project". Standby machines arrive as stopped, consequence becomes importance, couplings are bridged. "Export planner project" writes only the changes back, so sensor points, rules, cables and items without a model stay as they were |
| `detection_logic/cm_engine` flat-line check | A sensor that repeats the same value is ignored and opens a sensor case |
| `detection_logic/cm_engine` persistence idea | The median of 5 readings is judged, so up to two wrong readings change nothing |
| `machine_guide` chapters | 26 chapters are mapped to 14 of the 17 machine types here. The others have no monitoring model here yet and are reported at import |

An unchanged project comes back identical. A machine deleted here is also removed from the exported project, with its connections, sensor points and rule. A rule that used it as a condition is switched off, so it cannot act on half a condition.

## Known contradictions with `cm_engine`

Duties: a member can carry the duty `shift manager` or `safety officer` (set by an admin). A duty adds messages, not rights, and nobody gets the same case twice in one step.

| | `detection_logic/cm_engine` | Plan monitor and `schema.sql` |
|---|---|---|
| Most urgent case | 15 minutes, shift manager and safety officer | 15 minutes to acknowledge, operator first; the shift manager gets the same message at the same time; the safety officer at once for a class A machine, otherwise if nobody acknowledges within 30 minutes (set per plant) |
| Next levels | 4 h, 72 h, 168 h | 2 and 7 days |
| Safety | Raises the priority | The machine's safety class (A, B or C) comes with the finding (`evidence.class`); class A on priority 1 tells the safety officer. Consequence 5 becomes "critical" |
| Standby machine | No effect | Lowers the priority by one level |

Both sets are examples. The owner has to choose one set with the plant. Until then, do not use the plan monitor's times for anything related to safety.

## Folders

`app` the page, `database` tables, access rules and escalation for Supabase or Lovable, `tests`, `example_layout` invented drawings for the import (`make_example.py` writes only the two `layout` files).

In the database, people report findings with `pm_report()`. A server job uses `pm_report_server()`, which only the service role may call.

A database made with an older `schema.sql` is brought up to date with `database/upgrade_alarm_path.sql` (run once). A new database needs only `schema.sql`.

## Tests

```
node tests/diagnosis_check.js
node tests/real_data_check.js app/index.html <path to SKAB/data>
cd database && npm install @electric-sql/pglite && node test_schema.mjs
node test_alarm_path.mjs
```

Results of 27 Dec 2026:

| Check | Result |
|---|---|
| 48 faults, fixed sensors, simulated | 2,400 of 2,400 named; 0 false alarms in 310,250 healthy machine-days |
| Same at changing speed and load | about 2,365 of 2,400 named, about 25 wrong |
| Fault that is not in the list | about 30 to 40 of 2,400 given a wrong name, the rest "unknown" |
| Forecast of the alarm date | in or near the given range in about 73 % of cases |
| Inspection robot alone | wheeled robot finds 39 of 48 faults |
| Two faults at once, simulated | about 2,220 of 2,600 both named |
| One-day spike | 0 false alarms on 550 signals (550 before the median was used) |
| Sensor stuck at a bad value | recognised on 550 of 550 signals (0 before) |
| Real pump bench (SKAB), limits only | 14 of 34 faults seen, no false warning in 35 files |
| Same, with early signs | 30 of 34 seen; early signs also at 4.8 % of healthy points |
| Database rules | 93 of 93 checks in a Postgres test engine (31 Dec 2026); not yet run on Supabase or Lovable |
| Alarm path upgrade | 37 of 37 checks: an old database upgraded, and a fresh schema (31 Dec 2026) |

The simulated tests use random numbers, so the counts change a little from run to run. Simulated results show that the logic is consistent, not that it works in a plant. Some settings were chosen on the same SKAB files, so new data can give weaker results.

## Third-party code

PDF reading uses pdf.js 4.10.38 by Mozilla, Apache License 2.0 (`app/pdfjs-LICENSE.txt`). Its files contain core-js 3.39.0, MIT (`app/core-js-LICENSE.txt`). The page loads nothing from other websites. Public test data is not included: SKAB (https://github.com/waico/SKAB, GPL-3.0) and the Case Western Reserve University Bearing Data Center.
