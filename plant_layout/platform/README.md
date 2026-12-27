# Plant layout + condition monitoring planner

Written 27 Dec 2026. One HTML file (`index.html`, about 390 KB). It runs offline in any modern browser: double-click it. It makes no network calls and loads nothing from the internet.

## The story in short

- **Task:** use the plant layout as the base of condition monitoring (CM) planning. Draw where machines sit and how they connect, then plan sensors, cables, inspection walks and criticality from that drawing.
- **Problem:** SimuLacrum Community Edition, a DCS simulator, has good ideas (function blocks and operator screens with live values) but is a control-system tool, not a layout tool (see `../layout-planning.md` for the data model).
- **Solution:** our own page. It uses the 4-table layout data from `../layout-planning.md` and links every machine to one of the 64 machine-guide chapters. SimuLacrum's ideas were copied as ideas only: an operator display (mimic) and small function-block rules. All code was written from scratch. Its installer was never downloaded or run.

## How to use

1. Open `index.html`. The first time, the **example** layout loads (see below). After that, your last layout comes back from browser storage.
2. **New** gives an empty plant. **Import** reads a project file (.json), the four table files (.csv) or a draw.io drawing.
3. Left panel tools:
   - **Add area**: drag a box.
   - **Add machine**: pick the chapter, then click on the plan.
   - **Connect**: click the feeding machine first, then the machine that depends on it. The arrow points that way.
4. Mouse and keys:
   - Wheel = zoom. Drag empty space (or Space + drag) = pan.
   - Drag = move. Positions snap to the grid (0.5 m by default).
   - Delete removes the selected item. Arrow keys nudge it.
   - Ctrl+Z / Ctrl+Y = undo / redo (100 steps). Tick "Lock areas" to pan over areas.
5. **Properties tab**: edit tag, name, chapter, type, position, duty, consequence (1-5) and monitoring. Renaming a tag also updates its connections, sensor points and rules. Click empty space to see the project data check.
6. **Catalogue tab**: shows the chapter's failure modes, early signs, sensors, alert and alarm limits, actions and standards, plus the sensor types the chapter needs.
7. **CM plan tab**: sensors per machine, counts per sensor type, cable estimate, inspection walk route (it can be drawn on the plan) and criticality ranking. Each table exports as CSV. "Write sensor points into sensors table" fills sensors.csv.
8. **Operator display**: a mimic screen with **simulated** health values. Click a machine to open its faceplate, inject a fault, and watch the alarm list. The event list exports as CSV.
9. **Function blocks tab**: one small rule per machine. Up to 4 conditions are joined by AND or OR, and the rule raises an alarm or a trip.
10. Everything is saved automatically in this browser (localStorage). **Export the project file** to keep it safe, because clearing browser data deletes the saved layout.

## Units and axes

All lengths are in metres. x points east, y points north, z is height. An area's (x, y) is its south-west corner; a machine's (x, y) is its centre. Every machine is drawn as a 2.8 m x 1.8 m box, whatever its real size.

## Data format (the 4 tables from `../layout-planning.md`)

| File | Columns |
|---|---|
| areas.csv | area_id, name, x_m, y_m, w_m, h_m, level, hazard_zone, access (walk / robot / permit) |
| assets.csv | tag, name, chapter, type_variant, area_id, x_m, y_m, z_m, parent_tag, duty (running / standby), consequence (1-5), monitoring (online / route / none) |
| connections.csv | from_tag, to_tag, kind (pipe, shaft, belt, chain, air, cable, signal), chapter, length_m, medium, size, route_points ("x,y;x,y" bend points) |
| sensors.csv | point_id, tag, sensor, x_m, y_m, z_m, junction_box |

- The page recognises each table from its header row, so file names do not matter.
- Extra columns are kept.
- Files separated by semicolons (German Excel) and decimal commas are read too.
- Two changes from the layout notes: `name` was added to assets, and "medium / size" became two columns.
- The project file (.json) holds the four tables plus plan settings and function-block rules. Rules are not stored in the CSVs.

## How the numbers are made

- **Sensor types.** The catalogue's sensor column is free text. Keyword rules in `tools/sensor_rules.json` turn it into 16 types, such as vibration, temperature, ultrasound and visual. One text can give several types.
  - Each type is marked fixed and cabled (online), read on the walk (route), or already in the control system (data).
  - 25 of the 808 catalogue rows match no keyword. They show as "Other".
- **Points.** One point = one sensor type on one machine. This is the minimum: big machines need several, for example one accelerometer per bearing.
- **Cable estimate (example).** Cable per machine = right-angle distance to the chosen cabinet (|dx| + |dy| + |dz|) x slack factor (1.3 in the example) x number of online sensor types.
  - One cable per sensor is assumed.
  - This is not a cable schedule.
