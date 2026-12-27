# Plant layout planning

Why a layout: where machines sit and how they connect decides sensor and cable routes, inspection walk routes, which failures spread to neighbours, and routes for an inspection robot (module 7.5b). We keep the layout as our own plain data, linked to the 64 chapters and to `machine-catalogue.csv`, so any drawing tool can be used on top of it. The planner in `platform/` reads and writes this format.

Some ideas in the planner (control function blocks and an operator mimic screen) came from SimuLacrum Community Edition, a DCS simulator a colleague pointed us to. No code from it is used.

## 1. Established free alternatives (all checked on GitHub on 27 Dec 2026)

| Tool | What it does for us | Licence | Activity (27 Dec 2026) |
|---|---|---|---|
| **draw.io / diagrams.net** (jgraph/drawio, drawio-desktop) | 2D site plans, P&ID shapes (piping and instrumentation diagram = the standard drawing of pipes, valves, pumps and instruments), floor-plan shapes, layers for sensors and routes. Files are plain XML, so a script can generate them from our CSV. | Core Apache-2.0; desktop app GPL-3.0. Both allow personal and commercial use. | About 10 000 and 64 600 GitHub stars; last change 23 Dec 2026. |
| **FreeCAD** (with BIM and Draft workbenches) | 2D/3D plant and building layout, walls, equipment blocks, pipe runs, export to IFC (open building-model format) and DXF. Fits our existing CalculiX/FreeCAD work. | LGPL-2.1 (free for personal and commercial use). | About 37 000 stars; changed today. |
| **DWSIM** | Process flow simulation (mass and heat balance of pumps, exchangers, columns). Useful for chapter 4-5 process conditions, not for floor positions. | GPL-3.0 | About 550 stars; last change Jul 2026. |
| **QElectroTech** | Electrical schematics and cabinet drawings: useful for chapter 9 (transformers, switchgear, drives, cables) and sensor wiring lists. | GPL-2.0 | About 700 stars; changed today. |

Recommendation: **draw.io for the first 2D layout** (light, no install needed in the browser, scriptable XML), **FreeCAD later** if real distances, levels or 3D robot paths are needed. LibreCAD (2D DXF) is another option; its GitHub licence field is not stated, so it was left out of the table.

## 2. Proposal: how a plant layout links to the project

The layout should be **our own data**, not locked in any tool. A drawing tool only shows it. Four small CSV files in `plant_layout/`:

### 2.1 `areas.csv` - the rooms and zones

| Column | Example | Meaning |
|---|---|---|
| area_id | A-PUMP | short code |
| name | Pump house | plain name |
| x_m, y_m, w_m, h_m | 0, 0, 20, 12 | position and size in metres from a site corner (x east, y north) |
| level | 0 | floor (0 = ground) |
| hazard_zone | ATEX Zone 2 | explosion zone etc.; affects sensor type and robot access |
| access | walk / robot / permit | who may enter |

### 2.2 `assets.csv` - every machine placed on the plan

| Column | Example | Meaning |
|---|---|---|
| tag | P-101A | plant tag (unique name of one machine) |
| chapter | 1.1 | link to the machine guide module (one of the 64 chapters, 1.1 to 10.3 incl. 7.5a/7.5b) and so to all its rows in `machine-catalogue.csv` |
| type_variant | end-suction, 55 kW | the variant inside that chapter |
| area_id | A-PUMP | which area it stands in |
| x_m, y_m, z_m | 4.5, 3.0, 0.0 | centre position in metres |
| parent_tag | P-101A | for parts: e.g. motor M-101A and bearing B-101A-DE belong to pump P-101A |
| duty | running / standby | standby pairs (A/B) lower the consequence of one failure |
| consequence | 1-5 | what a stop costs (5 = whole plant down), set by the plant owner |
| monitoring | online / route / none | permanent sensors, walk-round readings, or not monitored |

### 2.3 `connections.csv` - how machines are joined

| Column | Example | Meaning |
|---|---|---|
| from_tag, to_tag | M-101A, P-101A | the two ends |
| kind | shaft / pipe / belt / chain / cable / signal / air | what joins them; shaft and pipe carry vibration and failures, cable carries power, signal carries data |
| chapter | 3.6 | the joining element's own module if it has one (3.6 coupling, 3.7 belt, 6.1 piping, 9.4 cables) |
| length_m | 0.4 | real or estimated length |
| medium / size | water, DN150 | content and nominal size for pipes |
| route_points | "4.5,3;10,3;10,8" | bend points (x,y) for drawing the route |

