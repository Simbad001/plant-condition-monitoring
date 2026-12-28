# Reading tags from scans, and a fuller P&ID symbol set

Added 27 Dec 2026. Two new files in `modules/`. Neither is wired into `index.html` yet: the hook is described at the end.

- `modules/scan-prep.js`: prepares a scanned drawing before OCR and reads tags from the OCR words with more tolerance.
- `modules/pid-symbols.js`: 76 P&ID symbols and 6 signal line types, with the same call shape as the page's `drawSymbol`.

## The story in short

**Task.** The planner can read tags from a scanned P&ID with OCR (Tesseract.js). We wanted to know how well that works on real-looking scans, and to make it better.

**Problem.** The page's current method found only **16 %** of the tags on our 20 test pictures (75 of 460). Two things caused most of the losses:
1. On P&IDs, an instrument tag is written in a circle (a "bubble") on **two text lines**: letters on top (`FIC`), number below (`101A`). OCR returns these as two separate words, and neither one alone looks like a tag.
2. On faded, noisy or low-resolution scans, one black/white threshold for the whole sheet (the Otsu method) loses faint text, and Tesseract then reads almost nothing.

**Solution.** `scan-prep.js` cleans the picture locally, straightens it, scales the text to a size OCR reads well, and removes pipes and bubbles. It then cuts out each line of text, stacks the lines into a tidy picture and lets OCR read that. A tolerant parser joins split tags, fixes common OCR letter/digit swaps, and gives every tag a confidence. Unsure tags are flagged "check". On the same 20 pictures it found **49 %** of the tags (227 of 460), on the real scan **71 %** (15 of 21, the old method 0). It also took less than half the OCR time.

## A. Scans: method

### Image steps (`PCM_SCAN.prepare`)
All steps work on grey pixels in plain JavaScript, one picture at a time.

1. **Grey** (`toGray`): standard weights 0.299 red + 0.587 green + 0.114 blue. Transparent parts count as white paper.
2. **Contrast stretch** (`contrastStretch`): the darkest 0.5 % of pixels become black and the paper (the 90th percentile of brightness) becomes white. This brings faded ink back to full contrast.
3. **Local threshold** (`adaptiveThreshold`): the Sauvola method. For each block of pixels, the mean brightness m and its spread s (standard deviation) are taken over the 3 x 3 neighbouring blocks. A pixel is ink if it is darker than T = m (1 + 0.25 (s/128 - 1)). T is blended smoothly between block centres. Unlike one threshold for the whole sheet, this follows uneven paper and toner.
4. **Skew** (`estimateSkew`), the "projection profile" method: for trial angles from -5° to +5° (0.25° steps, then 0.05°), the ink pixels are counted per tilted row. At the right angle, text lines and pipes fall into few rows, so the counts are most peaked (largest sum of squares).
5. **Text size** (`capHeight`): connected ink blobs of character shape are measured. Their median height is the cap height (height of a capital letter) in pixels.
6. **Turn and scale in one step** (`resample`): the picture is turned back by the skew and scaled so capitals are about **30 px** high. Tesseract reads best at about 20-40 px. The scale is kept between 0.5 and 4, and the result is at most 40 million pixels.
7. **Threshold again** on the scaled picture, with blocks of 1.5 cap heights.
8. **Clean** (`clean`): blobs smaller than 1.5 % of cap height squared (about 14 px) are removed as specks. Blobs taller than 2.2 cap heights or wider than 7 cap heights are removed as graphics: pipes, bubbles, symbols, frames.
9. **Text lines and mosaic** (`textLines`, `buildMosaics`): character-sized blobs side by side, with gaps under 0.9 cap height, form one text line. Hyphens and dots join the line they sit in. Each line is copied, one under the other, into a clean picture at most 3000 px high (the "mosaic"). Tesseract reads it in page mode 6 ("one block of text"). Each word is placed back on its line's position on the sheet.
10. **Back to sheet coordinates** (`mapBox`): every word box is mapped back through the scale and the turn, so positions match the original picture (`x_frac`, `y_frac`).
- **Tiles** (`makeTiles`, mode `'tiles'`) are the other option for big sheets. The whole cleaned sheet is cut into 2400 px tiles that overlap by at least 400 px (12 cap heights, so a whole tag always lies inside one tile). Tesseract reads them in page mode 11 (sparse text). Words cut by an inner tile edge are dropped, and double reads in the overlap are removed. On one test sheet, tiles found 13 of 23 tags in 42 s; the mosaic found 17 of 23 in 7 s. That is why the mosaic is the default.
- Optional **second pass turned 90°** (`rotate90: true`) for vertical text, as the page does now.

