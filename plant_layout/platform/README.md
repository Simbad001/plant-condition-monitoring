# Plant layout + condition monitoring planner

Written 27 Dec 2026. One HTML file (`index.html`, about 587 KB), plus optional helper libraries in `lib/` that load only when a document import needs them. It runs offline in any modern browser: double-click it. It makes no network calls and loads nothing from the internet.

Updated 27 Dec (stage 1 addition): **P&ID layer** (lines, valves, instruments, loops, a P&ID view, P&ID checks, draw.io P&ID export and import) and **Import document** (picture or PDF underlay, tag finder, OCR, DXF, equipment and instrument lists, tag lists). The old version is kept as `index.v1-before-pid.html`.

## The story in short

- **Task:** use the plant layout as the base of condition monitoring (CM) planning. Draw where machines sit and how they connect, then plan sensors, cables, inspection walks and criticality from that drawing.
- **Problem:** SimuLacrum Community Edition (see `../layout-tool-assessment.md`) has good ideas: function blocks and operator screens with live values. But it is an unknown binary with no licence, and it is not a layout tool.
- **Solution:** our own page. It uses the 4-table layout data from the assessment and links every machine to one of the 64 machine-guide chapters. SimuLacrum's ideas were copied as ideas only: an operator display (mimic) and small function-block rules. All code was written from scratch. Its installer was never downloaded or run.

## How to use

