r"""72-hour plant story for edge monitoring (28 Dec 2026). Five machines, one edge box each, one reading per hour.

What happens (hour = hours after Mon 4 Jan 2027 00:00):
   0      commissioning: every box records its normal reference (5 healthy runs) and sends a copy to the server
  12-71   gearbox GB103: pitting starts and grows slowly (severity 0.05 -> 1.0 by hour 60)
  20-29   network of area A down (pump, motor, gearbox): boxes keep judging and buffer; at 25 a technician taps the
          gearbox tag and takes a portable reading
  34-39   motor MO102: vibration sensor cable broken -> "sensor fault", not a machine fault; portable reading at 36;
          cable repaired at 40
  44-51   conveyor CV104: edge box dead; server notices the silence; tag tap + portable reading at 47; replacement box
          at 52 gets the reference back from the server copy (the machine was not repaired, so no new reference)
  50-61   pump PU101: outer race bearing fault; bearing changed at 62 (repair logged); new reference recorded at 64
  55-58   server down: every box keeps judging and buffering
  66-68   transformer TR105 runs in an overload band that has no reference -> "no reference", not an alarm

Writes scenario-log.txt, scenario-report.md and scenario-state.json. Run twice: the files must be identical.
Run: python -I scenario.py
"""
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import edge as E                                      # noqa: E402

HOURS = 72
AREA = {"PU101": "A", "MO102": "A", "GB103": "A", "CV104": "B", "TR105": "B"}


def gear_sev(t):
    return min(1.0, 0.05 + (t - 12) * 0.95 / 48)


def condition(mid, t):
    """The true state of each machine at hour t: (fault, severity, band, sensor_broken)."""
    if mid == "GB103" and t >= 12:
        return "pitting", gear_sev(t), "normal", False
    if mid == "PU101" and 50 <= t < 62:
        return "outer_race", 0.8, "normal", False
    if mid == "MO102" and 34 <= t <= 39:
        return "healthy", 1.0, "normal", True
    if mid == "TR105" and 66 <= t <= 68:
        return "healthy", 1.0, "overload", False
    return "healthy", 1.0, "normal", False


def break_sensor(raw):
    """Broken cable on the vibration channel: the signal goes flat."""
    raw = dict(raw)
    raw["x"] = raw["x"] * 0.0
    return raw


def run():
    srv = E.Server()
    nodes = {mid: E.EdgeNode(mid, ch, mod, AREA[mid]) for mid, (ch, mod) in E.MACHINES.items()}
    phone = E.PortableMeter()
    log, rows = [], []
    net_up = {"A": True, "B": True}

    def note(t, text):
        log.append(f"{E.stamp(t)}  {text}")

    def link_of(area):
        return lambda msg: net_up[area] and srv.receive(msg)

    # commissioning
    for i, (mid, n) in enumerate(nodes.items()):
        ref = n.record_reference("normal", range(50000 + 10 * i, 50005 + 10 * i), 0)
        srv.ref_copy.setdefault(n.point, {})["normal"] = json.loads(json.dumps(ref))
        note(0, f"{mid} commissioning: normal reference recorded ({len(ref['features'])} features), copy sent to server")

    peak_buffer = {mid: 0 for mid in nodes}
    msg_bytes = []
    for t in range(HOURS):
        srv.now = E.stamp(t)
        # events
        if t == 20: net_up["A"] = False; note(t, "network of area A DOWN")
        if t == 30: net_up["A"] = True; note(t, "network of area A back")
        if t == 44: nodes["CV104"].alive = False; note(t, "CV104 edge box DEAD (power supply failed)")
        if t == 52:
            old = nodes["CV104"]
            n = E.EdgeNode("CV104", *E.MACHINES["CV104"], AREA["CV104"])
            n.box = "CV104-B2"
            n.tag = old.tag                        # the tag is on the machine's label, not in the box
            n.restore_reference("normal", srv.ref_copy[n.point]["normal"])
            nodes["CV104"] = n
            note(t, "CV104 replacement box CV104-B2 fitted; reference restored from the server copy "
                    f"(dated {n.refs['normal']['date']})")
        if t == 55: srv.up = False; note(t, "SERVER DOWN")
        if t == 59: srv.up = True; note(t, "server back")
        if t == 62: srv.log_repair(nodes["PU101"].point, t); note(t, "PU101 bearing changed (repair logged on the server)")
        if t == 64:
            n = nodes["PU101"]
            ref = n.record_reference("normal", range(60000, 60005), t)
            srv.ref_copy[n.point]["normal"] = json.loads(json.dumps(ref))
            note(t, "PU101 new normal reference recorded after the repair, copy sent to server")

        # readings
        for i, (mid, n) in enumerate(nodes.items()):
            fault, sev, band, broken = condition(mid, t)
            raw = n.ad.raw(fault, sev, seed=100000 + 1000 * i + t)
            if broken:
                raw = break_sensor(raw)
            msg = n.measure(raw, band, t)
            if msg is not None:
                msg_bytes.append(len(json.dumps(msg, sort_keys=True, separators=(",", ":")).encode()))
                rows.append(dict(t=t, machine=mid, truth=f"{fault} {sev:.2f}" if fault != "healthy" else "healthy",
                                 status=msg["status"], health=msg["health"], fault=msg["fault"]))
            n.send(link_of(n.area))
            peak_buffer[mid] = max(peak_buffer[mid], len(n.outbox.q))

        # technician actions
        if t == 25:
            pay, cond = phone.tap(nodes["GB103"].tag)
            note(t, f"technician taps GB103 tag (network down): {pay}, last condition {cond['t']}: {cond['s']}, "
                    f"health {cond['h']}, '{cond['f'][:60]}'")
            n = nodes["GB103"]; f, s, _, _ = condition("GB103", t)
            m = phone.reading(n.tag, n.ad, n.ad.raw(f, s, seed=900000 + t), t)
            note(t, f"portable reading GB103 against the tag's reference: {m['status']}, health {m['health']}")
        if t == 36:
            n = nodes["MO102"]
            m = phone.reading(n.tag, n.ad, n.ad.raw("healthy", 1.0, seed=900000 + t), t)
            note(t, f"portable reading MO102 with the technician's own sensor: {m['status']}, health {m['health']} "
                    f"(the motor itself is fine)")
        if t == 47:
            n = nodes["CV104"]
            pay, cond = phone.tap(n.tag)
            note(t, f"technician taps CV104 tag (box dead): last condition {cond['t']}: {cond['s']}, health {cond['h']}")
            m = phone.reading(n.tag, n.ad, n.ad.raw("healthy", 1.0, seed=900000 + t), t)
            note(t, f"portable reading CV104 against the tag's reference: {m['status']}, health {m['health']}")
        phone.outbox.flush(lambda msg: srv.receive(msg))
        srv.watchdog(t, [n.point for n in nodes.values()])

    log += [f"{x[:16]}  SERVER: {x[17:]}" for x in srv.log]
    log.sort(key=lambda x: x[:16])
    return srv, nodes, phone, log, rows, peak_buffer, msg_bytes


