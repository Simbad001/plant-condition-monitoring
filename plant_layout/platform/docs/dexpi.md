# DEXPI P&ID import and export

Written 27 Dec 2026. Code: `modules/pid-dexpi.js`. Tests: `tests/run_dexpi_tests.js`, `tests/dexpi_check.py`, `tests/chrome_dexpi_run.js`. Sample files and their licence: `tests/samples/dexpi/SOURCES.md`.

## The story in short

- **Task:** read and write P&IDs in DEXPI, the open XML exchange format for P&IDs (DEXPI 1.x is stored as Proteus XML, a `<PlantModel>` file). Tools such as AVEVA, SmartPlant, COMOS or the P&ID Toolbox can write it.
- **Problem:** DEXPI stores far more than the planner (graphics, nozzles, fittings, plant structure), stores it differently (a line is a network of segments joined by tees, an instrument tag is split into letters and number), and other people's files leave things out. A blind import would invent data without saying so.
- **Solution:** a small module that reads the file into the planner's tables (`assets`, `lines`, `inline`, `loops`, `pid_layout`) and writes a **report** of every guess. It changes nothing in the project. Only after the user confirms the report does `mergeDexpi` put the rows into the project, the same pattern as the draw.io import. The export writes a DEXPI 1.3 file from the tables. It also stores the planner's own row data in a separate attribute set, so a file written by the planner reads back exactly.

## How to use (functions)

```js
// browser: window.PCM_DEXPI      node: const D = require('./modules/pid-dexpi.js')
const r = PCM_DEXPI.importDexpi(xmlText, P);          // reads only; P is not changed
// r.error         -> text if the file could not be read (then the tables are empty)
// r.tables        -> {equipment, lines, inline, loops, pid_layout}   (equipment = rows for the assets table)
// r.report        -> [{level: 'info' | 'guess' | 'warn' | 'error', text}]
// r.own           -> true if the file was written by this planner (read back exactly, nothing guessed)
const m = PCM_DEXPI.mergeDexpi(P, r);                 // after the user confirmed: {project, added, kept}
const xml = PCM_DEXPI.exportDexpi(P, {layout: rows}); // DEXPI 1.3 text; {withReport: true} returns {xml, report}
```

Options: `importDexpi(text, P, {mmPerUnit: 5, ignoreOwnAttributes: false, forceLite: false})`, `exportDexpi(P, {mmPerUnit: 5, layout: [...], ownAttributes: true, date: '...', withReport: false})`, `mergeDexpi(P, r, {mode: 'replace' | 'add'})`.

- `mode: 'replace'` (default, as in the draw.io import): new machines are added, machines with a known tag are kept as they are, and the lines, inline items and loops are replaced. `'add'` keeps the old P&ID rows and adds rows whose line number, tag or loop id is new.
- `mmPerUnit`: one P&ID drawing unit of the planner = 5 mm of the DEXPI sheet. On an A3 sheet (420 mm wide) that gives 84 units, about 5 columns of the planner's auto-arrange (15 units apart).

## Units

DEXPI files give units per value. The import converts them to SI as the README asks:

| DEXPI unit | Planner column | Example |
|---|---|---|
| Millimetre, Metre, Inch, Foot | `..._m` (metre) | InsulationThickness 80 mm -> `insulation_thickness_m` = 0.08 |
| Bar, Millibar, Pascal, kPa, MPa | `..._Pa` | UpperLimitDesignPressure 60 bar -> `design_p_max_Pa` = 6 000 000 |
| DegreeCelsius, Kelvin, DegreeFahrenheit | `..._degC` | 212 °F -> 100 °C. Celsius is an SI-derived unit; kelvin was not used to avoid the 273.15 offset in every number |
| MetreCubedPerHour, Litre per minute ... | `..._m3_s` (m³/s) | 200 m³/h -> 0.0556 m³/s |
| Kilowatt, Watt, Megawatt | `..._W` | 60 kW -> 60 000 W |
| ReciprocalMinute (1/min, rpm) | `..._1_s` (revolutions per second) | 600 1/min -> 10 1/s |
| MetreSquared, MetreCubed, Litre | `..._m2`, `..._m3` | |
| Percent | `..._frac` (0 to 1) | |

