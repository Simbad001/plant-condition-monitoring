# Line tracing for "Import document" (27 Dec 2026)

## The story in short

- **Task:** the document import already finds tags (P-101, FCV-109, ...) on a drawing. It did not find the lines between them. So a user still had to draw every pipe by hand.
- **Problem:** a drawing is only loose strokes. Pipes, valve outlines, arrowheads, the sheet border, the title block and text all look the same to a program. Two lines that cross are often not connected. A small filled dot is what tells you they are.
- **Solution:** `modules/pid-trace.js` turns the strokes into a graph (points joined by line pieces). It decides what is a symbol, what is a pipe, what is an arrowhead and what to ignore. It then follows each pipe from one tagged symbol to the next. The result is a list of **proposed lines** (from tag, to tag, the valves passed on the way, flow direction, a confidence and a plain reason). Each one goes into the existing review list. Nothing changes until the user confirms.

Files:

| File | What it is |
|---|---|
| `modules/pid-trace.js` | The tracer. Plain JavaScript, no packages. Browser: `window.PCM_TRACE`. Node: `require()`. |
| `tools/make_trace_fixtures.py` | Makes a synthetic P&ID with known connections, as JSON, DXF, PDF and 2 noisy, skewed scans. |
| `tests/run_trace_tests.js` | Tests. They score precision and recall, run the sample files and write the inputs for the Python check. |
| `tests/trace_check.py` | An independent Python version of the graph step. It must give the same answer as the JS. |
| `tests/fixtures/trace/` | The synthetic drawing in all its forms, plus the truth list. |

## Method

### 1. Getting line pieces out of the file

- **DXF** (`segmentsFromDxf`): reads LINE, LWPOLYLINE (with bulges, so rounded corners become arcs), POLYLINE, ARC, CIRCLE, ELLIPSE, SPLINE (as its fit or control points), SOLID and TRACE (filled shapes, usually arrowheads), and INSERT.
  - For an INSERT, the block contents are moved, turned and scaled into place, also when blocks sit inside blocks (up to 8 levels deep) and for MINSERT arrays.
  - Arcs and circles become straight chords of at most 15 degrees each.
  - Everything inside one INSERT, and every closed outline, gets one shared `shape` id. This is how the tracer knows "this is one symbol".
  - Dashed lines are found from the linetype: on the entity, else from the layer table, and BYBLOCK inside a block.
  - Texts are TEXT, MTEXT and ATTRIB (block attributes, where CAD drawings often keep the tag). Alignment points are used, so centred texts are placed correctly.
- **PDF** (`segmentsFromPdfOps`): reads the pdf.js `getOperatorList()` output.
  - It reads `constructPath` (moveTo, lineTo, the 3 Bezier forms, closePath, rectangle). Curves become 8 straight steps.
  - It follows the CTM through save, restore and transform, and through form XObjects. You can pass a final matrix (`opts.transform`, e.g. the viewport transform) so the pieces land in the same coordinates as the text items.
  - A path that is closed, curved or filled is a shape. An open stroked path is a pipe candidate. `setDash` marks signal lines.
  - White fills and white strokes (page backgrounds, masks) are skipped.
  - Tested with pdf.js 3.11.174, the copy in `lib/`. Pass `opts.OPS = pdfjsLib.OPS` so the operator numbers always match the loaded pdf.js.
- **Text to tags** (`tagsFromTexts`): takes text pieces `{str, x, y(baseline), w, h}`. It runs a tag finder on each piece and returns a box for each tag. The planner passes its own `CORE.IMP.findTagsInText`, so the tags are exactly the ones the review list already shows.

### 2. The graph step (`traceVector`)

All tolerances are fractions of the drawing diagonal D (the size of the bounding box of all line work). This makes the same numbers work in mm, m, PDF points or pixels.

1. **Ignored at once:**
   - layers named title, border, frame, defpoints or dim...;
   - large filled-only shapes (backgrounds).
