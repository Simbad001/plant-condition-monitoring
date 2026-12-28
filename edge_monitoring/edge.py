r"""Edge monitoring: each machine keeps its own normal reference, judges its current condition on the spot and sends
only that condition (28 Dec 2026).

Parts (all simulated in software; see README.md for what real hardware would do):
  Adapter        calls one machine-guide module (machine_guide, read-only) in one uniform way
  SensorCheck    tells "the sensor is broken" apart from "the machine is faulty"
  NfcTag         memory image of an ISO 15693 (NFC Type 5) tag: CC + NDEF message with two text records
                 record 1 = the label payload "URN:PCM:<ID>" (same text as the QR code from modules/labels.js)
                 record 2 = "PCM-COND/1 {...}" the latest condition + the normal reference, written by the edge node
  Outbox         store-and-forward queue on the edge node (messages wait here while the network or server is down)
  EdgeNode       one box per machine: reference per operating band, measure -> judge -> message -> outbox + tag
  Server         receives messages, drops duplicates, finds gaps, notices silent nodes, opens/closes route tasks,
                 keeps a backup copy of every reference
  PortableMeter  the technician's fallback: reads the tag, takes a reading and judges it against the reference on the tag

Run: python -I scenario.py   (the 72-hour plant story)      python -I test_edge.py   (the tests)
"""
import hashlib
import importlib
import json
import math
import re
import sys
from datetime import datetime, timedelta
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
GUIDE = HERE.parent / "machine_guide"
for _d in [GUIDE] + sorted(GUIDE.glob("modules/family_*")):
    if str(_d) not in sys.path:
        sys.path.insert(0, str(_d))

START = datetime(2027, 1, 4, 0, 0)          # scenario clock: step t = hours after this time
ALERT_HEALTH = 0.7                           # same rule as the 64 modules: a fault is named below 0.7
COND_PREFIX = "PCM-COND/1 "


def stamp(t):
    """t = hours after START (scenario and tests) or a real datetime (live boxes)."""
    when = t if isinstance(t, datetime) else START + timedelta(hours=t)
    return when.strftime("%Y-%m-%dT%H:%M")


def hours(t):
    return t.timestamp() / 3600 if isinstance(t, datetime) else float(t)


def r4(v):
    """4 significant digits, so messages and tag records stay small and identical from run to run."""
    v = float(v)
    if v == 0 or not math.isfinite(v):
        return v
    return float(f"{v:.4g}")


def shown_health(h):
    """Health as sent: rounded DOWN to 2 decimals, so the number and the status always agree. Rounding to the nearest
    value would show 0.6999 as 0.70 (normal) while it is below the 0.7 alert line. The 1e-9 absorbs float error
    (0.29 * 100 = 28.999...). The shared cases in docs/shared-cases check this against PlantPulse."""
    return math.floor(float(h) * 100 + 1e-9) / 100


# ---------------------------------------------------------------- machine adapters
class Adapter:
    """One machine-guide module behind one interface: raw(fault, sev, seed) -> raw signal, feats(raw) -> reference
    features, judge(raw, ref) -> dict(health, fault). The module files are only imported, never changed."""

    def __init__(self, label, modname):
        self.label, self.modname = label, modname
        self.m = importlib.import_module(modname)
        self.pump = modname == "m1_1_centrifugal_pump"

    def raw(self, fault="healthy", sev=1.0, seed=0):
        s = self.m.simulate(fault, sev, seed=seed)
        return s[1] if self.pump else s

    def feats(self, raw):
        return self.m.features(raw, 25600) if self.pump else self.m.features(raw)

    def judge(self, raw, ref):
        r = self.m.detect(raw, 25600, ref) if self.pump else self.m.detect(self.m.features(raw), ref)
        return dict(health=float(r["health"]), fault=str(r["fault"]))

    def reference(self, seeds):
        """Normal reference = mean of the features of healthy runs (the same rule as each module's baseline())."""
        return self.reference_from([self.raw("healthy", 1.0, seed=s) for s in seeds])

    def reference_from(self, raws):
        """The same reference from real readings (taken while the machine is known to be healthy)."""
        runs = [self.feats(r) for r in raws]
        return {k: r4(np.mean([x[k] for x in runs])) for k in runs[0]}


MACHINES = {   # id -> (machine-guide chapter, module)
    "PU101": ("1.1 centrifugal pump", "m1_1_centrifugal_pump"),
    "MO102": ("2.1 induction motor", "m2_1_induction_motor"),
    "GB103": ("3.3 gearbox", "m3_3_gearbox"),
    "CV104": ("7.1 belt conveyor", "m7_1_belt_conveyor"),
    "TR105": ("9.1 power transformer", "m9_1_power_transformer"),
}