- Line sizes stay **DN in mm** (`size_DN`), as in the README. NPS / inch sizes are turned into DN with the usual table (2" = DN 50).
- Pressures are copied as given. DEXPI does not say if a design pressure is gauge or absolute.
- A value with a unit the importer does not know is not copied; the report names it.
- Drawing positions are read in the file's drawing units (`PlantInformation Units`, mm or m) and turned into planner P&ID units: `pid_x = (X - sheet left) x mm / mmPerUnit`, `pid_y = (sheet top - Y) x mm / mmPerUnit`. DEXPI's y points up; the planner's P&ID y points down.

## What is mapped

| DEXPI | Planner | How |
|---|---|---|
| `Equipment` (top level, not inside another machine and not in the `ShapeCatalogue`) | assets row | Tag from `TagName` (1.2) or `TagNameAssignmentClass`, else prefix + number + suffix, else the tag label text, else `EQ-1`... Name from `EquipmentDescriptionAssignmentClass` (English first), else the class name in words. `type_variant` = "DEXPI <class>". Extra columns: `dexpi_class`, `dexpi_id` and design data in SI. |
| Equipment class | chapter | 67 exact class names (e.g. CentrifugalPump 1.1, ReciprocatingPump 1.2, PlateHeatExchanger 4.2, TubularHeatExchanger 4.1, Tank 5.2, ProcessColumn 5.3, AlternatingCurrentMotor 2.1). Other names by word rules (marked "guessed" in the report). No match: chapter blank, named in the report. |
| Sub-parts (`Chamber`, `Impeller`, `TubeBundle`, `Displacer`, ...) | part of their machine | Their design values are copied only if all sub-parts agree (e.g. one design temperature); otherwise the report lists the different values. |
| `PipingNetworkSystem` | lines row | `line_no` = `LineNumberAssignmentClass`, `medium` = `FluidCodeAssignmentClass`, `size_DN` = nominal diameter, `line_class` = `PipingClassCodeAssignmentClass`, `insulation` = `InsulationTypeAssignmentClass` (+ `insulation_thickness_m`). No line number: `NEW-1`, ... |
| `PipingNetworkSegment` + `Connection FromID/ToID` | from_tag, to_tag | Each segment is a chain: From item, the items inside the segment in file order, To item. A nozzle belongs to its machine, so the line end is that machine. An off-page connector or a missing end = blank (battery limit). |
| Branches (tees) | extra lines `<line>-B2`, ... | A system with two real ends (e.g. one to a machine, one off the page) becomes one line per end. A line that starts at a tee on another line is traced back to the machine that feeds it (guessed). |
| Valves (`PipingComponent` with Valve/Cock in the class) | inline row | Check valves -> check_valve, safety/relief/rupture disc -> relief_valve, strainer/filter -> strainer. A valve that an `ActuatingSystem` points to (`OperatedValveReference` / `ShutOffValveReference`) -> control_valve (globe, operated) or onoff_valve (ball, butterfly, gate, plug, shut-off). Other valves -> manual_valve. Tag = `PipingComponentNumberAssignmentClass`; a number used more than once gets the line number in front (`47124-C1`); no number -> `V-1`. |
| Position of a valve on its line | position (0-1) | Evenly spaced in flow order: DEXPI gives the order on the line, not the distance. Valves on short dead-end stubs (drains, instrument branches) get the position of the branch point. |
| `ProcessInstrumentationFunction` | inline row, kind instrument | Tag = category + modifier + functions + "-" + number, e.g. P + I + 4712.01 = `PI-4712.01` (DEXPI 1.2's `TagName` is used only if the letters are missing). `LocationSpecialization` Field -> field, Central -> shared (DCS), Local -> panel. |
| `ProcessSignalGeneratingFunction` "is located in" | watches_tag or line_no | Sensing point on a machine nozzle -> `watches_tag` = that machine. Sensing point on a pipe item -> the instrument sits on that line at that position (`watches_tag` stays blank and is reported). |
| `InstrumentationLoopFunction` | loops row | Members in signal order: measuring instruments, then controllers (function letter C), then the valves their `ActuatingFunction` -> `ActuatingSystem` -> valve reference points to. `loop_id` = the controller tag, else `LOOP-<loop number>`. Type safety if a member has function letter Z (IEC 62424) or an ISA trip tag (TSH, PSL, ...), else control. |
| Signal line from an instrument to an actuating system, with no loop element | loops row | Made into a loop so the link is not lost (reported). |
| `Position/Location` of machines and of off-line instruments | pid_layout | See Units. Instruments on a line get no pid_layout row (the planner places them on their line). |

## What is not mapped

- **Graphics:** symbols (`ShapeCatalogue`), labels, text, line routes (`CenterLine`), flow arrows (only used to tell if a flow direction is known), colours, sheet border. The planner draws its own simplified symbols.
- **Nozzles** as own items (used only to find the machine at a line end), nozzle sizes and ratings.
- **Fittings:** tees, reducers, flanges, blind flanges, orifices, generic pipe fittings. They are counted in the report and skipped.
- **Plant structure** (`PlantStructureItem`: site, area, unit, ISA-95 levels). `area_id` stays blank, and no area is made.
- **Layout positions:** a P&ID has no plant coordinates. New machines get placeholder positions in rows of 10, 4 m apart, south of the plan (y = -8 m and lower). Move them.
- **Duty, consequence, monitoring:** not in DEXPI. Defaults running, 3, route (the planner's own defaults).
- **Flow direction:** taken as "forward" (Connection From -> To). DEXPI 1.x has no line-level flow direction attribute.
- **Normal valve position** (open/closed), valve fail action, actuator type, signal lines as drawn objects, property and spec breaks, off-page connector references to other sheets, multi-sheet P&IDs, DEXPI 2.0 / DEXPI+ files (only DEXPI 1.x Proteus XML is read).
- **watches_tag for instruments on a line**: DEXPI says where an instrument measures (a pipe), not which machine the reading is for. Left blank and reported, so the planner's "unlinked instrument" check flags it.
- **Instruments that are machines in the planner:** the example has transmitters such as `LT-401` in the assets table (they are line ends). They are written as `CustomEquipment` machines, not as instrument functions, so a plain-DEXPI reader sees them as equipment.
- **Loop members that are machines** (e.g. a drive `VFD-101A` as the final element): DEXPI links loops to valves only. The member is kept in the planner attribute set, so the planner reads it back, but other tools do not see it.
- **Valves with no line:** DEXPI keeps piping items only inside a line, so they are not written (the export report names them).

## What the export writes

- `PlantInformation` (Application Dexpi, ApplicationVersion 1.3, SchemaVersion 4.1.1, Units mm), `MetaData` (drawing name), then actuating systems, piping network systems, instrument functions, equipment, loop functions and the `Drawing` extent, in the order of the DEXPI reference file C01.
- Each machine is an `Equipment` with a DEXPI class from its chapter (CentrifugalPump, PlateHeatExchanger, Tank, ...) or `CustomEquipment` where DEXPI has no clear class (drives, switchgear, transformers, transmitters and valves drawn as machines). One nozzle is added per line end.
- Each line is one `PipingNetworkSystem` with one segment. Its valves are `PipingComponent`s in position order (control GlobeValve, on/off BallValve, relief SpringLoadedGlobeSafetyValve, check SwingCheckValve, manual GateValve, strainer Strainer). The `Connection` runs from the nozzle of `from_tag` to the nozzle of `to_tag`; a blank end has no From/To ID.
- Each instrument is a `ProcessInstrumentationFunction` with category, modifier, functions and number split from the ISA tag, a location, and a `ProcessSignalGeneratingFunction` on the watched machine's nozzle or on its line.
- Each loop is an `InstrumentationLoopFunction`. A valve final element gets an `ActuatingFunction`, a `SignalConveyingFunction` from the controller and an `ActuatingSystem` (controlled actuator + operated valve reference).
- Every row is also stored in `GenericAttributes Set="PlantCMAttributes"` (all columns, extra columns too). This makes our own files read back exactly. Other tools ignore an unknown attribute set.
- Positions: from `pid_layout`, or from `opts.layout`. If the project has no P&ID positions, no `Position` is written; pass `CORE.PID.autoArrange(P)` as `layout` to get a drawable file.
- **Validity:** the Proteus XSD schema was not available with a licence (see SOURCES.md), so the export was not checked against the schema. Instead a test checks that every element-in-element nesting (43 kinds) and every element-attribute pair (82 kinds) that the export writes also occurs in the DEXPI 1.3 reference files, and Python's ElementTree reads the export and counts the same machines, lines, valves, instruments and loops.

## Integration hook (for index.html)

1. **Load the module** (the page is opened from file://, where a plain script tag to a local file works). Before the page's main `<script>`:
   ```html
   <script src="modules/pid-dexpi.js"></script>
   ```
   (Or paste the file's content into an inline `<script>` if the page must stay one single file.)

2. **Import menu**: add after the `piddrawio` button
   ```html
   <button data-imp="dexpi">Import DEXPI</button>
   ```
   In the `[data-imp]` click handler, let the file picker take XML:
   ```js
   fi.accept = importKind === 'json' ? '.json,application/json' : importKind === 'csv' ? '.csv,text/csv' : importKind === 'dexpi' ? '.xml,.dexpi' : '.drawio,.xml';
   ```
   In `$('#fileInput').onchange`, add a branch next to `piddrawio`:
   ```js
   } else if (importKind === 'dexpi') {
     const txt = await readText(files[0]);
     const r = PCM_DEXPI.importDexpi(txt, P);
     if (r.error) throw new Error(r.error);
     const body = h('div', null, [h('ul', null, r.report.map(x => h('li', {text: (x.level === 'guess' ? 'GUESSED: ' : x.level === 'warn' ? 'CHECK: ' : '') + x.text})))]);
     showDlg('DEXPI P&ID: check before import', body, [
       ['Import', () => { const m = PCM_DEXPI.mergeDexpi(P, r); replaceProject(CORE.normalizeProject(m.project)); setView('pid'); pidFit(); closeDlg(); }],
       ['Cancel', closeDlg]]);
   }
   ```
   The exact call is `PCM_DEXPI.importDexpi(txt, P)`, then after the user clicks Import, `PCM_DEXPI.mergeDexpi(P, r)`. Undo brings the old project back (replaceProject pushes an undo step).

3. **Export menu**: add after the `piddrawio` export button
   ```html
   <button data-pexp="dexpi">Export DEXPI</button>
   ```
   and at the top of `exportPid(k)`:
   ```js
   if (k === 'dexpi') { download(base + '-pid.dexpi.xml', PCM_DEXPI.exportDexpi(P, {layout: P.pid_layout.length ? P.pid_layout : CORE.PID.autoArrange(P)}), 'application/xml'); return; }
   ```
   The exact call is `PCM_DEXPI.exportDexpi(P, {layout: ...})`. Passing the auto-arranged layout only when `pid_layout` is empty gives other tools positions to draw with; it does not change the project.

4. **README**: the "DEXPI import (later)" paragraph under "draw.io P&ID export and import" can then point to this file.

## Tests (27 Dec 2026)

Run from `platform/tests`:

```
node run_dexpi_tests.js        (calls dexpi_check.py with python -I; set PYTHON to change it)
node chrome_dexpi_run.js       (optional: headless Chrome, debug port 9336)
```

- `run_dexpi_tests.js`: 342 checks, all passed, on two runs with identical output.
  - **Each of the 12 samples:** the JS XML parser finds as many elements as Python's ElementTree (5 216 in C01). Machines, machine tags, piping systems, lines (one per real line end), valves, instruments, loops and loops made from signal lines all equal the Python count. Python is a second parser and a second way of counting (`dexpi_check.py`). For every one-segment line, the from/to machines and the DN equal Python's. Every reference in the imported tables points to an existing tag. Tags and line numbers are unique. The planner's own normalisers leave the imported rows unchanged.
  - **Hand checks:** P01 line 48122 from pump P4712 to exchanger H1008, DN 80. I02 loop HC-02 > HV-02 with HV-02 a control valve. C01 pump data (600 1/min = 10 1/s, 60 kW, 200 m³/h). Safety valve set pressure 6 bar = 600 000 Pa. Insulation 80 mm = 0.08 m. The relief line traced to pump P4712. Position of H1007 = (28, 28.7) units. C02 in metres lands on the sheet. Unit conversions (°F, bar, K).
  - **Round trip:** the example project (31 machines, 16 lines, 29 inline items, 6 loops) exported and imported again gives equal assets, lines, inline, loops and pid_layout, row by row and column by column. Also with 31 auto-arranged positions, and with quotes, <, &, line breaks, umlauts and an extra column in the data. Read as plain DEXPI (planner attribute set ignored), the same file still gives back every machine tag, every line's number, ends, DN, medium and class, every valve's tag, kind, line and order, every instrument's tag, line, watched machine and location, and every loop's instrument and valve members in order with their type.
  - **Merge:** import does not change the project. Merge adds the 5 new machines of C01 and passes the planner's P&ID data check; mode "add" keeps the old rows.
  - **Structure:** see "Validity" above. Python reads our export and counts 31 machines, 16 lines, 16 valves, 13 instruments and 6 loops.
  - **Malformed files:** empty text, not a string, a cut-off file, a wrong closing tag, a bare &, two roots, an unquoted attribute, an entity bomb (DTD), binary garbage, an HTML page, a draw.io file and JSON each give a clean error message with empty tables and no exception. 3 000 levels of nesting do not crash.
  - **Deterministic:** the same file imported twice gives identical results; the export with a fixed date is identical text.
- `chrome_dexpi_run.js`: 16 of 16 passed. In headless Chrome (DOMParser path) all 12 samples give exactly the same result as in node (own parser); the browser export text equals the node export; the browser round trip keeps lines, inline and loops; a malformed file gives a clean error; no page errors.
- Results: `tests/dexpi_out/results.json` (per sample counts, guesses, warnings), `tests/chrome-dexpi-result.txt`. The example as DEXPI: `tests/dexpi_out/example.dexpi.xml` and `example-arranged.dexpi.xml` (with positions).

## Not tested

- DEXPI files from commercial tools other than those in the DEXPI training set.
- Opening our export in another DEXPI tool (none is installed; the DEXPI GraphicBuilder and viewer were not downloaded).
- Schema validation (no licensed XSD found).
- The integration in index.html (not done here; see the hook above).
