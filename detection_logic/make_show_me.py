"""Builds diagrams/*.svg and show-me.html (self-contained, offline) from demo_results.json.
Run after demo.py:  python -I -B make_show_me.py"""
import html
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
D = json.load(open(os.path.join(HERE, "demo_results.json"), encoding="utf-8"))
R, TR = D["results"], D["traces"]["brake_ramp_seed0"]

INK, MUTED, LINE, BG = "#1f2933", "#52606d", "#9aa5b1", "#ffffff"
C = dict(da="#e8f0fe", dm="#e6f4ea", sd="#fef7e0", ha="#fce8e6", pa="#f3e8fd", ag="#e0f2f1", grey="#f1f3f4")
NE = dict(F="#d93025", C="#f29900", S="#f9ab00", M="#1a73e8", N="#188038")
FONT = "font-family:Segoe UI,Arial,Helvetica,sans-serif"


def esc(s):
    return html.escape(str(s))


def box(x, y, w, h, title, lines=(), fill=C["grey"], stroke=LINE, tsize=14, lsize=12, bold=True):
    out = [f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="8" fill="{fill}" stroke="{stroke}" stroke-width="1.2"/>']
    ty = y + 20
    out.append(f'<text x="{x + 10}" y="{ty}" font-size="{tsize}" font-weight="{600 if bold else 400}" fill="{INK}">{esc(title)}</text>')
    for i, ln in enumerate(lines):
        out.append(f'<text x="{x + 10}" y="{ty + 18 + i * (lsize + 4)}" font-size="{lsize}" fill="{MUTED}">{esc(ln)}</text>')
    return "\n".join(out)


def arrow(x1, y1, x2, y2, label=None, color=INK):
    s = f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="{color}" stroke-width="1.6" marker-end="url(#ah)"/>'
    if label:
        s += f'<text x="{(x1 + x2) / 2 + 6}" y="{(y1 + y2) / 2 + 4}" font-size="12" fill="{MUTED}">{esc(label)}</text>'
    return s


def svg(w, h, body, title):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="100%" style="max-width:{w}px;{FONT}" '
            f'role="img" aria-label="{esc(title)}"><title>{esc(title)}</title>'
            f'<defs><marker id="ah" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto">'
            f'<path d="M0,0 L10,5 L0,10 z" fill="{INK}"/></marker></defs>'
            f'<rect width="{w}" height="{h}" fill="{BG}"/>{body}</svg>')