2. **Junction dots:** a plain circle no wider than 0.008 D, or a small, round, filled outline.
3. **Arrowheads:**
   - a filled triangle no longer than 0.025 D; its tip is the corner opposite the shortest side;
   - two triangles that touch tip to tip are a valve (bow tie), not arrows;
   - open "V" arrowheads are 2 short strokes whose meeting point lies on a longer pipe, symmetric about it, with both far ends free.
4. **Sheet border:** a closed outline at least 0.9 of the extent in both directions, or straight lines along at least 3 sides of the extent.
5. **Title block:** outlines that touch the border, together with all outlines touching those, if they cover at most 40 % of the sheet. Everything inside is dropped. Tag-like text inside (a drawing number such as A-1001) is ignored and listed in the notes.
6. **Area frames** (rooms, package borders): a closed outline holding at least 2 other outlines, or at least 3 tag labels. It is not a symbol.
7. **Symbols:** the remaining shapes. Shapes that touch or overlap within the snap tolerance are one symbol (a valve body and its actuator; two halves of a bow tie).
8. **Tag to symbol:** a label inside a symbol belongs to it. Otherwise it belongs to the nearest symbol within 0.04 D. If no symbol is that close, the label box itself stands in for the item.
9. **Pipe candidates:** open lines, minus the following:
   - strokes lying inside a text box (underlines, letters drawn as lines);
   - open-V arrow legs.
10. **Cut at symbols:** the part of a pipe inside a symbol box is removed. A pipe drawn straight through a valve therefore ends on both sides of it.
11. **T-junctions:** a line end within the snap tolerance (0.003 D) of another line's middle splits that line there.
12. **Crossings:** two lines crossing in their middles stay **apart**, unless a junction dot sits at the crossing.
13. **Snap:** line ends closer than 0.003 D become one point. Process (solid) and signal (dashed) lines are kept in separate layers and never join each other.
14. **Attach:** a point inside a symbol box (plus the tolerance) belongs to that symbol (the smallest one if several).
15. **Arrows to pipes:** each arrowhead is given to the parallel pipe piece it sits on. It votes for that piece's direction.
16. **Parts:**
   - an untagged symbol hanging on a stub shorter than 0.03 D, whose only link is to one neighbour, is a part of that neighbour (a valve actuator, a motor);
   - the stub is dropped;
   - a signal line ending on the actuator then ends on the valve.
17. **Runs:**
   - starting from any point, everything reachable is collected;
   - the search passes through inline items (valves, and instruments with 2 or more connections);
   - it stops at equipment;
   - a valve or instrument with only one connection (an instrument on a tap, a drain valve) is a **branch**.
18. **Proposals:**
   - for each pair of terminals (end symbols) in a run, the shortest path is found;
   - `via` lists the inline items in order along it;
   - arrows on the path set the flow: all agree gives `forward`; none gives `unknown`;
   - in a branched run (3 or more ends), a pair whose arrows disagree is dropped. Both ends are then downstream (or both upstream), so it is not a flow path. This is what turns a crossing with a dot into 4 correct lines instead of 6;
   - a run with one terminal and an open end gives a line with one blank end (a battery limit, as in the lines table);
   - line numbers written beside a pipe (`80-CW-101-A1`) are given to the proposal whose path passes the nearest pipe piece.
19. **Confidence** (a simple score, not a probability):
   - starts at 0.9;
   - minus 0.1 per end whose label is only near (not inside) its symbol;
   - minus 0.15 per end with a label but no symbol;
   - minus 0.2 per untagged end;
   - minus 0.15 for a pair in a branched run with no arrow on its path;
   - minus 0.1 if the arrows disagree;
   - a battery-limit line starts at 0.6;
   - raster results are multiplied by 0.8.
20. **Unconnected ends:** every loose end, with the nearest symbol if one is within 0.04 D ("gap in the drawing?"). Loose lines touching the border with no tag (title-block rulings) are not listed.

### 3. Scans (`traceRaster`)

Simple and cheap. It is **weaker than vector tracing**: check every proposal.

1. **Grey and black/white:**
   - the picture is turned grey, then black/white with an Otsu threshold;
   - all word boxes from OCR are erased (pass every OCR word, not only the tags);
   - lone specks and pin holes are removed.