1. Open `index.html`. The first time, the **example** layout loads (see below). After that, your last layout comes back from browser storage.
2. **New** gives an empty plant. **Import** reads a project file (.json), the four table files (.csv) or a draw.io drawing.
3. Left panel tools:
   - **Add area**: drag a box.
   - **Add machine**: pick the chapter, then click on the plan.
   - **Connect**: click the feeding machine first, then the machine that depends on it. The arrow points that way.
   - **Add text note** (key T): click on the plan, then type the text in Properties.
   - **Draw plain line** (key L): drag. Use it for walls, fences or road edges.
   - Notes and plain lines are drawing marks only. They are not machines or connections and are not used in any number. They are saved in the project file as `markup` (kind text / line, x_m, y_m, x2_m, y2_m in m, text, size_m = letter height in m). The idea came from plan_monitor (PR #1) and was rewritten here.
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
10. **P&ID view** (button in the header): see the section "P&ID layer" below.
11. **Import document** (menu): see the section "Import document" below.
12. Everything is saved automatically in this browser (localStorage). **Export the project file** to keep it safe, because clearing browser data deletes the saved layout.
13. **Live health** (menu, added 28 Dec): the real condition messages from the edge boxes in `../../edge_monitoring`, read from an MQTT broker over WebSocket, one row per measurement point; and the condition on a point's NFC tag. See the section "Live health" below and `docs/live.md`.

## Units and axes

All lengths are in metres. x points east, y points north, z is height. An area's (x, y) is its south-west corner; a machine's (x, y) is its centre. Every machine is drawn as a 2.8 m x 1.8 m box, whatever its real size.

## Data format (the 4 tables from the assessment)

| File | Columns |
|---|---|
| areas.csv | area_id, name, x_m, y_m, w_m, h_m, level, hazard_zone, access (walk / robot / permit) |
| assets.csv | tag, name, chapter, type_variant, area_id, x_m, y_m, z_m, parent_tag, duty (running / standby), consequence (1-5), monitoring (online / route / none) |
| connections.csv | from_tag, to_tag, kind (pipe, shaft, belt, chain, air, cable, signal), chapter, length_m, medium, size, route_points ("x,y;x,y" bend points) |
| sensors.csv | point_id, tag, sensor, x_m, y_m, z_m, junction_box |

- The page recognises each table from its header row, so file names do not matter.
- Extra columns are kept.
- Files separated by semicolons (German Excel) and decimal commas are read too.
- Two changes from the assessment: `name` was added to assets, and "medium / size" became two columns.
- The project file also holds the `labels` table (added 28 Dec): one row per labelled item, with the columns `id, kind, tag, parent_id, rfid_uid, created`. `id` is the printed label ID (for example `MC-26-7Q4K9M-T`) and `tag` is the item's key. IDs are made only from the Labels menu and are never renumbered. A deleted item's row stays, so a printed label never gets a new meaning. Older project files without the table load with an empty one.
- The project file (.json) holds the four tables plus plan settings and function-block rules. Rules are not stored in the CSVs.

## P&ID layer (added 27 Dec)

The P&ID (piping and instrumentation diagram) is drawn from the same data as the layout. Machines stay in assets.csv. Lines, inline items and loops are 3 new tables. A 4th small table keeps the P&ID drawing positions. **Old projects load unchanged**: the new tables simply start empty, and the layout CSV export still writes exactly the 4 old tables.

### New tables (all lengths in m, sizes in mm)

| File | Column | Meaning |
|---|---|---|
| lines.csv | line_no | Line number, e.g. `150-CW-101-A1` (size, medium, serial, class). Must be unique. Blank = flagged by the checks. |
| | from_tag, to_tag | Machine tags at the upstream and downstream end. A blank end = battery limit (the line comes from or goes to outside the drawing). |
| | medium | What flows: CW (cooling water), IA (instrument air), etc. Free text. |
| | size_DN | Nominal size DN in mm (the page also reads `DN150`, `6"` and `3/4in` and converts inch to DN). |
| | line_class | Piping class (pressure and material spec), free text, e.g. A1. |
| | insulation | Free text, e.g. none, H (heat), P (personnel protection). |
| | flow_direction | forward (from_tag to to_tag), reverse, both, or blank (blank = flagged). |
| inline.csv | tag | ISA 5.1 tag of the item, e.g. FCV-109, PSV-601, TT-201. |
| | kind | control_valve (chapter 6.2), onoff_valve (6.3), relief_valve (6.4), check_valve (6.3), manual_valve (6.3), strainer (5.4) or instrument (10.1). Common words such as PSV, NRV or "transmitter" are recognised. |
| | line_no | The line it sits on. Instruments may be blank (mounted on a machine). |
| | position | Where on the line, 0 = upstream end, 1 = downstream end (no unit). Default 0.5. |
| | chapter | Machine-guide chapter; filled from the kind if blank. |
| | watches_tag | For instruments: the machine it measures. This links the reading to the machine (chapter 10.1 rules). Blank = flagged. |
| | name, location | Free text. Location for instruments: field, panel, DCS (shared display) or PLC. |
| | normal_position | For valves: open or closed in normal operation. Used later by safety checks. |
| loops.csv | loop_id | e.g. LIC-401 or SIF-601. |
| | tags | Member tags in signal order, joined by " > ", e.g. `PT-105 > PIC-105 > VFD-101A` (sensor > controller > final element). |
| | type | control (chapter 10.2) or safety (chapter 10.3, a safety instrumented function). |
| | chapter, description | Filled from the type if blank; free text. |
| pid-layout.csv | tag, pid_x, pid_y | Saved P&ID drawing position of a machine (drawing units, not m). Only written once a machine is dragged in the P&ID view. |

ISA 5.1 letters are read from the tag: the first letter is the measured variable (F flow, L level, P pressure, T temperature, V vibration, A analysis, ...), then an optional modifier (D difference), then the functions (T transmitter, I indicator, C controller, V valve, S/SH/SL switch or trip, E element). Example: `PDT-401` = pressure-difference transmitter.

### P&ID view

- Symbols simplified after ISO 10628-2 and ISA 5.1: pump, compressor, fan, tank, exchanger, motor, valves (gate, control with actuator, on/off, relief, check), strainer, instrument bubbles (field, panel, DCS, PLC).
- Flow arrows and line numbers are drawn on every line. Orange = a line problem.
- **Auto-arrange** lays the machines out left to right along the flow. Drives sit under their machines. Drag a symbol to move it; positions are saved in pid_layout.
- Tools: **Draw line** (click the upstream, then the downstream machine) and **Place item** (click on a line).
- Clicking a symbol shows its data and its catalogue rows (failure modes, sensors, limits) for the chosen variant.
- In run mode the symbols are tinted with the simulated health. When one member of a loop alarms, all members of the loop light up together.

### P&ID checks (EXAMPLE RULES, VERIFY)

The P&ID tab lists findings from 5 simple rules. They are **example rules** for learning. They are not taken from a standard and must be checked by an engineer.

1. **Relief:** every pressure source (chapters 1.1, 1.2, 1.5, 1.6, 1.7, 5.1, 5.3) needs a relief valve on a line leaving it, or on the machine itself.
2. **Isolation:** every control valve needs an isolation valve (manual or on/off) upstream and downstream on the same line.
3. **Unlinked instrument:** an instrument with no `watches_tag`.
4. **Safety loop without a final element:** a safety loop needs a valve, motor or switchgear (chapters 6.2, 6.3, 6.4, 9.2, 9.3, family 2) to act on.
5. **Line ID:** a line with no number or no flow direction.

A separate P&ID data check finds broken references, for example a line end, a watches_tag or a loop tag that does not exist. The same 5 rules are re-implemented in Python (`tests/pid_check.py`). Both give the same findings on the example.

### draw.io P&ID export and import

- **Export → P&ID draw.io** writes an uncompressed .drawio file with draw.io's own P&ID shapes:
  - `mxgraph.pid.pumps.centrifugal_pump_1`, plus matching compressor, fan, vessel and exchanger shapes
  - `mxgraph.pid2valves.valve;valveType=gate|globe|check|...;actuator=diaphragm|...`
  - `mxgraph.pid2inst.discInst|sharedCont|progLogCont;mounting=field|room`
- The planner data is stored in style keys (`cmpid=1;cmtag=...;cmkind=...;cmline=...;cmpos=...`), so our own files read back exactly.
- **Import → draw.io P&ID diagram** reads our files exactly, and **guesses** on other people's files:
  - It reads the P&ID shape names and the tags from labels.
  - A valve sitting on a pipe becomes an inline item on that line, and pipes split by valves are joined into one line.
  - Dashed lines between instruments are read as loops.
  - Lines without a number get `NEW-1`, `NEW-2`, ...; unnamed shapes get `X-101`, ...
  - Everything guessed is listed in a report after import. Check it.
- CSV and JSON export of lines, inline, loops and pid-layout: **Export** menu.
- **DEXPI import (done 27 Dec, see `docs/dexpi.md`; text below kept for the background).** DEXPI is the XML exchange standard for P&IDs (based on ISO 15926 / Proteus XML). Importing it would need:
  - a reader for its `Equipment`, `PipingNetworkSystem` / `PipingNetworkSegment`, `PipingComponent` and `ProcessInstrumentationFunction` elements
  - a map from DEXPI class names (e.g. `CentrifugalPump`, `GlobeValve`, `PressureSafetyValve`) to our chapters and kinds
  - their `Connection` FromID/ToID to become from_tag / to_tag
  - `SignalLine` elements to become loops
  - the DEXPI 1.3 specification and example files, which are free from dexpi.org (not downloaded here)

## Import document (added 27 Dec)

Menu **Import document**. It works in both views. **Nothing changes until you confirm the review list.** Every found item is marked "guessed, check" or "OCR, check".

- **Picture or PDF page as underlay:** PNG, JPG or a PDF page is put under the plan.
  - Scale it by clicking 2 points and typing their real distance in m.
  - Set the opacity. Lock it so it does not move. Then trace machines over it.
  - The underlay is saved in browser storage only (`plantcm.underlay.v1`), not in the project file.
- **Tag finder (PDF):** reads the PDF's text layer with pdf.js. Words that look like tags (`P-101A`, `TT 201`, `FCV-109`) or line numbers (`150-CW-101-A1`) become a review list. In the list you choose for each one: machine, instrument, valve or ignore.
  - Chapters are guessed from the letters (`P` = 1.1 pump, `K` = 1.6 compressor, `E` = 4.x exchanger, ...).
  - Unknown letter codes are offered as machines with no chapter.
  - If the PDF has no text layer (a scan), the page says so plainly and offers OCR.
- **OCR (scans):** Tesseract.js reads the underlay picture.
  - The picture is scaled up 2-3 times, turned grey, made black/white (Otsu threshold) and read twice: as it is and turned 90° (for vertical text).
  - Only words that match a tag or line-number pattern with a confidence over 60 % are kept.
  - It runs in a background worker with a progress bar and a Cancel button. OCR misreads O/0, I/1 and S/5, so check every tag.
- **DXF (ASCII):** LINE, LWPOLYLINE, POLYLINE, CIRCLE, INSERT (block references) and TEXT/MTEXT are drawn as the underlay, scaled from `$INSUNITS` (mm, cm, m, inch, ft). Texts become tag candidates.
  - Arcs, hatches and dimensions are not drawn.
  - DWG and binary DXF are refused with "save as DXF (ASCII) first".
- **Equipment, instrument or line list (CSV or xlsx):**
  1. A column-mapping dialog guesses which column is tag, description, type, line, size, x, y.
  2. You check and change the mapping and see a preview.
  3. The rows go into assets, inline or lines. Skipped rows are listed with the reason (no tag, tag already used, ...).
- **Tag list CSV** (`tag, kind, line_no, x_frac, y_frac, note`): x_frac and y_frac are 0-1 fractions of the underlay picture's width and height, measured from the top-left corner. This is the **tag-list** path for scans that OCR cannot read:
  1. List the tags by hand or with any tool that reads drawings: every equipment tag, instrument tag and line number, with kind and its position as fractions of the picture width and height from the top-left, as CSV with columns tag, kind, line_no, x_frac, y_frac, note.
  2. Load the scan as the underlay, then **Import tag list**. The tags are placed on the scan for review.

### Libraries in lib/ (local files, loaded only when needed)

| File | Library and version | Licence | SHA-256 (first 16 characters) |
|---|---|---|---|
| pdf.min.js, pdf.worker.min.js | pdf.js (pdfjs-dist) 3.11.174 | Apache-2.0 (LICENSE-pdfjs.txt) | 5b5799e6f8c68066, feabdf309770ed24 |
| xlsx.full.min.js | SheetJS Community Edition 0.20.3 (from cdn.sheetjs.com) | Apache-2.0 (LICENSE-sheetjs.txt) | cc015130aa8521e7 |
| xlsx.full.min.text.js | The same file with its 841 raw control characters written as \xNN escapes, so hosts that refuse binary-looking script files accept it as text. Same behaviour: a round trip through xlsx, xls, ods and csv gives identical results. This is the copy the page loads. | Apache-2.0 | 91db91eda1cc5cb0 |
| tesseract.min.js, tesseract-worker.min.js | tesseract.js 5.1.1 | Apache-2.0 (LICENSE-tesseractjs.txt) | a8e29918d098b2b0, aca1229639fc9907 |
| tesseract-core-simd-lstm.wasm.js | tesseract.js-core 5.1.1 | Apache-2.0 (LICENSE-tesseractjs-core.txt) | ce20eda9533cbed1 |
| eng.traineddata.gz | @tesseract.js-data/eng 1.0.0 (4.0.0_best_int, 2.95 MB) | MIT package; Tesseract data Apache-2.0 | 45b4cb346724ac17 |
| qrcode-generator.js | qrcode-generator 2.0.4 by Kazuhiko Arase, unchanged from the npm tarball (sha512 matches npm) | MIT (LICENSE-qrcode-generator.txt) | see SHA256SUMS.txt |

- Full hashes are in `lib/SHA256SUMS.txt`.
- In this repository `lib/` holds only the files the page loads. The build inputs `tesseract-worker.min.js`, `tesseract-core-simd-lstm.wasm.js`, `eng.traineddata.gz` and `xlsx.full.min.js` are left out to keep the repository small; their content is inside `wrap-*.js` and `xlsx.full.min.text.js`. To rebuild the wrappers, download the versions listed above into `lib/` and run `tools/build_lib_wrappers.py`.
- The npm files were checked against the npm registry's sha512 integrity values; all 4 matched. SheetJS publishes no hash, so its SHA-256 is recorded for later checks.
- **Why the wrap-*.js files:** a page opened from disk (file://) may not fetch other files or share blob links with a worker. So:
  - `tools/build_lib_wrappers.py` packs the Tesseract worker, its engine and the English data into script files (`wrap-tess-worker.js`, `wrap-tess-core.js`, `wrap-eng-data.js`) with unchanged content.
  - The page hands that content to the OCR worker inside the worker's own script. There, the engine is run directly and the data request is answered from memory.
  - pdf.js runs its worker code in the page itself (loaded by a script tag).
- No network call is made.

### Standards (not downloaded)

No standard was downloaded: none of these is free from an official source. Links for buying or reading:
- ISA 5.1 Instrumentation symbols and identification: https://www.isa.org/standards-and-publications/isa-standards/isa-5-1-standards (paid).
- ISO 10628-2 Graphical symbols for P&IDs: https://www.iso.org/standard/51841.html (paid).
- IEC 62424 Representation of process control engineering in P&IDs: https://webstore.iec.ch/en/publication/32863 (paid).
- DEXPI P&ID specification: https://dexpi.org (free after registration; not fetched, no logins used).

## How the numbers are made

- **Sensor types.** The catalogue's sensor column is free text. Keyword rules in `tools/sensor_rules.json` turn it into 16 types, such as vibration, temperature, ultrasound and visual. One text can give several types.
  - Each type is marked fixed and cabled (online), read on the walk (route), or already in the control system (data).
  - 29 of the 861 catalogue rows match no keyword. They show as "Other". (It was 25 of 808 before the catalogue grew on 27 Dec.)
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

Everything in `../example/` and the preloaded layout is **EXAMPLE**: a cooling-water and compressed-air utility block with 4 areas, 31 machines, 39 connections and 206 sensor points, plus a P&ID: 16 lines, 29 inline items (valves, strainers, instruments) and 6 loops (4 control, 2 safety). It uses real chapter numbers (1.1, 1.4, 1.6, 2.1, 3.3, 3.6, 4.2, 4.4, 5.1, 5.4, 6.2, 6.3, 6.4, 6.6, 9.1, 9.2, 9.3, 10.1, 10.2). Positions, sizes, consequences, slack factor, walk start, walking speed and the two function-block rules are all invented.

Example plan results:

- 206 points, 145 of them online.
- About 6 208 m of cable to PLC-01.
- A 209 m walk plus 24 m back to the start, about 66 min including readings.
- Top criticality: transformer TR-01 (score 100, 27 machines stop with it), then switchgear SWG-01 (95), then the cooling-tower fan drive chain (VFD-401, M-401, GB-401, FAN-401). The fan chain ranks high because cooling-water loss also stops both compressors.
- Each pump and each compressor scores low because its spare covers it.
- The example P&ID has **planted defects** so that every check has something to find. It gives 7 findings:
  - relief: P-101A and P-101B have no relief valve
  - isolation: FCV-109 has no downstream isolation valve
  - unlinked instrument: AT-105
  - safety loop without a final element: SIF-602
  - line ID: CW-110 has no direction, and the line R-601 → PSV-601 has no number
- The transmitters TT-201, LT-401 and PT-601 now have their machine as parent_tag (E-201, CT-401, AIR-601).

## Added modules (27 Dec, evening)

Four modules in `modules/`, each a plain script with its own tests and write-up in `docs/`. The page loads them with script tags; if one fails to load, the page falls back to the older code.

| Module | What it does | Write-up | Tests (each run twice, identical) |
|---|---|---|---|
| `pid-rules.js` | 45 P&ID checks (the 5 old ones plus 40 new) in 8 groups, each with why, source, severity and fix. EXAMPLE RULES, VERIFY: items V-PID-01 to 44 still to verify | `docs/pid-rules.md` | `run_rules_tests.js` 113/113; `rules_check.py` 0 differences |
| `pid-dexpi.js` | Import > DEXPI P&ID, Export > P&ID as DEXPI (DEXPI 1.3 / Proteus XML). Report of what was guessed before anything changes | `docs/dexpi.md` | `run_dexpi_tests.js` 342/342 (12 DEXPI training files, CC BY 4.0) |
| `pid-trace.js` | Proposes the lines between tags on PDF, DXF and scans; the lines go into the review list as GUESSED rows. A traced line that found its line number replaces the bare line-number row | `docs/trace.md` | `run_trace_tests.js` 55/55; `trace_check.py` 11/11 agree |
| `scan-prep.js` | Prepares scans before OCR (straighten, local threshold, scale, remove pipes and bubbles) and a tolerant tag parser. Synthetic set: tags found 16 % before, 49 % after | `docs/scan-and-symbols.md` | `test_scan_prep.js` 56/56 |
| `pid-symbols.js` | 76 simplified P&ID symbols (valves, pumps, vessels, exchangers, instrument bubbles), "simplified, verify against the standard" | `docs/scan-and-symbols.md`, `docs/symbols-verify.md`, `docs/symbol-sheet.svg` | `test_pid_symbols.js` 1190/1190 |
| `labels.js` (28 Dec) | QR and RFID label IDs on every level: plant, area, machine, component, measurement point, sensor, inline item, line. Header menu "Labels (QR / RFID)": create or update IDs, a label sheet to print, an RFID programming list, labels.csv, scan or type an ID, chip or tag to open the item, and pair a chip. The codes are standard QR codes (ISO/IEC 18004, level M). Each ID has a check character that catches every single wrong character and every swap of neighbours | `docs/labels.md` | `run_labels_tests.js` 89/89; `labels_qr_check.py`: an independent decoder reads 537 of 537 codes back and refuses 4 of 4 damaged codes |
| `mqtt-live.js` (28 Dec) | Live health: a small MQTT 3.1.1 client over WebSocket written for this page (no library), the newest condition message per measurement point with status colour, age and "no data" after 2 h, the matching planner label, and the NFC condition record (byte-identical to edge.py) with a Web NFC write, read-back and a tag reader. Header menu "Live health" | `docs/live.md` | `run_live_tests.js` 128/128 (NDEF bytes equal edge.py in 7 of 7 cases); `run_live_broker_test.js` 21/21 against the real Mosquitto broker |

Browser check of the whole page with all modules: `tests/chrome_modules_run.js` (result in `tests/chrome-modules-result.txt`). On the example: 45 rules, 22 findings; DEXPI round trip equal; the trace test DXF adds 12 lines, 11 with both ends; the real hand-drafted scan (Wikimedia Commons, CC BY-SA 3.0) gives 17 tags, 15 of them right out of 20 labelled, plus 9 traced lines to check.

Re-run 28 Dec with the live step (`tests/chrome-modules-result.txt` now holds this run): all steps pass with no JavaScript errors, but the scan step reads 16 tags and 5 traced lines instead of 17 and 9. The page as it was before the live module gives the same 16 and 5, so the change is not from the live module; `modules/scan-prep.js` was changed (28 Dec 01:31) after the earlier result was written. The 15-of-20 count above was not re-checked.

SheetJS is served as `lib/xlsx.full.min.text.js`: the same file with its 841 raw control characters written as escapes, because some hosts refuse the raw file. Same behaviour in a round trip through xlsx, xls, ods and csv.

Symbol choice by name (28 Dec): the P&ID view now also reads the item's name, description and variant. "Ball valve" draws the ball valve symbol, for example. The name only changes the symbol within the same group, so a valve never becomes a pump. The draw.io export still uses the symbol by kind.

Not done yet: signal line types need a new loops column.

## Live health (added 28 Dec)

Menu **Live health**. Full write-up: `docs/live.md`.

- **Live health table:** enter the broker address (default `ws://127.0.0.1:9001`, the test Mosquitto broker in WSL Docker) and press Connect. The page subscribes to `plant/#` and shows one row per measurement point: point, machine, planner item, chapter, status, health, fault, time, age, source (box or phone), box serial and message number.
  - Status colours: ok green, alert red, sensor_fault and judge_error amber, no_reference grey.
  - Age = hours behind the newest message seen from any point. More than 2 h = "no data" (row greyed).
  - Planner item = the item whose label ID (labels table) equals the message's point ID or machine. Points without a match are still listed ("not in this plan").
  - If the broker stops, the page reconnects by itself (waits of 1, 2, 4, 8, 15, then 30 s) and subscribes again.
- **Write condition to tag** (per row) and **Read a condition tag**: the two NDEF text records the edge box writes (`URN:PCM:<ID>` and `PCM-COND/1 {json}`). Writing needs Chrome on Android over https as a normal page; elsewhere the page says so in one line and shows no button. The reader also takes pasted tag bytes in hex.
- **Data format:** unchanged. The broker address is kept in this browser only (localStorage `plantcm.live.url.v1`), because it belongs to the computer, not to the plant. Messages are held in memory while the page is open; nothing is written into the project.
- **Tested:** offline unit tests, a real broker test from node (publish with Python paho, retained delivery on a late connect, broker stop and start with automatic reconnect, topics cleared at the end), and the page itself in headless Chrome, both with injected messages and against the real broker (`PCM_LIVE_BROKER=1`). **Not tested:** a phone (Web NFC was tested with a fake reader only) and a copy of the page embedded in a frame on an https site, which very probably cannot reach `ws://127.0.0.1` or use Web NFC from inside its frame.

## Files

| File | What it is |
|---|---|
| index.html | The page (all code, catalogue and example inline) |
| tools/sensor_rules.json | Keyword rules: sensor text -> sensor type |
| tools/make_example.py | Writes the example CSVs + example-project.json to `../example/` |
| tools/build_embeds.py | Embeds catalogue (861 rows on 27 Dec), chapter titles from `machine_guide/README.md`, sensor rules and the example into index.html |
| tools/build_lib_wrappers.py | Writes lib/wrap-*.js and lib/SHA256SUMS.txt from the library files |
| lib/ | pdf.js, SheetJS, Tesseract.js + English data, licences, hashes (see "Libraries") |
| tests/run_tests.js | 64 checks of the page's core functions in node |
| tests/plan_check.py | Independent Python re-computation of the example plan, compared with the JS results |
| tests/run_pid_tests.js | 99 checks of the P&ID layer, import functions and markup in node; writes js_pid.json and samples/sample-results.json |
| tests/pid_check.py | Independent Python version of the 5 P&ID checks, compared with js_pid.json |
| tests/chrome_pid_run.js | Scripted headless-Chrome run of the page from file:// (result in chrome-run-result.txt) |
| modules/mqtt-live.js | Live health: MQTT over WebSocket client, newest message per point, NFC condition record (see `docs/live.md`) |
| tests/run_live_tests.js, tests/ndef_cond_check.py | Offline tests of mqtt-live.js; the Python helper prints edge.py's own tag bytes for the byte-for-byte comparison |
| tests/run_live_broker_test.js, tests/mqtt_pub.py | Real-broker test (needs the WSL Docker broker); the Python helper publishes with paho-mqtt |
| tests/fixtures/ | old-v1 (the project before the P&ID, for backward compatibility), ocr-sample.json (a hand-made OCR result), pid-rules/ (one test project per P&ID rule, built by build_fixtures.js) |
| tests/samples/ | Example and third-party drawings; not in this repository (see below) |

### Not in this repository

The drawings the tests were also run on are left out: `tests/samples/` (the 4 example drawings from PR #1, 12 DEXPI training files under CC BY 4.0, 2 Wikimedia Commons P&IDs under CC BY-SA 3.0, synthetic scans), `tests/real-bench/`, `tests/scan-bench/`, `tests/dexpi_out/` and `tests/fixtures/trace/`.

- Run without them: `run_tests.js`, `run_pid_tests.js` (section 14 reads the 4 example drawings from `../../plan_monitor/example_layout`), `run_labels_tests.js`, `run_rules_tests.js`, `run_live_tests.js`, `test_scan_prep.js`, `test_pid_symbols.js`, `plan_check.py`, `pid_check.py`, `rules_check.py`.
- Need them: `run_dexpi_tests.js`, `run_trace_tests.js` and `trace_check.py`, the `scan_bench_*` and `real_bench_*` scripts and the headless-Chrome scripts that open samples. `tools/make_trace_fixtures.py` rebuilds `tests/fixtures/trace/` and `tools/make_scan_fixtures.py` the synthetic scans.
- The saved results of those runs (`js_trace.json`, `py_trace.json`, `chrome-*-result.txt`) are kept as they were.

Rebuild after the catalogue changes (Python = `python`):

```
cd tools
python -I make_example.py
python -I build_embeds.py
cd ..\tests
node run_tests.js
python -I plan_check.py
node run_pid_tests.js
python -I pid_check.py
node chrome_pid_run.js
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
- `run_pid_tests.js`: 99 of 99 passed. It checks:
  - Backward compatibility. The old v1 project (JSON and 4 CSVs) loads unchanged with empty P&ID tables. The connections header is not mistaken for lines. The layout export still writes 4 tables.
  - CSV and JSON round trips of lines, inline, loops and pid-layout, the normalisers (DN from inch, kind words, flow words) and ISA tag reading.
  - The 5 P&ID checks on the example (7 findings). Hand-made changes move each count as expected.
  - Auto-arrange and line geometry.
  - draw.io export then re-import: tags, kinds, lines, positions and loops come back the same. A foreign draw.io P&ID (valves splitting pipes, dashed signal lines, no line numbers) and a compressed file are also read.
  - Tag finder regex, DXF parsing (units, entities, DWG refused), list mapping from CSV and from xlsx (SheetJS in node), the OCR filter on a stored result, the tag-list CSV and applying the review list.
  - Markup (notes and plain lines): normaliser and round trip. The project file keeps every field the plan_monitor importer reads.
  - The 4 PR #1 sample drawings (PDFs read with pdf.js in node). What was found:
    - layout.dxf: 13 tags (B-201, E-201, GB-201, K-201A/B, M-204, P-201, P-202A/B, TK-201, TR-201, W-201, Z-301), 22.8 m x 14.4 m, mm units, 1 arc not drawn.
    - layout.pdf: the same 13 tags plus the drawing number A-1001 (to ignore in review) on page 1, and P-901 on page 2.
    - pump_diagram.pdf: text with part names only, no tags.
    - system_diagram.pdf: C-101 (guessed 3.6 coupling), E-102, P-101, V-777.
- `pid_check.py` (Python) agrees with JS on every P&ID finding.
- `chrome_pid_run.js` (headless Chrome, page opened from file://, no JS errors), steps:
  - P&ID view: 31 machines, 21 inline symbols and 23 line pieces drawn; auto-arrange; checks list shown with "Example rules, verify".
  - Run mode tints the symbols.
  - A real mouse click selects a symbol.
  - Text note and plain line drawn with real mouse events, then undo.
  - SheetJS writes and reads an xlsx.
  - pdf.js reads system_diagram.pdf and finds its 4 tags.
  - **OCR ran for real from the local files**: on a drawn test picture it read P-101A, TT-201 and 100-CW-110-A1 (confidence 91-92 %) in about 3 s.
- **Not tested:** real mouse dragging, zooming and panning by hand, the file-picker dialogs, real draw.io files from other people, and browsers other than Chrome.

## Limits

- 2D only. Areas carry a level number, but levels are not drawn separately. Walls and doors are not modelled for walks.
- Criticality has no failure likelihood yet. Spares are found only by "same kind + same chapter" feeds.
- Walk route = nearest neighbour, which is not always the shortest route.
- Cable lengths are rough example estimates.
- draw.io import reads shapes, labels, attached lines and bend points from the first page only. It does not read colours, rotation, images, layers or shape sizes. Chapters are guessed from label words and must be checked. Compressed files need a browser with DecompressionStream (current Chrome, Edge and Firefox have it).
- The operator display never reads real data. Real condition messages are shown only in the Live health table (28 Dec); they do not drive the operator display or the function blocks.
- P&ID checks are 5 example rules, not a standard. Symbols are simplified. The P&ID shows one symbol per machine and does not draw nozzles, spec breaks or off-page connectors.
- Foreign draw.io P&IDs, PDFs, DXFs and lists are read by guessing. Every guess is shown in the review list or the import report and must be checked.
- OCR was tested on a clean drawn picture only, not on real scans. Expect misreads on poor scans. The tag-list path is the fallback.
- DXF: arcs, hatches, dimensions, blocks' inner geometry and binary DXF are not read. DWG is not read (save as DXF).
- plan_monitor (PR #1) carries lines, inline, loops, pid_layout and markup through unchanged, but does not yet rename or delete tags in them.