### Tag parser (`PCM_SCAN.parseTags`)
- **Tags:** letters (1-5), then digits (2-5, or 1 when two pieces were joined), then an optional suffix (0-2 letters). Examples: `FIC-101A`, `PT 2001`, `P-101A`.
- **Line numbers:** size, medium, serial, then optional class. Examples: `100-CW-110-A1`, `4"-CW-101`, `DN200-CW-101`.
- **OCR swaps fixed by position.** In a letter position: 0→O, 1→I, 5→S, 8→B, 2→Z, 6→G. In a digit position: O/Q/D→0, I/L/|→1, S→5, B→8, Z→2, G→6. Example: `PT-1O1` → `PT-101`, `F1C-101` → `FIC-101`.
  - Each change is listed and costs 8 confidence points.
  - A letter part may hold at most 1 changed character, and its first character must be a real letter.
  - `I` and `O` are never read as suffix letters (ISA practice avoids them because they look like 1 and 0), so `T-50I` → `T-501`.
  - A single word without a hyphen needs 2 real digits if letters had to be changed into digits, so `ZS0` does not become `Z-50`.
- **Joins:**
  - **Bubble:** a letters-only word with a number word centred under it (gap up to 1.8 word heights).
  - **Words on one line:** `PT` + `2001`, `MP` + `02` + `S`.
  - **A line number split at a hyphen:** `100-CW-` + `110-A1`.
- **Not tags:** document words (REV, DWG, SHEET, NOTE, DN, PN, ...) and, without a hyphen, unit words (KW, BAR, M, V, ...).
  - Letter codes must look like an equipment code (P, K, E, V, T, ...) or an ISA 5.1 instrument code. In the page, `CORE.PID.classifyTag` is used as well.
  - Unknown codes are kept only with a hyphen and at most 3 letters.
- **Confidence (0-100)** = Tesseract's word confidence (the lowest one if joined), minus these penalties:
  - 8 per changed character
  - 4 for a join
  - 15 for an unknown letter code
  - 8 for a 1-digit number

  Tesseract sometimes reports 0 for a word it read correctly, so 0 is treated as "unknown" (50). Tags under 30 are dropped.
- **Flag "check"** when any of these is true: confidence under 75, a character was changed, the letter code is unknown, or the number has 1 digit. Every flagged tag says why in its review note.

### Test set
- **Synthetic** (`tools/make_scan_fixtures.py`):
  - 2 sheets, 240 x 160 mm, each with 23 known tags: 6 machines, 2 valves, 9 bubbles, 1 tag written with a space, 5 line numbers.
  - They also carry text that is not a tag (DN200, notes, title block), and some pipes cross tags as on real drawings.
  - Sheet A uses DejaVu Sans. Sheet B uses a hand-lettering font (Architects Daughter, SIL Open Font License).
  - Each sheet comes in 10 versions: see the table below.
- **Real:** 2 openly licensed P&IDs from Wikimedia Commons (CC BY-SA 3.0), with tags labelled by eye. Sources and licences are in `tests/samples/scans/SOURCES.md`. No public-domain government P&ID scan was found.

### Measurement
- `node tests/scan_bench_chrome.js <label>`
  - Runs headless Chrome from file:// with the page's own local Tesseract files.
  - Uses one worker, one picture at a time, and holds the CPU lock file for the run.