2. **Thick blobs** (ink thicker than a line) are filled arrowheads or junction dots:
   - the line through the blob is found from the ink beyond it;
   - a filled triangle has about 3/4 of its off-line ink on the base side, so the tip is on the other side;
   - an open V has almost all of it behind the tip;
   - a dot is even.
3. **Skeleton:** Zhang-Suen thinning, then short side spurs are pruned. That includes the base corners of filled arrowheads, but not the pipe running through the arrow.
4. **Symbols:**
   - small closed white areas are symbol insides (valve halves, circles);
   - so is any closed area holding a tag label (a large tank);
   - skeleton lines next to such an area are its outline.
5. **Follow:**
   - the skeleton is followed from end to end and junction to junction;
   - junctions closer than a stroke width are merged;
   - a 4-way junction with no dot, whose branches pair up straight, is two lines **crossing**, so they are joined through and stay unconnected;
   - each chain is simplified (Douglas-Peucker).
6. **Dashed lines:**
   - small loose pieces in a row, with gaps up to 0.018 of the picture diagonal, become one dashed signal line;
   - a short piece joining two symbol outlines (a valve stem) is not a dash.
7. **Skew:** the median angle of the long lines is removed (scans are often 1-2 degrees off). The results are turned back into picture pixels.
8. **Graph step:** the same vector graph step as above.
9. **Size limit:** pictures over 3 million pixels are first reduced (box average). A 2400 x 1700 underlay therefore costs about the same as the 1680 x 1188 test scans (3-9 s in node on the test computer, depending on what else is running). Run it in a worker in the page if possible.

## Why these tolerances

| Name | Value | Size on an A3 sheet (D ~ 490 mm) | Why |
|---|---|---|---|
| snap | 0.003 D | 1.5 mm | CAD ends meet exactly. Hand-drafted or PDF-exported ends miss by under 1 mm. A smaller value leaves real joints open; a larger one joins lines that pass close by (a pipe running past a valve). Raster uses at least 2 stroke widths. |
| arrow max | 0.025 D | 12 mm | Usual arrowheads are 2-5 mm. Valve bow ties (about 10 mm) are excluded by the tip-to-tip rule, not by size. |
| dot max | 0.008 D | 3.9 mm | Junction dots are 1-3 mm. Instrument bubbles (10-12 mm) must stay symbols. |
| label distance | 0.04 D | 20 mm | Tag labels sit 2-10 mm from their symbol. Further away, a label is more likely to belong to something else. |
| part stub | 0.03 D | 15 mm | Actuator stems and motor couplings are drawn 3-10 mm long. Real pipes between two items are longer. |
| border / title | 0.9 of extent / 40 % of sheet | | A border spans the sheet. A title block or revision table is a corner box. |
| signal attach (raster) | half of the dash gap allowance | ~9 mm at 4 px/mm | The last dash may stop one gap short of the bubble. |

All of them can be set in `opts` (`snapTol`, `arrowMax`, `dotMax`, `labelDist`, `partLen`, `signalTol`) in drawing units.

## Results

Synthetic P&ID (`tests/fixtures/trace/`, made by `tools/make_trace_fixtures.py`):
- 11 process connections and 1 battery-limit line;
- 2 dashed signal links;
- 2 crossings without a dot, 1 crossing with a dot, 1 T-junction;
- 14 arrowheads (13 filled, 1 open V);
- 1 title block holding a tag-like drawing number.

How to read the table:
- **P (precision)** = share of proposed process connections that are true. **R (recall)** = share of true connections that were found. Both count only pairs with a tag at each end.
- **dir** = share of found connections whose flow direction (from the arrows) is right.
- **via** = share whose inline items are exactly right, in order.
- **sig P / sig R** = precision and recall of the dashed signal links.
- **ends** = loose ends found / expected. Only the battery-limit end is expected.

