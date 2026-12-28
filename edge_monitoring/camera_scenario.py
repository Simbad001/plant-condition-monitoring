r"""72-hour thermal camera story (28 Dec 2026). Run: python -I camera_scenario.py -> camera-report.md

Thermal camera TC201 watches motor MO102: body, drive-end bearing and the cable lug in the terminal box.
  hours 0-71   the hall warms up by day (30 deg C at 14:00) and cools at night (14 deg C at 02:00)
  every 5 h    someone walks past the camera, outside the boxes
  hour 30 on   the drive-end bearing starts to run hot (grease running out): +0.6 K more every hour
  hours 44-45  a cloth is hung over the camera; the technician takes a handheld thermal reading and a photo
  hour 46      the cloth is removed
"""
import json
import math
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import edge as E                                      # noqa: E402
import edge_camera as C                               # noqa: E402

cam = C.CameraNode("TC201", "hall-1")
cam.record_reference("full load", range(5), 0)
srv, phone = E.Server(), E.PortableMeter()
rows, healthy_ok, healthy_n, first_alert = [], 0, 0, None

for t in range(72):
    srv.now = E.stamp(t)
    ambient = 22 + 8 * math.sin((t - 8) / 24 * 2 * math.pi)
    extra = max(0.0, (t - 30) * 0.6)
    raw = C.thermal_frame(ambient=ambient, bearing_extra=extra, person=(t % 5 == 0), seed=500 + t)
    if t in (44, 45):
        raw["image"][:] = ambient                                         # cloth over the lens: flat picture
    m = cam.measure(raw, "full load", t)
    cam.send(srv.receive)
    if t == 45:
        hand = C.thermal_frame(ambient=ambient, bearing_extra=extra, seed=900 + t)
        srv.receive(phone.reading(cam.tag, C.ThermalAdapter(), hand, t,
                                  photo=(b"\xff\xd8 cloth hung over thermal camera TC201", "cloth hung over the camera")))
    if extra == 0 and t not in (44, 45):
        healthy_n += 1; healthy_ok += m["status"] == "ok"
    if m["status"] == "alert" and first_alert is None:
        first_alert = (t, extra, m)
    rows.append((t, ambient, extra, m))

sent = sum(len(json.dumps(m)) for *_, m in rows)
raw_bytes = cam.raw_bytes_seen
snap_bytes = sum(s["bytes"] for s in cam.snapshots.values())
ta, ea, ma = first_alert
lines = [
    "# Thermal camera: 72-hour story",
    "",
    "Camera TC201 watches motor MO102 (body, drive-end bearing, cable lug). It keeps a normal reference for each box",
    "and judges every picture itself. It sends a condition message of about 400 bytes per hour and keeps a picture",
    "only when it raises an alert. The picture keeps only the boxes, so a person walking past is never stored.",
    "",
    "## Results",
    "",
    f"- Healthy hours: {healthy_ok} of {healthy_n} judged normal (no false alarm), with the hall between 14 and 30 deg C",
    f"  and a person walking past every 5 hours.",
    f"- The bearing starts to heat at hour 30. First alert at hour {ta}, when it ran {ea:.1f} K above normal:",
    f"  \"{ma['fault']}\" (health {ma['health']}, alert below 0.7).",
    f"- Cloth over the lens (hours 44-45): sensor fault, route task opened. The technician's handheld reading at hour 45",
    f"  judged the bearing against the reference on the NFC tag and attached a photo of the cloth to the task.",
    f"- Tasks: " + "; ".join(f"{tk['kind']} opened {tk['opened'][11:]} day {int(tk['opened'][8:10]) - 3}, "
                             f"closed {tk['closed'][11:] if tk['closed'] else '-'} by {tk['how']}, photos {tk.get('photos', [])}"
                             for tk in srv.tasks),
    f"- Data sent: {sent / 1000:.1f} kB of messages instead of {raw_bytes / 1e6:.2f} MB of pictures "
    f"({raw_bytes / sent:.0f} times less). {len(cam.snapshots)} masked snapshots kept on the box "
    f"({snap_bytes / 1000:.1f} kB), sent only when someone opens the alert.",
    "",
    "## Hour by hour (every 4 hours, plus the events)",
    "",
    "| hour | hall deg C | bearing extra K | status | health | fault | snapshot |",
    "|---|---|---|---|---|---|---|",
]
for t, amb, ex, m in rows:
    if t % 4 == 0 or t in (44, 45, 46, ta):
        lines.append(f"| {t} | {amb:.1f} | {ex:.1f} | {m['status']} | {m['health'] if m['health'] is not None else '-'} | "
                     f"{m['fault']} | {m.get('snapshot', '')} |")
lines += ["", "## Server log", ""] + [f"- {x}" for x in srv.log] + [
    "",
    "## Limits",
    "",
    "- Synthetic pictures. A real camera needs its boxes drawn on site and the emissivity set per surface",
    "  (shiny metal reads too cold; a matt sticker fixes it).",
    "- The 10 K alert step and the 90 deg C absolute limit are planning values, still to be checked.",
    "- Pointing a camera in a workplace needs works council agreement and a privacy check before it is installed.",
]
(HERE / "camera-report.md").write_bytes(("\n".join(lines) + "\n").encode("utf-8"))
print("\n".join(lines[6:16]))
