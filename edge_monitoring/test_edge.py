r"""Tests for edge.py (28 Dec 2026). Run: python -I test_edge.py   -> prints one line per test and "N passed, M failed"."""
import json
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import edge as E                                      # noqa: E402

PASS, FAIL = [], []


def test(name):
    def deco(fn):
        try:
            fn()
            PASS.append(name); print(f"ok    {name}")
        except AssertionError as e:
            FAIL.append(name); print(f"FAIL  {name}: {e}")
        except Exception as e:                       # a crash is a failed test, not the end of the run
            FAIL.append(name); print(f"FAIL  {name}: crashed with {type(e).__name__}: {e}")
        return fn
    return deco


def node(mid, **kw):
    ch, mod = E.MACHINES[mid]
    n = E.EdgeNode(mid, ch, mod, "T", **kw)
    n.record_reference("normal", range(50000, 50005), 0)
    return n


CV = node("CV104")
TR = node("TR105")


# ---------------------------------------------------------------- tag
@test("tag: empty tag holds only the label payload, same text as the QR code")
def _():
    t = E.NfcTag("CV104P1")
    pay, cond = E.NfcTag.read(t.mem)
    assert pay == "URN:PCM:CV104P1" and cond is None, (pay, cond)
    assert t.mem[:4] == bytes([0xE1, 0x40, 0xFF, 0x01]), t.mem[:4].hex()


@test("tag: condition record round trip after a reading")
def _():
    m = CV.measure(CV.ad.raw("healthy", 1.0, seed=1), "normal", 1)
    pay, cond = E.NfcTag.read(CV.tag.mem)
    assert pay == "URN:PCM:CV104P1"
    assert cond["s"] == m["status"] and cond["h"] == m["health"] and cond["ref"] == CV.refs["normal"]["features"], cond


@test("tag: the biggest record (gearbox, 16 reference features) fits a 2 kB tag; a 256-byte tag refuses it")
def _():
    g = node("GB103")
    g.measure(g.ad.raw("pitting", 1.0, seed=2), "normal", 1)
    used = len(g.tag.mem.rstrip(b"\x00"))                                  # image ends with the 0xFE terminator
    assert used <= 2048, used
    small = E.NfcTag("GB103P1", size=256)
    try:
        small.write(E.NfcTag.read(g.tag.mem)[1]); assert False, "a too-big record was accepted"
    except ValueError:
        pass


@test("tag: long record (payload over 255 bytes) uses the 4-byte length and reads back")
def _():
    t = E.NfcTag("X1", size=2048)
    big = dict(f="y" * 400)
    t.write(big)
    assert E.NfcTag.read(t.mem)[1] == big


@test("tag: a blank or foreign chip is refused, not misread")
def _():
    try:
        E.NfcTag.read(bytes(64)); assert False, "blank chip accepted"
    except ValueError:
        pass


# ---------------------------------------------------------------- judging
@test("judging: healthy reading -> ok for all five machines; fault -> alert with the right name")
def _():
    cases = {"PU101": ("outer_race", "outer race"), "MO102": ("broken_bar", "broken rotor bar"), "GB103": ("pitting", "pitting"),
             "CV104": ("idler_bearing", "idler bearing"), "TR105": ("arcing", "arcing")}
    for mid, (f, word) in cases.items():
        n = node(mid)
        h = n.measure(n.ad.raw("healthy", 1.0, seed=777), "normal", 1)
        a = n.measure(n.ad.raw(f, 1.0, seed=778), "normal", 2)
        assert h["status"] == "ok", (mid, h)
        assert a["status"] == "alert" and word in a["fault"], (mid, a)


@test("judging: band without a reference -> no_reference, never an alert")
def _():
    m = TR.measure(TR.ad.raw("arcing", 1.0, seed=3), "overload", 3)
    assert m["status"] == "no_reference" and m["health"] is None, m


@test("judging: condition message is small (under 600 bytes) and carries topic, seq, box and reference date")
def _():
    m = CV.measure(CV.ad.raw("healthy", 1.0, seed=4), "normal", 4)
    b = len(json.dumps(m, separators=(",", ":")).encode())
    assert b < 600, b
    for k in ("topic", "seq", "box", "ref_date", "health", "status"):
        assert k in m, k


# ---------------------------------------------------------------- sensor check
@test("sensor: flat vibration signal (broken cable) -> sensor_fault, not a machine fault")
def _():
    n = node("GB103")
    raw = n.ad.raw("healthy", 1.0, seed=5); raw["x"] = raw["x"] * 0
    m = n.measure(raw, "normal", 5)
    assert m["status"] == "sensor_fault" and "flat" in m["fault"], m