| Input | P | R | dir | via | sig P | sig R | battery-limit line | ends | extra loose ends |
|---|---|---|---|---|---|---|---|---|---|
| synthetic.json (reference geometry) | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | yes | 1 of 1 | 0 |
| synthetic.dxf (read by `segmentsFromDxf`) | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | yes | 1 of 1 | 0 |
| synthetic.pdf (pdf.js 3.11 in node + `segmentsFromPdfOps`) | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | yes | 1 of 1 | 0 |
| raster_1deg.png (scan, 4 px/mm, turned 1 deg, noise) | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | yes | 1 of 1 | 0 |
| raster_2deg.png (scan, turned 2 deg, other noise) | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | yes | 1 of 1 | 0 |

- Both final runs gave the same numbers, and the output files were byte-identical (run 1 = run 2).
- The JS test also runs every case twice inside the same process and compares the results.
- The skew found was -1.00 and -1.97 degrees (the scans were turned 1 and 2 degrees).
- **Before the raster fixes** (same day), the scans scored:
  - P 0.85, R 1.00, direction 0.64-0.73, signal links 0 of 2;
  - after that, a later version still missed the junction dot on the 2-degree scan (R 0.82).
  - The fixes: arrow direction from the off-line ink, round core = dot, no spur pruning along the arrow axis, dash grouping, signal snap.
  - So the raster numbers are **tuned on this one drawing**. Expect lower numbers on real scans.

The sample files in `tests/samples`:

| File | Found | Comment |
|---|---|---|
| layout.dxf (floor plan) | 0 lines; 13 tagged symbols; 4 room outlines treated as frames; 2 loose ends | Right: a floor plan has no pipes. The 2 loose ends are the 2 ends of the one ARC in the file (a door swing). |
| layout.pdf page 1, page 2 | 0 lines | Right: floor plan. A-1001 (the drawing number) is not near any line. |
| system_diagram.pdf | C-101 - E-102, C-101 - P-101, E-102 - V-777, each with flow unknown, confidence 0.90 | Matches the drawing. It has no arrowheads, so no direction. |
| pump_diagram.pdf page 1, page 2 | 0 lines | A sectional drawing of a pump with part names, no tags. One outline is treated as a frame. Right. |

**Cross-check with Python** (`tests/trace_check.py`):
- An independent version of the graph step: all-pairs loops, no grids, no shared code.
- It ran on the exact inputs of all 11 cases (the 5 synthetic ones and the 6 sample pages; for the scans, the line pieces after vectorising).
- It gave the same lines (ends, via, branches, flow, layer, line number, confidence), the same loose ends and the same counts (T-junctions, crossings joined and kept apart, arrows found and used, dots, symbols): **11 of 11 cases agree**, in both runs.
- The Python check covers the graph step only. The DXF and PDF readers are checked separately: their total drawn length equals the reference geometry (DXF exactly, PDF within 1 %, because circles are Bezier curves there).

Time (node, the test computer, other jobs running): vector cases under 0.2 s each. Scans 3.9-13 s each (1680 x 1188 pixels); most of it is a few full passes over the picture.

## Real drawings: DEXPI example P&IDs (28 Dec 2026)

**Task:** the results above come from a synthetic drawing made together with the tracer. The tracer also had to be tested on real P&IDs with a known answer.
**Problem:** on 7 public DEXPI example drawings the tracer found almost nothing, and on the Covestro sheet it proposed 378 wrong pairs. The causes:
- symbols drawn as loose strokes;
- text split glyph by glyph;
- instrument bubbles written as two words;
- a sheet border drawn in several pieces;
- the page's classifier calling valves "equipment" and equipment "instruments".

**Solution:** six general changes in `modules/pid-trace.js` (below). They were tuned on 3 drawings and then measured on 4 drawings that were never used for tuning ("held-out").

### Test drawings and scoring
- **Drawings:** 7 example P&IDs from the public DEXPI TrainingTestCases repository (CC BY 4.0). They are in `tests/samples/dexpi-renders/`; source, commit and sha256 sums are in `SOURCES.md` there.
  - **Tune set:** C01V01-HEX.EX02, C04V01-SAG.EX01, C05V01-SAG.EX01.
  - **Held-out set:** C01V01-SAG.EX02, C03V01-SAG.EX01, C01V04-VER.EX01 (converted from SVG to PDF here), and UER-1234567_bw (Covestro).
