# How a failure is detected, evaluated and escalated today

Read from the code of `machine_guide` on 27 Dec 2026 (modules m9_5, m8_6, m7_4, m10_1 and the harnesses
`_recheck.py`, `_variant_check.py`). Nothing was changed. Diagram: `diagrams/current-flow.svg` (also inside `show-me.html`).

**Short story.** Every module turns readings into one verdict per sample. Each feature is compared with a healthy
reference, its change is turned into a 0–1 health score, and the worst score decides. If the worst score is below
0.7, a fixed list of rules picks one fault name and writes the action into the message. That is where it stops.
No alarm, no priority and no person is asked to act. The catalogue has alarm limits and actions, but the code
never uses the alarm limits.

Abbreviations used once: CM = condition monitoring. EXTRA = the extra check that one machine type adds (a
"type" is a variant such as a lithium UPS or a gantry crane). VRLA = valve-regulated lead-acid battery.
ISO 4406 = oil cleanliness code. dP = differential pressure. LMA = loss of metallic area (rope test).

---

## 1. Detection: is something wrong?

| Step | What the code does | Where |
|---|---|---|
| Data | `simulate(fault, sev, seed, kind)` makes one sample of 7–10 features (one sample = a daily or per-shift average, example). `features(sig)` returns them unchanged. | every recent module |
| Reference | `baseline()` = **mean of 5 healthy runs** (seeds 0–4) for the chosen type. One fixed reference. No operating states (load, speed, season). | `baseline(n=5)` |
| Change | `change = reading − baseline`, signed. For most features only a rise counts. A fall gives health above 1, which is clipped to 1. A few features use the size of the change (7.4 skew uses `abs`). "Drop" features of a type flip the sign (EXTRA `mode="drop"`). | `ch = lambda k: sig[k] - base[k]` |
| Health per feature | `h = 1 − 0.3 × change / alert`, clipped to 0..1. **At the alert, h = 0.7.** h = 0 at 3.33 × the alert. | `h = {k: 1 - 0.3 * ch(k) / a ...}` |
| Overall health | `health = min(h)`, so the single worst feature decides. `worst` = the name of that feature. | `health = min(h.values())` |
| Threshold | **One threshold: health < 0.7** (= change above the alert). Below the threshold the answer is `"none"`. | `if health < 0.7:` |

Where the alert values live: only 7 of the 64 modules have an `ALERT` dict (9.5 and 10.1 among them). The others write
the alert into the formula (for example 7.4: `ch("stop") / STOP_ALERT`, `ch("hook") / 1.2`). Some alerts are tuned
constants with a comment saying why: `ISO_ALERT = 1.5` in 8.6 and `STOP_ALERT = 10.0` in 7.4.

Each sample is judged **on its own**. There is no memory from one sample to the next.

## 2. Evaluation: which fault is it?

Once health < 0.7, an **ordered `if / elif` list** runs. The first rule that matches writes the message. The order
is the same in every recent module:

1. **Type check first (EXTRA).** If the module has a type with an extra feature, and that feature's health is
   below 0.7, its text wins, even over safety checks. Example: in 9.5 with the `dc_system` type, a DC earth fault
   message would hide a thermal-runaway message in the same sample. Features a type does not have are removed
   from `h` (`VALVES[kind]["drop"]`).
2. **Safety-related checks** come next. 9.5: thermal runaway (`fcur`), then loose connector (`conn`).
   7.4: limit switch, overload, hook, rope. 10.1: wiring, electronics.
3. **Rank rules** (3 modules use `RANK_` flags). Two readings that can point to the same symptom are compared, and
   the worse one names the fault. 8.6: `iso < 0.7 and not (dpf < iso)` means particle contamination is named only
   if the filter dP is not worse. 10.1: calibration drift vs housing temperature.
4. **Hints** for mild cases. 9.5 `WEAK_HINT = 12 mV`: when only the worst-block resistance is past its alert,
   capacity is normal and the voltage spread is above 12 mV, the module names "weak cell starting" instead of
   "battery ageing".
5. **The remaining faults**, in a fixed order.
6. **`"unclear: analyst review"`** if no rule fits. In the recent modules every feature with an alert has a rule,
   so this branch is rarely reached.

**Message.** Fault name + the numbers + the action in plain words. Some safety checks add a **near-alert note**
when the change is between 1.0 and 1.5 × the alert: "(near the alert: repeat the … check at once to confirm)".
8 modules do this (for example 9.5 `fcur`, `conn`, `xfer` and 7.4 `stop`).

**Output.** `dict(health=…, fault=<message or "none">, worst=<feature>)`. There is no confidence, no second
candidate and no time to failure.

**Testing.** `_recheck.py` and `_variant_check.py` count "named / still green / unclear / wrong" over single random
samples (fresh severity 0.3–1.0 and mild severity 0.12–0.45). Results are in `recheck_all_modules.txt`.

