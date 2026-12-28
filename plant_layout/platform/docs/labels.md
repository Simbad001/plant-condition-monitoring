# Identity labels: QR codes and RFID (28 Dec)

Module: `modules/labels.js` (browser `window.PCM_LABELS`, node `module.exports`). QR library: `lib/qrcode-generator.js`.
Tests: `tests/run_labels_tests.js` and `tests/labels_qr_check.py`.

## The story in short

- **Task:** every item in the plant gets a label that a phone or a scanner can read. The label opens that item in the planner. The items are the plant, its areas, machines, machine parts, measurement points, sensors, valves and instruments, and pipelines.
- **Problem:** a tag such as `P-101A` is not a safe key for this. Tags get renamed, a label printed today must still mean the same item in ten years, and scanners mistype letters on German keyboards.
- **Solution:** every item gets an opaque ID with a check character, for example `MC-26-7Q4K9M-T`. The ID is printed as a QR code and can also be stored on an RFID chip. The planner keeps a `labels` table that maps each ID to its item. The ID form follows a common asset-label pattern; the code is new.

## 1. Hierarchy

| Level | Prefix | Where it comes from | Hangs under |
|---|---|---|---|
| Plant | PL | the project (one per project file, key `PLANT`) | nothing |
| Area | AR | areas table, `area_id` | plant |
| Machine | MC | assets table, `tag` | its area, or the machine named in `parent_tag` (for example motor M-101A under pump P-101A) |
| Component | CP | the machine's chapter (list below), key `<tag>/<code>`, e.g. `P-101A/DEB` | its machine |
| Measurement point | MP | sensors table, `point_id` | a component of its machine (see below), else the machine |
| Sensor | SN | one per fixed measurement point, key `<point_id>/SN` | its measurement point |
| Inline item | IL | inline table, `tag` (valves, instruments) | the machine in `watches_tag`; else the upstream machine of its line (the downstream one if there is no upstream machine); else the line's area |
| Line | LN | lines table, `line_no` | the area of its upstream machine (else downstream), else the plant |

Every node has `kind`, `tag` (its key), `parent` (key of the parent node), `parent_tag`, `name`, `id`, `area` and an `order` (depth-first: area, then each machine with its parts). Lists and sheets use that order.

**Where the component list comes from.** `COMPONENTS` in `labels.js` is a short hand-written list for each of the 63 machine chapters. It was written from the failure modes in that chapter of the machine guide (the catalogue rows). For example, chapter 2.1 lists rolling bearing damage and stator winding faults, so a motor gets DE bearing, NDE bearing, stator winding and rotor. Chapter 10.1 (sensors and transmitters) has no list, because an instrument is the smallest unit. This is a simple first list, not a full parts breakdown. To change it, edit `COMPONENTS`.

**Which component a measurement point belongs to.** Each component names the sensor types fitted to it. For example, the DE bearing of a pump takes vibration, shaft probe, temperature, ultrasound and oil sample points. A point goes to the first component that takes its sensor type; if no component takes it, it stays on the machine. **This is a guess.** Each point node says how it was placed (`basis`). To decide it yourself, add a `component` column to sensors.csv with the code (for example `NDEB`); extra columns are already kept by the planner.

**Sensors.** A fixed point (vibration, temperature, pressure, flow, electrical, speed, level, analyser, force) gets a sensor label as well as a point label. The point label stays on the machine; the sensor label goes on the device, which may be replaced. A walk-route point gets only a point label, because nothing stays fitted there. Walk-route points are visual inspection, oil sample, thermography and portable ultrasound.

The example project gives: 1 plant, 4 areas, 31 machines, 79 components, 206 measurement points, 151 sensors, 15 lines and 29 inline items, 516 labels in all. The 16th line has no line number, so it gets no label until it is numbered.

## 2. ID scheme

`MC-26-7Q4K9M-T` = level prefix, year the ID was made (2 digits), 6 random characters, 1 check character.

- **Opaque.** The ID says nothing about tag, area or order. The item can be renamed or moved without changing its label.
- **Alphabet.** It has 31 characters: `0123456789ABCDEFGHJKMNPQRSTUVWX`.
  - No I, L or O, because they are confused with 1 and 0.
  - No Y or Z, because a scanner typing in US layout into a German PC swaps them.
  - No symbols, so a keyboard-mode scanner or RFID reader types the ID correctly on any layout.
  - 31 is a prime number, which the check character needs.