- **Truth** (`truth.json`): which equipment is joined to which by process pipes, passing through valves and instruments but not through other equipment. Each such link is a "pair".
  - It comes from the DEXPI XML via `importDexpi`, checked by eye.
  - The Covestro sheet has no XML, so its 34 pairs were **labelled by hand** and may contain mistakes.
- **Scoring:** a proposed process line whose two end tags form a true pair is right.
  - **Precision** = right ÷ proposed pairs.
  - **Recall** = right ÷ true pairs.
- **Modes:**
  - *vector/page* = the PDF's own strokes and text layer, with exactly the page's import code path (its tag finder and classifier);
  - *raster300/page* = the page drawn into a 300 dpi picture, traced with `traceRaster`, with tags from OCR, exactly as the page's OCR path does;
  - *oracle* modes give the tracer the true tag boxes instead (they show the tracer alone);
  - 150 dpi was measured too (see the run files).
- **Runs:**
  - Before = `before1` (modules as on 27 Dec).
  - After = `final3`, which reuses the OCR words of `final1`. The tracing changed after `final1`, but the OCR did not.
  - `final3` and `final4` gave **identical** results, and `final1` and `final2` gave identical results too.
  - Files are in `tests/real-bench/`. Tables: `node tests/real_bench_table.js before1 final3 final4`.

### Results (pairs right/proposed = precision, right/true = recall)

**Tune drawings**

| Drawing | Mode | Before: precision | Before: recall | After: precision | After: recall |
|---|---|---|---|---|---|
| C01V01-HEX.EX02 | vector/page | 0/1 | 0/5 | 5/5 | 5/5 |
| C01V01-HEX.EX02 | raster300/page | 1/1 | 1/5 | 1/1 | 1/5 |
| C04V01-SAG.EX01 | vector/page | 0/0 | 0/1 | 1/1 | 1/1 |
| C04V01-SAG.EX01 | raster300/page | 1/1 | 1/1 | 1/2 | 1/1 |
| C05V01-SAG.EX01 | vector/page | 0/0 | 0/1 | 1/1 | 1/1 |
| C05V01-SAG.EX01 | raster300/page | 0/0 | 0/1 | 0/0 | 0/1 |
| **all tune** | vector/page | 0/1 | 0/7 (0 %) | 7/7 (100 %) | 7/7 (100 %) |
| **all tune** | vector/oracle | 0/0 | 0/7 (0 %) | 6/6 (100 %) | 6/7 (86 %) |
| **all tune** | raster300/page | 2/2 (100 %) | 2/7 (29 %) | 2/3 (67 %) | 2/7 (29 %) |

**Held-out drawings** (never used for tuning)

| Drawing | Mode | Before: precision | Before: recall | After: precision | After: recall |
|---|---|---|---|---|---|
| C01V01-SAG.EX02 | vector/page | 0/0 | 0/5 | 4/7 | 4/5 |
| C01V01-SAG.EX02 | raster300/page | 4/5 | 4/5 | 4/5 | 4/5 |
| C03V01-SAG.EX01 | vector/page | 0/3 | 0/1 | 0/4 | 0/1 |
| C03V01-SAG.EX01 | raster300/page | 0/1 | 0/1 | 0/2 | 0/1 |
| C01V04-VER.EX01 | vector/page | 3/4 | 3/5 | 2/3 | 2/5 |
| C01V04-VER.EX01 | raster300/page | 0/0 | 0/5 | 0/0 | 0/5 |
| UER-1234567_bw | vector/page | 0/378 | 0/34 | 0/3 | 0/34 |
| UER-1234567_bw | raster300/page | 0/1 | 0/34 | 0/1 | 0/34 |
| **all held-out** | vector/page | 3/385 (1 %) | 3/45 (7 %) | 6/17 (35 %) | 6/45 (13 %) |
| **all held-out** | vector/oracle | 1/20 (5 %) | 1/45 (2 %) | 2/24 (8 %) | 2/45 (4 %) |
| **all held-out** | raster300/page | 4/7 (57 %) | 4/45 (9 %) | 4/8 (50 %) | 4/45 (9 %) |

