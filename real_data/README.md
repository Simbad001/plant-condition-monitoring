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
- Suggested fix, not made here: add a `2 x bsf` feature, and answer "high-frequency noise: bearing or cavitation" while the envelope lines are unclear.

Limits of this test: one motor test rig, damage made on purpose, no pump and no cavitation in the data. The healthy sample is small.
