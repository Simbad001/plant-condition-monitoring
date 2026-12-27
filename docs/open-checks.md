# Open checks

Values and standard numbers quoted from memory in the guide and the write-up. Check each one against the current edition, then tick it and correct the doc if needed. New items are added with every machine.

## Write-up (Condition monitoring of a whole plant)

- [ ] ISO 20816-1/-3 zone limits for medium machines, rigid base: 1.4 / 2.8 / 4.5 mm/s (Step 5)
- [ ] Standards table numbers and scope: ISO 17359, 13374, 20816 (replaces 10816), 13373, 18436, 55000, VDI 3832
- [ ] Cost figures (sensors, software, analyst) - get real supplier quotes

## 1.1 Centrifugal pump

- [ ] ISO 10816-7 / 20816-7 zone limits, category I, up to 200 kW: 2.5 / 4.0 / 6.6 mm/s; get category II and above 200 kW values
- [ ] Is ISO 20816-7 published, and does it replace ISO 10816-7?
- [ ] Preferred operating region about 70-120 % of BEP (ANSI/HI 9.6.3)
- [ ] NPSH margin ratios per application (ANSI/HI 9.6.1)
- [ ] Balance grade for pump impellers, often G 2.5 (ISO 21940-11)
- [ ] Standards table: API 610, ISO 13709, ISO 9906, ANSI/HI 9.6.1, 9.6.3, 9.6.4, ISO 21940-11, ISO 281

## 1.2 Positive displacement pump