How to read it:
- **Vector PDFs, tune set:** from nothing (0 of 7 pairs) to all 7 right, with no wrong pair.
- **Vector PDFs, held-out set:** recall went from 3 to 6 of 45 pairs, and the wrong proposals fell from 382 to 11. Without the Covestro sheet, held-out recall is 6 of 11 pairs (it was 3 of 11).
- **C01V04 is a held-out cost:** 3 → 2 of 5 pairs. This comes from the "80 % rule" in change 1. Without that rule this drawing gets all 5, but the tune drawing C01V01-HEX then proposes 5 wrong pairs on top of its 5 right ones (precision 5/10). The rule was decided on the tune set only, so it stays.
- **Scans (raster):** no real gain. Recall stays at 2 of 7 (tune) and 4 of 45 (held-out). Even with the true tags given, the raster tracer finds only 1 of 7 tune pairs. The picture-to-lines step is the weak part on these drawings.
- **Covestro (0 of 34):** even with the true tags given, nothing is right. Giving the page's new project equipment codes (`P.settings.equip_codes` = 'PA BA WA KA', or 'PA=1.1 BA WA KA AB AG') changes nothing (runs `codes1`, `codes2`). So the block is in the tracing of this sheet, not only in the classifier.

### The changes (`modules/pid-trace.js`)
1. **Symbols drawn as loose lines** (`looseLineShapes`, new step 0b; tolerances in `LOOSE`).
   - Open, solid lines that close a small loop (box at most 0.04 × the drawing diagonal D) form one outline: valve bow ties, pump circles drawn as short pieces, bubbles.
   - Bigger loops (up to 0.25 D) count only if at least 30 % of their length is curves, and at most 20 % of it runs along outlines found before. Curves are short chords, PDF curves, or chords that meet at a 3–35° bend. This finds tanks and vessels with dished heads, but not a pipe bypass loop around a heat exchanger.
   - A line joins an outline only if at least 80 % of its length lies on loops (the "80 % rule"). Otherwise a long pipe that just touches a valve would become part of the valve.
   - Short strokes fully inside an outline (the X in an exchanger, a pump triangle) belong to it.
   - Why: many PDF exports draw every symbol as separate strokes. Before, these symbols were seen as pipes, and the HEX drawing had 0 symbols.
2. **PDF paths:** a stroked path with several sub-paths now gives one shape per closed or curved sub-path, and open straight sub-paths stay pipes. Open curves are marked so step 1 can use them. Why: one PDF path often holds a whole symbol plus the pipes leaving it.
3. **Sheet border in pieces:** if no single outline covers the sheet, outlines lying in a thin strip (0.02 D) along at least 3 edges, each covering 80 % of that edge, are the border.
4. **Class by size** (`DEF.instMaxFrac` = 0.055 D):
   - A drawn symbol bigger than this is equipment, even if its tag letters read like an instrument (KA002 is a column; KA reads like an ISA code).
   - A small symbol whose tag the page's classifier calls equipment (unknown codes such as PV, SV, TV) takes the built-in valve or instrument class instead.
   - Why: instrument bubbles and valves are small; vessels and pumps are not.
5. **Text joining** in `tagsFromTexts`:
   - Pieces on one baseline (glyph by glyph, or "P-47" + "12") are joined into one text.
   - Instrument bubbles (2–5 letters with a number word centred below them, e.g. `TI` over `T0023`) become one tag, `TI-0023`.
   - A text that is only "TV 4750" is also tried as "TV-4750".
   - Bubble letters must be 2–5 letters. A single "R" or "C" over a number is a revision mark or a note. This was added after `final1`, where such marks in OCR words made false tags on scans. It took the tune raster precision from 2/9 back to 2/3.
6. **Independent check:** `tests/trace_check.py` now has its own Python version of changes 1 and 4 (plain loops, no grids). It agrees with the JS on all 11 cases.

