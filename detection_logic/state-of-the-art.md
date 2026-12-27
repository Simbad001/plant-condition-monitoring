# State of the art: detect → evaluate → escalate

This is written from general knowledge of the standards. No paid texts were fetched. Clause numbers are not
quoted. **Check every point against the current edition before you rely on it.** Values marked "example" are
proposals for this project, not taken from a standard.

## 1. The reference chain

**ISO 13374 (parts 1–4) / MIMOSA OSA-CBM** (OSA-CBM = Open System Architecture for Condition-Based Maintenance)
splits CM processing into six blocks. Each block passes a defined result to the next:

| Block | Job | In this project today | Target |
|---|---|---|---|
| DA data acquisition | Get readings with time, unit and quality | `simulate()` | the same, plus a quality flag per reading |
| DM data manipulation | Clean, check validity, extract features, compare with a reference | `features()`, mean-of-5 baseline | validity gate, robust reference per operating state, normalised change |
| SD state detection | Is the reading abnormal? Zones, thresholds, events | `health < 0.7` per sample | persistence plus hysteresis, a separate alarm level, change detection (CUSUM) |
| HA health assessment | Which fault, and how sure? | ordered rule list | the same rules, plus a confidence value and a second candidate |
| PA prognostic assessment | How long until the limit? | none | trend fit → time to alert and alarm, with a band |
| AG advisory generation | What to do, who does it, by when | message text | priority, NE 107 status, escalation record, work order |

**ISO 17359** (CM general guidelines). The procedure: cost-benefit and criticality → failure modes (FMECA =
failure modes, effects and criticality analysis) → choose measurements → set alert and alarm criteria → collect
data → diagnose and predict → decide the action → **feed back the result of the repair**. The project covers the
first steps well (the catalogue). The last two are missing.

**ISO 13379-1** (diagnostics). It recommends a structured diagnosis (symptom → fault rules) and a **confidence
factor**. The confidence factor depends on the quality of the data, the reference, how many symptoms confirm the
fault and how far it is from other faults. Our rule list is the "symptom table". The confidence is missing.

**ISO 13381-1** (prognostics). Estimate the time to a stated limit (ETTF = estimated time to failure, or RUL =
remaining useful life). State the assumptions about future operation and the **uncertainty**. Re-estimate every
time new data arrives.

**ISO 10816 / 20816 zones** (vibration machines) already show the two-level idea: zone C = alert, zone D = alarm.
The catalogue uses it, the code does not.

## 2. Alarm management

**ISA-18.2 / IEC 62682 / EEMUA 191** (process-industry alarm management):

* **An alarm needs a defined operator response.** If nobody must act, it is a message or journal entry, not an
  alarm. Our "alert" for slow wear is really a *maintenance notification*. Safety-related readings are true alarms.
* **Rationalisation.** Every alarm is documented with cause, consequence, response, time to respond and priority.
  The catalogue already has cause and action. It lacks consequence, time and priority.
* **Priority** comes from the severity of the consequence × the time available to respond. Usually 3–4 levels,
  used in a rough proportion (EEMUA guidance: most alarms low, few high, very few urgent).
* **Bad-actor control:** on-delay / off-delay (persistence), deadband (hysteresis), and suppression of chattering
  and fleeting alarms. One fault should give **one** alarm (flood control: consequential alarms are grouped).
* **Shelving** (temporary, with an expiry time and a reason) and **out-of-service** states, both logged.
* **Acknowledgement** state model: unacknowledged/active → acknowledged/active → returned → normal.
  **Escalation** if not acknowledged in time.
* **Performance KPIs:** alarms per operator per hour, standing alarms, floods, chattering count.

**NAMUR NE 107** (diagnostic status of field devices, widely reused for asset status). It has four status signals
plus normal, with standard colours:

| Status | Meaning | Use in CM (example mapping) |
|---|---|---|
| **F** failure | function lost or reading invalid | confirmed alarm level (2 × alert, example), or a fault that requires a stop (limit switch, thermal runaway) |
| **C** check function | temporarily not valid: test, maintenance, unconfirmed | sensor invalid, or a safety retest pending |
| **S** out of specification | running outside its specified conditions | process or ambient cause (room overtemperature, overload use) |
| **M** maintenance required | still working, wear is building up | confirmed alert, or a trend warning |

**NAMUR NE 43** (4–20 mA failure currents: below 3.6 mA or above 21 mA) is the basis of out-of-range validity
checks. 10.1 in this project already models sensor faults. Its result should gate the machine modules.

## 3. Risk-based escalation

**ISO 55000 / ISO 31000 thinking:** the response depends on **risk = consequence × likelihood/urgency**.
**Machine criticality** (A/B/C from a criticality ranking: safety, environment, production, cost) sets the
consequence. The **severity** of the finding (trend, alert, alarm) and the time to the limit set the urgency. A
**safety flag** raises the consequence by one step.