# ---------------- diagram 1: current flow ----------------
def current_svg():
    b = []
    X, W = 30, 470
    steps = [
        ("1  simulate() + features()", ["7-10 features per sample (daily or per-shift average, example)"], C["da"]),
        ("2  change = reading - baseline", ["baseline = mean of 5 healthy runs, one fixed reference"], C["dm"]),
        ("3  health per feature = 1 - 0.3 x change / alert", ["clipped 0..1;  at the alert h = 0.7;  h = 0 at 3.3 x alert"], C["dm"]),
        ("4  overall health = the lowest feature health", ["'worst' = that feature;  each sample judged on its own"], C["sd"]),
    ]
    y = 20
    for t, ls, f in steps:
        b.append(box(X, y, W, 58, t, ls, f)); b.append(arrow(X + W / 2, y + 58, X + W / 2, y + 78)); y += 78
    # decision
    b.append(f'<polygon points="{X + W / 2},{y} {X + W / 2 + 120},{y + 34} {X + W / 2},{y + 68} {X + W / 2 - 120},{y + 34}" fill="{C["sd"]}" stroke="{LINE}"/>')
    b.append(f'<text x="{X + W / 2}" y="{y + 39}" font-size="14" font-weight="600" text-anchor="middle" fill="{INK}">health &lt; 0.7 ?</text>')
    b.append(arrow(X + W / 2 - 120, y + 34, X + 40, y + 34))
    b.append(f'<text x="{X + 46}" y="{y + 26}" font-size="12" fill="{MUTED}">no</text>')
    b.append(box(X - 20, y + 44, 120, 40, '"none"', ["green"], "#e6f4ea", tsize=13))
    b.append(arrow(X + W / 2, y + 68, X + W / 2, y + 92, "yes"))
    y += 92
    rules = ["a  type check first (EXTRA feature of the machine type)",
             "b  safety-related checks (e.g. thermal runaway, limit switch)",
             "c  rank rules: the worse of two readings names it (RANK_)",
             "d  hints for mild cases (e.g. WEAK_HINT 12 mV)",
             "e  remaining faults in fixed order",
             "f  else  'unclear: analyst review'"]
    b.append(box(X, y, W, 30 + 16 * len(rules), "5  ordered if / elif rule list - first match wins", rules, C["ha"]))
    y += 30 + 16 * len(rules)
    b.append(arrow(X + W / 2, y, X + W / 2, y + 20)); y += 20
    b.append(box(X, y, W, 74, "6  message = fault name + numbers + action",
                 ["+ near-alert note on some safety checks (1.0-1.5 x alert):", "  'repeat the ... check at once to confirm'",
                  "return dict(health, fault, worst)"], C["ag"]))
    y_end = y + 74
    # right panel: catalogue + missing
    RX = 540
    b.append(box(RX, 20, 400, 112, "machine-catalogue.csv (not read by code)",
                 ["alert_limit  - same value as in the code", "alarm_limit  - text only (e.g. 'Maker limit')",
                  "action       - also written into the message", "no criticality, priority, role or time"], "#fff"))
    miss = ["no persistence or debounce - one noisy sample = fault", "no hysteresis - flips on/off near the alert",
            "no trend or rate of change", "no confidence, no second candidate", "no time to alarm / remaining life",
            "alarm level not used - alert and alarm look alike", "no priority, no roles, no response time",
            "no acknowledgement, shelving or escalation", "no sensor-validity check (stuck sensor = fault)",
            "no plant roll-up (README line only)"]
    b.append(box(RX, 150, 400, 34 + 16 * len(miss), "What does not exist (escalation stops here)", miss, "#fff4f2", stroke="#d93025"))
    H = max(y_end, 150 + 34 + 16 * len(miss)) + 20
    return svg(960, H, "\n".join(b), "Current detection flow in each machine module")