- **Before** = the page today: `preprocess()` (scale up, grey, Otsu), worker defaults, then `CORE.IMP.filterOcrWords` with confidence > 60.
  - Only the first pass is used. The page's 2nd pass on the picture turned 90° only adds vertical text, and the test pictures have none.
- **After** = `PCM_SCAN.ocrSheet()` with default options.
- **Recall** = right tags found / known tags. **Precision** = right tags found / all tags reported.
  - A reported tag is right when its text equals a known tag (hyphens and spaces ignored) and its centre lies within 6 % of the picture width and height of that tag.
  - Each known tag counts once.
- `node tests/scan_bench_table.js final1 final2` prints the table and compares the two runs.

## Results (final runs `final1` and `final2`, 27 Dec 2026)

Both final runs gave **identical** results on all 44 picture/method pairs: the same tags, positions, confidences and flags. Each row covers 2 sheets (46 known tags); the real pictures are 1 sheet each. Files: `tests/scan-bench/run-final1.json`, `run-final2.json`.

| Picture | Known tags | Before: found right | Before: recall | Before: precision | After: found right | After: recall | After: precision | After: right but flagged "check" | After: wrong, flagged "check" |
|---|---|---|---|---|---|---|---|---|---|
| clean, 300 dpi | 46 | 10 of 12 | 22 % | 83 % | 30 of 35 | 65 % | 86 % | 9 of 30 | 3 of 5 |
| clean, 200 dpi | 46 | 13 of 15 | 28 % | 87 % | 27 of 37 | 59 % | 73 % | 11 of 27 | 6 of 10 |
| clean, 150 dpi | 46 | 8 of 9 | 17 % | 89 % | 25 of 33 | 54 % | 76 % | 10 of 25 | 5 of 8 |
| blur (200 dpi) | 46 | 8 of 10 | 17 % | 80 % | 13 of 23 | 28 % | 57 % | 4 of 13 | 7 of 10 |
| noise (200 dpi) | 46 | 3 of 3 | 7 % | 100 % | 24 of 34 | 52 % | 71 % | 11 of 24 | 8 of 10 |
| turned 1° (200 dpi) | 46 | 9 of 10 | 20 % | 90 % | 25 of 34 | 54 % | 74 % | 12 of 25 | 5 of 9 |
| turned 3° (200 dpi) | 46 | 11 of 13 | 24 % | 85 % | 23 of 34 | 50 % | 68 % | 7 of 23 | 7 of 11 |
| faded photocopy (200 dpi) | 46 | 1 of 1 | 2 % | 100 % | 27 of 32 | 59 % | 84 % | 10 of 27 | 2 of 5 |
| JPEG quality 20 (200 dpi) | 46 | 10 of 11 | 22 % | 91 % | 24 of 34 | 52 % | 71 % | 11 of 24 | 7 of 10 |
| all at once, 150 dpi | 46 | 2 of 4 | 4 % | 50 % | 9 of 24 | 20 % | 38 % | 3 of 9 | 15 of 15 |
| real scan (Commons, 21 tags) | 21 | 0 of 0 | 0 % | - | 15 of 16 | 71 % | 94 % | 7 of 15 | 1 of 1 |
| real CAD JPEG, tiny text (7 tags) | 7 | 0 of 0 | 0 % | - | 3 of 21 | 43 % | 14 % | 3 of 3 | 18 of 18 |
| **all 20 synthetic pictures** | 460 | 75 of 88 | 16 % | 85 % | 227 of 320 | 49 % | 71 % | 88 of 227 | 65 of 93 |

How to read it:
- **Recall roughly tripled** (16 % → 49 % on the synthetic set). The biggest gains are on faded copies (2 % → 59 %), noise (7 % → 52 %) and the real scan (0 → 71 %), where nearly every tag sits in a bubble.
- **Precision fell** (85 % → 71 %). The new method reports more, including more wrong tags. But **65 of its 93 wrong tags are flagged "check"**. Counting only the tags *not* flagged, precision is 139 of 167 = **83 %**, about the old level, at 3 times the recall. The old method marks every tag "OCR, check" anyway.
- **By font:** sheet A (print font) 52 → 162 of 230; sheet B (hand lettering) 23 → 65 of 230.
- **OCR time** for all 22 pictures: before 637 s, after 285 s. The mosaic gives Tesseract only the text, in 2-3 calls per sheet.
- Development run `run-dev1.json` (before the last 3 parser tweaks: I/O suffix, 1-digit flag, wider bubble gap) gave 219 of 460 after; the final gives 227.

