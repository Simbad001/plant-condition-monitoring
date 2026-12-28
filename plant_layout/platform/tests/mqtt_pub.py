r"""Publisher for run_live_broker_test.js (28 Dec 2026): reads a JSON list of [topic, payload_text, retain] from stdin and
publishes each with QoS 1 to the test broker on 127.0.0.1:1883 using paho-mqtt (the same library as edge_mqtt.py).
An empty payload_text with retain true clears that retained topic. Prints JSON {"published": n, "confirmed": n}.

Run: python -I mqtt_pub.py < list.json
"""
import json
import sys

import paho.mqtt.client as mqtt
from paho.mqtt.client import CallbackAPIVersion

items = json.loads(sys.stdin.buffer.read().decode("utf-8"))
c = mqtt.Client(CallbackAPIVersion.VERSION2, client_id="pcm-live-test-pub", protocol=mqtt.MQTTv311)
c.connect("127.0.0.1", 1883, 10)
c.loop_start()
ok = 0
for topic, payload, retain in items:
    info = c.publish(topic, payload.encode("utf-8"), qos=1, retain=bool(retain))
    info.wait_for_publish(5)
    ok += 1 if info.is_published() else 0
c.loop_stop()
c.disconnect()
print(json.dumps({"published": len(items), "confirmed": ok}))
