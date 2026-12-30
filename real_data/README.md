# Checks on real data

`bearing_module_on_real_data.py` runs module 1.1 (centrifugal pump) on real bearing recordings from the Case Western Reserve University Bearing Data Center. The module is not changed. Only the bearing geometry (6205-2RS) and speed are set, and filters are cut at 5.5 kHz because the recordings have 12 kHz. The data is not included.

Result of 27 Dec 2026, most frequent answer per recording:

| Real condition | Recordings | Named correctly | Other answers |
|---|---|---|---|
| Outer race damage | 28 | 24 | cavitation 3, none 1 |
| Inner race damage | 16 | 12 | cavitation 4 |
| Rolling element damage | 16 | 0 | cavitation 14, inner race 2 |
| Healthy (2 s windows) | 7 | 6 | misalignment 1 |

## What this means for module 1.1

- **Rolling element damage has no rule.** `frequencies()` calculates `bsf`, but `features()` and `detect()` do not use it.
- **Bearing damage can be named cavitation.** The cavitation rule looks at high-frequency energy, which any bearing damage also raises. The advice "check suction pressure" would then send people to the wrong place.
- Suggested fix on 27 Dec: add a `2 x bsf` feature, and answer "high-frequency noise: bearing or cavitation" while the envelope lines are unclear.

Limits of this test: one motor test rig, damage made on purpose, no pump and no cavitation in the data. The healthy sample is small.

## Repeat of 30 Dec 2026, after the rolling element rule was added

Same recordings, old and new module side by side. The rule had named 40 of 40 simulated cases.

The module in the repository since 30 Dec (cavitation named only with suction data) gives the same named counts; where the table says "cavitation or bearing damage" it answers "unclear: HF rise without bearing comb - cavitation or bearing damage (check suction pressure and bearing)".

| Real condition | Recordings | Old module | New module | Other answers of the new module |
|---|---|---|---|---|
| Outer race damage | 28 | 24 | 24 | cavitation or bearing damage 3, none 1 |
| Inner race damage | 16 | 12 | 12 | cavitation or bearing damage 4 |
| Rolling element damage | 16 | 0 | **1** | cavitation or bearing damage 13, inner race 2 |
| Healthy (2 s windows) | 7 | 6 | 6 | misalignment 1 |

- **Something wrong was noticed in 59 of 60 damaged recordings.** The exact part was named in 37.
- **The rolling element rule does not work on real recordings.** The line at 2 x BSF rises only to 1.2 to 3.2 times the healthy value (median per recording); the rule needs more than 3. The simulated damage is much clearer than the real one.
- **The answer "cavitation" was wrong advice in 20 recordings.** The module now names both causes and says to check the bearing as well. That is a more honest answer, not better detection.
- Limits were not tuned on these recordings. Tuning and testing on the same data would only look good.

Open: a better sign for rolling element damage, tested on recordings that were not used to develop it (for example the fan end or another test rig).