- **Walk route.** Start at a chosen point and always go to the nearest machine not yet visited (nearest neighbour). Ties go to the tag that sorts first.
  - Distances are right-angle distances (people walk along aisles).
  - Time = distance / walking speed + reading minutes per stop.
- **Criticality.** Score = duty factor x (own consequence + the consequences of every machine that stops with it).
  - Duty factor: 1.0 for running machines, 0.5 for standby machines.
  - A downstream machine stops when *all* of its feeds of one kind from one machine type are lost. So two chapter-1.1 pumps feeding one strainer are spares for each other.
  - Signal lines are information only and never pass a stop on.
  - The page explains this in plain words next to the table.
- **Display values are SIMULATED.** Health starts near 0.92 and wanders randomly.
  - An injected fault (a failure mode of that chapter, taken from the catalogue) pulls health towards 0.05.
  - Colours: green at 0.7 and above, amber from 0.4 to 0.7, red below 0.4.
  - Vibration (mm/s), temperature (°C), current (% of rated) and pressure (bar) are made-up functions of health.

## What is example

Everything in `../example/` and the preloaded layout is **EXAMPLE**: a cooling-water and compressed-air utility block with 4 areas, 31 machines, 39 connections and 202 sensor points. It uses real chapter numbers (1.1, 1.4, 1.6, 2.1, 3.3, 3.6, 4.2, 4.4, 5.1, 5.4, 6.2, 6.3, 6.4, 6.6, 9.1, 9.2, 9.3, 10.1, 10.2). Positions, sizes, consequences, slack factor, walk start, walking speed and the two function-block rules are all invented.

Example plan results:

- 202 points, 144 of them online.
- About 6 170 m of cable to PLC-01.
- A 209 m walk plus 24 m back to the start, about 66 min including readings.
- Top criticality: transformer TR-01 (score 100, 27 machines stop with it), then switchgear SWG-01 (95), then the cooling-tower fan drive chain (VFD-401, M-401, GB-401, FAN-401). The fan chain ranks high because cooling-water loss also stops both compressors.
- Each pump and each compressor scores low because its spare covers it.

## Files

| File | What it is |
|---|---|
| index.html | The page (all code, catalogue and example inline) |
| tools/sensor_rules.json | Keyword rules: sensor text -> sensor type |
| tools/make_example.py | Writes the example CSVs + example-project.json to `../example/` |
| tools/build_embeds.py | Embeds catalogue (808 rows), chapter titles from machine_guide/README.md, sensor rules and the example into index.html |
| tests/run_tests.js | 64 checks of the page's core functions in node |
| tests/plan_check.py | Independent Python re-computation of the example plan, compared with the JS results |

Rebuild after the catalogue changes (Python 3, and Node for the JS tests):

```
cd tools
python -I make_example.py
python -I build_embeds.py
cd ..\tests
node run_tests.js
python -I plan_check.py
```

## Tests done (27 Dec)

- `run_tests.js`: 64 of 64 passed. It checks:
  - The embedded catalogue is identical to the CSV.
  - CSV round trips, including commas, quotes, line breaks, semicolon files and extra columns.
  - The example CSVs written by Python are read correctly by the page.
  - The data check finds errors.
  - JS sensor points equal Python's.
  - Criticality hand checks.
  - Every walk leg goes to the nearest remaining machine.
  - Cable hand check: TT-201 is 48 m from PLC-01, x 1.3 x its online sensor types.
  - draw.io: export then import keeps tags, chapters, positions, areas and kinds. A hand-written draw.io file with a swimlane, an object label, a text label, a loose line and 2 pages is read with correct notes. A compressed draw.io file is detected and unpacks.
  - Simulation and function-block logic.
- `plan_check.py` (a second method in Python) agrees with JS on every number: sensor types, counts, all 31 cable lengths, walk order and length, and all 31 criticality scores and lists.
- UI smoke run in headless Chrome (already installed; nothing downloaded): 26 scripted steps ran with no JavaScript errors. The steps covered editing, rename, undo/redo, all tabs, plan settings, sensor-point generation, rules, run mode with fault injection and a rule trip, imports and localStorage. Screenshots of edit and display mode were checked at 1366 x 768.
- **Not tested:** real mouse dragging, zooming and panning by hand, the file-picker dialogs, real draw.io files from other people, and browsers other than Chrome.

## Limits

- 2D only. Areas carry a level number, but levels are not drawn separately. Walls and doors are not modelled for walks.
- Criticality has no failure likelihood yet. Spares are found only by "same kind + same chapter" feeds.
- Walk route = nearest neighbour, which is not always the shortest route.
- Cable lengths are rough example estimates.
- draw.io import reads shapes, labels, attached lines and bend points from the first page only. It does not read colours, rotation, images, layers or shape sizes. Chapters are guessed from label words and must be checked. Compressed files need a browser with DecompressionStream (current Chrome, Edge and Firefox have it).
- The operator display never reads real data.
