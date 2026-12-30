# Sources used to check the numbers (30 Dec 2026)

Only free, public pages were used. No logins and no paywalled standards. Maker catalogue data is cited and summarised here, not copied into the code.

PDFs are not committed (`*.pdf` is in `.gitignore`). The ISO preview below is kept only in the local working copy, and anyone can download it again from the URL.

| # | source (URL, read 30 Dec 2026) | licence / status | what was checked | result |
|---|---|---|---|---|
| 1 | ISO 286-2:1988 free preview, iTeh Standards: https://cdn.standards.iteh.ai/samples/4203/60d393189d884a20abde5d57218855f9/ISO-286-2-1988.pdf (local copy `ISO-286-2-1988-iteh-preview.pdf`, not committed) | ISO copyright, free official preview; not redistributed | Table 1: every IT5..IT11 value up to 500 mm (91 values) in `fits.IT_TABLE`. Table 3: lower deviations of holes D and E (= upper deviations of shafts d and e) for all 13 ranges | all 91 IT values agree; all 26 d and e values agree; 60 E9 = +134/+60 agrees |
| 2 | Simply Bearings, "ISO 286 limits and fits reference": https://simplybearings.co.uk/shop/Info-Pages-ISO-Limits/c4746_4779/index.html | supplier information page (secondary source) | f7, g6, k5, m6, n6, p6 shafts and G7, K7, M7, N7, P7 holes at 18-30, 30-50, 50-80, 180-250 and 250-315 mm | all agree with `fits.py`, including the K/M/N/P delta rule. The page's column labels are shifted: its values follow the main ISO steps |
| 3 | Roymech, "How to use ISO tolerances": https://www.roymech.co.uk/Useful_Tables/ISO_Tolerances/how-to-use-iso-tolerances/ | free engineering reference | 40 H7 = +25/0 | agrees |
| 4 | Schaeffler, "Load carrying capacity and life": https://medias-at.schaeffler.com/en/load-carrying-capacity-and-life | free maker technical page | a1 table (90 to 99.95 %); eC table; a_ISO ≤ 50; kappa > 4 → use 4; kappa < 0.1 not valid | all agree with `A1_TABLE`, `EC_TABLE`, the cap and the kappa clamp. Schaeffler also limits a_ISO to 3 for EP additives at kappa = 1; that case is not covered here |
| 5 | NSK knowledge base, "Reference kinematic viscosity": https://www.nsk.com/engineering/knowledge-base/reference-kinematic-viscosity | free maker technical page | nu1 = 45000 n^-0.83 Dpw^-0.5 below 1000 rpm; 4500 n^-0.5 Dpw^-0.5 from 1000 rpm (ISO 281:2007) | agrees with `rated_viscosity` |
| 6 | CWRU Bearing Data Center, bearing information: https://engineering.case.edu/bearingdatacenter/bearing-information | public research data page | 6205-2RS JEM SKF: ball 0.3126 in, pitch 1.537 in; factors 5.4152 / 3.5848 / 0.39828 / 4.7135. 6203-2RS JEM SKF: ball 0.2656 in, pitch 1.122 in; factors 4.9469 / 3.0530 / 0.3817 / 3.9874 | the geometry in `EXAMPLE_BEARINGS` and the computed factors agree to 4 digits; CWRU's "rolling element" factor is 2 x BSF |
| 7 | MathWorks, `rainflow` documentation: https://www.mathworks.com/help/signal/ref/rainflow.html (cites ASTM E1049-85(2017)) | free documentation | the ASTM E1049 sequence -2 1 -3 5 -1 3 -4 4 -2 → cycles (count, range, mean): 0.5/3/-0.5, 0.5/4/-1, 1/4/1, 0.5/8/1, 0.5/9/0.5, 0.5/8/0, 0.5/6/1 | `rainflow()` gives exactly these seven cycles (now a test) |
| 8 | RS Components listings of SKF 6205 variants, e.g. https://uk.rs-online.com/web/p/ball-bearings/1440840 | distributor page reproducing SKF data | C = 14.8 kN, C0 = 7.8 kN | agree. Pu = 0.335 kN was not found in a free source: still to verify |
| 9 | arXiv 1910.13764, "Software framework for tribotronic systems": https://arxiv.org/pdf/1910.13764 | open paper | NASA IMS test: 2000 rpm, BPFO 236 Hz | agrees (code: 236.4 Hz). The ZA-2115 geometry (16 rollers, 0.331 in, 2.815 in, 15.17°) is from the IMS readme and was not found in a free page: still to verify |

## Not found in a free source (still on the verification list)

- The ISO 281:2007 a_ISO equation constants (2.5671, 2.2649, 1.9987, 0.054381, 0.19087, 0.071739, -9.3; 1.5859, 1.3993, 1.2348, -9.185) and the thrust divisors 3 and 2.5. Schaeffler and NSK show these only as charts or images. The ISO text is paywalled.
- The fundamental deviations of shafts f, g, k, m, n, p in all 13 ranges. Five ranges were checked through source 2; all 13 agree with the ISO formulas within 1 µm + 3 %.
- ISO 3448 VG limits (±10 %), and the SKF 6203 ratings (9.95 / 4.75 / 0.2 kN).