# ---------------- diagram 2: upgraded flow ----------------
def upgraded_svg():
    b = []
    lanes = [
        ("DA  data acquisition", C["da"], ["module simulate() + features()", "unchanged, imported read-only"]),
        ("DM  data manipulation", C["dm"], ["validity gate: missing, out of range (> 15 x alert),", "flat-line (3 identical), flags from 10.1",
                                            "robust baseline: median / MAD of 100 healthy runs", "r = change / alert  (found by probing detect())"]),
        ("SD  state detection", C["sd"], ["module detect() on cleaned data - its rules unchanged", "persistence: raise at 3 of 5, clear at health >= 0.8 x 3",
                                          "safety feature: retest at once - confirm or discard"]),
        ("HA  health assessment", C["ha"], ["fault name = module rule (majority of last 5)", "confidence = consistency x evidence x margin",
                                            "NE 107 status  F / C / S / M / N"]),
        ("PA  prognostics", C["pa"], ["EWMA of r, CUSUM onset, trend fit (last 20)", "warning when alert expected within 30 days",
                                      "time to alert and alarm (2 x alert), 80 % band"]),
        ("AG  advisory generation", C["ag"], ["priority = (criticality + safety) x urgency", "one record per machine: who, by when, action,",
                                              "safety retest; ack, shelve, step up if overdue"]),
    ]
    y = 20
    for i, (t, f, ls) in enumerate(lanes):
        h = 30 + 16 * len(ls)
        b.append(box(30, y, 560, h, t, ls, f))
        if i < len(lanes) - 1:
            b.append(arrow(310, y + h, 310, y + h + 18))
        y += h + 18
    yend = y
    # right: NE107 legend and outputs
    RX = 620
    b.append(f'<text x="{RX}" y="34" font-size="14" font-weight="600" fill="{INK}">NAMUR NE 107 status (used here)</text>')
    items = [("F", "failure: alarm (2 x alert) or stop fault"), ("C", "check function: sensor invalid / retest"),
             ("S", "out of specification: process cause"), ("M", "maintenance required: alert or trend"), ("N", "normal")]
    for i, (k, txt) in enumerate(items):
        yy = 50 + i * 28
        b.append(f'<rect x="{RX}" y="{yy}" width="26" height="20" rx="4" fill="{NE[k]}"/>')
        b.append(f'<text x="{RX + 13}" y="{yy + 15}" font-size="13" font-weight="700" fill="#fff" text-anchor="middle">{k}</text>')
        b.append(f'<text x="{RX + 36}" y="{yy + 15}" font-size="12" fill="{INK}">{esc(txt)}</text>')
    b.append(box(RX, 200, 320, 150, "Record (escalation output)",
                 ["machine, fault, NE 107 status", "priority Urgent / High / Medium / Low", "who + respond within (hours)",
                  "action (from machine-catalogue.csv)", "safety retest, confidence", "time to alarm, related faults"], "#fff"))
    b.append(box(RX, 370, 320, 96, "Sensor record (separate)",
                 ["who: I&C technician (see 10.1)", "reading replaced by baseline", "lists the faults that are now blind"], "#fff8e1"))
    b.append(f'<text x="{RX}" y="{490}" font-size="12" fill="{MUTED}">Layers after ISO 13374 / MIMOSA OSA-CBM.</text>')
    b.append(f'<text x="{RX}" y="{506}" font-size="12" fill="{MUTED}">All limits and roles are example values.</text>')
    return svg(960, max(yend, 520) + 10, "\n".join(b), "Upgraded detection, evaluation and escalation chain")


# ---------------- diagram 3: escalation ladder ----------------
def ladder_svg():
    b = []
    rungs = [("Urgent", "#d93025", "shift manager + safety officer", "15 min", "operator makes safe; emergency work order; restart after safety retest"),
             ("High", "#e8710a", "CM engineer", "4 h", "confirm; planner raises work order within 24 h"),
             ("Medium", "#f9ab00", "CM engineer", "3 days", "planned into the next stop"),
             ("Low", "#1a73e8", "CM engineer weekly list", "1 week", "watch the trend")]
    for i, (p, col, who, t, nxt) in enumerate(rungs):
        y = 20 + i * 74
        b.append(f'<rect x="30" y="{y}" width="120" height="58" rx="8" fill="{col}"/>')
        b.append(f'<text x="90" y="{y + 35}" font-size="16" font-weight="700" fill="#fff" text-anchor="middle">{p}</text>')
        b.append(box(160, y, 560, 58, f"{who}  -  respond within {t}", [nxt], "#fff"))
        if i:
            b.append(f'<path d="M 740 {y + 29} C 780 {y + 29}, 780 {y - 45}, 740 {y - 45}" fill="none" stroke="{INK}" stroke-width="1.4" marker-end="url(#ah)"/>')
    b.append(f'<text x="788" y="140" font-size="12" fill="{MUTED}">not acknowledged</text>')
    b.append(f'<text x="788" y="156" font-size="12" fill="{MUTED}">in time: one rung up</text>')
    b.append(box(30, 322, 690, 46, "Sensor invalid (NE 107 C): I&C technician", ["priority Low to Medium by machine criticality; High if a safety reading is blind"], "#fff8e1"))
    b.append(box(30, 380, 690, 62, "Priority = consequence x urgency  (example)",
                 ["consequence: criticality A 3 / B 2 / C 1, +1 if safety;  urgency: F 3, alert with safety or alarm <= 14 days 2, else 1",
                  "Urgent >= 9,  High >= 6,  Medium >= 2,  else Low"], "#fff"))
    return svg(900, 456, "\n".join(b), "Escalation ladder (example)")