# ---------------------------------------------------------------- sensor check
class SensorCheck:
    """Signs that the measuring chain is broken rather than the machine. Waveforms (pump, motor, gearbox): flat signal
    (broken cable / lost sensor supply), not-a-number, or clipping (amplifier saturated). Single values (conveyor,
    transformer): missing value, or the same value exactly repeated `stuck_n` times in a row (a live sensor always
    has some noise, so an exactly repeated reading means a frozen transmitter)."""

    def __init__(self, stuck_n=3):
        self.stuck_n = stuck_n
        self.last = []

    @staticmethod
    def _arrays(raw):
        if isinstance(raw, np.ndarray):
            return {"signal": raw}, {}
        arrays, values = {}, {}
        for k, v in raw.items():
            if isinstance(v, np.ndarray) and v.size >= 100:
                arrays[k] = v
            elif isinstance(v, (float, int, np.floating)):
                values[k] = float(v)
        return arrays, values

    def check(self, raw):
        arrays, values = self._arrays(raw)
        for k, a in arrays.items():
            if not np.all(np.isfinite(a)):
                return f"sensor fault: {k} has no valid samples"
            if float(np.std(a)) < 1e-9:
                return f"sensor fault: {k} is flat (broken cable or lost sensor supply)"
            peak = float(np.max(np.abs(a)))
            if peak > 0 and np.mean(np.abs(a) >= 0.999 * peak) > 0.01:
                return f"sensor fault: {k} is clipped (amplifier saturated)"
        for k, v in values.items():
            if not math.isfinite(v):
                return f"sensor fault: no reading from {k}"
        if values and not arrays:
            key = tuple(sorted(values.items()))
            self.last = (self.last + [key])[-self.stuck_n:]
            if len(self.last) == self.stuck_n and len(set(self.last)) == 1:
                return f"sensor fault: readings frozen ({self.stuck_n} identical in a row)"
        return None


# ---------------------------------------------------------------- NFC tag (ISO 15693 / NFC Forum Type 5)
def _text_record(text, first, last):
    payload = bytes([2]) + b"en" + text.encode("utf-8")              # status byte: UTF-8, language code length 2
    head = (0x80 if first else 0) | (0x40 if last else 0) | 0x01     # MB, ME, TNF = well-known
    if len(payload) < 256:
        return bytes([head | 0x10, 1, len(payload)]) + b"T" + payload   # short record
    return bytes([head, 1]) + len(payload).to_bytes(4, "big") + b"T" + payload


def _parse_records(msg):
    out, i = [], 0
    while i < len(msg):
        h = msg[i]; tl = msg[i + 1]
        if h & 0x10:
            pl = msg[i + 2]; j = i + 3
        else:
            pl = int.from_bytes(msg[i + 2:i + 6], "big"); j = i + 6
        if h & 0x08:
            raise ValueError("ID field not used by this format")
        typ = msg[j:j + tl]; p = msg[j + tl:j + tl + pl]
        if typ != b"T":
            raise ValueError("not a text record")
        n = p[0] & 0x3F
        out.append(p[1 + n:].decode("utf-8"))
        i = j + tl + pl
        if h & 0x40:
            break
    return out