### What still fails on the real drawings
- **C03:** the tank-to-pump line has a tee with branches to H001 and R002. The tracer counts H001 and R002 as equipment ends, so it proposes T4712–H001, H001–P001, T4712–R002 and P001–R002 (4 wrong) instead of T4712–P001.
- **Covestro:** 0 of 34 pairs, even with the true tags given and the project codes set. It is a large, dense sheet with many crossings and pipes drawn in short pieces; this was not solved.
- **Scans:** the picture-to-lines step misses most pipes on these drawings. Recall is at most 2 of 7 on the tune set, even with the true tags given.
- **The page's own parts** (index.html, not changed here) still limit the vector path:
  - its tag finder misses rotated text;
  - its classifier reads KKS-style equipment codes as instruments unless the project lists them in `equip_codes`.

## Limits (what fails or is not done)

- **The synthetic drawing was made together with the tracer.** Its perfect scores show the rules work as intended. Real drawings score lower: see "Real drawings" above (7 DEXPI P&IDs, 28 Dec).
- **Symbols drawn as loose lines:** since 28 Dec, small closed loops of loose lines are read as symbols (see "Real drawings"). An open symbol drawn with loose lines (a check valve as a bare V, a reducer as 2 slanted lines) is still seen as pipe.
- **Items that touch** (a valve drawn right on a pump nozzle, within 0.003 D) merge into one symbol. The valve then disappears into the pump.
- **A tank holding 2 or more internal outlines** (trays, coils) is treated as an area frame and dropped.
- **Branched runs without arrows** give every pair of ends as a proposal (confidence lowered by 0.15). Some of them are not real flow paths.
- **Arrowheads** are only read as filled triangles (or SOLID) and open V strokes. Arrows drawn as text characters, or as blocks with only open lines, are not read.
- **Flow direction of signal lines** is always unknown. Signal links are not chained into loops. They come as info rows.
- **Off-page connectors** (arrows with "TO P&ID 102") are not read. A line to one becomes a battery-limit line with one blank end, which is the planner's meaning anyway.
- **DXF:**
  - text rotation is ignored (the box is placed unrotated);
  - MTEXT positions are approximate;
  - HATCH (filled areas, sometimes used for dots) and DIMENSION are not read;
  - dashed lines that were exploded into separate short LINEs are not joined in vector files (only in scans);
  - 3D and OCS cases other than the mirrored Z-axis are not handled.
- **PDF:**
  - only the pdf.js 3.x/4.x `constructPath` form is read;
  - pdf.js 5 changed that form; it is not supported or tested;
  - text drawn as outlines (no text layer) gives no tags, so lines then end at "label only" symbols or at nothing.
- **Scans** (weaker; check every proposal):
  - tag boxes must come from OCR, and all OCR word boxes should be passed so the text is erased;
  - lines must be at least 2 pixels wide;
  - blurred, hand-drawn or very noisy scans were not tested;
  - solid black filled symbols are read as blobs;
  - a dashed line crossing a pipe can lose a dash, and gaps wider than 0.018 of the picture diagonal break the signal link;
  - arrow directions are found in 5-degree steps;
  - skew over 10 degrees is not corrected;
  - it costs 4-13 s per page in node on the test computer (more CPU than anything else here). Run it in a worker, and only when the user asks.
- **Untagged ends:** a pair whose both ends are untagged symbols is not proposed. A pair with one untagged end is proposed with a blank tag and confidence lowered by 0.2.

## Integration hook (for index.html; not changed here)

1. **Load the module:** add `<script src="modules/pid-trace.js"></script>` (or inline it like the other libs). It defines `window.PCM_TRACE`.
2. **Use the planner's own tag rules:**
   ```js
   const TR = window.PCM_TRACE;
   const classify = t => { const c = CORE.PID.classifyTag(t); if (!c || c.kind === 'equipment') return 'equipment'; return c.kind === 'instrument' ? 'instrument' : 'valve'; };
   ```