# ---------------- page ----------------
def table(rows, head):
    th = "".join(f"<th>{esc(h)}</th>" for h in head)
    tr = "".join("<tr>" + "".join(f"<td>{c}</td>" for c in r) + "</tr>" for r in rows)
    return f"<table><thead><tr>{th}</tr></thead><tbody>{tr}</tbody></table>"


def chip(s):
    return f'<span class="chip" style="background:{NE.get(s, "#999")}">{s}</span>'


def page(s1, s2, s3):
    a, h, c = R["m9_5_ups_battery"], R["m8_6_hydraulic_unit"], R["m7_4_crane_hoist"]
    cmp_rows = [
        ["Healthy 200 days: false alarms", f"{a['healthy']['cur_raises']} &rarr; {a['healthy']['upg_raises']}",
         f"{h['healthy']['cur_raises']} &rarr; {h['healthy']['upg_raises']}", f"{c['healthy']['cur_raises']} &rarr; {c['healthy']['upg_raises']}"],
        ["One-day spike: false alarms", f"{a['spike']['cur_raises']} &rarr; {a['spike']['upg_raises']}",
         f"{h['spike']['cur_raises']} &rarr; {h['spike']['upg_raises']}", f"{c['spike']['cur_raises']} &rarr; {c['spike']['upg_raises']}"],
        ["Stuck sensor: samples wrongly named a machine fault (of 500)", f"{a['sensor']['cur_wrong_after']} &rarr; {a['sensor']['upg_alarm_after']}",
         f"{h['sensor']['cur_wrong_after']} &rarr; {h['sensor']['upg_alarm_after']}", f"{c['sensor']['cur_wrong_after']} &rarr; {c['sensor']['upg_alarm_after']}"],
        ["Slow fault: alarm switched on (chatter)", f"{a['ramp']['cur_chatter']} &rarr; {a['ramp']['upg_chatter']}",
         f"{h['ramp']['cur_chatter']} &rarr; {h['ramp']['upg_chatter']}", f"{c['ramp']['cur_chatter']} &rarr; {c['ramp']['upg_chatter']}"],
        ["Slow fault: first warning, days vs noise-free alert crossing (current &rarr; upgrade)",
         f"{a['ramp']['x_cur_first']:+.1f} &rarr; {a['ramp']['x_upg_warn']:+.1f}", f"{h['ramp']['x_cur_first']:+.1f} &rarr; {h['ramp']['x_upg_warn']:+.1f}",
         f"{c['ramp']['x_cur_first']:+.1f} &rarr; {c['ramp']['x_upg_warn']:+.1f}"],
        ["Slow fault: upgrade confirmed alarm, days vs crossing", f"{a['ramp']['x_upg_conf']:+.1f}", f"{h['ramp']['x_upg_conf']:+.1f}", f"{c['ramp']['x_upg_conf']:+.1f}"],
        ["Sudden fault: delay current &rarr; upgrade (days)", f"{a['step']['cur_first']:.0f} &rarr; {a['step']['upg_conf_ok']:.0f} (safety retest)",
         f"{h['step']['cur_first']:.0f} &rarr; {h['step']['upg_conf_ok']:.0f} (3 of 5)", f"{c['step']['cur_first']:.0f} &rarr; {c['step']['upg_conf_ok']:.0f} (safety retest)"],
        ["Correct fault name when alarmed", "100 % &rarr; 100 %", "100 % &rarr; 100 %", "100 % &rarr; 100 %"],
    ]
    # worked example
    tr_rows = []
    for x in TR:
        if x["t"] > 76:
            break
        ta = f"{x['to_alert'][0]:.0f} ({x['to_alert'][1]:.0f}-{x['to_alert'][2]:.0f})" if x["to_alert"] and x["source"] == "trend" else ""
        ev = "; ".join(x["events"])
        tr_rows.append([x["t"], f"{x['change']:+.1f}", f"{x['r']:.2f}", esc(x["current"]), f"{x['ewma']:.2f}", ta,
                        chip(x["status"]), esc(x["priority"] or ""), esc(ev)])
    first_warn = next(x for x in TR if x["source"] == "trend")
    first_conf = next(x for x in TR if x["source"] == "machine")
    first_f = next((x for x in TR if x["status"] == "F"), None)
    first_retest = next(x for x in TR if any("did not repeat" in e for e in x["events"]))
    cur_on = sum(1 for p, q in zip(TR, TR[1:]) if q["current"] != "none" and p["current"] == "none") + (TR[0]["current"] != "none")
    rec = next(e for x in TR for e in x["events"] if e.startswith("record"))
    steps = f"""
<ol class="steps">
<li><b>Day {first_retest['t']}.</b> One brake test reads <b>{first_retest['change']:+.1f} mm</b> (r = {first_retest['r']:.2f}, past the 10 mm alert).
 <i>Today:</i> "brake wear" plus a note to repeat the test. <i>Upgrade:</i> brake distance is a safety reading, so the engine retests at once.
 The retest stays under the alert, so it is logged and no alarm is raised.</li>
<li><b>Day {first_warn['t']}.</b> The smoothed value (EWMA) reaches {first_warn['ewma']:.2f} and the 20-day trend is clearly rising.
 The engine forecasts the alert in about <b>{first_warn['to_alert'][0]:.0f} days ({first_warn['to_alert'][1]:.0f}&ndash;{first_warn['to_alert'][2]:.0f})</b>.
 Status {chip('M')} trend warning, priority <b>{first_warn['priority']}</b>: CM engineer within 72 h. {esc(rec[0].upper() + rec[1:])}.</li>
<li><b>Day {first_conf['t']}.</b> Another reading of {first_conf['change']:+.1f} mm, and the retest repeats it: <b>confirmed at once</b>.
 Same record, now {chip('M')} confirmed, priority <b>{first_conf['priority']}</b> (crane = A, brake = safety): CM engineer within 4 h,
 work order within 24 h. Action from the catalogue: "Adjust or reline brake; retest with rated load".</li>
""" + (f"""<li><b>Day {first_f['t']}.</b> The change passes 2 &times; alert (20 mm, example alarm). Status {chip('F')}, priority
 <b>{first_f['priority']}</b>: shift manager and safety officer within 15 min. The hoist is made safe.</li>""" if first_f else "") + f"""
<li><b>Meanwhile, today's logic</b> switched its alarm on <b>{cur_on} times</b> between day {TR[0]['t']} and day {TR[-1]['t']}.
 It never said how soon, who should act, or that 24 mm is worse than 11 mm.</li>
</ol>"""
    css = """
body{margin:0;background:#f8f9fa;color:#1f2933;font:16px/1.55 'Segoe UI',Arial,Helvetica,sans-serif}
main{max-width:1000px;margin:0 auto;padding:24px}
h1{font-size:28px;margin:8px 0 4px} h2{font-size:21px;margin:36px 0 8px;border-bottom:2px solid #e4e7eb;padding-bottom:4px}
.lead{font-size:18px;color:#3e4c59} .card{background:#fff;border:1px solid #e4e7eb;border-radius:10px;padding:16px;margin:12px 0}
table{border-collapse:collapse;width:100%;font-size:14px;background:#fff} th,td{border:1px solid #e4e7eb;padding:6px 8px;text-align:left;vertical-align:top}
th{background:#f1f3f4} .chip{display:inline-block;min-width:20px;text-align:center;color:#fff;font-weight:700;border-radius:4px;padding:0 5px}
.note{font-size:14px;color:#52606d} .steps li{margin:8px 0} .grid{display:grid;grid-template-columns:1fr 1fr;gap:12px}
@media(max-width:760px){.grid{grid-template-columns:1fr}} .tbl-wrap{overflow-x:auto}
"""
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Detect, evaluate, escalate - how it works and the upgrade</title><style>{css}</style></head>
<body><main>
<h1>Detect &rarr; evaluate &rarr; escalate</h1>
<p class="lead">How a machine fault is found, named and passed on in the Plant Condition Monitoring modules today, and what the upgrade adds.
Simulated data only. Limits, criticality and response times are <b>example</b> values.</p>

