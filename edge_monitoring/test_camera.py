r"""Tests for edge_camera.py (thermal camera, step 3) and the photo on a route reading (step 1) (28 Dec 2026).
Run: python -I test_camera.py   -> prints one line per test and "N passed, M failed"."""
import json
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import edge as E                                      # noqa: E402
import edge_camera as C                               # noqa: E402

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


def cam(**kw):
    n = C.CameraNode("TC201", "T", **kw)
    n.record_reference("full load", range(5), 0)
    return n


# ---------------------------------------------------------------- thermal camera
@test("healthy: 300 frames, ambient 10 to 35 deg C, a person walking past: no alert, no sensor fault")
def _():
    n = cam()
    for s in range(300):
        m = n.measure(C.thermal_frame(ambient=10 + 25 * (s % 24) / 23, person=(s % 7 == 0), seed=1000 + s), "full load", s)
        assert m["status"] == "ok", m


@test("a hot day alone (45 deg C) is not a fault: every box is judged by its rise over the background")
def _():
    n = cam()
    m = n.measure(C.thermal_frame(ambient=45, seed=9), "full load", 1)
    assert m["status"] == "ok" and m["health"] > 0.95, m


@test("bearing heating: no alert at +8 K, alert at +12 K, and the fault names the drive-end bearing")
def _():
    n = cam()
    a = n.measure(C.thermal_frame(bearing_extra=8, seed=7), "full load", 1)
    b = n.measure(C.thermal_frame(bearing_extra=12, seed=7), "full load", 2)
    assert a["status"] == "ok", a
    assert b["status"] == "alert" and b["fault"].startswith("drive-end bearing"), b


@test("health falls steadily as the bearing heats up")
def _():
    ad = C.ThermalAdapter(); ref = ad.reference(range(5))
    hs = [ad.judge(C.thermal_frame(bearing_extra=e, seed=7), ref)["health"] for e in range(0, 31, 3)]
    assert all(x >= y for x, y in zip(hs, hs[1:])), hs
    assert hs[0] > 0.95 and hs[-1] < 0.2, hs


@test("a hot cable lug is named as the cable lug, not the bearing")
def _():
    n = cam()
    m = n.measure(C.thermal_frame(lug_extra=12, seed=8), "full load", 1)
    assert m["status"] == "alert" and m["fault"].startswith("cable lug"), m


@test("absolute limit: a bearing above 90 deg C is an alert even when its rise looks small")
def _():
    n = cam()
    m = n.measure(C.thermal_frame(ambient=60, bearing_extra=8, seed=11), "full load", 1)
    assert m["status"] == "alert" and "absolute limit" in m["fault"], m


@test("camera faults: covered lens (flat image), lost frame (no numbers), saturated image are sensor faults")
def _():
    n = cam()
    flat = C.thermal_frame(seed=3); flat["image"][:] = 21.0
    nan = C.thermal_frame(seed=4); nan["image"][:] = np.nan
    sat = C.thermal_frame(seed=5); sat["image"] = np.minimum(sat["image"], 25.0)
    for i, raw in enumerate((flat, nan, sat)):
        m = n.measure(raw, "full load", i + 1)
        assert m["status"] == "sensor_fault", (i, m)


@test("no reference recorded: the camera says so instead of guessing")
def _():
    n = C.CameraNode("TC201", "T")
    m = n.measure(C.thermal_frame(seed=1), "full load", 0)
    assert m["status"] == "no_reference", m


@test("snapshot only on an alert; the message carries its name, never the picture")
def _():
    n = cam()
    ok = n.measure(C.thermal_frame(seed=20), "full load", 1)
    assert "snapshot" not in ok and not n.snapshots, ok
    al = n.measure(C.thermal_frame(bearing_extra=20, seed=21), "full load", 2)
    assert al["snapshot"] in n.snapshots, al
    assert len(json.dumps(al)) < 500, len(json.dumps(al))
    assert n.fetch_snapshot(al["snapshot"])["bytes"] == C.H * C.W


@test("privacy: the snapshot keeps only the boxes; a person outside them is not stored")
def _():
    with_p = C.thermal_frame(bearing_extra=20, person=True, seed=30)
    without = C.thermal_frame(bearing_extra=20, person=False, seed=30)
    q1, keep = C.masked_snapshot(with_p["image"]); q0, _ = C.masked_snapshot(without["image"])
    assert np.all(q1[~keep] == 0), "pixels outside the boxes must be blanked"
    yy, xx = np.mgrid[0:C.H, 0:C.W]
    near_person = (xx - 70) ** 2 + (yy - 10) ** 2 < 25
    assert not np.any(keep & near_person), "a box overlaps the person"
    assert np.array_equal(q1, q0), "the person changed the stored picture"


