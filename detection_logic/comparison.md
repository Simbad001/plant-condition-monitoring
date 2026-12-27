# Comparison: current logic vs `cm_engine` upgrade

All numbers come from `demo_output.txt` (run with `python -I -B demo.py`, about 80 s, one process). The data is
**simulated only**: the modules' own `simulate()`. Every limit, the criticality and the response times are
**example** values. 3 modules × 5 scenarios × 10 seeds. One sample = one day (example).

**Three arms**
* **Current**: the module's `detect()` on every sample, with its mean-of-5 baseline. Exactly what the code does today.
* **Current rules + robust baseline**: the same `detect()`, but with the median-of-100 baseline. This separates the
  effect of the baseline from the effect of the filters.
* **Upgrade**: `cm_engine` (validity gate, median/MAD baseline, 3-of-5 persistence with hysteresis, immediate
  retest for safety features, EWMA trend warning, confidence, NE 107 status, priority, escalation record). The fault
  **names** still come from the module's own rules.

## Results

### False alarms (sum over 10 runs)

| Scenario | 9.5 UPS | 8.6 hydraulic | 7.4 crane |
|---|---|---|---|
| Healthy, 200 days: current / robust baseline / upgrade | 0 / 0 / 0 | 0 / 0 / 0 | **5 / 0 / 0** |
| One-day spike (+6 × alert): current / robust baseline / upgrade | 10 / 10 / **0** | 10 / 10 / **0** | 13 / 10 / **0** |
| Spike on a safety feature: retests run / not repeated | 10 / 10 | n/a (ISO code is not a safety feature) | 10 / 10 |
| Sensor stuck at baseline + 3 × alert: samples wrongly named a machine fault (of 500) | **500** / – / **0** | **500** / – / **0** | **500** / – / **0** |
| Sensor record opened after (days) | – / – / 2 | – / – / 2 | – / – / 2 |

### Slow fault (ramp from day 30, severity 0 → 1.2 by day 150)

The noise-free change crosses the alert on day 47 (9.5 battery ageing), day 55 (8.6 filter clogging) and day 55
(7.4 brake wear). The table gives the mean days relative to that crossing. Negative = before the crossing.

| | 9.5 battery ageing | 8.6 filter clog | 7.4 brake wear |
|---|---|---|---|
| Current: first alarm | −0.9 | −6.0 | −13.0 |
| Current rules + robust baseline: first alarm | −5.0 | −3.9 | −6.7 |
| Upgrade: first trend warning (correct name) | **−3.1** | **−6.7** | **−6.1** |
| Upgrade: confirmed alarm | +3.2 | +2.8 | +0.4 |
| Alarm raises after onset (chatter): current / robust baseline / upgrade | 30 / 33 / **10** | 31 / 38 / **10** | 44 / 53 / **10** |
| False raises before onset: current / upgrade | 0 / 0 | 0 / 0 | 1 / 0 |
| Correct name share of alarmed samples: current / upgrade | 1.0 / 1.0 | 1.0 / 1.0 | 1.0 / 1.0 |
| Mean confidence when confirmed | 0.95 | 0.88 | 0.86 |

### Sudden fault (step at day 50, severity 0.6)

| | 9.5 loose connector (safety) | 8.6 water ingress | 7.4 limit switch (safety) |
|---|---|---|---|
| Delay current / upgrade confirmed (days) | 0 / **0** (retest confirmed at once) | 0 / 2.0 (3-of-5) | 0 / **0** (retest confirmed at once) |
| False raises before onset: current / upgrade | 0 / 0 | 0 / 0 | 2 / 0 |
| Confidence when confirmed | 0.67 | 1.0 | 0.67 |
| Status and priority (seed 0) | F, Urgent: shift manager + safety officer within 15 min | F, High: CM engineer within 4 h | F, Urgent |

## Where the upgrade helps