<div class="grid">
<div class="card"><b>Today, in one breath</b><br>Each reading is compared with a healthy average and turned into a 0&ndash;1 health score
(0.7 = at the alert). The worst score decides. Below 0.7, a fixed rule list picks one fault name and writes the action into the message.
Then it stops: no alarm level, no priority, no person, no deadline. One noisy sample is enough.</div>
<div class="card"><b>Upgrade, in one breath</b><br>Check the sensor first. Use a sturdier reference. Believe a fault only after 3 of 5 samples
(safety readings: retest at once). Watch the trend and say <i>when</i>. Give a confidence. Turn the result into a status, a priority and a
named person with a deadline, who is reminded if nobody reacts.</div>
</div>

<h2>1. Current pipeline (inside every module)</h2>
{s1}
<p class="note">Traced cases: a 9.5 weak cell with a 41 mV spread gives health 0.59 &rarr; "weak cell". At 19 mV it is health 0.81 &rarr; "none",
and nothing records that it is growing. On 8.6, filter dP health 0.52 and particle code health 0.60: the rank rule names "filter clogging", with no confidence
given although the margin is only 0.08. Details in current-logic.md.</p>

<h2>2. Upgraded pipeline (cm_engine wraps the module; its rules stay)</h2>
{s2}

<h2>3. Escalation ladder</h2>
{s3}