## Real drawings: DEXPI example P&IDs (28 Dec 2026)

**Task:** the results above come from sheets we drew ourselves. The OCR also had to be checked on real P&IDs.
**Problem:** on real drawings almost every OCR "tag" was rubbish. For example, the small C04 sheet gave 41 reads and only 2 of them were real tags. Typical junk was a single letter plus a single digit (`Z-3`, `E-5`, `T-3`). These come from hatching, symbol marks and title-block text. Some real tags were also misread: `AB035` came out as `ABO-35`, `H001` as `HO-01`, `V003` gave nothing, and `SV 104.01` gave nothing.
**Solution:** four small, general rules in the tag parser (below). They were tuned on 3 drawings and then measured on 4 drawings they were never tuned on ("held-out").

### Test drawings and how they were scored
- **Drawings:** 7 example P&IDs from the public DEXPI TrainingTestCases repository (CC BY 4.0). Source, commit and checksums are in `tests/samples/dexpi-renders/SOURCES.md`.
  - **Tune set:** C01V01-HEX.EX02, C04V01-SAG.EX01, C05V01-SAG.EX01.
  - **Held-out set:** C01V01-SAG.EX02, C03V01-SAG.EX01, C01V04-VER.EX01, and the Covestro sheet UER-1234567_bw.
- **Pictures:** each PDF page is drawn into a picture by pdf.js at 150 and at 300 dpi. That picture goes through `PCM_SCAN.ocrSheet` with `rotate90: true` and the page's own `isKnown`, exactly as the page's OCR does.
- **True tags:**
  - The positions come from the PDF's own text layer, not from OCR.
  - The tag list comes from the DEXPI XML. For Covestro, the list was made by hand as a letter rule for equipment and valve codes (PA, BA, WA, KA, AB, AH, AG, AK, AR + 3 digits).
- **Scoring:**
  - **Right:** the text equals a true tag (hyphens, spaces and a `.01` sub-number ignored), and its centre is within 6 % of the picture width and height of a place where that tag is printed. Each true tag counts once.
  - **Repeat:** a true tag read a second time where it really is printed a second time. This counts neither right nor wrong.
  - **Wrong:** everything else.
  - **Recall** = right ÷ true tags. **Precision** = right ÷ reads (not counting repeats).
- **Runs:** `node tests/real_bench_chrome.js final1` and again as `final2`. Tables: `node tests/real_bench_table.js before1 final1 final2`. "Before" is run `before1`: the same pictures with the scan-prep module as it was on 27 Dec.
- **Two-run check:** `final1` and `final2` gave **identical** results: all reads, words, positions and lines.

### Results

Each cell shows *recall* (right/true) and then *precision* (right/reads).

**Tune drawings**

| Drawing | dpi | Before: recall | Before: precision | After: recall | After: precision |
|---|---|---|---|---|---|
| C01V01-HEX.EX02 | 150 | 5/13 (38 %) | 5/35 (14 %) | 6/13 (46 %) | 6/30 (20 %) |
| C01V01-HEX.EX02 | 300 | 5/13 (38 %) | 5/31 (16 %) | 6/13 (46 %) | 6/28 (21 %) |
| C04V01-SAG.EX01 | 150 | 2/2 (100 %) | 2/32 (6 %) | 2/2 (100 %) | 2/9 (22 %) |
| C04V01-SAG.EX01 | 300 | 2/2 (100 %) | 2/41 (5 %) | 2/2 (100 %) | 2/11 (18 %) |
| C05V01-SAG.EX01 | 150 | 4/6 (67 %) | 4/45 (9 %) | 4/6 (67 %) | 4/13 (31 %) |
| C05V01-SAG.EX01 | 300 | 5/6 (83 %) | 5/47 (11 %) | 5/6 (83 %) | 5/15 (33 %) |
| **all tune** | 150 | 11/21 (52 %) | 11/112 (10 %) | 12/21 (57 %) | 12/52 (23 %) |
| **all tune** | 300 | 12/21 (57 %) | 12/119 (10 %) | 13/21 (62 %) | 13/54 (24 %) |