- **Random part.** 6 characters give 31^6 = 887 million values per level and year. A new ID is checked against all IDs in the table, so two items never share one. Bytes come from `crypto.getRandomValues`; bytes of 248 or more are dropped, so every character is equally likely.
- **Check character (weighted mod 31).**
  - The checked string is: the level value (PL = 1, AR = 2, ... LN = 8), then the 2 year digits, then the 6 random characters.
  - These 9 values get the weights 1 to 9. The check character gets weight 10. It is chosen so that the weighted sum of all 10 values is 0 modulo 31.
  - **Why it catches every single wrong character:** a wrong character changes the sum by (difference x weight). Both numbers lie between 1 and 30 and 31 is prime, so the change is never a multiple of 31. This also covers a wrong check character and a wrong level prefix (MC read as MP).
  - **Why it catches every swap of neighbours:** swapping two different neighbours a and b changes the sum by exactly (a - b), which is never 0 modulo 31.
  - The tests try every case on 320 sample IDs (75,200 wrong characters, 7,779 swaps) and find none missed.
  - The level prefix is part of the check because there are 8 prefixes; with a single prefix a check over the year and random part alone would be equally strong.
- **Parser (`parseId`).** It accepts what scanners really type:
  - an optional `URN:PCM:` prefix
  - a phone link (the ID is the last 11 characters, and the host is not checked)
  - any separators, including a garbled "-" (`ß`)
  - lower case
  - O for 0, and I or L for 1 (in the body only)

  It returns `{id, kind, prefix}`, or null if the check fails.
- **Stable.** `sync(project)` runs at set moments (see section 7):
  - It keeps every existing row and adds rows only for new items. It never renumbers.
  - Moving an item changes only its `parent_id`.
  - A deleted item's row stays in the table as an orphan, so its printed label never gets a new meaning. A scan of it says "no longer exists".
  - Renames must call the rename hooks (section 7), so that the item keeps its ID.

### Project table `labels` (new)

| Column | Unit / form | Meaning |
|---|---|---|
| id | text, e.g. `MC-26-7Q4K9M-T` | The label ID. Unique. Never changed or re-used. |
| kind | plant, area, machine, component, point, sensor, inline, line | Level of the item. |
| tag | text | The item's key: area_id, asset tag, `<tag>/<component code>`, point_id, `<point_id>/SN`, inline tag, line_no, or `PLANT`. |
| parent_id | text (an id) | ID of the parent item, refreshed by each sync. Blank for the plant. |
| rfid_uid | upper-case hex, MSB first, no separators, e.g. `E004010012345678` | UID of the paired RFID chip. Blank = not paired. |
| created | date, ISO 8601 `YYYY-MM-DD` | Day the ID was made. |

Old projects without the table still load. `normLabels(undefined)` returns an empty table, and the first sync fills it. Extra columns are kept.

## 3. QR codes

- **Content.** Two forms:
  - `urn` (the default): `URN:PCM:<ID>`, 22 characters. This is a version 2 code (25 x 25 modules) at error correction level M.
  - `link`: `<base>/id/<ID>`, which a phone camera opens directly. The base must be https and must not be localhost, a private IP, a `.local` name, or an editor or tunnel preview host. A printed label lives for years, so it must point to the published address.

  Without a valid base, the code falls back to the URN and says why. A static host can use a hash route: base `https://host/plant/#` gives `https://host/plant/#/id/<ID>`.