## 3. Escalation: who acts, and how fast?

**What exists today**

* `machine-catalogue.csv` has, per failure mode, an `alert_limit`, an `alarm_limit` and an `action`.
  The **alert** matches the code (with one exception below). The **alarm limit is text only** ("Maker limit",
  "Capacity below 80 %"). No module reads the catalogue.
* The action is written into the message text.
* Near-alert retest notes on safety checks (see above).
* A safety policy written in the module docstrings: "safety-related alerts are not raised to hide scatter". The
  7.4 brake alert was put back from 13 to 10 mm on 27 Dec. False alarms are the accepted price.
* The plant-level roll-up exists only as a README line: "03 Simbad plant view: plant tree + health roll-up
  (not started)".

**What does not exist**

| Missing | What happens today because of it |
|---|---|
| Persistence / debounce | One noisy sample past the alert = fault named. The next sample can say "none". |
| Hysteresis (separate on and off levels) | Near the alert the verdict flips on and off (chatter). |
| Trend or rate of change | A slow rise is invisible until it crosses the alert. Its speed is never used. |
| Confidence | A clear case and a borderline case look the same. No second candidate is given. |
| Prognosis / remaining life | No "alarm expected in N days". |
| Alarm level used in code | Alert and alarm lead to the same output. Only the size of the health score differs. |
| Priority | A battery fan fault and a thermal runaway have the same output format. |
| Escalation path, roles, response times | Nobody is named, and nothing has a deadline. |
| Acknowledgement, shelving, overdue escalation | Not modelled. |
| Sensor validity | A stuck or broken sensor is read as a machine fault (see the demo: 500 of 500 samples). |
| Plant-level roll-up | README line only. |
| Robust reference | A mean of 5 runs. In the demo it was 1.5 mm off on the 7.4 brake (0.14 × alert) and 0.15 × alert off on 8.6 ISO code. |

**Mismatch seen while reading.** The catalogue row "7.4 Brake wear" says alert "+13 mm (example)". The code uses
`STOP_ALERT = 10.0` (reverted on 27 Dec). The catalogue is being edited by others right now, so this may already
be fixed. The wrapper takes the alert from the code (it probes `detect()`), so the demo uses 10 mm.

---

## 4. Three cases traced through the real code

Changes are against the module's own mean-of-5 baseline, seed 99. Computed with the unchanged module code.

### a) 9.5 weak cell (UPS battery, VRLA string)

| | severity 0.15 | severity 0.30 |
|---|---|---|
| voltage spread change (alert 30 mV) | +18.6 mV → h = 1 − 0.3·18.6/30 = **0.81** | +41.1 mV → h = **0.59** |
| worst-block resistance (alert 10 %) | +3.8 % → h = 0.88 | +7.6 % → h = 0.77 |
| overall health = min | 0.81 → **"none"** | 0.59 → rules run |
| rules, in order | – | no EXTRA; `fcur` OK; `conn` OK; `vspread` < 0.7 → **"weak cell (spread +41 mV, resistance +8 %): exchange the block"** |

The mild weak cell is not shown at all, even though it is already about 60 % of the way to the alert. Nothing
records that it is growing.

### b) 8.6 filter clogging vs particle contamination (rank rule)

* Filter clog at severity 0.3: filter dP +0.61 bar (alert 0.5) → h 0.64. ISO code +0.57 steps (alert 1.5) → h 0.89.
  Result: "filter clogging".
* Contamination at severity 0.3: ISO code +1.32 steps → h 0.74 → **"none"** (still green).
  At severity 0.6: +2.22 steps → h 0.56 → "particle contamination".
* When both are past their alert (example numbers): dP +0.8 bar → h = 1 − 0.3·0.8/0.5 = **0.52**.
  ISO +2.0 steps → h = 1 − 0.3·2.0/1.5 = **0.60**. The rule `iso < 0.7 and not (dpf < iso)` is false because
  0.52 < 0.60, so the module skips contamination and names **filter clogging** (the worse one). No confidence is
  given, even though the margin is only 0.08.

### c) 7.4 brake wear near the alert (safety-related)

* Severity 0.3: stopping distance +12.1 mm (alert 10 mm) → h 0.64. The rule order (limit, overload, hook, rope all
  OK) reaches `stop` → "brake wear (+12 mm): adjust or reline … **(near the alert: repeat the brake test at once
  to confirm)**", because 12.1 < 1.5 × 10.
* Severity 0.6: +24.1 mm → h 0.28 → the same message without the note. Nothing marks that 24 mm is more than
  twice the alert. There is no "alarm" level, no priority and no deadline.
* In the time series (demo, healthy crane, 10 × 200 days) this check alone named brake wear in single noisy
  samples. Over all features it gave 5 false raises. The note asks for a retest, but nothing records whether the
  retest was done or what it showed.