**Held-out drawings** (never used for tuning)

| Drawing | dpi | Before: recall | Before: precision | After: recall | After: precision |
|---|---|---|---|---|---|
| C01V01-SAG.EX02 | 150 | 11/14 (79 %) | 11/82 (13 %) | 13/14 (93 %) | 13/34 (38 %) |
| C01V01-SAG.EX02 | 300 | 11/14 (79 %) | 11/93 (12 %) | 14/14 (100 %) | 14/32 (44 %) |
| C03V01-SAG.EX01 | 150 | 3/9 (33 %) | 3/34 (9 %) | 5/9 (56 %) | 5/13 (38 %) |
| C03V01-SAG.EX01 | 300 | 3/9 (33 %) | 3/32 (9 %) | 7/9 (78 %) | 7/15 (47 %) |
| C01V04-VER.EX01 | 150 | 5/12 (42 %) | 5/99 (5 %) | 12/12 (100 %) | 12/53 (23 %) |
| C01V04-VER.EX01 | 300 | 5/12 (42 %) | 5/97 (5 %) | 12/12 (100 %) | 12/40 (30 %) |
| UER-1234567_bw (Covestro) | 150 | 57/88 (65 %) | 57/293 (19 %) | 71/88 (81 %) | 71/197 (36 %) |
| UER-1234567_bw (Covestro) | 300 | 58/88 (66 %) | 58/290 (20 %) | 71/88 (81 %) | 71/201 (35 %) |
| **all held-out** | 150 | 76/123 (62 %) | 76/508 (15 %) | 101/123 (82 %) | 101/297 (34 %) |
| **all held-out** | 300 | 77/123 (63 %) | 77/512 (15 %) | 104/123 (85 %) | 104/288 (36 %) |

How to read it:
- **Held-out:** recall went from 63 % to 85 % at 300 dpi, and precision more than doubled (15 % → 36 %). The number of wrong reads fell from 435 to 184.
- **Tune:** the gains are smaller (recall 57 % → 62 %, precision 10 % → 24 %). The tune sheets have few tags, so one tag is 5 points of recall.
- **Precision is still low.** On a real sheet, about 2 of every 3 OCR tags are wrong, so every OCR tag needs a look. On Covestro, part of the "wrong" reads are real instrument loop numbers (`T-0025`, `P-0016`). They are counted wrong only because that sheet's hand-made truth list holds equipment and valve tags only.

### The four parser changes (`modules/scan-prep.js`)
1. **A one-digit tag joined from two pieces** (a letter word next to or above a digit word) is kept only if it has 2 or more letters and the OCR fixes changed nothing in it.
   - `HV 7` stays `HV-7`.
   - `Z 3` is dropped, and so is `E S` (where S would be read as 5).
   - Why: most junk on real sheets has exactly this form, while real one-digit tags (hand valves `HV-7`) have 2+ letters.
2. **A letter O right before a 1–2 digit number is a zero**, so the split that reads it as 0 wins even though it needs one letter fix.
   - `ABO35` becomes `AB-035`, `HO01` becomes `H-001`.
   - `ZSO104` keeps its O, because 3 digits already follow.
   - Why: plants number their tags with a fixed width (035, 001), and OCR often reads 0 as O.
