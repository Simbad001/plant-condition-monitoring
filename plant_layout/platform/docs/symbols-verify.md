# P&ID symbols: what to verify against the standards

The symbols in `modules/pid-symbols.js` are **simplified**. They were drawn from widely known public descriptions of ISO 10628-2 and ISA 5.1 style drawings, not from the standards: both are paid and were not bought or downloaded. Check each group below against the standard your project uses before you rely on it. Picture of all symbols: `docs/symbol-sheet.svg`.

One line per symbol group (what to check):

- [ ] **Valves** (gate, manual, globe, ball, butterfly, check, plug, needle, 3-way, angle, relief, safety, rupture disc): body shapes, the dot/circle/rectangle that marks globe/ball/plug, the butterfly disc, the check-valve arrow direction and the relief/safety spring and lever, against ISO 10628-2 (valves) and ISA 5.1.
- [ ] **Control valves and actuators** (diaphragm, piston, electric motor, electro-hydraulic, on/off, solenoid): actuator shapes and the letters M, S, EH, against ISA 5.1 (final control element actuators).
- [ ] **Pumps** (centrifugal, positive displacement rotary and reciprocating, vacuum): the inner marks (triangle, two gears, piston, "V") and the base line, against ISO 10628-2 (pumps).
- [ ] **Compressors and fans** (centrifugal/axial, reciprocating, screw, rotary lobe blower, centrifugal and axial fan): inner marks and which way the converging lines point, against ISO 10628-2 (compressors, fans).
- [ ] **Drives** (electric motor, turbine): circle with M and the trapezoid turbine, against ISO 10628-2 (drives).
- [ ] **Vessels and tanks** (agitated vessel, vertical and horizontal vessel, dome, cone and floating roof tank, open tank, sphere): roof marks, supports and the agitator, against ISO 10628-2 (vessels, tanks).
- [ ] **Heat exchangers** (general, shell and tube, plate, air cooler, cooling tower): the tube/plate/fan marks and the cooling tower outline, against ISO 10628-2 (heat transfer equipment).
- [ ] **Columns** (tray and packed): dashed tray lines and the packing cross, against ISO 10628-2 (columns).
- [ ] **Filters and line items** (filter, Y and basket strainer, concentric and eccentric reducer, spectacle blind, blind flange, header): shapes and which side of a spectacle blind is shown filled (closed), against ISO 10628-2 (piping components).
- [ ] **Flowmeters** (orifice, venturi, magnetic, turbine, vortex, Coriolis, ultrasonic, rotameter, positive displacement): the letter codes MAG/VTX/COR/US/PD in a box are a planner convention, not standard symbols; check against ISA 5.1 (primary elements) and replace if your project uses other marks.
- [ ] **Instrument bubbles** (field, main panel, behind panel, local panel, DCS shared display, PLC, SIS, computer, interlock): bubble shapes and lines per location (ISA 5.1). The SIS symbol (diamond in a double square) is one common practice; projects differ, so check yours.
- [ ] **Signal lines** (pneumatic, electric, data link, capillary, hydraulic, process connection): line patterns, against ISA 5.1 (instrument line symbols).

Where to read or buy the standards (not downloaded): ISA 5.1 https://www.isa.org/standards-and-publications/isa-standards/isa-5-1-standards , ISO 10628-2 https://www.iso.org/standard/51841.html .