1. **Sensor faults.** This is the biggest gain. Today a stuck sensor gives a wrong machine fault on every sample
   (1500 of 1500 over the three modules). The flat-line gate catches it on the 3rd identical reading. The reading
   is replaced by the baseline, and a separate I&C record says which faults are now blind.
2. **One-day spikes.** 33 of 33 spike alarms removed (10 + 10 + 13 raises today, 0 after the upgrade). On safety
   features this is done by a **real retest**, not by waiting, so safety speed is kept.
3. **Chatter.** A slowly growing fault switched the alarm on 30–44 times per 10 runs today. The upgrade gives one
   record per run, and the priority then rises (Medium → High → Urgent) instead of the alarm flickering.
4. **Earlier, honest warning for slow faults.** The EWMA/trend warning comes 3–7 days before the noise-free alert
   crossing, with a time-to-alert estimate (example from the crane: "alert in 4 days (3–6)" on day 46).
5. **Healthy false alarms on 7.4.** 5 → 0. This came from the **baseline**: with the robust baseline, the current
   rules alone also give 0. The mean-of-5 baseline is 0.14 × alert low on the brake and 0.18 × alert low on the
   gearbox, against a 2000-run reference.
6. **Escalation exists.** Every finding now has an NE 107 status, a priority, a named role, a deadline and the
   catalogue action. An unacknowledged record moves up one rung (demo: Medium → High at 80 h → Urgent at 90 h).

## Where it does not help, or costs something

1. **Fault names are not better.** The upgrade uses the module's rules, and in these scenarios they were already
   100 % right. Confidence is reported, but it is **not validated**: there were no wrong names to test it against.
2. **Non-safety sudden faults are confirmed 2 days later** (8.6 water ingress, because of 3-of-5). If that matters,
   use 2-of-3, or a retest where one is possible.
3. **The confirmed alarm on slow faults comes 0.4–3.2 days after the noise-free crossing**, while the current logic
   often fires earlier. Those earlier current alarms are single noisy samples. For 7.4 the 13 days early is mostly
   the low baseline (−6.7 days with the robust one), and the same bias gives its healthy false alarms. The trend
   warning covers this gap, but it is a warning (priority Medium), not a confirmed alarm.
4. **A stuck *safety* sensor would be confirmed by the retest**, if the retest uses the same sensor. It repeats the
   wrong value before the 3-sample flat-line check fires. The retest must use an independent method (hand
   instrument, second sensor or function test). This is noted, not solved.
5. **The flat-line check assumes that real readings never repeat exactly.** Quantised or slow signals (counts,
   yearly inspections such as the hook gauge) need a longer window or no flat-line check.
6. **The time to alarm is a straight-line fit** over the last 20 samples, with an 80 % band from the slope error.
   Wear that speeds up (bearings, thermal runaway) will be later than predicted. That is not full RUL.
7. **No operating-state bins.** The simulation has no load or speed changes, so this part of a robust baseline is
   not shown.
8. **The retest is simulated** as a fresh sample at the same severity, done at once. In the plant it costs time and
   a person.

## Assumptions (all example)

* Alarm = 2 × alert (health 0.4), because the catalogue alarm limits are mostly text.
* Criticality: 9.5 UPS = A, 7.4 crane = A, 8.6 hydraulic unit = B.
* Safety features: from the module docstrings. 8.6 `relief` is my choice.
* Stop faults (status F at once): 9.5 thermal runaway, 7.4 limit switch fault. Process faults (status S):
  room overtemperature, overload use.
* Priority = (criticality A3/B2/C1, +1 if safety) × urgency (F = 3; M with safety or alarm ≤ 14 days = 2; else 1).
  Urgent ≥ 9, High ≥ 6, Medium ≥ 2.
* Ladder: Urgent 15 min, High 4 h, Medium 72 h, Low 168 h. One sample = 24 h.
* Spike = +6 × alert for one day. Stuck sensor = baseline + 3 × alert, constant.
* Seeds: baseline 10000+, series 20000+, retests 900000+, reference 50000+ (no overlap with the modules' test
  seeds 0–4, 99, 200+, 500+).