- [ ] ISO 10816-6 scope (reciprocating machines above 100 kW) and values
- [ ] Acceleration-head constants C = 0.066 (triplex) and K = 1.4 (water) in ANSI/HI 6.1-6.5, and whether the formula is used unchanged in SI
- [ ] Real triplex flow ripple with connecting-rod effect, about 20-25 %
- [ ] Damper nitrogen precharge as a fraction of line pressure (maker's value)
- [ ] Standards table: API 674 = ISO 13710, API 675, API 676 = ISO 14847, ANSI/HI 3.1-3.5, 6.1-6.5, 7.1-7.8

## 1.3 Centrifugal fan and blower

- [ ] ISO 14694 BV categories and limits, BV-3 rigid: 4.5 / 7.1 / 9.0 mm/s (start-up / alarm / shut-down); flexible mount values
- [ ] Balance grade per BV category (G 6.3 assumed for the example fan)
- [ ] Rotating stall frequency range, about 0.2-0.8x running speed
- [ ] Standards table: ISO 14694, 14695, 21940-11, 5801, 13348, 10816-3 / 20816-3, 281

## 1.4 Axial fan

- [ ] CTI STD-163 limit tables per tower structure; check the ISA example 0.5 in/s alert, 0.8 in/s trip (12.7 / 20.3 mm/s) and the 6-8 s alarm delay
- [ ] ISO 14694 scope: fans below 300 kW, larger fans under ISO 10816-3
- [ ] ISO 20816-9 (gear units): edition, scope, limits
- [ ] Blade natural-frequency separation margin, about 10 % (fan maker's standard)
- [ ] AGMA 6000 series document numbers for gear unit vibration
- [ ] ISO 4406 named for oil cleanliness in the catalogue - confirm it is the right reference for gearbox oil

## 1.5 Centrifugal compressor

- [ ] API 617 shop test limit A = 25.4 sqrt(12000/N) um p-p, capped at 25.4 um
- [ ] ISO 7919-3 shaft vibration zone constants 4800 / 9000 / 13200 divided by sqrt(N) um, and which ISO 20816 part replaces it
- [ ] Oil whirl ratio 0.42-0.48x and the "above 2x first critical" whip condition (API 684)
- [ ] Surge frequency range (about 0.5 Hz to a few Hz) and anti-surge control line about 10 % from the surge line
- [ ] Babbitt pad temperature alarm about 115-120 C
- [ ] Standards table: API 617 = ISO 10439, API 672 = ISO 10442, API 670, 614, 692, 684, ASME PTC 10

## 1.6 Screw compressor

- [ ] Oil-injected discharge temperature: normal band and maker's warning/trip (about 100-110 C?) and the dew-point margin for the thermostat setting
- [ ] Separator element change value (about 0.7-1 bar pressure drop) - maker-specific
- [ ] Polytropic exponent with oil injection about 1.1-1.2 (used for the Vi example)
- [ ] ISO 20816-3 zone values for screw compressor packages (group, support class)
- [ ] Standards table: ISO 1217, 20816-3, 13373, 8573-1, 11011, 6743-3, 5388, EN 1012-1, API 619

## 1.7 Reciprocating compressor

- [ ] API 618 discharge temperature cap 150 C (300 F) for predicted discharge temperature
- [ ] API 618 rod load reversal minimum: duration (about 15 deg crank angle?) and size (about 3 % of the opposite load?)
- [ ] Rod drop alarm value and the probe-to-wear geometry factor
- [ ] Field rule: a ring leak changes both ends' p-V (looks like suction-valve leakage on both ends?)
- [ ] ISO 20816-8 zone values for reciprocating compressor systems; ISO 10816-6 scope (>100 kW)
- [ ] Standards table: API 618, ISO 13631 (replaced API 11P), ISO 20816-8, ISO 10816-6, API 670, EFRC guidelines, GMRC, ISO 1217, ISO 13373

## 1.8 Vacuum pump

- [ ] Liquid ring capacity vs seal liquid temperature: check the simple model S0 (p - pv(T)) / (p - pv(15 C)) against maker correction charts
- [ ] Cavitation margin: maker's minimum suction pressure / anti-cavitation rule (module assumes p/pv below about 2)
- [ ] Standards table: API 681, ISO 21360-1 and -2 (and whether a liquid ring part exists), HEI liquid ring performance standard, ISO 3529, ISO 20816-3, ISO 13373

## 1.9 Agitator and mixer

- [ ] Rushton turbine turbulent power number Np about 5 (and pitched blade about 1.3); turbulent above Re about 10^4
- [ ] Critical speed margin for overhung agitator shafts (running below about 70 % of first lateral critical?) and the effect of liquid on it
- [ ] Vibration limits for agitator drives below 15 kW (ISO 10816-1 / maker)
- [ ] Standards table: ISO 20816-3, ISO 10816-1, ISO 8579-2, ISO 6336, ISO 281, DIN 28131, DIN 28138, API 682, ISO 4406, ISO 13373

## 1.10 Centrifuge and separator

- [ ] Typical speed ranges: decanters 2000-4000 rpm, disc stack separators 5000-10000 rpm; differential speed range up to about 30 rpm
- [ ] Balance grade for centrifuge bowls in ISO 21940-11
- [ ] Standards table: EN 12547, ISO 21940-11, ISO 20816-3 / 10816-3, ISO 281, ISO 4406, ISO 13373

## 2.1 LV induction motor

- [ ] Broken rotor bar dB table (54 / 48 / 42 / 36 dB) and minimum load for MCSA (about 50 %)
- [ ] Current unbalance 6-10x voltage unbalance; NEMA MG 1 extra temperature rise 2 x (unbalance %)^2 and derating curve; IEC 60034-1 voltage unbalance limit
- [ ] Insulation life halves per 10 K (Arrhenius rule) and insulation class temperatures 130/155/180 C
- [ ] IEEE 43: 500 V test below 1 kV, PI >= 2.0 for class B/F/H, IR1min >= 5 MOhm below 1 kV, correction to 40 C (halves per 10 C)
- [ ] Share of motor failures from bearings (often quoted ~40-50 %)
- [ ] Standards table: IEC 60034-1, -14, -18, -25, -30-1, ISO 20816-3, ISO 20958, IEEE 43, IEEE 1415, NEMA MG 1, NFPA 70B, ISO 13373

## 2.2 MV motor

- [ ] PD trend rule: Qm doubling in about 6 months = fast deterioration; 80 pF coupling capacitors; supplier database percentiles
- [ ] Rotor heat per no-load start = kinetic energy at full speed; starts limit 2 cold / 1 hot
- [ ] IEEE 43 for 5-12 kV windings: 2.5-5 kV test voltage, IR1min >= 100 MOhm (form-wound after 1970), PI >= 2
- [ ] RTD alarm margins vs insulation class; rolling vs sleeve bearing size boundary (~1 MW is my example)
- [ ] Standards table: API 541, API 547, IEC 60034-27-1/-27-2, IEEE 1434, IEEE 43, IEEE 286, IEC 60894, IEEE 95, IEC 60034-1/-11/-14, ISO 20816 shaft parts, API 670, IEEE 1415

## 2.3 Synchronous and PM motor

- [ ] Flux probe: weak-pole percentage vs share of shorted turns; load dependence
- [ ] Brushless exciter diode-failure ripple signature (orders of exciter frequency)
- [ ] Rotor earth-fault relay alarm setting (tens of kohm?)
- [ ] NdFeB reversible remanence coefficient about -0.1 %/K
- [ ] Standards table: API 546, IEEE 115, IEEE 43, IEC 60034-1/-14/-25/-27-2, IEEE 1434, ISO 20816

## 2.4 DC motor

- [ ] Commutator runout and bar-to-bar limits (a few hundredths of a mm?) from maker / brush supplier
- [ ] Brush wear at low current density (film breakdown) and typical wear rates
- [ ] Sparking grading scale used on site
- [ ] Standards table: IEC 60034-1, IEC 60034-14 (DC included?), IEEE 113, NEMA MG 1, IEEE 43, ISO 20816-3

## 2.5 Steam turbine

- [ ] Steam table values used: 40 bar/400 C h=3214.5, s=6.7714; 4 bar sat hf=604.66, hfg=2133.4, sf=1.7765, sfg=5.1191; 4 bar 150/200 C h=2752.8/2860.9
- [ ] Slow-roll start permissive (ratio to normal runout) and casing top-bottom difference trip values (ASME TDP-1)
- [ ] First-stage pressure proportional to flow (choked nozzles) as a fouling/erosion indicator
- [ ] Standards table: API 611, API 612, API 670, API 614, ISO 20816-2, ASME TDP-1, ASME PTC 6, IEC 60953, ASTM D7843, ISO 4406

## 2.6 Gas turbine

- [ ] Correction formulas (corrected flow m*sqrt(theta)/delta, speed N/sqrt(theta)) and ISO reference conditions 15 C / 101.325 kPa (ISO 3977-2)
- [ ] Exhaust spread limits and swirl charts (maker-specific); EOH formula and start/trip factors
- [ ] ISO 20816-4 zone values for gas turbines
- [ ] Standards table: API 616, ISO 3977, ISO 2314, ASME PTC 22, ISO 20816-4, API 670, API 614, ISO 4406

## 2.7 Diesel and gas engine

- [ ] Exhaust temperature deviation alarm values (50-100 K?) and typical cylinder scatter
- [ ] Oil analysis limits: wear metals, glycol / Na / K, fuel dilution, sampling interval 250-500 h
- [ ] Oil mist detection requirement thresholds (IACS UR M10, engine size)
- [ ] Standards table: ISO 3046, ISO 8528, ISO 10816-6 / ISO 20816 successor, CIMAC recommendations, IACS UR M10, ISO 4406

## 2.8 Hydraulic motor

- [ ] Case drain limits: normal share of supply flow (about 1-5 %?) and the "replace at x2" rule of thumb, per maker
- [ ] Maximum case pressure for standard shaft seals (about 2 bar?) and minimum boost pressure
- [ ] Water saturation in ISO VG 46 mineral oil (about 200-300 ppm at 40 C?) and the oil sampling interval
- [ ] Standards table: ISO 4409 (current edition), ISO 4391, ISO 4413, ISO 4406, ISO 11171 / 11500

## 3.1 Rolling-element bearing

- [ ] 6205 geometry (9 balls, 7.94 / 39.04 mm) and C = 14.8 kN against the maker's catalogue
- [ ] Grease life rule (halves per 15 K above ~70 C) per grease maker
- [ ] ISO 20816-3 zones for the bearing's machine group; ISO 13373-3 and ISO 15243 current editions
- [ ] Ultrasound standard ISO 29821 and the ultrasonic greasing practice

## 3.2 Plain (journal) bearing

- [ ] Babbitt temperature alarm/trip values (~115 / 125-130 C for tin babbitt) per API 670 practice and maker
- [ ] VG 32 viscosity at 50 C (0.018 Pa.s?) and typical unit load range 1-3 MPa
- [ ] Shaft vibration limit as a share of clearance; ISO 20816-2 zones (replaces ISO 7919)
- [ ] Standards table: ISO 7902, ISO 12129, ISO 4378, API 614 / 670, ASTM D7843 (varnish MPC)

## 3.3 Parallel-shaft gearbox

- [ ] ISO 20816-9 acceptance grades for the example unit (30 kW, 1500 rpm)
- [ ] Sideband energy guidance per gear quality (Simbad 20/30/50/70 %) against DIN 3962 / ISO 1328-1 or literature
- [ ] ISO 8579-2 status and AGMA 6000 relation to ISO 20816-9
- [ ] Standards table: ISO 6336 parts, ISO 1328-1, ISO 10825-1:2022

## 3.4 Planetary gearbox

- [ ] Planetary frequency formulas (sun / planet / ring fault, planet pass) against a textbook source (e.g. McFadden & Smith 1985, Lei et al. review)
- [ ] ISO 20816-21:2025 and VDI 3834-1:2015 limits for wind turbine gearboxes; ISO 81400-4 status
- [ ] ISO 6336 load sharing factor K-gamma typical values for 3 planets

## 3.5 Worm gearbox

- [ ] Friction coefficient 0.025 (bronze/steel, synthetic, ~4 m/s) from ISO/TS 14521 or DIN 3996 chart
- [ ] Maximum oil temperature (mineral vs PAG/PAO) and copper-in-oil limits for bronze wheels (maker / lab)
- [ ] ISO 14521:2026 vs ISO/TS 14521:2020 status; ISO 20816-9 scope for worm units

## 3.6 Coupling

- [ ] Alignment tolerance table (offset and angle per speed, e.g. 1500 rpm) from a maker or ANSI/ASA S2.75
- [ ] Phase bands for misalignment vs unbalance (180 deg +- 30-45 deg) in VDI 3839-2 / ISO 13373-3
- [ ] API 671 and ISO 14691 current editions; ISO 21940-32 key convention

## 3.7 Belt drive

- [ ] V-belt mass per metre m' (example 0.12 kg/m for SPA) and maker installation tension / span frequency tables
- [ ] Effective friction coefficient in a 38-40 deg groove (example mu' = 0.5) and tension ratio limit
- [ ] ISO 4184 / ISO 9608 / DIN 2215 / DIN 7753 belt sections and current editions; slip limit (example 2-3 %) from a maker
- [ ] Pulley alignment tolerance (angle 0.25-0.5 deg, offset) from a maker or VDI 3839

## 3.8 Chain drive

- [ ] Chain wear limit: 3 % elongation and the 200/z2 % rule for large sprockets (maker, e.g. Renold / iwis / Tsubaki)
- [ ] Recommended sag (example 2 % of centre distance) and maximum before the chain jumps
- [ ] 16B-1 minimum breaking strength (example 60 kN) and ISO 606 current edition; ISO 10823 status
- [ ] Sprocket alignment tolerance (offset and angle) from a maker

## 3.9 Machine tool spindle

- [ ] 7014 hybrid bearing geometry (example Z 20, Dw 12.7 mm, Dm 90 mm, 15 deg) from the maker catalogue
- [ ] n x dm limit for oil-air lubrication (example 1.5-2 million) and front bearing temperature limits
- [ ] HSK-A63 drawbar clamping force (example 25 kN) and runout acceptance (example 2-5 um) - ISO 12164-1 / maker
- [ ] ISO 16084 balance grade for toolholders and ISO 230-7 / 230-3 / 230-8 current editions

## 4.1 Shell-and-tube heat exchanger

- [ ] LMTD correction factor F for 1-2 exchanger at these temperatures (example 0.9) from TEMA / VDI Heat Atlas chart
- [ ] Typical U oil-water (example 300-700 W/m2K) and TEMA fouling resistances for cooling water and lube oil
- [ ] Oil-in-water alarm level (example +10 ppm) - site discharge permit / maker
- [ ] TEMA edition (10th, 2019?) and API 660 current edition

## 4.2 Plate heat exchanger

- [ ] Typical U water-water for gasketed plates (example 3000-6000 W/m2K) and plate pitch for tightening dimension (example 3.0 mm)
- [ ] Gasket temperature limits (EPDM about 150 degC, NBR about 110 degC - verify) and maker gasket life
- [ ] EN 1148 status (plate heat exchangers - testing) and any ISO equivalent; plate material chloride limits
- [ ] Pressure-drop exponent for plate units (example flow^1.8-2.0) for the dp normalisation

## 4.3 Air cooler (fin-fan)

- [ ] Fan tip speed limit (example about 61 m/s) and vibration switch requirement - API 661 / ISO 13706
- [ ] LMTD correction factor for crossflow bundles (example F 0.95) and typical air-side fouling resistance
- [ ] Fan vibration limits for low-speed fin-fan fans - ISO 14694 categories
- [ ] API 661 / ISO 13706 current editions

## 4.4 Cooling tower

- [ ] 42. BImSchV: Legionella values CONFIRMED from the law text (Anlage 1: evaporative cooling 100 / 1 000 / 10 000 CFU per 100 mL; cooling towers 500 / 5 000 / 50 000). Still open: the colony-count rise rule in para. 5, the testing intervals, and the VDI 2047-2 draft 2026 status
- [ ] Evaporation share of heat (example: all heat by evaporation = upper bound; typical 75-90 %) and drift rate target (example 0.001 %)
- [ ] CTI ATC-105 test tolerance (capability) and typical KaV/L for film fill (example 1.5 at L/G 1.2)
- [ ] Conductivity control band (example +-10 %) and cycles-of-concentration limits for the site water

## 4.5 Boiler

- [ ] Steam table values at 13 bar abs (hg 2786 kJ/kg, Tsat 191.6 degC) and hf at 105 degC (440.2 kJ/kg) - IAPWS-IF97
- [ ] Siegert constants for natural gas (A2 0.66, B 0.009) - 1. BImSchV Anlage; whether the same method applies to a 7 MW boiler under the 44. BImSchV
- [ ] EN 12953-10 feedwater and boiler water limits (hardness, conductivity, O2) for this pressure
- [ ] 44. BImSchV (law text downloaded): gas firing with public-supply gas CO 80 mg/m3 and NOx 0.10 g/m3 found - confirm whether para. 13 or 14 applies below 10 MW, the O2 reference (3 %?), and that para. 17 stack loss max 9 % covers this boiler (BetrSichV boiler intervals 1 / 3 / 9 years confirmed, see 5.1)

## 4.6 Furnace and fired heater

- [ ] Coke thermal conductivity (example 1 W/mK) and typical radiant flux (example 35 kW/m2) - API 530 / literature
- [ ] Larson-Miller constant and creep curves for 9Cr-1Mo (example C = 20, 650 degC for 100 000 h) - API 530 data
- [ ] Normal arch draft (example -25 Pa) and tube diameter growth limit (example 2 %) - API 560 / API 573
- [ ] ISO 13705 / API 560 current editions; API 535, API 556 status

## 5.1 Pressure vessel

- [ ] Design stress f for P265GH at 150 degC (example 140 MPa) and EN 13445-3 cylinder formula with weld joint factor
- [ ] PED test pressure rule max(1.25 PS fT/f, 1.43 PS). BetrSichV intervals CONFIRMED from the law text (Anhang 2 Abschnitt 4, 5.8 Tabelle 1, approved body): pressure vessels external 2 / internal 5 / strength test 10 years; steam boilers 1 / 3 / 9; competent person max 10 years (strength test up to 15, 5.9). Still open: which category table (Nr. 6 Tabelle 3-6) applies to the example vessel
- [ ] Inspection interval rule (example: lesser of half remaining life or 10 years - API 510) and its German equivalent
- [ ] CUI temperature range for carbon steel (example 50-175 degC) - API 583 / NACE SP0198; EN 13554 for acoustic emission

## 5.2 Storage tank
- [ ] API 653 shell minimum t = 4.9 D (H - 0.3) G / (S E) (SI form) and the allowable stress S = 160 MPa used in the example (API 653 Table 4.1 for the actual steel)
- [ ] API 653 floor: minimum remaining bottom thickness 2.5 mm (no leak barrier) / 1.27 mm (with barrier) at the next inspection, and the 20-year internal inspection cap
- [ ] Leak detection numbers: radar gauge accuracy about 1 mm, gasoline expansion 0.00095 per K (1 K = 13 mm in 14 m), static-hold leak limit 40 L/h (example) - check against the statistical leak detection supplier / EN 13160
- [ ] AwSV CONFIRMED from the law text: above-ground plants class C and D - expert inspection every 5 years (Anlage 5, outside protected zones). Still open: hazard class of the example tank (gasoline WGK 3, 4400 m3 -> class D?) and the shorter intervals inside protected zones (Anlage 6)
- [ ] Overfill: API 2350 alarm categories and response time; vent sizing ISO 28300 (filling 500 m3/h + thermal breathing); EN 15856 AE floor test limits (+6 dB here is an example only)

## 5.3 Column and reactor
- [ ] Souders-Brown flooding: C_SB = 0.08 m/s for 0.6 m tray spacing (Fair chart, example) and the net area 88 % of the column area
- [ ] Activation energy 80 kJ/mol (example) and the end-of-run inlet temperature (330 C example) - licensor data for the real catalyst
- [ ] Semenov runaway margin UA / (dQgen/dT) and the design margin of 2 used here - check against a reaction calorimetry / HAZOP basis
- [ ] Column limits (dp fluctuation +6 dB, normalised dp +-20 %, impurity x2) and reactor limits (+5 K, bed dp +30 %, radial +8 K) - example values from practice
- [ ] Standards table: EN 13445 / API 510 for the shell, ISO 4126 for relief, IEC 61511 for the reactor trips; Kister "Distillation Troubleshooting" as the column reference (book)

## 5.4 Filter and strainer
- [ ] ISO VG 46 viscosity at 20 C (about 135 mm2/s?) used for the cold-start dp example (0.3 bar -> 0.88 bar), and laminar dp proportional to flow x viscosity for oil elements
- [ ] Terminal dp 1.5 bar, indicator/bypass 2.0 / 2.5 bar (example maker values) and API 614 duplex filter dp alarm practice
- [ ] ISO 4406:2021 code table (code 16 = more than 320 to 640 particles per mL) and the target cleanliness for a turbine lube system (example 17/15/12)
- [ ] ISO 16889:2022 beta ratio meaning (beta 1000 = 99.9 %) and the particle-counter calibration standard ISO 11171
- [ ] Filter limits (dp +30 %, step 15 %/h, ISO code +2, residual dp +20 %, dp fluctuation -6 dB) - example values from practice

## 6.1 Process piping
- [ ] ASME B31.3 thickness t = PD / (2(SEW + PY)) with S = 138 MPa (A106 Gr B at 200 C?), Y = 0.4, mill tolerance 12.5 %; EN 13480-3 equivalent
- [ ] API 570 inspection interval: half remaining life, capped by piping class (class 1: 5 y, class 2 and 3: 10 y?); BetrSichV Tabelle 1 for Rohrleitungen (external 5 y, strength test 5 y - read from the law text, check the Nr. 6 table that applies)
- [ ] Joukowsky surge with wave speed 1200 m/s for water in steel pipe (depends on wall and fluid) and critical closing time 2L/a
- [ ] API RP 14E erosional velocity Ve = 122/sqrt(rho) (SI, C = 100) - note it is for multiphase production lines and is debated
- [ ] Energy Institute AVIFF guideline vibration screening levels for small-bore connections (+6 dB here is an example only)

## 6.2 Control valve
- [ ] Kv sizing Kv = Q / sqrt(dp / (rho/1000)) and Cv = 1.156 Kv; choked dp = FL^2 (p1 - FF pv) with FF = 0.96 - 0.28 sqrt(pv/pc) (IEC 60534-2-1) and FL 0.9 for the example globe
- [ ] Cavitation index sigma = (p1 - pv)/(p1 - p2) and onset about 1.5-2 for globe valves (maker data)
- [ ] Seat leakage classes IEC 60534-4 / FCI 70-2 (class IV = 0.01 % of rated capacity)
- [x] TA Luft 2021 5.2.6.4 CONFIRMED from the official text: valves from 1 Dec 2025 should meet stem leakage LB (<= 1e-4 mg/(s m)) up to 40 bar and 200 C, LC (<= 1e-2) above 200 C or above 40 bar; bellows + safety packing meets LB; proof per DIN EN ISO 15848-1 (2015)
- [ ] Type limits (butterfly lost motion 0.8 %, ball torque +3 dB, diaphragm leak port 50 ppm, electric motor current +3 dB) and base limits (stiction 0.5 %, air +50 %, deviation 1 %, closed flow 0.3 %, Kv +10 %, noise +6 dB) - example values
- [ ] 6.1 pipe types: CP criterion -850 mV CSE (ISO 15589-1), stainless SCC temperature range (above about 50-60 C?), plastic strain limit, NACE MR0175/ISO 15156 scope

## Family 1 types (retrofit 26 Dec)
- [ ] All type-specific limits are examples (alert = 4 x healthy scatter): thrust pad +8 K, motor-top +6 dB, leak-off +30 %, mag-drive shell +10 K, canned rotor position +0.2 mm, slurry head -5 %, diaphragm leak +0.5 bar, volumetric efficiency -5 %, timing gear +6 dB, damper +10 %, pitch 1 deg, belt slip 2 %, gas seal vent +50 %, intercooler +5 K, motor current +10 %, exhaust back pressure +30 %, motive steam -5 %, magnetic slip 2 %, sludge space +20 %
- [ ] Standards per type: API 685 (sealless pumps), API 675/676 (PD pumps), API 692 (dry gas seals), API 672 (packaged integrally geared air compressors), HEI ejector standards, ISO 20816 part for vertical pumps
- [ ] 1.2 change: cavitation/knock e3/e6 threshold lowered from 0.15 to 0.10 (simulator sweep, done twice) - check on real reciprocating pump data before trusting
- [ ] 2.1 change: overlap zone - voltage under 1 %, current unbalance over 3 %, residual over 2 % and at least the voltage-explained part -> "unclear: measure terminal voltage and run insulation test" (sweep done twice: 0 wrong, 3-6 unclear per 150). Check the K = 7 current/voltage unbalance factor on the real motor
- [ ] 2.7 change: misfire cylinder taken from lowest peak pressure instead of coldest exhaust (sweep done twice: 38-40/40 vs 25-34/40 at severity 0.15-0.2); injector cylinder stays on hottest exhaust (better there). Engines without cylinder pressure sensors: exhaust + cylinder cut-out test
- [ ] 1.9 change: blade-loss power gate (with 1x up) lowered from -4.5 % to -3.0 % (simulator sweep, done twice: no unbalance below -3 %) - check against real agitator power scatter (1 % assumed)

## Families 2-5 types (prepared 26 Dec, checks run one family at a time)
- [ ] Family 2 type limits (examples, alert = 4 x scatter): VFD bearing discharge +6 dB, slip ring +10 K, Ex surface +5 K (vs temperature class), submersible insulation -50 %, MV cooler leak, Ex p purge -20 %, PM encoder 2 deg, chopper ripple +6 dB, condenser +10 mbar, trip time +20 %, chip detector, recuperator +10 K, spark plug voltage +15 %, cam ring +6 dB
- [ ] Family 2 standards per type: IEC 60034-25 / -17 (VFD motors, bearing currents), IEC 60079 series (Ex motors), API 670 (chip detectors, trips), API 612 / 611 (steam turbines), ISO 3977 (gas turbines)
- [ ] Family 3 type limits: AE +6 dB (roller skidding, slow-speed bearings), end play 0.05 mm, pad spread +8 K, thrust position 0.1 mm, girth gear face spread +8 K, particle count +50 %, disc pack / gear coupling axial +6 dB, fluid coupling slip +20 %, timing belt +6 dB, conveyor chain pull +15 %, hydrostatic pressure -10 %
- [ ] Family 4 type limits: kettle level -10 %, condenser air flow +50 % (HEI condenser standard), drive temperature +10 K, pitch 1 deg, coil / dry cooler approach +2 K, drum level +30 mm, HRSG pinch +5 K, thermal oil flash point -10 % (DIN 4754), electrode current -10 %, reformer creep +0.5 % diameter (API 579 Part 10), TLE +10 K
- [ ] Family 5 type limits: SCC / HTHA UT indications +6 dB (API 941 Nelson curves), liner leak detector, quick-opening closure interlock (EN 13445-5 / DGUV), external floating roof tilt 50 mm, LNG stratification 2 kg/m3 (EN 1473), interstitial monitor (EN 13160), jacket U -15 %, defluidisation -10 %, bag filter triboelectric +6 dB, RO normalised permeate -10 % (ASTM D4516)

## Later task: align the machine modules with Simbad

- [ ] Switch every module to Simbad's rules: dB change from a median/MAD baseline (+3 dB somewhat worse, +6 dB clearly worse), kurtosis x2 for impulsive faults, birth-run rule for bearing lines, shaft-speed guard, health score anchors
- [ ] Re-test bearing and gear parts on real data (NASA IMS, Ottawa, Hou, MCC5-THU) instead of simulated signals only
- [ ] Simbad change proposal (from 3.1, 26 Dec): count 2xBSF as the ball fundamental when 1x BSF is absent. Simulator: ball 0/30 -> 27/30, but the simulator puts strikes at 2xBSF only. Prove on CWRU ball records (and the 2 Dec ball misses) before changing Simbad-Local.
- [ ] Simbad change proposal (from 3.2, 26 Dec): add a rub check at exactly 0.5x (+-1 %) next to the oil-whirl band 0.38-0.48x; today a 0.5x line is not named at all.
- [ ] Gear candidate to test (from 3.3, 26 Dec): NA4 trend against the gearbox's own start (followed the DST HUMS planet crack) for single broken/chipped teeth; FM4 yellow at x2 in the guide module.
- [ ] Simbad planetary proposals (from 3.4, 26 Dec): (1) ring fault = planet pass (N x carrier) in planetary.ts - healthy stages can be flagged; (2) add birth-run/baseline rule to planetary lines; (3) look for sun/planet lines in the demodulated mesh band. Test on NREL GRC planetary + DST HUMS.
- [ ] Phase rules candidate (from 3.6, 26 Dec): test misalignment vs unbalance by phase across the coupling on data with 2 sensors + tachometer (MaFaulDa has a tachometer and two bearing accelerometers - check it supports this).
- [ ] Holder number blind spots (from 3.9, 26 Dec, simulator only): the Simbad holder number (largest velocity or HF rise vs birth certificate, +6 dB) caught bearing 19/40 and lubrication 29/40 but unbalance, clamping, crash and chatter 0/40 each - these change one line or a non-vibration value. Proposal: keep the holder number, add line checks beside it (1x, bearing lines in the envelope, non-synchronous peak) and record runout/clamping force at the stand. Test on stand data before any change (m3_9_holder_rule_check.txt).

## Editions checked online (26 Dec) - see standards-index.md
- [x] ISO 13373-3:2015 current; ISO 17359:2018 current; ISO 13379-1:2025 (ed. 2) and ISO 13381-1:2025 (ed. 3) replace older editions; ISO 20816-9:2020 current; VDI 3832:2013-04 current; VDI 3839-2:2013-01 current. Chapters that cite "ISO 13381-1" or "ISO 13379-1" mean the 2025 editions.
- [ ] VDI 3839 Blatt 1 status ("Ü" mark) and Blatt 8 date

## Family 3 types (26 Dec)
- [ ] 3.4 planetary: carrier-sideband alert at 4x healthy gives about 1 healthy false alarm per 300 readings in the model; check against field data or maker guidance (AGMA 6006 / IEC 61400-4 for wind gearboxes) before fixing the alert.
- [ ] Plant model vs Simbad real data: gear tooth, misalignment, unbalance, looseness and belt results are far better in the model than on real data; confirm detection claims for these with field cases before using automatic names.

## 6.3 On/off and isolation valve (27 Dec)
- [ ] ISO 5208 / EN 12266-1 seat leakage rates: rate D = 0.1 mm3/s x DN for liquid (DN150 -> 15 mm3/s) - check the table in the current edition.
- [ ] Partial-stroke test coverage 60 % and lambda_DU 2e-6 /h are example values - use maker / exida data for the real valve and actuator.
- [ ] IEC 61511 PFDavg formula 1oo1 = lambda_DU x T / 2 with PST split - confirm against IEC 61508-6 and VDI/VDE 2180.
- [ ] Gate valve cavity: water about 4.6 bar per K pressure rise (rigid body) - check against API 6D / maker cavity relief guidance.
- [ ] TA Luft 5.2.6.4 stem leakage applies to on/off valves in organic service the same way as control valves - confirm scope.
- [ ] Check valve standards API 594 and EN 12334 named for flutter/slam - confirm they cover in-service checks or only design.

## 6.4 Safety relief valve (27 Dec)
- [ ] API 520 Part 1 gas sizing (SI): A = W/(C Kd P1 Kb Kc) sqrt(T Z/M), C = 0.03948 sqrt(k (2/(k+1))^((k+1)/(k-1))) - check constants against the current edition.
- [ ] API 526 orifice areas (K = 1186 mm2) - confirm table values.
- [ ] Inlet pressure loss max 3 % of set and built-up back pressure max 10 % of set for conventional valves (API 520 Part 2) - confirm wording and current edition.
- [ ] Set-pressure tolerance +/-3 % (ISO 4126-1, ASME VIII) and operating margin 90 % of set - confirm.
- [ ] API 527 seat tightness (bubbles per minute at 90 % of set by orifice size) - confirm values.
- [ ] Model assumption: on a conventional valve 40 % of the discharge back pressure rise adds to the opening pressure (superimposed part) - real share depends on the system; check with API 520 Part 1 guidance.
- [ ] German test intervals for safety valves (BetrSichV Anhang 2 Abschnitt 4, AD 2000-A2) - confirm intervals.

## 6.5 Steam trap (27 Dec)
- [ ] Steam loss of a failed-open trap: taken from the US DOE Steam Tip Sheet 1 table (Boiler Efficiency Institute, Cd 0.72), scaled by orifice area and absolute pressure; that table runs 1.21 x Napier (24.24 x P psia x D^2) - check why the two differ before quoting either.
- [ ] Steam price 35 EUR/t and 8000 h/yr are example values - use the site figures.
- [ ] Thermodynamic traps need low back pressure (maker limit, often about 80 % of inlet quoted) - confirm per maker.
- [ ] ISO 6552 (terms) and ISO 7841 (steam loss determination) titles and status - confirm.
- [x] Failed share of an unmaintained trap fleet: US DOE Steam Tip Sheet 1 says 15-30 % after 3-5 years without maintenance (official, downloaded).

## 6.6 Compressed-air network (27 Dec)
- [ ] Leak flow: choked orifice formula with Cd 0.65 gives 0.43 m3/min for 3 mm at 7 barg; US DOE Tip Sheet 3 table gives 0.39 (sharp, x0.61) to 0.63 (rounded, x0.97) - consistent; confirm which Cd suits real leaks.
- [ ] About 7 % compressor energy per bar of pressure - confirm with a source.
- [ ] ISO 8573-1 class limits (oil class 1 = 0.01 mg/m3; dew point classes) - confirm table.
- [ ] EN 12021 breathing air CO limit - confirm value and edition.
- [ ] Specific power 6.5 kW per m3/min at 7 bar and electricity 0.20 EUR/kWh are example values.
- [ ] ISO 11011 (energy assessment), ISO 7183 (dryers), ISO 1217 (compressor performance test) titles and status - confirm.

## 7.1 Belt conveyor (27 Dec)
- [ ] DIN 22101 main resistance F_H = C f L g (m'R + (2 m'G + m'L) cos delta): coefficient C = 1.2 for 500 m and friction factor f = 0.020 are example values - confirm from DIN 22101 tables.
- [ ] Lagging friction mu 0.35 dry / 0.25 wet - confirm with DIN 22101 or lagging maker.
- [ ] DIN 22129-4 (steel cord belt inspection), ISO 15236, ISO 1537, EN 620 - confirm numbers, titles and editions.
- [ ] Underground belt road CO monitoring rules (e.g. German mining rules) - confirm if a mine is in scope.

## 7.2 Screw conveyor (27 Dec)
- [ ] DIN 15262 power P = Q (lambda L + H) / 367 + D L / 20 with material factor lambda = 2.5 (example) - confirm formula form and lambda for the material.
- [ ] Fill degree 30 % for this material class (CEMA 350 / DIN 15262 tables) - confirm.
- [ ] EN 618 applies to screw conveyors and bucket elevators (DGUV 208-018 says so) - confirm current edition.

## 7.3 Bucket elevator (27 Dec)
- [ ] Boot scooping (digging) allowance +15 % on lifting power (example) - confirm with DIN 15201 / CEMA / maker method.
- [ ] Centrifugal discharge check: pole distance g/omega^2 inside the head pulley radius - confirm the rule and bucket centre radius with the maker.
- [ ] Speed switch alarm at 10 % underspeed (example; OSHA 1910.272 (q)(5) requires shut-down by 20 %) - confirm the setting used in German / ATEX practice (TRGS 727, VDI 2263, EN ISO 80079-36).
- [ ] Belt conductivity: OSHA says at most 300 megohm surface resistance - confirm the EU equivalent (ISO 284 / TRGS 727).
- [x] OSHA 29 CFR 1910.272 (q): motion detection, belt alignment alarm, inside-bearing monitoring, no jogging - read in the official eCFR text 27 Dec.

## 7.4 Overhead crane and hoist (27 Dec)
- [ ] ISO 4308-1 rope safety factor Zp 4.5 for group M5 and rope factor k 0.356 (6x36 IWRC, 1960 N/mm2) - confirm with the standard and rope maker data.
- [ ] Safe working period: M5 (FEM 2m) about 1600 full-load hours (12,500 h x km 0.125) - confirm with FEM 9.755 / ISO 12482 and the hoist maker.
- [ ] Hook opening discard limit (DIN 15405 / maker; often 5-10 %) - confirm.
- [ ] Brake stopping-distance example (0.2 s reaction, 1 m/s2 deceleration -> 36 mm) and the brake test method in EN 14492-2 - confirm.
- [ ] ISO 4309 broken-wire and diameter discard numbers for the chosen rope class - confirm (not given in the module, only the rule).
- [ ] DGUV Vorschrift 52 copy is the 2000 version - confirm no newer edition; check DGUV Vorschrift 54 (hoists) applies.

## 7.5 Industrial robot - arm and inspection robot (27 Dec)
- [ ] RV reducer life formula L = K (N0/Nm) (T0/Tm)^(10/3) with K 6000 h, T0 1000 Nm, N0 15 rpm (example) - confirm with the reducer maker catalogue.
- [ ] Robot brake test method and holding-torque limit (ISO 10218-1:2025 and maker) - confirm.
- [ ] Repeatability test method (ISO 9283) and the 0.025 mm example alert - confirm against the robot's rated repeatability.
- [ ] Cobot force limits depend on torque sensors (ISO/TS 15066, now partly in ISO 10218-2:2025) - confirm the current reference.
- [ ] Inspection robot thermal check against a black body (ISO 18434-1) and gas bump test (EN 60079-29-2) - confirm the methods and intervals.
- [ ] Safety standard for the inspection robot moving among people (ISO 3691-4 / IEC 63327 / maker) - confirm which applies.
- [ ] DGUV Information 209-074 is the 2015 edition - check for a newer one.

## 7.6 Forklift and AGV (27 Dec)
- [ ] Load-centre derating Q = Qrated (c0 + a)/(c + a) with a = 400 mm (example) - confirm against the truck's capacity plate (ISO 3691-1 / maker).
- [ ] Fork withdrawal at 10 % heel wear (ISO 5057) - confirm current edition.
- [ ] Lift-chain discard at about 2-3 % elongation (ISO 4347 / maker) - confirm.
- [ ] Brake test method and limits for industrial trucks (ISO 3691-1, maker) - confirm; example 1.5 m/s2 and 0.5 s reaction.
- [ ] Traction energy use 4 kWh/h (example; VDI 2198 test cycle gives the real figure) - confirm with the maker datasheet.
- [ ] DGUV Vorschrift 68 copy is the 1997 version - confirm no newer edition; DGUV G 308-003 (inspection) title and edition.

# Family 8: Production machines

## 8.1 CNC machine tool (27 Dec)
- [ ] Specific cutting force kc 2000 N/mm2 for steel at this chip thickness (example) - confirm with kc1.1 and mc tables (tool maker / VDI 3206 style data).
- [ ] Taylor exponent n 0.25 for carbide in steel (example) - confirm with ISO 3685 / ISO 8688 test data or tool maker.
- [ ] Thermal growth example uses alpha 11.5e-6 1/K for steel - confirm the spindle material; test method ISO 230-3.
- [ ] Balance grade G2.5 for tool holders at 12000 rpm (ISO 21940-11 / ISO 16084) - confirm which grade the holder maker states.
- [ ] Coolant limits (nitrite 20 mg/l from DGUV R 109-003 / TRGS 611; check intervals) - confirm current TRGS 611 edition.
- [ ] ISO 10791 / ISO 13041 / ISO 230 part numbers for 5-7 axis and mill-turn checks (ISO 10791-6, ISO 230-7) - confirm.

## 8.2 Press (27 Dec)
- [x] Safety distance S = v (T + t2) + C with v 2.0 m/s, 1.6 m/s and minimum 500 mm above 500 mm, C 0 for d <= 14 mm - read in DGUV Information 209-030 Annex 7 (27 Dec).
- [ ] Blanking force F = L t tau with tau = 0.8 Rm (example) - confirm the shear factor for the material (VDI 3368 / die maker).
- [ ] Stopping-time test method and interval for mechanical, hydraulic and servo presses (EN ISO 16092-1/-2/-3, DGUV I 209-030) - confirm.
- [ ] Flywheel energy example (I 50 kg m2, 300 rpm, 10 % slowdown) - confirm with the press maker data.

## 8.3 Injection moulding machine (27 Dec)
- [ ] Clamp force = projected area x cavity pressure x 1.2 with 40 MPa average cavity pressure (example) - confirm the pressure for the material and flow length (maker / material data).
- [ ] Cooling-time formula t = s^2/(pi^2 a) ln(8/pi^2 (Tm - Tw)/(Te - Tw)) with ABS a 0.1 mm2/s, Tm 240 C, Te 95 C (example) - confirm material data.
- [ ] Shot stroke 1-3 screw diameters as the good range (example 1.56 D) - confirm with the machine maker.
- [ ] Hydraulic oil temperature limit and heater alarm band (maker data) - confirm.
- [ ] EN ISO 20430 (injection moulding machine safety) - confirm it replaced EN 201 and the current edition.

## 8.4 Extruder (27 Dec)
- [ ] Drag-flow formula Q = pi^2 D^2 N h sin(theta) cos(theta) / 2 and the 10 % pressure-flow reduction (example) - confirm with an extrusion text (e.g. Rauwendaal) for this screw.
- [ ] Thrust bearing example C 900 kN at 100 rpm, 300 bar head pressure (example) - confirm with gearbox maker data.
- [ ] Screen changer pressure-drop limit and burst protection (EN 1114-1, maker) - confirm.
- [ ] EN 1114-1 edition and whether DGUV R 113-607 is the right German rule for pipe / profile lines too.


## 8.5 Paper and printing rolls (27 Dec)
- [ ] Roll first critical speed by the simply supported tube formula (39 Hz for the example roll) and the safe running ratio (example 0.18; maker rule often below about 0.7) - confirm with the roll maker.
- [ ] Dryer heat flux 15 kW/m2 and latent heat 2133 kJ/kg at about 4 bar abs (example) - confirm for the grade and steam pressure.
- [ ] Nip line load 100 kN/m (example) - confirm with the press section design.
- [ ] Yankee shell thickness survey interval and allowed pressure rules (pressure vessel; EN 13445 / BetrSichV) - confirm.
- [ ] Barring frequency method (cover pattern) and the 4 dB example alert - confirm with roll cover maker data.

## 8.6 Hydraulic power unit (27 Dec)
- [ ] Pump flow and power Q = V n eta_v, P = p Q / (600 eta_t) with eta_v 0.95, eta_t 0.88 (example) - confirm with the pump maker data.
- [ ] Case drain as a wear sign: healthy about 1-3 %, worn above about 5-6 % of rated flow (rule of thumb) - confirm with the pump maker.
- [ ] Accumulator usable volume by Boyle (isothermal 8.97 L, adiabatic n = 1.4 7.21 L) and precharge at about 90 % of minimum pressure (example) - confirm with the accumulator maker and DGUV I 209-070 section 4.7.
- [ ] Cooler heat load taken as 30 % of input power (example) - confirm from the real duty cycle.
- [ ] ISO 4406 target codes (servo about 16/14/11, industrial about 18/16/13) and the 1-step sample scatter - confirm with component makers (ISO 4406, ISO 11500).
- [ ] Hose replacement 6 years normal / 2 years increased demands (DGUV R 113-020, Table 2) - read 27 Dec; confirm no newer edition.

# Family 9

## 9.1 Power transformer (27 Dec)
- [ ] DGA alert rises (H2 50, C2H2 2, C2H4 20, CO 150 ppm vs own baseline) are example values - check against IEC 60599 / IEEE C57.104 tables and rates.
- [ ] Duval triangle zone T2 (C2H4 20-50 %, C2H2 below 4 %) for the example 65/33/2 % - confirm the zone borders in IEC 60599 Annex.
- [ ] Hot-spot formula and ONAN exponents x 0.8, y 1.3, H 1.3, gradient 26 K, top-oil rise 52 K, R 6 (example) - confirm with IEC 60076-7 tables and the test report.
- [ ] Ageing rate for thermally upgraded paper V = exp(15000/383 - 15000/(theta+273)): 0.65 at 105.8 C, 6.99 at 130 C - confirm with IEC 60076-7.
- [ ] Moisture saturation of mineral oil log10 Ws = 7.0895 - 1567/T (243 ppm at 60 C) - confirm with oil maker / IEC 60422.
- [ ] CO2/CO ratio below about 3 as paper-fault sign, bushing capacitance +5 % limit - confirm (IEC 60599, IEC 60137, maker).

## 9.2 Switchgear and circuit breaker (27 Dec)
- [ ] Main contact resistance: healthy about 40 micro-ohm for a 1250 A MV breaker and the +10 micro-ohm alert (example) - confirm factory values and limits with the breaker maker (IEC 62271-1).
- [ ] Opening time 45 ms, relay 20 ms, arcing 15 ms (example) and the +3 ms trip time alert - confirm with the maker tolerance and the protection study (IEC 62271-100).
- [ ] SF6 density correction by the ideal gas law (6.2 bar abs at -10 C = 6.91 bar at 20 C) - real SF6 deviates; confirm with the maker density curve (IEC 62271-203, IEC 60480).
- [ ] Partial discharge alert +6 dB (TEV/UHF, example) - confirm survey limits (IEC 60270, IEC TS 62478) and the sensor maker.
- [ ] Hot-spot alert +5 K / alarm +15 K vs similar phases (IR practice, example) - confirm the delta-T criteria used on site.
- [ ] Oil breaker breakdown voltage limit and test method (IEC 60156) - confirm with the maker.

## 9.3 Variable-frequency drive (27 Dec)
- [ ] Input current 222 A for 132 kW (motor efficiency 0.95, drive 0.97, true power factor 0.93, example) - confirm with the drive data sheet.
- [ ] Electrolytic capacitor life 5000 h at 105 C, doubling per 10 K cooler (56,600 h at 70 C) - confirm with the capacitor maker (10 K rule is a rule of thumb).
- [ ] Drive losses 3 % and heatsink thermal resistance 0.008 K/W (34 K rise, example) - confirm with the maker.
- [ ] Capacitance -5 % alert, Vce +3 % alert, earth leakage +10 mA alert (example) - confirm with drive maker diagnostics and IEC 61800-5-1.
- [ ] DC link 540 V (1.35 x 400 V) and 4.7 mF / 685 J stored (example) - confirm; wait time before opening the drive per maker label.

## 9.4 Cables and busbars (27 Dec)
- [ ] Ampacity example: 240 mm2 Al XLPE 400 A base (example), ground temperature factor sqrt((90-25)/(90-20)) = 0.964, soil 1.5 K m/W factor 0.93, grouping 0.80 -> 287 A - confirm factors from IEC 60287 / VDE 0276 tables and the maker.
- [ ] Conductor resistance 0.125 ohm/km at 20 C, 0.160 ohm/km at 90 C (alpha 0.00403 /K, DC, no skin effect) -> 13.2 W/m per phase at 287 A - confirm with the maker AC resistance.
- [ ] XLPE thermal ageing with activation energy 1.1 eV (105 vs 90 C = 4.0 x faster, example) - confirm with literature / maker.
- [ ] VLF tan delta action levels for XLPE (IEEE 400.2) and the +1e-3 rise alert (example) - confirm the current IEEE 400.2 table.
- [ ] Sheath test voltage and pass criteria (IEC 60229) and the 30 % insulation resistance drop alert (example) - confirm.
- [ ] Busduct joint 10 micro-ohm healthy / 30 micro-ohm worn at 2500 A (62.5 / 187.5 W) and the +5 micro-ohm alert - confirm with the busduct maker.

## 9.5 UPS and battery bank (27 Dec)
- [ ] Battery power 168 kW (160 kW load, inverter efficiency 0.95) = 702 W per cell for 15 min to 1.67 V/cell (example) - confirm with the battery maker's constant-power table.
- [ ] VRLA life halves per 10 K above 20 C (10 years at 20 C, 5 years at 30 C) - confirm with the maker (rule of thumb).
- [ ] Hydrogen ventilation Q = 0.05 x n x Igas x C x 1e-3 with Igas = 1 mA/Ah for VRLA float (2.4 m3/h, example) - confirm Igas and factors in EN IEC 62485-2.
- [ ] Capacity replacement point 80 % and internal resistance alert +10 % (example) - confirm with IEEE 1188 / maker.
- [ ] Weak-cell hint 12 mV float voltage spread and +30 mV alert (example) - confirm with battery monitor maker data.
- [ ] Bypass transfer time alert +2 ms and float current alert +30 % (example; safety) - confirm with IEC 62040-3 and maker.

# Family 10

## 10.1 Sensors and transmitters (27 Dec)
- [ ] Total probable error by root-sum-square (reference 0.075, temperature 0.1, static 0.05, drift 0.1 % of span per year = 0.17 % after one year; without drift 0.135 %) and the calibration interval of about 3.6 years for 0.5 % allowed error (example; corrected 27 Dec, the first figure counted one year of drift twice) - confirm with maker data and IEC 61298.
- [ ] Out-of-range limits 3.8 / 20.5 mA (NAMUR NE 43) - confirm.
- [ ] Impulse line response: first-order damping 1/sqrt(1+(2 pi f tau)^2), 0.2 s healthy vs 3.2 s plugged (example) - confirm with plant data.
- [ ] Type K thermocouple sensitivity about 41 microvolt/K (1 mV = 24 K) - confirm with IEC 60584-1 tables.
- [ ] Alerts: drift 0.5 % span, stuck 50 % variance drop, noise +0.1 % span, spikes 3/h (example) - confirm on plant history.

## 10.2 PLC and DCS hardware (27 Dec)
- [ ] Cabinet heat balance: k = 5.5 W/(m2 K), effective area 4.5 m2, 450 W losses -> 18.2 K natural rise; fan flow V = 3.1 (P - k A dT)/dT = 202 m3/h (constant 3.1) vs 195 m3/h from rho 1.2 kg/m3, cp 1005 J/(kg K) - confirm the method and constant (IEC TR 60890, cabinet maker).
- [ ] PSU capacitor at cabinet + 15 K and 5000 h at 105 C with the 10 K rule (160,000 h at 40 C cabinet, 64,000 h at 53 C) - confirm with the PSU maker.
- [ ] Controller MTBF 200,000 h and MTTR 8 h (example) -> unavailability 4.0e-5 (21 min/yr); redundant pair 1.6e-9 ignores common cause and failover failures - confirm with maker data.
- [ ] Profinet frame 112 bytes on the wire for 64 bytes I/O data (example) -> 14.3 Mbit/s per direction for 32 devices at 2 ms - confirm with PROFINET planning guideline.
- [ ] Alert values (ripple +30 mV, cabinet +4 K, 3 I/O events/day, 5 comm errors/h, scan +8 %, battery -8 %, clock 0.5 s/day, humidity +10 % points) are examples - confirm with maker diagnostics and NAMUR NE 107 practice.
- [ ] Allowed cabinet internal temperature (example 40 C for 35 C ambient) - confirm with the controller maker's limits.

## 10.3 Safety instrumented system (27 Dec)
- [ ] PFDavg formulas (1oo1 = lambda_DU TI/2; 1oo2 = ((1-beta) lambda_DU TI)^2/3 + beta lambda_DU TI/2; 2oo3 = ((1-beta) lambda_DU TI)^2 + beta lambda_DU TI/2) and lambda_DU 2e-6/h, beta 10 % (example) - confirm with IEC 61508-6 Annex B (simplified, no diagnostics, no repair time) and maker certificates.
- [ ] SIL bands for low demand (SIL 1: 1e-2 to 1e-1, SIL 2: 1e-3 to 1e-2, SIL 3: 1e-4 to 1e-3) and the low/high demand border of 1 demand per year - confirm with IEC 61511-1 / IEC 61508-1.
- [ ] Spurious trip rates (1oo1 lambda_S, 1oo2 2 lambda_S, 2oo3 6 lambda_S^2 MTTR + beta lambda_S) with lambda_S 1e-5/h, MTTR 8 h (example) - confirm with ISA TR84.00.02 / maker data.
- [ ] Partial stroke test coverage and the +10 % stroke time alert (example) - confirm with the valve maker and the SRS.
- [ ] Transmitter deviation alarm 0.5 % of span and allowed bypass time (example) - confirm with the safety requirements specification (SRS).
- [ ] Machinery types: EN ISO 13849 PL / IEC 62061 SIL rules for safety relays and e-stops - confirm; fire and gas detector bump test interval (IEC 60079-29-2) - confirm.

## Coverage review (27 Dec)
- [ ] The ISO 14224 equipment classes and reference failure modes used in audit/coverage-gaps.csv (797 rows) come from general knowledge - check them against the real ISO 14224 text (equipment class tables and failure mode lists).

## Safety fixes A2, A5, A6 (27 Dec)
- [ ] Safety-alert judgement per machine (audit/safety-alerts-1-8.md) - confirm, especially the "none" calls for 1.1 centrifugal pump (fire-water duty), 3.5 worm gearbox (hoist drives) and 5.4 filter.
- [ ] 8.3 barrel zone alert was raised 4 -> 5 K after a sweep - confirm it is acceptable for heat-sensitive polymers (PVC, POM); if not, set it back to 4 K.
- [ ] Overspeed trip test intervals and trip settings for 2.5, 2.6, 2.7 (example values; API 612 / API 616 / maker) - confirm.
- [ ] Boiler and press safety valve test intervals (4.5 with 6.4, 8.2) (example; EN 12953 / BetrSichV / maker) - confirm.
- [ ] Hydraulic motor holding brake test (2.8) and arc-flash protection test (9.2) intervals and pass criteria (example) - confirm.
- [ ] Safety laser scanner test interval and field check (7.5a, 7.5b, 7.6) (example; IEC 61496-3 / maker) - confirm.
- [ ] Fail-to-start test intervals: fire-water pump (1.1; NFPA 25 weekly/monthly churn test, EN 12845), standby genset (2.7), auxiliary lube oil pumps (2.5, 2.6, 1.5) (example) - confirm.
- [ ] 10.3 seat leakage alert +20 % of the allowed leak rate (example) and leak classes (IEC 60534-4 / FCI 70-2) - confirm.
- [ ] 10.3 whole-function example: safety PLC PFD 1.0e-4, proof test coverage 90 %, mission time 15 years (all example) and the PFD-with-coverage formula (IEC 61508-6) - confirm.
- [ ] 10.3 deluge release test interval (NFPA 15 / NFPA 25 / EN 12845) and common-cause beta review (IEC 61508-6 Annex D) - confirm.
- [ ] 9.5 open string: alert 15 % string current shortfall in the UPS battery test, test frequency (example; IEEE 1188 / IEEE 1491 / maker) - confirm.