<h2>4. Worked example: 7.4 crane brake slowly wearing (demo, seed 0)</h2>
<p>The stopping distance grows from day 30. Without noise it would cross the 10 mm alert on day 55. Each row is one day.
<i>r</i> = change &divide; alert (1.00 = at the alert). EWMA = smoothed r.</p>
{steps}
<div class="tbl-wrap">{table(tr_rows, ["day", "change mm", "r", "today's logic", "EWMA", "alert in (days)", "status", "priority", "upgrade events"])}</div>

<h2>5. Comparison over 3 machines &times; 10 runs each</h2>
<div class="tbl-wrap">{table(cmp_rows, ["", "9.5 UPS battery", "8.6 hydraulic unit", "7.4 crane"])}</div>
<p class="note">Where it does <b>not</b> help: fault names were already right. Confidence is not yet validated (no wrong names to test it on).
Non-safety sudden faults are confirmed 2 days later (3 of 5). A stuck <i>safety</i> sensor would pass a retest that uses the same sensor,
so the retest must be independent. The time to alarm is a straight line, not a full remaining-life model. Much of the crane's
healthy false alarms came from the 5-run baseline itself. Full story in comparison.md.</p>

<h2>6. Words used</h2>
<p class="note">CM condition monitoring &middot; EWMA exponentially weighted moving average &middot; CUSUM cumulative sum &middot; MAD median absolute deviation &middot;
NE 107 NAMUR status signals (F failure, C check function, S out of specification, M maintenance required) &middot; ISA-18.2 / IEC 62682 / EEMUA 191 alarm-management guides &middot;
ISO 13374 CM data-processing layers &middot; I&amp;C instrument and control &middot; RUL remaining useful life.</p>
</main></body></html>"""


def main():
    os.makedirs(os.path.join(HERE, "diagrams"), exist_ok=True)
    s1, s2, s3 = [d.replace('id="ah"', f'id="ah{i}"').replace("url(#ah)", f"url(#ah{i})")
                  for i, d in enumerate((current_svg(), upgraded_svg(), ladder_svg()), 1)]
    for name, s in (("current-flow.svg", s1), ("upgraded-flow.svg", s2), ("escalation-ladder.svg", s3)):
        with open(os.path.join(HERE, "diagrams", name), "w", encoding="utf-8") as fh:
            fh.write('<?xml version="1.0" encoding="UTF-8"?>\n' + s)
    with open(os.path.join(HERE, "show-me.html"), "w", encoding="utf-8") as fh:
        fh.write(page(s1, s2, s3))
    print("written: diagrams/*.svg, show-me.html")


if __name__ == "__main__":
    main()