def first(rows, mid, cond):
    for r in rows:
        if r["machine"] == mid and cond(r):
            return r
    return None


def report(srv, nodes, phone, log, rows, peak, msg_bytes):
    L = []
    w = L.append
    sent = sum(len(v) for v in srv.history.values())
    raw_mb = sum(n.raw_bytes_seen for n in nodes.values()) / 1e6
    cond_kb = sum(msg_bytes) / 1e3
    gear = first(rows, "GB103", lambda r: r["status"] == "alert")
    pump = first(rows, "PU101", lambda r: r["status"] == "alert")
    false_alarms = [r for r in rows if r["truth"] == "healthy" and r["status"] == "alert"]
    w("# Edge monitoring: 72-hour plant story\n")
    w("Written 28 Dec 2026 by `scenario.py` (run it again to reproduce every number; two runs give identical files).\n")
    w("## The story\n")
    w("- **Task:** every machine should know its own normal condition, judge its current condition on the spot and send "
      "only that condition. When one part fails (sensor, network, edge box, server), another part must take over.")
    w("- **Problem:** sending raw signals all the time needs a fast network and a working server; when either is down, "
      "nobody knows the machine's condition.")
    w("- **Solution tested here:** one small edge box per machine keeps the normal reference, judges each reading with the "
      "machine-guide module, sends a short condition message, keeps messages while the link is down, and writes the latest "
      "condition into the RFID/NFC tag on the machine's label. A technician's phone can read that tag and judge a "
      "portable reading against the reference stored on it, with nothing else working.\n")
    w("## How to read the numbers\n")
    w("- **health** runs from 1 (same as the machine's own normal reference) to 0 (at or past the alarm limit). Below 0.7 the "
      "box names a fault and the status is **alert**. This is the same rule the 64 machine-guide modules use.")
    w("- **status**: ok, alert, sensor_fault (the measuring chain is broken, the machine is not judged), no_reference (no "
      "normal reference for the current operating band, so no judgement).")
    w("- **seq** is the number each box gives its messages (1, 2, 3 ...). A missing number on the server = a lost message.")
    w("- Times are hours after Monday 4 Jan 2027 00:00; one reading per machine per hour.\n")
    w("## Results\n")
    w("| check | result | what it means |")
    w("|---|---|---|")
    w(f"| messages received by the server | {sent} | 5 boxes x 72 hours = 360 possible, minus 8 hours of the dead conveyor box = 352 from boxes, plus 3 portable readings |")
    w(f"| lost messages (gaps in seq) | {sum(len(v) for v in srv.gaps.values())} | every message held during the network and server outages arrived later |")
    w(f"| duplicates dropped | {srv.dupes} | a message sent twice is stored once |")
    w(f"| most messages held in one box | {max(peak.values())} ({max(peak, key=peak.get)}) | the backlog during the longest outage (10 h network) |")
    w(f"| data sent as conditions | {cond_kb:.0f} kB (about {sum(msg_bytes) / len(msg_bytes):.0f} bytes per message) | instead of {raw_mb:.0f} MB of raw signals: {raw_mb * 1e3 / cond_kb:.0f} times less |")
    w(f"| false alarms on healthy machines | {len(false_alarms)} of {sum(1 for r in rows if r['truth'] == 'healthy')} healthy readings | |")
    if gear:
        w(f"| gearbox pitting first alert | hour {gear['t']}, severity {gear_sev(gear['t']):.2f}, health {gear['health']} | pitting started at hour 12 with severity 0.05 and grows by 0.02 per hour |")
    if pump:
        w(f"| pump bearing first alert | hour {pump['t']}, health {pump['health']} | the fault was set at hour 50 |")
    w(f"| tag writes | {', '.join(f'{m} {n.tag.writes}' for m, n in nodes.items())} | written on a change or every 6 h, not every hour |")
    w(f"| route tasks | {len(srv.tasks)} opened, {sum(not tk['open'] for tk in srv.tasks)} closed | see the task table |\n")
    w("## What took over when something failed\n")
    w("| failure | hours | what kept working |")
    w("|---|---|---|")
    w("| network area A | 20-29 | the three boxes kept judging and held their messages; the server opened 'no data' tasks after 2 h; the technician read the gearbox tag and took a portable reading; when the network came back the held messages arrived in order and the tasks closed |")
    w("| motor vibration sensor cable | 34-39 | the box sent 'sensor fault' instead of a false machine fault; a portable reading showed the motor itself was fine; the task closed when the repaired sensor gave a good reading |")
    w("| conveyor edge box | 44-51 | the server noticed the silence; the tag still held the last condition and the reference; the portable reading used that reference; the replacement box got the reference back from the server copy |")
    w("| server | 55-58 | all boxes kept judging and holding messages; nothing was lost |")
    w("| transformer in a band with no reference | 66-68 | 'no reference' instead of an alarm: a reading taken at overload is not compared with the normal-load reference |\n")
    w("## Route tasks\n")
    w("| point | opened | why | closed | closed by |")
    w("|---|---|---|---|---|")
    for tk in srv.tasks:
        w(f"| {tk['point']} | {tk['opened']} | {tk['why']} | {tk['closed'] or 'OPEN'} | {tk['how'] or ''} |")
    w("\n## Health every 6 hours\n")
    w("| hour | " + " | ".join(nodes) + " |")
    w("|---|" + "---|" * len(nodes))
    for t in range(0, HOURS, 6):
        cells = []
        for mid in nodes:
            r = next((r for r in rows if r["t"] == t and r["machine"] == mid), None)
            cells.append("box dead" if r is None else (str(r["health"]) if r["health"] is not None else r["status"]) +
                         (" alert" if r and r["status"] == "alert" else ""))
        w(f"| {t} | " + " | ".join(cells) + " |")
    w("\n## Final state on the server\n")
    w("| machine | status | last message | health | fault or note |")
    w("|---|---|---|---|---|")
    for mid, n in nodes.items():
        m = srv.last.get(n.point, {})
        w(f"| {mid} ({n.chapter}) | {srv.status(n.point)} | {m.get('time')} ({m.get('source')}) | {m.get('health')} | {str(m.get('fault'))[:110]} |")
    w("\n## Limits\n")
    w("- Everything here is software: the boxes, the network, the server and the tag are simulated. The tag image follows the "
      "NFC Type 5 layout (capability container + NDEF text records), but it has not been written to a real chip.")
    w("- The machine-guide modules do not model load, so the operating-band logic is only tested by the 'no reference' case.")
    w("- The portable reading uses the same simulated signals as the box; a real portable meter has its own sensor, mounting "
      "and calibration, so its numbers differ a little from the fixed sensor's.")
    w("- A route reading is a safety net, not an equal replacement: it is one reading, not one per hour.")
    w("- Condition monitoring is not a safety system: trips (overpressure, overspeed) stay separate and hard-wired.\n")
    w("## Event log\n")
    w("```")
    L += log
    w("```")
    return "\n".join(L) + "\n"


def main():
    srv, nodes, phone, log, rows, peak, msg_bytes = run()
    (HERE / "scenario-log.txt").write_text("\n".join(log) + "\n", encoding="utf-8")
    (HERE / "scenario-report.md").write_text(report(srv, nodes, phone, log, rows, peak, msg_bytes), encoding="utf-8")
    state = dict(last={p: m for p, m in sorted(srv.last.items())}, tasks=srv.tasks, gaps={f"{k[0]}/{k[1]}": v for k, v in sorted(srv.gaps.items())},
                 dupes=srv.dupes, tags={m: n.tag.mem.rstrip(b"\x00").hex() for m, n in nodes.items()}, rows=rows)
    (HERE / "scenario-state.json").write_text(json.dumps(state, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    print(f"{len(rows)} readings, {sum(len(v) for v in srv.history.values())} messages on the server, "
          f"{sum(len(v) for v in srv.gaps.values())} lost, {len(srv.tasks)} route tasks")


if __name__ == "__main__":
    main()