@test("sensor: pump waveform with NaN or clipping -> sensor_fault")
def _():
    n = node("PU101")
    x = n.ad.raw("healthy", 1.0, seed=6)
    y = x.copy(); y[100:200] = np.nan
    assert n.measure(y, "normal", 6)["status"] == "sensor_fault"
    z = np.clip(x * 50, -1, 1)
    m = n.measure(z, "normal", 7)
    assert m["status"] == "sensor_fault" and "clipped" in m["fault"], m


@test("sensor: missing single value -> sensor_fault; frozen value 3 times -> sensor_fault; healthy noise -> no false sensor fault")
def _():
    n = node("TR105")
    raw = n.ad.raw("healthy", 1.0, seed=8); raw["h2"] = float("nan")
    assert n.measure(raw, "normal", 8)["status"] == "sensor_fault"
    n2 = node("TR105")
    fz = n2.ad.raw("healthy", 1.0, seed=9)
    st = [n2.measure(dict(fz), "normal", 9 + i)["status"] for i in range(3)]
    assert st[:2] != ["sensor_fault"] * 2 and st[2] == "sensor_fault", st
    n3 = node("TR105")
    st = [n3.measure(n3.ad.raw("healthy", 1.0, seed=20 + i), "normal", 20 + i)["status"] for i in range(10)]
    assert "sensor_fault" not in st, st


# ---------------------------------------------------------------- store and forward
@test("outbox: 10 readings while the link is down are held, then delivered in order, nothing lost")
def _():
    n = node("CV104"); srv = E.Server()
    for t in range(10):
        n.measure(n.ad.raw("healthy", 1.0, seed=30 + t), "normal", t)
        n.send(lambda m: False)
    assert len(n.outbox.q) == 10
    n.send(srv.receive)
    seqs = [m["seq"] for m in srv.history["CV104P1"]]
    assert seqs == list(range(1, 11)) and not srv.gaps[("CV104P1", "CV104-B1")], (seqs, srv.gaps)


@test("outbox: server down = same as link down (server refuses, box keeps the message)")
def _():
    n = node("CV104"); srv = E.Server(); srv.up = False
    n.measure(n.ad.raw("healthy", 1.0, seed=40), "normal", 0)
    n.send(srv.receive)
    assert len(n.outbox.q) == 1
    srv.up = True; n.send(srv.receive)
    assert len(n.outbox.q) == 0 and len(srv.history["CV104P1"]) == 1


@test("outbox: a message sent twice is stored once")
def _():
    n = node("CV104"); srv = E.Server()
    m = n.measure(n.ad.raw("healthy", 1.0, seed=41), "normal", 0)
    srv.receive(m); srv.receive(m)
    assert srv.dupes == 1 and len(srv.history["CV104P1"]) == 1


@test("outbox: when full, the oldest are dropped, counted, and the server sees the gap")
def _():
    n = node("CV104", outbox_capacity=5); srv = E.Server()
    for t in range(8):
        n.measure(n.ad.raw("healthy", 1.0, seed=50 + t), "normal", t)
    n.send(srv.receive)
    assert n.outbox.dropped == 3 and srv.gaps[("CV104P1", "CV104-B1")] == [1, 2, 3], (n.outbox.dropped, srv.gaps)


# ---------------------------------------------------------------- server
@test("server: a silent box is reported once after 2 missed hours, and the task closes when data returns")
def _():
    n = node("CV104"); srv = E.Server()
    srv.now = E.stamp(0); n.measure(n.ad.raw("healthy", 1.0, seed=60), "normal", 0); n.send(srv.receive)
    for t in range(1, 6):
        srv.now = E.stamp(t); srv.watchdog(t, ["CV104P1"])
    assert len(srv.tasks) == 1 and srv.tasks[0]["kind"] == "silence" and srv.tasks[0]["opened"] == E.stamp(3), srv.tasks
    srv.now = E.stamp(6); n.measure(n.ad.raw("healthy", 1.0, seed=61), "normal", 6); n.send(srv.receive)
    assert not srv.tasks[0]["open"] and srv.tasks[0]["closed"] == E.stamp(6), srv.tasks


@test("server: a sensor task stays open after a portable reading and closes only on a good sensor reading")
def _():
    n = node("GB103"); srv = E.Server(); ph = E.PortableMeter()
    raw = n.ad.raw("healthy", 1.0, seed=70); raw["x"] = raw["x"] * 0
    srv.now = E.stamp(0); n.measure(raw, "normal", 0); n.send(srv.receive)
    assert srv.tasks and srv.tasks[0]["kind"] == "sensor" and srv.tasks[0]["open"]
    srv.now = E.stamp(1); srv.receive(ph.reading(n.tag, n.ad, n.ad.raw("healthy", 1.0, seed=71), 1))
    assert srv.tasks[0]["open"], "the portable reading must not close a sensor task"
    srv.now = E.stamp(2); n.measure(n.ad.raw("healthy", 1.0, seed=72), "normal", 2); n.send(srv.receive)
    assert not srv.tasks[0]["open"], srv.tasks