- **Encoder.** The encoder is [qrcode-generator](https://github.com/kazuhikoarase/qrcode-generator) 2.0.4 by Kazuhiko Arase, under the MIT licence. It comes from the npm tarball: its sha512 equals npm's `dist.integrity`, `sha512-mZSiP6RnbHl4xL2Ap5HfkjLnmxfKcPWpWe/c+5XxCuetEenqmNFf1FH/ftXPCtFG5/TDobjsjz6sSNL0Sr8Z9g==`. The file `dist/qrcode.js` is unchanged in `lib/qrcode-generator.js`. The licence, from the official GitHub repository, is in `lib/LICENSE-qrcode-generator.txt`. Both files are listed in `lib/SHA256SUMS.txt`.
- **Settings.** Byte mode, level M (about 15 % of the code can be damaged), the smallest version that fits, and text as UTF-8. The library's default keeps only the low 8 bits of each character, so `labels.js` switches it to UTF-8.
- **Output.** SVG with one black path on white and a 4-module quiet zone, with the size given in mm.

## 4. RFID

- **Choice: HF 13.56 MHz, ISO/IEC 15693 (NFC-V) or NFC Forum tags.** Reasons:
  - Phones read them: Android with Web NFC, and many readers.
  - Cheap keyboard-mode desktop readers exist.
  - The read range of a few cm means you read the item you hold the reader to, not its neighbour.
- **Machines and metal parts need on-metal tags.** These have a ferrite layer or a spacer. A plain sticker tag on steel does not read.
- **To verify for each site.** UHF (860-960 MHz, ISO 18000-63) reads from metres away. It suits walk-by inventory and large areas, but it needs other readers, and its range on metal and near liquids depends strongly on the tag and how it is mounted. Which on-metal HF or UHF tag works, the temperature and chemical rating, and the fixing (rivet, epoxy, cable tie) all depend on the site. **They are to be tested on the real surfaces before buying many.**
- **UID normalisation (`canonicalUid`).** A chip UID is stored once, as upper-case hex with no separators, most significant byte first. ISO 15693 UIDs are 8 bytes starting with E0. Android and Web NFC report them least significant byte first (`..:04:E0`), so those are turned round. For lookups, `uidCandidates` also tries the reversed byte order and the decimal number that some cheap readers type, so a chip paired with one reader opens with another.
- **Pairing (`pairRfid(project, id, uid)`).** It writes the UID into the `rfid_uid` column. It refuses:
  - an unknown ID
  - a UID that is not 4 to 16 bytes of hex
  - a chip already paired with another ID (in any byte order)
- **Writing the ID onto the chip (optional).** `writeNfcText(payload)` writes the payload as one NDEF text record with Web NFC, then reads it back. Web NFC works only in Chrome on Android over https; elsewhere the function says so and writes nothing. The chip then carries the same text as the QR code, so a phone reading the chip gets the ID even without pairing.
- **RFID programming list (`rfidCsv`).** Columns `id, kind, tag, parent, payload, rfid_uid`:
  - `parent` is the parent item's tag.
  - `payload` is the NDEF text, the same as the QR text.
  - `rfid_uid` is empty until pairing; after pairing it shows the UID.

## 5. Labels and sizes

| Stock | Used for | QR printed | Text | A4 layout |
|---|---|---|---|---|
| 50 x 25 mm | plant, areas, machines, components, lines | 21 mm square (version 2: 0.64 mm per module) | level, tag (bold), name, ID | 4 x 11 |
| 25 x 25 mm | measurement points, sensors, inline items | 16 mm square (version 2: 0.48 mm per module) | prefix + tag, name (one line), ID | 8 x 11 |

- `sheetHtml(tree, {levels, area, content, linkBase})` makes a printable HTML page. A4 has no page margin, and the sheet keeps 11 mm at the top and 5 mm at the sides. Each stock size starts on its own pages. A dotted outline shows the cut lines; it is very light on print.
- Filter by level (a list of kinds) and by area. The default is every level except the plant.
- **Print at 100 %, without "fit to page".** Die-cut sheets from different makers have different margins, so print one test page on plain paper and hold it over the label sheet first.
- Links are longer (version 3 to 5), so their modules are smaller: about 0.4 mm on the 16 mm code. Use the URN on small labels.
- For outdoor or hot places use polyester or anodised aluminium labels, not paper.

## 6. Limits

- **The component lists are a simple first list per chapter.** The point-to-component placement is a guess from the sensor type. Check both on site, and set the `component` column where it matters.
- **Lines without a line number get no label.**
- **Labels belong to one project file.** If you merge two projects, keep both labels tables: IDs from different projects do not collide, because the random part is 6 characters.
- **Deleted items keep their rows.** The table grows and is never cleaned automatically. This is on purpose.
- **The QR codes were decoded by our own decoder** from the SVG (see Tests), not by a phone camera. Before printing many, scan one printed sheet with a phone and with the site's scanner.
- **Web NFC writing was not tested on a device.** It needs Chrome on Android over https; the planner opened from a file is not https.
- **The RFID choices are not tested on real surfaces.** HF versus UHF, the on-metal tag type and the fixing must be tried on the real machines (see section 4).
- **The renameTag hook assumes the planner's rule for point ids:** point ids start with the machine tag and a "-". A point whose id does not follow that rule keeps its old key and gets a new ID after a rename.

## 7. Integration into index.html (to do; index.html was not changed)

1. **Load the scripts** after the other modules (around line 1739):

   ```html
   <script src="lib/qrcode-generator.js"></script>
   <script src="modules/labels.js"></script>
   ```

2. **Keep the table when a project loads.** In `normalizeProject(p)` (inside CORE), after the markup line, add:

   ```js
   q.labels = (typeof PCM_LABELS !== 'undefined') ? PCM_LABELS.normLabels(p.labels) : (Array.isArray(p.labels) ? p.labels : []);
   ```

   The project JSON export (`JSON.stringify(P)`) and the browser save then carry it. Optional: add `labels: ['id','kind','tag','parent_id','rfid_uid','created']` to the CSV header recognition, so that `labels.csv` can be imported too.

3. **Keep IDs on rename.**
   - In `renameTag(oldT, newT)`, as the first line: `if (window.PCM_LABELS) PCM_LABELS.renameTag(P, oldT, newT);`
   - In `renameArea(oldId, newId)`: `if (window.PCM_LABELS) PCM_LABELS.renameArea(P, oldId, newId);`
   - In the P&ID line form (line number edit, about line 3107), inside the edit: `if (old && window.PCM_LABELS) PCM_LABELS.renameLine(P, old, l.line_no);`
   - In the inline tag edit (about line 3137): `if (window.PCM_LABELS) PCM_LABELS.renameKey(P, 'inline', old, v);`
   - Area and line renames must be done by the hooks. The tests show that `renameTag` works whether it is called before or after the planner's own changes.

4. **Add a header menu "Labels (QR / RFID)"** next to Export:

   ```html
   <details class="menu" id="menuLabels"><summary>Labels (QR / RFID) &#9662;</summary><div class="drop">
     <button data-lab="sync">Create / update label IDs</button>
     <button data-lab="sheet">Label sheet to print (HTML)</button>
     <button data-lab="rfid">RFID programming list (.csv)</button>
     <button data-lab="table">labels.csv (the ID table)</button>
     <button data-lab="scan">Scan or type an ID / chip / tag...</button>
     <button data-lab="pair">Pair an RFID chip...</button>
   </div></details>
   ```

5. **Where IDs are created.** IDs are created only when the user picks one of these menu items. Each item first runs `sync`. IDs are not created on every edit, so half-drawn items do not get IDs and undo stays clean. The handler:

   ```js
   function labelsSync() { pushUndo(); const r = PCM_LABELS.sync(P); if (r.changed) changed(); else { undoStack.pop(); updUndo(); } return r; }
   $$('[data-lab]').forEach(b => b.onclick = () => {
     const k = b.dataset.lab; $('#menuLabels').open = false;
     const base = (P.name || 'plant').replace(/[^\w.-]+/g, '_').slice(0, 60);
     const r = labelsSync();                       // ensures every item has an ID
     const opt = {levels: null, area: '', content: P.settings.label_link ? 'link' : 'urn', linkBase: P.settings.label_link || ''};
     if (k === 'sync') modal('Labels', r.added.length + ' new IDs, ' + r.kept.length + ' kept, ' + r.orphans.length + ' of deleted items kept.');
     else if (k === 'sheet') download(base + '-labels.html', PCM_LABELS.sheetHtml(r, opt), 'text/html');
     else if (k === 'rfid') download(base + '-rfid.csv', PCM_LABELS.rfidCsv(r, opt), 'text/csv');
     else if (k === 'table') download(base + '-labels.csv', PCM_LABELS.labelsCsv(P), 'text/csv');
     else if (k === 'scan') openScanBox(r);
     else if (k === 'pair') openPairBox(r);
   });
   ```

   The level and area filter goes in a small form in the modal before "sheet" and "rfid": tick boxes for the 8 levels, and an area select from `P.areas`. The optional link address is stored as `P.settings.label_link`. Leave it empty for URN codes.

6. **How a scan opens an item.** A keyboard-mode scanner or RFID reader types into a text box and ends with Enter. A phone link brings the ID in the address after `#/id/`.

   ```js
   function openScanned(text) {
     const hit = PCM_LABELS.readScan(P, text);       // QR text, typed ID, link, chip UID or plain tag
     if (hit.via === 'none' || !hit.node) { modal('Scan', esc(hit.note || 'Not found.')); return; }
     let n = hit.node; const t = PCM_LABELS.build(P).byKey;
     if (n.kind === 'inline') { setView('pid'); pidSel = {type: 'inl', id: n.tag}; pidRender(); showTab('pid'); return; }
     if (n.kind === 'line') { setView('pid'); pidSel = {type: 'line', id: P.lines.findIndex(l => l.line_no === n.tag)}; pidRender(); showTab('pid'); return; }
     while (n && n.kind !== 'machine' && n.kind !== 'area') n = t.get(n.parent);   // component / point / sensor -> its machine
     if (!n) return;
     setView('layout');
     select(n.kind === 'area' ? {type: 'area', id: n.tag} : {type: 'asset', id: n.tag});
     showTab(hit.node.kind === 'point' || hit.node.kind === 'sensor' ? 'plan' : 'props');
   }
   // on load and on hash change: https://host/plant/#/id/MC-26-7Q4K9M-T
   function scanFromHash() { if (/#\/id\//.test(location.hash)) openScanned(location.hash); }
   window.addEventListener('hashchange', scanFromHash);   // and call scanFromHash() once after the project has loaded
   ```

   - `openScanBox` is a modal with one text input that has focus. On Enter it calls `openScanned(input.value)` and clears the input.
   - `openPairBox` asks for the ID (scan the QR label), then the chip (hold the reader to the chip). It calls `PCM_LABELS.pairRfid(P, id, uid)`, shows `note`, and runs `changed()` when `ok`.
   - On Android Chrome over https, an extra button can call `PCM_LABELS.writeNfcText(PCM_LABELS.payload(id))`. Show the button only when `PCM_LABELS.webNfcAvailable()` is true.

7. **README.** Add the `labels` table to "Data format", `labels.js` to "Added modules", and the two library files to "Libraries in lib/".

## 8. Tests

`node run_labels_tests.js` runs all of the checks below. `labels_qr_check.py` is started by it with `python -I`.

- **Check character:**
  - all single wrong characters (including a wrong level prefix) and all neighbour swaps on 320 sample IDs
  - all 31 x 31 neighbour pairs in the random part
- **Parser:** the scanner spellings listed in section 2, and refusal of tags, short codes and bad prefixes. Link bases: http, localhost, private IPs, preview hosts and user:password are refused; hash routes work.
- **Hierarchy on the example:**
  - all 8 levels appear
  - every node has kind, tag, parent, name and id; every parent exists; there are no loops
  - the ID prefix matches the level
  - the expected parents (motor under pump, vibration point on the DE bearing, inline items)
- **Stability:**
  - a re-run with another date and random seed changes nothing
  - after a JSON round trip, the IDs are the same
  - edits (add a machine with a point, delete a machine, rename a machine, move a machine, rename an area and a line) keep every old ID, add only the new ones and keep the deleted item's row
  - the old v1 fixture and a missing table load
- **QR decode method (independent).** No QR decoding library is available offline (no zbar, OpenCV or zxing), and Chrome on Windows has no BarcodeDetector. So `labels_qr_check.py` is a separate decoder written in Python from ISO/IEC 18004. For every printed SVG it:
  - reads the modules back from the SVG path
  - checks the finder, timing, alignment and dark-module patterns
  - checks both copies of the format bits against its own BCH table, and the version bits from version 7 up
  - removes the mask and reads the zigzag codewords
  - splits the blocks with its own level M table
  - checks every block with Reed-Solomon syndromes (all must be 0; nothing is repaired)
  - reads the byte segment and compares it with the payload

  It covers 537 codes: all 516 example labels, 20 links up to version 9, and one UTF-8 text with umlauts. Four deliberately damaged codes must be refused: one data module, one format bit, one timing module and one module near the corner. As a second method, the Python encoder segno encodes each payload with the same version and mask. Our decoder must read segno's code too, with the same message bits. The whole grids differ only in the padding: in these codes segno puts one extra 0x00 byte before the 0xEC/0x11 pad bytes, which readers ignore.
- **RFID:** UID spellings, pairing, refusal of a chip used twice, and `readScan` by URN, typed ID, link, UID (MSB, LSB, decimal), 7-byte NFC UID and plain tag. It also checks an ID from another project and a deleted item.
- **Sheet and list:** stock sizes in mm, the QR sizes, filters by level and area, the tree order, escaping, and the CSV columns, payload and the UID after pairing.
- **Library:** the hashes of `qrcode-generator.js` and its licence equal `lib/SHA256SUMS.txt`.