3. **A sub-number after a dot is kept:** `SV 104.01` becomes `SV-104.01`, and `PICSA` over `4712.01` becomes `PICSA-4712.01`. Why: German and DEXPI drawings number items within a loop this way.
4. **Unit letters glued to 3+ digits are a tag:** `V003` becomes `V-003` and `M001` becomes `M-001`. `M20`, `A3` and `KW15` are still not tags. Why: a unit comes *after* a value (230 V). A unit letter in front of a 3-digit number with a leading zero is a tag number.

New tests in `tests/test_scan_prep.js` (65 checks, was 56).

### Synthetic set check (the rules must not make it worse)
- **Run:** `PCM_METHODS=after node tests/scan_bench_chrome.js realfix1`, compared with the "after" column of `final1` (27 Dec).
- **Recall:** unchanged on all 12 picture groups.
- **Wrong reads:** 6 fewer and 2 new, so 4 fewer in total.
  - Gone: `L-7`, `L-1`, `L-3`, `L-8`, `T-1`, `C-1`, all one-letter one-digit junk.
  - New: `C-016` on the noisy sheet B, and `S-000M` on the CAD JPEG in place of the old `SO-00M` (both from rule 2).
- **Verdict:** recall is not worse and the total of wrong reads went down, so all four rules are kept.

## What still fails (limits)
- **Real drawings (DEXPI, 28 Dec):** about 2 in 3 OCR tags are still wrong, and short codes (`R-10`, `C-100`, `NZ-80`) still get through.
  - Bubble numbers with a sub-number lose the dot in OCR (`4750.01` read as `475001`), so `HS-4750` is missed.
  - Vertical text crossed by lines (`TV4750.03`) is read as one glued word and gives nothing.
  - The idea of re-reading line-crossed word boxes was not built or tried: there was not enough CPU time for a fair test.
- **Text crossed or touched by a line** (a pipe, a leader line or a bubble edge) is removed together with the line, or read wrongly. On the test sheets this causes the same misses every time: `150-P-10` for `150-P-101-B2`, `E-01` for `E-201`, `FIC-101` for `FIC-101A`. These wrong tags are not always flagged. On the real scan, the 3 bubbles with a double line through the middle (LAH, HMY, HMS) are lost this way.
- **Hand lettering** is read much worse: 28 % recall against 70 % for the print font.
  - Thin 1s, 7s and 6s get dropped (`LT-3` for `LT-713`, `E-03` for `E-603`).
  - `-A1` at the end of a line number loses its 1.
- **Blur and the combined copy at 150 dpi** stay weak (28 % and 20 %). When strokes run together, OCR cannot recover them.
- **Very small text** (the CAD picture, bubble text 3-5 px high) produces mostly noise: 3 right, 18 wrong, all wrong ones flagged. Below about 8 px cap height, ask for a better scan or use the tag-list path.
- **Vertical text** is only read if `rotate90: true` is set. It was not measured: the test sheets have none.
- **Two tags that read the same** within 3 text heights of each other are merged into one.
- **Confidence is approximate.** Tesseract's word confidence is not calibrated; the flag is a hint, and every OCR tag still needs a look.
- **Synthetic sheets are not real scans.** They were drawn by us, so real drawings with other fonts, title blocks and densities may score differently. Only 1 real scan was measured.

## B. Symbols: `modules/pid-symbols.js`