3. **PDF** (in `docPdf`, after `page.getTextContent()`; same viewport `vp`, so pieces and texts share pixel coordinates, y down):
   ```js
   const ol = await page.getOperatorList();
   const vec = TR.segmentsFromPdfOps(ol, {OPS: pdfjs.OPS, transform: vp.transform});
   const tags = TR.tagsFromTexts(items.map(i => ({str: i.str, x: i.x, y: i.y, w: i.w, h: i.h})), {findTags: CORE.IMP.findTagsInText, yDown: true});
   const tr = TR.traceVector(vec.segments, tags, {classify});
   const lineRows = TR.toReviewRows(tr, {source: 'PDF', bounds: {minX: 0, minY: 0, maxX: cv.width, maxY: cv.height}, yDown: true});
   showReview(cands.concat(lineRows), title, notes.concat(tr.notes, [tr.lines.length + ' lines traced, ' + tr.unconnected.length + ' loose ends: GUESSED, check.']));
   ```
4. **DXF** (in `docDxf`; the planner's `parseDXF` stays for the underlay):
   ```js
   const dx = TR.segmentsFromDxf(txt);
   const tags = TR.tagsFromTexts(dx.texts, {findTags: CORE.IMP.findTagsInText});
   const tr = TR.traceVector(dx.segments, tags, {classify});
   const lineRows = TR.toReviewRows(tr, {source: 'DXF', bounds: d.bounds});   // y up, same as dxfCandidates
   ```
5. **Scan / picture** (after OCR, with the same canvas):
   ```js
   const img = ctx.getImageData(0, 0, cv.width, cv.height);
   const words = ocrWords.map(w => ({str: w.text, x: (w.bbox.x0 + w.bbox.x1) / 2, y: (w.bbox.y0 + w.bbox.y1) / 2, w: w.bbox.x1 - w.bbox.x0, h: w.bbox.y1 - w.bbox.y0}));
   const tags = TR.tagsFromTexts(words.map(w => ({str: w.str, x: w.x - w.w / 2, y: w.y + 0.3 * w.h, w: w.w, h: w.h})), {findTags: CORE.IMP.findTagsInText, yDown: true});
   const tr = TR.traceRaster(img, tags, {textBoxes: words, classify});
   const lineRows = TR.toReviewRows(tr, {source: 'scan', bounds: {minX: 0, minY: 0, maxX: cv.width, maxY: cv.height}, yDown: true});
   ```
6. **Review list rows:** `toReviewRows` gives one row per proposal, in the same shape as the tag rows:
   - `place: 'line'`, `kind: 'line'`, `tag` = the line number if one was found, else `NEW-1`, `NEW-2`, ...;
   - also `from_tag`, `to_tag`, `flow_direction` (`forward` or blank), `via` (inline tags in order), `branches`, `confidence`;
   - `note` and `extra_note` (the reason), `source: '... (traced line)'`, and `x_frac` / `y_frac` (middle of the path, for the orange marker);
   - signal links come as `place: 'ignore'`, `kind: 'signal'`: shown for information, nothing applied.
7. **Two small changes needed in index.html:**
   - `showReview`: show `from_tag -> to_tag` (and via) for rows with `traced`. The "Why" column already shows `note` + `extra_note`.
   - `CORE.IMP.applyReview`, branch `c.place === 'line'`: today it writes `from_tag: '', to_tag: ''`. Use the row values instead, so the line keeps its ends:
     ```js
     q.lines.push(CORE.PID_NORM.lines({line_no: c.tag, from_tag: c.from_tag || '', to_tag: c.to_tag || '', flow_direction: c.flow_direction || '',
       import_note: 'from document (' + c.source + ')' + (c.traced ? ', traced, check' : ', ends not set')}));
     ```
     Then, optionally: for each tag in `c.via`, if that inline item exists (or is added in the same review), set its `line_no` to `c.tag` and `position` to `(k + 1) / (via.length + 1)`.
   - Lines whose ends are not in the project (and not added in the same review) are flagged by the existing P&ID data check ("broken references"), so no extra check is needed.
8. **Preview (optional):** `tr.lines[k].path` is the polyline in the same coordinates as the input. Draw it in orange over the underlay while the review list is open. `tr.unconnected` gives the loose ends to mark.