**Escalation ladder** (example, to be set in the plant's alarm philosophy):

| Priority | First person | Respond within | Next step |
|---|---|---|---|
| Urgent | shift manager + safety officer; the operator makes the machine safe | 15 min | emergency work order; restart only after a safety retest |
| High | CM engineer | 4 h | maintenance planner raises a work order within 24 h |
| Medium | CM engineer | 3 days | planned into the next stop |
| Low | CM engineer, weekly list | 1 week | watch the trend |
| Sensor (C) | I&C technician (instrument and control) | by priority | fix the sensor; until then the machine is partly blind |

If a level is not acknowledged in time, the record moves up one rung.

## 4. Modern methods (practical for this project)

| Method | What it does | Why here |
|---|---|---|
| **Robust baseline:** median and MAD (median absolute deviation × 1.4826 ≈ σ) from ≥ 30–100 healthy samples, **per operating-state bin** (load, speed, temperature) | outliers do not move the reference, and each operating state gets its own reference | demo: mean-of-5 was 0.12–0.18 × alert off on several features (7.4 brake and gearbox, 8.6 ISO code, drain, oil temperature) |
| **Sensor-validity gate:** missing value, out of range (NE 43), flat-line, rate limit, and flags from 10.1 | a bad sensor is not read as a machine fault | demo: 500 of 500 samples were wrongly named today |
| **Persistence k-of-n** (e.g. 3 of 5) plus **hysteresis** (raise at health < 0.7, clear at ≥ 0.8 for 3 samples) | removes one-sample alarms and chatter | demo ramps: 30–44 raises → 10 (one per run) |
| **Immediate retest for safety features** (instead of waiting for k-of-n) | keeps safety alarms fast but filters one-off scatter | demo: delay 0 for sudden safety faults, 0 false raises on spikes |
| **EWMA** (exponentially weighted moving average) and **CUSUM** (cumulative sum) | catches small, steady shifts before a single reading crosses the alert | trend warning came 3–7 days before the noise-free crossing |
| **Trend fit → time to alert and alarm with a band** (ISO 13381-1) | answers "when" and gives the planner lead time | example: "alert in 4 days (3–6)" on the brake |
| **Evidence fusion with confidence** (Bayesian network, Dempster–Shafer, or a simpler margin-plus-persistence score) | ranks candidates, shows uncertainty, suggests a confirming test | rank rules today give no confidence |
| **RUL with uncertainty** (degradation model, particle filter, or similarity to past failures) | full prognostics | needs run-to-failure data (for example NASA IMS) – later |
| **Work-order link:** CMMS (computerised maintenance management system) notification with the asset, fault, priority, action and due date; repair feedback closes the loop (ISO 17359) | learning: thresholds and rules are tuned from real repairs | catalogue note already says "tune on repair feedback" |

## 5. Gap table: current vs target

| # | Item | Current (code) | Target | Prototype (`cm_engine`) |
|---|---|---|---|---|
| 1 | Reference | mean of 5 healthy runs, one state | median/MAD of ≥ 30–100, per operating state | median/MAD of 100 runs; **no operating-state bins** (the simulation has no states) |
| 2 | Sensor validity | none | gate: range, flat-line, rate, 10.1 flags | range + flat-line + external flags; **no rate limit** |
| 3 | Threshold levels | alert only (health < 0.7) | alert + alarm (+ trip for safety) | alert, alarm = 2 × alert (example) |
| 4 | Persistence | none | k-of-n + hysteresis | 3-of-5, clear at ≥ 0.8 for 3 samples |
| 5 | Safety confirmation | text note "repeat at once" | retest executed and logged | retest executed (fresh sample), logged, confirm or discard |
| 6 | Trend / rate | none | EWMA / CUSUM, rate alarms | EWMA warning, CUSUM onset, linear trend |
| 7 | Prognosis | none | time to limit with uncertainty | time to alert / alarm, 80 % band, linear only |
| 8 | Diagnosis | ordered rules | rules + confidence + second candidate | module rules kept; confidence = margin × consistency × evidence |
| 9 | Status | fault text | NE 107 F/C/S/M | NE 107 F/C/S/M/N |
| 10 | Priority | none | consequence × urgency, 3–4 levels | criticality (+ safety) × urgency → Urgent/High/Medium/Low |
| 11 | Escalation | none | ladder, roles, response times, overdue escalation | ladder (example), record, ack, shelve, overdue step-up |
| 12 | Flood control | n/a (one message per sample) | one alarm per fault, related alarms grouped | one record per machine, related names attached |
| 13 | Work order / feedback | none | CMMS link, repair feedback tunes limits | record holds action and due time; **no CMMS, no feedback loop** |
| 14 | Plant roll-up | README line | plant tree, worst status per area, KPI | **not done** |
| 15 | Alarm KPI | none | alarms/day, chattering, standing | demo counts raises and chatter only |