- **76 symbols in 12 groups.** Full list with pictures: `docs/symbol-sheet.svg` (made by `node tools/make_symbol_sheet.js`).
  - **valves (13):** gate, manual (hand wheel), globe, ball, butterfly, check, plug, needle, 3-way, angle, relief, safety, rupture disc
  - **control valves (7):** diaphragm, piston, electric motor and electro-hydraulic actuators, globe body with diaphragm, on/off, solenoid. The `control_valve` actuator can also be chosen with `o.actuator`.
  - **pumps (4):** centrifugal, positive displacement rotary (gear), reciprocating, vacuum
  - **compressors and fans (6):** centrifugal/axial, reciprocating, screw, rotary lobe blower, centrifugal fan, axial fan
  - **drives (2):** motor, turbine
  - **vessels (8):** agitated vessel, vertical, horizontal, dome roof, cone roof and floating roof tank, open tank, sphere
  - **heat exchangers (6):** general, shell and tube, plate, air cooler, cooling tower, plus `tower` (the page's name for the cooling tower)
  - **columns (2):** tray, packed
  - **filters and line items (8):** filter, Y strainer, basket strainer, concentric and eccentric reducer, spectacle blind, blind flange, header
  - **flowmeters (9):** orifice, venturi, magnetic, turbine, vortex, Coriolis, ultrasonic, rotameter, positive displacement
  - **instrument bubbles (10):** field, main panel, behind panel, local panel, DCS, PLC, SIS, computer, interlock, plus `instrument`, which takes its shape from `o.location`
  - **other (1):** box
- **Signal lines** (`signalLine(type, x1, y1, x2, y2)`): pneumatic, electric, data link, capillary, hydraulic, process connection.
- **Same call shape:** `PCM_SYMBOLS.drawSymbol(g, sym, o)` returns R, as the page's `drawSymbol`.
  - All page names are kept with the same R values: pump, compressor, fan, hx, tower, vessel, tank, filter, strainer, header, agitator, motor, control_valve, onoff_valve, manual_valve, check_valve, relief_valve, instrument, box.
  - Unknown names fall back to `box`, as now.
  - The one visible change: `strainer` is now drawn as a Y strainer, not as the filter square.
- **Simplified, verify against the standard.** ISO 10628-2 and ISA 5.1 are paid; the symbols follow widely known public descriptions. One check line per group is in `docs/symbols-verify.md`.
- **Tests:**
  - `node tests/test_pid_symbols.js` (1190 checks). Every symbol, in 5 variants, gives well-formed SVG and stays inside its declared box. Old names and R values are unchanged. Signal lines, `guessSymbol` and the contact sheet are checked too.
  - `node tests/chrome_symbols_check.js` swaps the module into the live page. Result: the same 31 machines and 21 line items drawn, run mode works, all 76 symbols draw through the DOM, no page errors.

## Integration hook (for whoever wires it into index.html)

Both modules are plain scripts and work from file://. The page's `loadScript()` loads them, as it loads lib/. For a single-file build, paste their content into a `<script>` instead.

### 1. OCR: in `runOcr()` (section "OCR (Tesseract.js, local files, in a Web Worker)")
Replace the part from `const sz = await imageSize(u.href); const pp = preprocess(sz.im);` up to the `showReview(...)` call with:

```js
await loadScript('modules/scan-prep.js');
const sz = await imageSize(u.href);
const cv = document.createElement('canvas'); cv.width = sz.w; cv.height = sz.h;
const g2 = cv.getContext('2d'); g2.fillStyle = '#fff'; g2.fillRect(0, 0, sz.w, sz.h); g2.drawImage(sz.im, 0, 0);
job.worker = await makeOcrWorker(m => { if (m && m.status) msg.textContent = 'Starting: ' + m.status; }); if (job.cancel) return;
const r = await PCM_SCAN.ocrSheet(job.worker, g2.getImageData(0, 0, sz.w, sz.h), {
  rotate90: true,                                          // keep the page's vertical-text pass
  isKnown: (L, tag) => !!CORE.PID.classifyTag(tag) || PCM_SCAN.defaultKnown(L),
  onProgress: (done, total, text) => { bar.style.width = Math.round(100 * done / total) + '%'; msg.textContent = 'Reading ' + text; },
  isCancelled: () => job.cancel});
await job.worker.terminate(); job.worker = null; if (r.cancelled) return; closeDlg();
const cands = PCM_SCAN.toReviewItems(r.cands, CORE.IMP.candidateFromTag);   // adds x_frac, y_frac, confidence, ocr:true, check, flag, extra_note "CHECK: why"
if (!cands.length) { modal('OCR found no tags', 'OCR read ' + r.words + ' words but none looked like a tag or line number. Try a sharper scan (300 dpi), or the tag-list path in the README.'); return; }
showReview(cands, 'Tags found by OCR (' + cands.length + ', ' + cands.filter(c => c.check).length + ' to check)', [
  'Picture straightened by ' + r.prep.skewDeg + '°, scaled x' + r.prep.scale + ' (capitals about 30 px), local threshold, pipes and bubbles removed; ' + r.prep.textLines + ' text lines read. Tags marked CHECK were changed, joined or read with low confidence.']);
```

Notes:
- Keep `preprocess()`, `rotate90()` and `CORE.IMP.filterOcrWords`: the existing tests use them.
- Optional: in `showReview`, colour rows with `r.check` orange (the note already starts with "CHECK:").
- For pictures over about 40 million pixels, `prepare()` lowers the scale on its own. The `getImageData` of the full picture still needs width x height x 4 bytes of memory (for example 280 MB for an A1 sheet at 300 dpi), so for very large scans downscale the canvas first.
- The dialog's static text ("Steps: scale up, grey, black/white (Otsu) ...") should be updated to the new steps.

### 2. Symbols: in the P&ID view (section "symbols", `function drawSymbol(g, sym, o)`)
- Load the module once at start-up: `<script src="modules/pid-symbols.js"></script>` in the head (or inline it).
- Replace the body of `drawSymbol` with a call to the module and keep the old code as a fallback:
  ```js
  function drawSymbol(g, sym, o) { if (window.PCM_SYMBOLS) return PCM_SYMBOLS.drawSymbol(g, sym, o); /* old switch below as fallback */ ... }
  ```
- `pidRender()` needs no change: it calls `drawSymbol(grp, n.symbol, {fill, stroke, location, tag})` and uses the returned R for the tag label.
- To show the new valve and equipment types, choose the symbol name where nodes and inline items get their `symbol` (in `CORE.PID.geometry`, the `symbol:` fields):
  - for inline items: `PCM_SYMBOLS.guessSymbol(item.name) || item.kind`, e.g. "Ball valve DN50" → `ball_valve`, "Y-strainer" → `strainer`
  - for machines: `PCM_SYMBOLS.guessSymbol(asset.description || asset.variant) || symbolOf(chapter)`
- Instrument `location` may now also be `sis`, `interlock`, `computer` or `aux` (behind panel), besides field, panel, local, shared and plc.
- Signal lines (optional): in the `g.signals.forEach` loop of `pidRender`, `PCM_SYMBOLS.drawSignal(gS, type, s.a.x, s.a.y, s.b.x, s.b.y, {stroke})` can replace the dashed line. `type` would come from a new loops column (pneumatic / electric / data). The current tables do not store it.
- draw.io export/import is not affected: it uses its own shape names (`DRAWIO_SHAPE`).

## Files
| File | What |
|---|---|
| modules/scan-prep.js | image preparation, text-line mosaic OCR driver, tolerant tag parser (window.PCM_SCAN / module.exports) |
| modules/pid-symbols.js | 76 symbols + 6 signal lines (window.PCM_SYMBOLS / module.exports) |
| tools/make_scan_fixtures.py | draws the synthetic sheets and degraded copies, writes truth.json |
| tools/fonts/ | Architects Daughter font + its OFL licence (used only to draw sheet B) |
| tools/make_symbol_sheet.js | writes docs/symbol-sheet.svg |
| tests/samples/scans/ | synthetic/ (20 pictures + truth.json), real/ (2 Commons P&IDs + truth.json), SOURCES.md |
| tests/test_scan_prep.js | 56 unit tests of the parser and image steps (node, about 1 s) |
| tests/test_pid_symbols.js | 1190 symbol checks (node) |
| tests/scan_bench_chrome.js | before/after OCR measurement in headless Chrome (port 9335, takes the CPU lock) |
| tests/scan_bench_table.js | results table + run-to-run comparison |
| tests/chrome_symbols_check.js | swaps the symbols into the live page (port 9336, short) |
| tests/scan-bench/run-final1.json, run-final2.json, run-dev1.json | measurement results |
| docs/symbol-sheet.svg, docs/symbols-verify.md | contact sheet; verification list |