@test("server: repair logged -> 're-record reference' until a message with a newer reference date arrives")
def _():
    n = node("CV104"); srv = E.Server()
    srv.log_repair("CV104P1", 5)
    srv.receive(n.measure(n.ad.raw("healthy", 1.0, seed=80), "normal", 6))
    assert srv.status("CV104P1") == "re-record reference"
    n.record_reference("normal", range(60000, 60005), 7)
    srv.receive(n.measure(n.ad.raw("healthy", 1.0, seed=81), "normal", 8))
    assert srv.status("CV104P1") != "re-record reference", srv.status("CV104P1")


@test("server: a replacement box with a new serial counts from 1 again without being taken for duplicates")
def _():
    a = node("CV104"); srv = E.Server()
    for t in range(3):
        srv.receive(a.measure(a.ad.raw("healthy", 1.0, seed=90 + t), "normal", t))
    b = node("CV104"); b.box = "CV104-B2"
    for t in range(3, 5):
        srv.receive(b.measure(b.ad.raw("healthy", 1.0, seed=90 + t), "normal", t))
    assert srv.dupes == 0 and len(srv.history["CV104P1"]) == 5, (srv.dupes, len(srv.history["CV104P1"]))


# ---------------------------------------------------------------- fallbacks
@test("fallback: replacement box gets the reference back from the server copy, identical")
def _():
    srv_copy = json.loads(json.dumps(CV.refs["normal"]))
    b = E.EdgeNode("CV104", *E.MACHINES["CV104"], "T")
    b.restore_reference("normal", srv_copy)
    assert b.refs["normal"] == CV.refs["normal"]
    r1 = CV.ad.judge(CV.ad.raw("idler_bearing", 0.5, seed=95), CV.refs["normal"]["features"])
    r2 = b.ad.judge(b.ad.raw("idler_bearing", 0.5, seed=95), b.refs["normal"]["features"])
    assert r1 == r2, (r1, r2)


@test("fallback: portable reading judged with the tag's reference gives the same verdict as the edge box")
def _():
    for mid, f in (("GB103", "pitting"), ("TR105", "thermal_oil"), ("CV104", "healthy")):
        n = node(mid)
        n.measure(n.ad.raw("healthy", 1.0, seed=100), "normal", 0)          # the box writes its tag
        n.alive = False                                                     # then the box dies
        raw = n.ad.raw(f, 0.8, seed=101)
        ph = E.PortableMeter().reading(n.tag, n.ad, raw, 1)
        box = n.ad.judge(raw, n.refs["normal"]["features"])
        assert ph["health"] == E.shown_health(box["health"]) and ph["fault"] == box["fault"], (mid, ph, box)


@test("fallback: a dead box sends nothing and does not touch its tag")
def _():
    n = node("CV104")
    n.measure(n.ad.raw("healthy", 1.0, seed=110), "normal", 0)
    before = n.tag.mem; n.alive = False
    assert n.measure(n.ad.raw("idler_bearing", 1.0, seed=111), "normal", 1) is None and n.tag.mem == before


@test("judging: a reading the module cannot judge gives judge_error and a task; the box keeps running")
def _():
    n = node("GB103"); srv = E.Server()
    n.ad.judge = lambda raw, ref: 1 / 0                       # stands in for any module failure
    m = n.measure(n.ad.raw("healthy", 1.0, seed=130), "normal", 0)
    assert m["status"] == "judge_error" and m["health"] is None, m
    srv.receive(m)
    assert srv.tasks and srv.tasks[0]["kind"] == "sensor", srv.tasks


@test("tag writes: no rewrite for the same fault with a different number; rewrite on a status change")
def _():
    n = node("GB103")
    n.measure(n.ad.raw("pitting", 1.0, seed=120), "normal", 0)
    w = n.tag.writes
    n.measure(n.ad.raw("pitting", 1.0, seed=121), "normal", 1)
    assert n.tag.writes == w, (w, n.tag.writes)
    n.measure(n.ad.raw("healthy", 1.0, seed=122), "normal", 2)
    assert n.tag.writes == w + 1


print(f"\n{len(PASS)} passed, {len(FAIL)} failed")
sys.exit(1 if FAIL else 0)