class NfcTag:
    """Memory image of a dual-interface NFC tag: the edge node writes it by wire (I2C on real parts), a phone reads it
    by radio. Layout: capability container (4 bytes) + NDEF TLV + terminator 0xFE. `size` = user memory in bytes."""

    def __init__(self, label_id, size=2048):
        self.label_id, self.size = label_id, size
        self.mem = bytes(size)
        self.writes = 0
        self.write(None)

    def image(self, cond):
        recs = [f"URN:PCM:{self.label_id}"] + ([COND_PREFIX + json.dumps(cond, sort_keys=True, separators=(",", ":"))]
                                                if cond is not None else [])
        msg = b"".join(_text_record(t, i == 0, i == len(recs) - 1) for i, t in enumerate(recs))
        tlv = bytes([0x03, len(msg)]) if len(msg) < 255 else bytes([0x03, 0xFF]) + len(msg).to_bytes(2, "big")
        cc = bytes([0xE1, 0x40, min(self.size // 8, 255), 0x01])      # magic, version 1.0 read/write, memory/8, multi-block read
        img = cc + tlv + msg + b"\xFE"
        if len(img) > self.size:
            raise ValueError(f"tag record {len(img)} bytes does not fit in {self.size} bytes")
        return img

    def write(self, cond):
        img = self.image(cond)
        self.mem = img + bytes(self.size - len(img))
        self.writes += 1
        return len(img)

    @staticmethod
    def read(mem):
        """What a phone gets from a tap: (label payload, condition dict or None). Checks the layout."""
        if mem[0] != 0xE1:
            raise ValueError("no NFC Type 5 capability container")
        i = 4
        if mem[i] != 0x03:
            raise ValueError("no NDEF message")
        if mem[i + 1] == 0xFF:
            n = int.from_bytes(mem[i + 2:i + 4], "big"); s = i + 4
        else:
            n = mem[i + 1]; s = i + 2
        recs = _parse_records(mem[s:s + n])
        cond = None
        for t in recs[1:]:
            if t.startswith(COND_PREFIX):
                cond = json.loads(t[len(COND_PREFIX):])
        return recs[0], cond


# ---------------------------------------------------------------- store and forward
class Outbox:
    """Messages wait here until the server confirms them (MQTT QoS 1 style: at least once). Capacity is limited like
    real flash; when full, the oldest message is dropped and counted, and the server sees the gap in the numbers."""

    def __init__(self, capacity=10000):
        self.capacity = capacity
        self.q = []
        self.dropped = 0

    def put(self, msg):
        self.q.append(msg)
        while len(self.q) > self.capacity:
            self.q.pop(0); self.dropped += 1

    def flush(self, link):
        sent = 0
        while self.q:
            if not link(self.q[0]):
                break
            self.q.pop(0); sent += 1
        return sent


# ---------------------------------------------------------------- edge node
class EdgeNode:
    """One small box at the machine. It keeps the normal reference for each operating band, judges every reading
    itself and sends only the condition (about 300 bytes). The raw signal stays on the box unless asked for."""

    def __init__(self, label_id, chapter, modname, area, interval_h=1, tag_size=2048, outbox_capacity=10000, adapter=None):
        self.id, self.chapter, self.area = label_id, chapter, area
        self.point = label_id + "P1"
        self.box = label_id + "-B1"   # serial of the box; a replacement box gets a new one and counts from 1 again
        self.ad = adapter or Adapter(chapter, modname)   # adapter: any object with feats / judge / reference_from
        self.refs = {}              # band -> dict(features=..., date=...)
        self.seq = 0
        self.alive = True
        self.interval_h = interval_h
        self.outbox = Outbox(outbox_capacity)
        self.tag = NfcTag(self.point, tag_size)
        self.sensor = SensorCheck()
        self.last_cond = None
        self.last_tag_t = None
        self.raw_kept = 0           # raw snapshots kept on the box (alerts only)
        self.raw_bytes_seen = 0     # what sending every raw signal would have cost

    def record_reference(self, band, seeds, t):
        self.refs[band] = dict(features=self.ad.reference(seeds), date=stamp(t))
        return self.refs[band]

    def record_reference_from(self, band, raws, t):
        """Reference from real healthy readings (Modbus, phone, data logger) instead of simulated runs."""
        self.refs[band] = dict(features=self.ad.reference_from(raws), date=stamp(t))
        return self.refs[band]

    def restore_reference(self, band, copy):
        self.refs[band] = json.loads(json.dumps(copy))

    def measure(self, raw, band, t):
        """Judge one reading and return the condition message (or None if the box is dead)."""
        if not self.alive:
            return None
        self.raw_bytes_seen += int(raw.nbytes if isinstance(raw, np.ndarray)
                                   else sum(v.nbytes if isinstance(v, np.ndarray) else 8 for v in raw.values()))
        ref = self.refs.get(band)
        bad = self.sensor.check(raw)
        if bad:
            status, health, fault = "sensor_fault", None, bad
        elif ref is None:
            status, health, fault = "no_reference", None, f"no normal reference for band '{band}': record one before judging"
        else:
            try:
                r = self.ad.judge(raw, ref["features"])
            except (ArithmeticError, ValueError) as e:      # a reading the module cannot judge must not stop the box
                r = None
                status, health, fault = "judge_error", None, f"could not judge this reading ({type(e).__name__}): check the sensor chain"
            if r is not None:
                health, fault = shown_health(r["health"]), r["fault"]
                status = "alert" if health < ALERT_HEALTH else "ok"
                if status == "alert":
                    self.raw_kept += 1
        self.seq += 1
        msg = dict(id=self.point, machine=self.id, chapter=self.chapter, area=self.area, box=self.box, seq=self.seq, time=stamp(t),
                   band=band, status=status, health=health, fault=fault,
                   ref_date=ref["date"] if ref else None, source="edge",
                   topic=f"plant/{self.area}/{self.id}/{self.point}/condition",
                   raw="kept on box, send on request" if status == "alert" else None)
        self.outbox.put(msg)
        self._tag_update(msg, t)
        self.last_cond = msg
        return msg

    def _tag_update(self, msg, t):
        """Write the tag only when the status or fault changes, or every 6 hours: tag memory has a limited number of
        write cycles (check the chosen part's data sheet), so it is not rewritten every reading."""
        prev = self.last_cond
        def kind(m):     # fault text without its numbers: "sideband energy x27.2" and "x27.9" are the same fault
            return m["status"], re.sub(r"[-+]?\d+(?:\.\d+)?", "#", m["fault"])
        changed = prev is None or kind(prev) != kind(msg)
        if changed or self.last_tag_t is None or hours(t) - hours(self.last_tag_t) >= 6:
            ref = self.refs.get(msg["band"])
            self.tag.write(dict(t=msg["time"], s=msg["status"], h=msg["health"], f=msg["fault"][:120], b=msg["band"],
                                rd=ref["date"] if ref else None, ref=ref["features"] if ref else None, m=self.chapter))
            self.last_tag_t = t

    def send(self, link):
        return 0 if not self.alive else self.outbox.flush(link)


# ---------------------------------------------------------------- server
class Server:
    def __init__(self, interval_h=1, silent_after=2):
        self.up = True
        self.interval_h, self.silent_after = interval_h, silent_after
        self.last = {}            # point -> last message
        self.history = {}         # point -> list of messages
        self.seen = {}            # point -> set of seq
        self.dupes = 0
        self.gaps = {}            # point -> list of missing seq
        self.ref_copy = {}        # point -> band -> reference (backup copy for replacement boxes)
        self.tasks = []           # route tasks
        self.repairs = {}         # point -> repair time stamp, until a newer reference arrives
        self.now = None           # server clock (set by the caller each hour); tasks open and close on this clock
        self.last_edge = {}       # point -> time of the newest message from its edge box
        self.silence = {}         # point -> last_edge time for which a silence was already reported
        self.photos = {}          # point -> photos sent with route readings (name, sha256, bytes, caption, time)
        self.log = []

    def receive(self, msg):
        """Return True = confirmed (the edge node may drop it from its outbox)."""
        if not self.up:
            return False
        p = msg["id"]
        edge = msg["source"] == "edge"
        src = msg.get("box") or msg["source"]
        seen = self.seen.setdefault((p, src), set())                # each box and the phone count their own numbers
        if msg["seq"] in seen:
            self.dupes += 1
            return True
        seen.add(msg["seq"])
        self.history.setdefault(p, []).append(msg)
        if msg.get("photo"):
            self._attach_photo(p, msg)
        if edge:
            top = max(seen)
            self.gaps[(p, src)] = [s for s in range(1, top + 1) if s not in seen]
            if msg["time"] >= self.last_edge.get(p, ""):
                self.last_edge[p] = msg["time"]
                self.close_tasks(p, msg["time"], kind="silence", how="data from the edge box arrived again")
        if p not in self.last or (msg["source"] == "route" or msg["time"] >= self.last[p]["time"]):
            self.last[p] = msg
        if msg["status"] in ("sensor_fault", "judge_error"):
            self.open_task(p, msg["time"], "sensor fault: take a portable reading and repair the sensor chain", "sensor")
        if edge and msg["status"] not in ("sensor_fault", "judge_error"):
            self.close_tasks(p, msg["time"], kind="sensor", how="a good reading from the repaired sensor")
        if msg["source"] == "route":
            self.close_tasks(p, msg["time"], kind="silence", how="a portable reading")
            if any(tk["point"] == p and tk["open"] for tk in self.tasks):
                self.log.append(f"{msg['time']} {p}: machine condition covered by a portable reading "
                                f"(health {msg['health']}, {msg['status']}); sensor still to be repaired")
        if p in self.repairs and msg.get("ref_date") and msg["ref_date"] >= self.repairs[p]:
            self.log.append(f"{msg['time']} {p}: new normal reference recorded after the repair - reminder closed")
            del self.repairs[p]
        return True

    def _attach_photo(self, p, msg):
        """A photo taken with a route reading belongs to the point and to every task still open there. The message
        carries only the photo's name, size and fingerprint; the picture is uploaded separately from the phone."""
        ph = msg["photo"]
        known = self.photos.setdefault(p, [])
        if any(x["sha256"] == ph["sha256"] for x in known):
            return                                   # the same picture sent twice is kept once
        known.append(dict(ph, time=msg["time"]))
        for tk in self.tasks:
            if tk["point"] == p and tk["open"]:
                tk.setdefault("photos", []).append(ph["name"])
        self.log.append(f"{msg['time']} {p}: photo {ph['name']} attached ({ph['caption']})")

    def open_task(self, p, when, why, kind):
        if any(tk["point"] == p and tk["open"] for tk in self.tasks):
            return
        when = max(when, self.now or when)
        self.tasks.append(dict(point=p, kind=kind, opened=when, why=why, open=True, closed=None, how=None))
        self.log.append(f"{when} {p}: route task opened - {why}")

    def close_tasks(self, p, when, kind=None, how="a portable reading"):
        for tk in self.tasks:
            if tk["point"] == p and tk["open"] and (kind is None or tk["kind"] == kind):
                when = max(when, self.now or when)       # a held message carries its measuring time, not now
                tk["open"], tk["closed"], tk["how"] = False, when, how
                self.log.append(f"{when} {p}: route task closed by {how}")

    def watchdog(self, t, points):
        """A node that has sent nothing for more than `silent_after` intervals is marked 'no data' and gets a task."""
        if not self.up:
            return
        now = stamp(t)
        for p in points:
            le = self.last_edge.get(p)
            if le is None or self.silence.get(p) == le:       # never heard from, or this silence is already reported
                continue
            age = (datetime.strptime(now, "%Y-%m-%dT%H:%M") - datetime.strptime(le, "%Y-%m-%dT%H:%M")).total_seconds() / 3600
            if age > self.silent_after * self.interval_h:
                self.silence[p] = le
                self.open_task(p, now, f"no data from the edge box for {age:.0f} h: check the box and its network; "
                                       f"tap the tag for the last condition and take a portable reading", "silence")

    def silent(self, p, t):
        le = self.last_edge.get(p)
        if le is None:
            return False
        age = (datetime.strptime(stamp(t), "%Y-%m-%dT%H:%M") - datetime.strptime(le, "%Y-%m-%dT%H:%M")).total_seconds() / 3600
        return age > self.silent_after * self.interval_h

    def log_repair(self, p, t):
        self.repairs[p] = stamp(t)
        self.log.append(f"{stamp(t)} {p}: repair logged - the normal reference must be recorded again")

    def status(self, p):
        if p in self.repairs:
            return "re-record reference"
        if any(tk["point"] == p and tk["open"] for tk in self.tasks):
            return "route task open"
        m = self.last.get(p)
        return m["status"] if m else "unknown"


# ---------------------------------------------------------------- technician
class PortableMeter:
    """Fallback reading. Uses the reference stored on the machine's own tag, so it works with the network, the server
    and the edge node all down. The reading is kept on the phone and uploaded when the server can be reached."""

    def __init__(self):
        self.outbox = Outbox()
        self.seq = {}

    def tap(self, tag):
        return NfcTag.read(tag.mem)

    def reading(self, tag, adapter, raw, t, photo=None):
        """photo: optional (picture bytes, caption). The phone keeps the picture; the message names it."""
        payload, cond = self.tap(tag)
        p = payload.replace("URN:PCM:", "")
        if not cond or not cond.get("ref"):
            msg_status, health, fault = "no_reference", None, "no reference on the tag"
        else:
            r = adapter.judge(raw, cond["ref"])
            health, fault = shown_health(r["health"]), r["fault"]
            msg_status = "alert" if health < ALERT_HEALTH else "ok"
        self.seq[p] = self.seq.get(p, 0) + 1
        msg = dict(id=p, machine=p[:-2], chapter=adapter.label, area=None, seq=100000 + self.seq[p], time=stamp(t),
                   band=cond.get("b") if cond else None, status=msg_status, health=health, fault=fault,
                   ref_date=cond.get("rd") if cond else None, source="route", topic=None, raw=None)
        if photo is not None:
            data, caption = photo
            sha = hashlib.sha256(data).hexdigest()[:16]
            msg["photo"] = dict(name=f"{p}-{stamp(t).replace(':', '')}-{sha[:6]}.jpg", sha256=sha, bytes=len(data),
                                caption=str(caption)[:80])
        self.outbox.put(msg)
        return msg
