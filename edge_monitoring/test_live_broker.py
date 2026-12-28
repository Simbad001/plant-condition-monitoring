r"""Test against a REAL broker (28 Dec 2026): Mosquitto in WSL Docker (broker/run-broker.sh), paho-mqtt 2.x.
The broker is really stopped and started (docker stop / start) and the server bridge is really disconnected.
Run: python -I test_live_broker.py      (needs the container pcm-mosquitto; restarts it during the test)
"""
import json
import os
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import edge as E                                      # noqa: E402
import edge_mqtt as Q                                 # noqa: E402

PASS, FAIL = [], []
ENV = dict(os.environ, MSYS_NO_PATHCONV="1")


def check(name, cond, info=""):
    (PASS if cond else FAIL).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}" + ("" if cond else f": {info}"), flush=True)


def docker(*args):
    return subprocess.run(["wsl", "-e", "docker", *args], capture_output=True, stdin=subprocess.DEVNULL, env=ENV, timeout=60).returncode == 0


def wait(fn, s=15.0):
    t0 = time.time()
    while time.time() - t0 < s:
        if fn():
            return True
        time.sleep(0.1)
    return False


def main():
    if not docker("start", "pcm-mosquitto"):
        print("broker container pcm-mosquitto not found: run broker/run-broker.sh first"); sys.exit(2)
    ids = ["CV104", "TR105", "GB103"]
    nodes = {}
    for i, mid in enumerate(ids):
        ch, mod = E.MACHINES[mid]
        n = E.EdgeNode(mid, ch, mod, "A")
        n.record_reference("normal", range(50000 + 10 * i, 50005 + 10 * i), 0)
        nodes[mid] = n
    topics = [f"plant/A/{m}/{m}P1/condition" for m in ids] + ["plant/route/GB103P1/condition"]
    wait(lambda: Q.MqttLink("pcm-probe").wait_connected(1), 20)
    Q.clear_retained(topics)

    # wipe any old persistent session of the test server, then start it with a persistent session
    import paho.mqtt.client as mqtt
    w = mqtt.Client(Q.CallbackAPIVersion.VERSION2, client_id="pcm-server-livetest", protocol=mqtt.MQTTv5)
    w.connect(Q.HOST, Q.PORT, 10, clean_start=True); w.disconnect()

    srv = E.Server()
    br = Q.ServerBridge(srv, client_id="pcm-server-livetest")
    check("server bridge connects to the broker", br.start())
    links = {m: Q.MqttLink(f"pcm-box-{m}") for m in ids}
    check("three edge boxes connect to the broker", all(l.wait_connected() for l in links.values()))

    t = 0
    seed = 300000

    def hour(sensor_broken=None):
        nonlocal t, seed
        for m, n in nodes.items():
            raw = n.ad.raw("healthy", 1.0, seed=seed); seed += 1
            if m == sensor_broken:
                raw = dict(raw); raw["x"] = raw["x"] * 0
            n.measure(raw, "normal", t)
            n.send(links[m])
        t += 1

    def total():
        return sum(len(v) for v in srv.history.values())

    # 1 normal operation
    for _ in range(5):
        hour()
    check("normal: 15 messages arrive through the broker", wait(lambda: total() == 15), total())
    check("normal: no gaps", not any(srv.gaps.values()), srv.gaps)

    # 2 broker down for real
    check("broker stopped (docker stop)", docker("stop", "-t", "1", "pcm-mosquitto"))
    wait(lambda: not any(l.connected for l in links.values()), 10)
    for _ in range(4):
        hour()
    held = {m: len(n.outbox.q) for m, n in nodes.items()}
    check("broker down: each box holds its 4 messages", all(v == 4 for v in held.values()), held)
    check("broker started again", docker("start", "pcm-mosquitto"))
    check("boxes reconnect by themselves", wait(lambda: all(l.connected for l in links.values()), 30))
    check("server bridge reconnects and re-subscribes by itself", wait(lambda: br.connected, 30))
    # the broker restarted without persistence, so the server re-subscribes on reconnect (on_connect does that)
    time.sleep(1)
    for m, n in nodes.items():
        n.send(links[m])
    check("broker back: held messages delivered, 27 in total", wait(lambda: total() == 27), total())
    check("broker back: no gaps, every message in order",
          not any(srv.gaps.values()) and all([x["seq"] for x in v] == list(range(1, 10)) for v in srv.history.values()),
          {p: [x["seq"] for x in v] for p, v in srv.history.items()})

    # 3 server down: the broker queues for the persistent session
    br.stop()
    for _ in range(3):
        hour()
    check("server down: the broker confirms, so the boxes hold nothing", all(not n.outbox.q for n in nodes.values()),
          {m: len(n.outbox.q) for m, n in nodes.items()})
    check("server bridge back", br.start())
    check("server back: the 9 messages queued by the broker arrive", wait(lambda: total() == 36), total())
    check("server back: no gaps", not any(srv.gaps.values()), srv.gaps)

    # 4 sensor fault end to end
    hour(sensor_broken="GB103")
    check("sensor fault travels through the broker and opens a task",
          wait(lambda: any(tk["point"] == "GB103P1" and tk["kind"] == "sensor" for tk in srv.tasks)), srv.tasks)

    # 5 technician's reading through the broker (route topic)
    phone = E.PortableMeter()
    g = nodes["GB103"]
    m = phone.reading(g.tag, g.ad, g.ad.raw("healthy", 1.0, seed=999), t)
    plink = Q.MqttLink("pcm-phone"); plink.wait_connected()
    check("phone reading published on plant/route/GB103P1/condition", plink(m))
    check("server stores the phone reading", wait(lambda: any(x["source"] == "route" for x in srv.history.get("GB103P1", []))))

    # 6 retained: a planner connecting now sees every machine's latest condition at once
    got = {}
    c = mqtt.Client(Q.CallbackAPIVersion.VERSION2, client_id="pcm-late-viewer", protocol=mqtt.MQTTv311)
    c.on_message = lambda cl, u, mm: got.__setitem__(mm.topic, json.loads(mm.payload)) if mm.payload else None
    c.connect(Q.HOST, Q.PORT, 10); c.subscribe("plant/#", 1); c.loop_start()
    wait(lambda: len(got) >= 4, 5); c.loop_stop(); c.disconnect()
    latest = {tp: v["seq"] for tp, v in got.items() if tp in topics[:3]}
    check("a viewer connecting late gets the newest message of each machine (retained)",
          latest == {tp: 13 for tp in topics[:3]}, latest)

    for l in list(links.values()) + [plink]:
        l.close()
    br.stop()
    Q.clear_retained(topics)
    print(f"\n{len(PASS)} passed, {len(FAIL)} failed")
    sys.exit(1 if FAIL else 0)


if __name__ == "__main__":
    main()