### 2.4 `sensors.csv` - measuring points

| Column | Example | Meaning |
|---|---|---|
| point_id | P-101A-NDE-H | measuring point name (NDE = non-drive end, H = horizontal) |
| tag | P-101A | machine it sits on |
| sensor | accelerometer | taken from the catalogue `sensor` column for that chapter and failure mode |
| x_m, y_m, z_m | 5.1, 3.0, 0.8 | where it is |
| junction_box | JB-A1 | where its cable goes; cable length is then computed from positions |

`machine-catalogue.csv` (804 rows) stays unchanged. The link is simply the `chapter` column: every placed machine pulls its failure modes, early signs, sensors, alert/alarm limits and actions from the catalogue rows with the same chapter number.

### 2.5 What this enables

1. **Sensor list and cable routes:** for each machine, look up the catalogue sensors, place points, and sum cable length to the nearest junction box (straight distance x a routing factor of about 1.3, meaning cables run along walls and trays, so roughly 30 % longer than a straight line). Gives a first cable and sensor bill of materials.
2. **Walk-route planning (portable data collector rounds):** all `monitoring = route` points become stops; a shortest-path ordering (a travelling-salesman style ordering, simple nearest-neighbour first) gives a walk order and time, e.g. 40 stops x 2 min reading + walking at about 1 m/s.
3. **Criticality by position:** criticality = likelihood x consequence. The layout adds a third input: **neighbours**. A machine joined by shaft or pipe to a high-consequence machine, or standing in an area with no spare (no standby partner), ranks higher.
4. **Spread of failures to neighbours:** follow `connections.csv` as a network. Examples: misalignment at coupling 3.6 loads bearings 3.1 on both sides; cavitation in pump 1.1 sends pulsation down piping 6.1 to control valve 6.2; a fan 1.3 unbalance shakes its duct. This tells where to add sensors "one step downstream".
5. **Inspection robot routes (chapter 7.5b):** areas with `access = robot` and the sensor points that need only a camera, thermal camera or acoustic reading become robot waypoints; ATEX zones and stairs set where a wheeled robot can and cannot go. This gives the robot module a real mission to check.
6. **Plant view:** the same CSVs can later feed the planned Simbad plant view (`03 Simbad plant view`) and the `02 Simulator`, so faults can be shown on the plan.

## 3. Steps to build an example plant layout

1. **Pick a small, realistic example plant**, e.g. a cooling-water and compressed-air utility block: 2 pumps (1.1, duty/standby), their motors (2.1), couplings (3.6), a plate heat exchanger (4.2), a cooling tower with fan (4.4, 1.4), a screw compressor (1.6) with air network (6.6), control valves (6.2), a relief valve (6.4), a VFD (9.3), a transformer (9.1), PLC (10.2). About 20-30 tags, so it stays readable.
2. **Draw the areas** (pump house, cooling tower yard, compressor room, electrical room) in `areas.csv` with metre sizes.
3. **Place the machines** in `assets.csv` with tags, chapter numbers and x/y.
4. **Join them** in `connections.csv` (shafts, pipes, cables, signals).
5. **Generate sensor points** in `sensors.csv` from the catalogue rows of each chapter (a short Python script, same style as the `04 Machine guide` scripts).
6. **Check the data** with a script: every chapter exists in the catalogue, every tag is unique, every connection end exists, all positions lie inside their area.
7. **Draw it**: a script writes a draw.io file (areas as rectangles, machines as labelled shapes, connections as coloured lines by kind, sensors as dots); open it in draw.io in the browser to view and adjust.
8. **Run the first analyses**: cable lengths, a walk-route order, a neighbour-based criticality ranking, a robot route for 7.5b. Report each result with plain-word explanations.
9. **Later:** a 3D version in FreeCAD if heights or robot paths need it.


## Sources

- Alternatives (GitHub API licence and activity): FreeCAD/FreeCAD, jgraph/drawio, jgraph/drawio-desktop, DanWBR/dwsim, qelectrotech/qelectrotech-source-mirror, LibreCAD/LibreCAD