@test("old snapshots are dropped when the box memory limit is reached")
def _():
    n = cam(keep_snapshots=3)
    for i in range(6):
        n.measure(C.thermal_frame(bearing_extra=20, seed=40 + i), "full load", i + 1)
    assert len(n.snapshots) == 3 and min(n.snapshots) == "TC201P1-000004.thm", sorted(n.snapshots)


@test("the camera is an ordinary edge box: server, outbox and NFC tag work unchanged")
def _():
    n = cam(); srv = E.Server()
    n.measure(C.thermal_frame(seed=50), "full load", 1)
    m = n.measure(C.thermal_frame(bearing_extra=20, seed=51), "full load", 2)
    assert n.send(srv.receive) == 2 and srv.last["TC201P1"]["snapshot"] == m["snapshot"]
    payload, cond = E.NfcTag.read(n.tag.mem)
    assert payload == "URN:PCM:TC201P1" and cond["s"] == "alert" and "drive-end bearing" in cond["ref"], cond


@test("the phone can judge a handheld thermal picture against the reference stored on the tag")
def _():
    n = cam()
    n.measure(C.thermal_frame(seed=60), "full load", 1)
    n.alive = False                                            # camera box dead: the tag still holds the reference
    m = E.PortableMeter().reading(n.tag, C.ThermalAdapter(), C.thermal_frame(lug_extra=15, seed=61), 3)
    assert m["source"] == "route" and m["status"] == "alert" and m["fault"].startswith("cable lug"), m


@test("same input, same output: two camera runs give identical messages")
def _():
    def run():
        n = cam(); out = []
        for s in range(30):
            out.append(n.measure(C.thermal_frame(bearing_extra=max(0, s - 10), seed=70 + s), "full load", s))
        return json.dumps(out, sort_keys=True)
    assert run() == run()


# ---------------------------------------------------------------- photo on a route reading
def gearbox_with_task():
    ch, mod = E.MACHINES["GB103"]
    n = E.EdgeNode("GB103", ch, mod, "T")
    n.record_reference("normal", range(5), 0)
    srv = E.Server()
    bad = n.ad.raw("healthy", 1.0, seed=80); bad["x"] = bad["x"] * 0         # flat signal: sensor fault, task opens
    srv.receive(n.measure(bad, "normal", 1))
    return n, srv


@test("photo: a route reading with a photo attaches it to the open task and to the point")
def _():
    n, srv = gearbox_with_task()
    m = E.PortableMeter().reading(n.tag, n.ad, n.ad.raw("healthy", 1.0, seed=81), 2,
                                  photo=(b"\xff\xd8 picture of the loose sensor cable", "sensor cable loose at the gland"))
    srv.receive(m)
    tk = srv.tasks[0]
    assert tk["open"] and tk["photos"] == [m["photo"]["name"]], tk
    assert srv.photos["GB103P1"][0]["caption"] == "sensor cable loose at the gland"
    assert len(json.dumps(m)) < 600, len(json.dumps(m))


@test("photo: the same picture sent twice is kept once")
def _():
    n, srv = gearbox_with_task(); pm = E.PortableMeter()
    pic = (b"\xff\xd8 same picture", "gland")
    srv.receive(pm.reading(n.tag, n.ad, n.ad.raw("healthy", 1.0, seed=82), 2, photo=pic))
    srv.receive(pm.reading(n.tag, n.ad, n.ad.raw("healthy", 1.0, seed=83), 3, photo=pic))
    assert len(srv.photos["GB103P1"]) == 1 and srv.tasks[0]["photos"] == [srv.photos["GB103P1"][0]["name"]]


@test("photo: a reading without a photo has no photo field, so older messages and stored results stay the same")
def _():
    n, srv = gearbox_with_task()
    m = E.PortableMeter().reading(n.tag, n.ad, n.ad.raw("healthy", 1.0, seed=84), 2)
    assert "photo" not in m and "photos" not in srv.tasks[0] and not srv.photos


@test("photo: a photo sent while the server is down arrives later and still lands on the task")
def _():
    n, srv = gearbox_with_task(); pm = E.PortableMeter()
    srv.up = False
    pm.reading(n.tag, n.ad, n.ad.raw("healthy", 1.0, seed=85), 2, photo=(b"\xff\xd8 later", "terminal box"))
    assert pm.outbox.flush(srv.receive) == 0
    srv.up = True
    assert pm.outbox.flush(srv.receive) == 1 and srv.tasks[0]["photos"], srv.tasks


print(f"\n{len(PASS)} passed, {len(FAIL)} failed")
sys.exit(1 if FAIL else 0)
