r"""Real MQTT for the edge boxes (28 Dec 2026). Needs paho-mqtt 2.x and a broker (broker/run-broker.sh starts Mosquitto).

MqttLink      the box side: publish(msg) to msg["topic"] with QoS 1 and retain; returns True only when the broker has
              confirmed (PUBACK). EdgeNode.send(link) keeps the message in its outbox when this returns False, so a
              broker outage is handled by the same store-and-forward as before.
ServerBridge  the server side: subscribes to plant/+/+/+/condition and plant/route/+/condition with a persistent
              session (clean_start False), so the broker keeps the messages while the server is down and hands them
              over when it comes back. Every message goes to Server.receive().

Topics: plant/<area>/<machine>/<point>/condition (edge box)    plant/route/<point>/condition (technician's phone)
Retained: the broker keeps the newest message of each topic, so a planner that connects later sees every machine's
current condition at once.
"""
import json
import threading
import time

import paho.mqtt.client as mqtt
from paho.mqtt.client import CallbackAPIVersion
from paho.mqtt.properties import Properties
from paho.mqtt.packettypes import PacketTypes

HOST, PORT = "127.0.0.1", 1883


def topic_of(msg):
    return msg.get("topic") or f"plant/route/{msg['id']}/condition"


class MqttLink:
    def __init__(self, client_id, host=HOST, port=PORT, timeout=3.0):
        self.host, self.port, self.timeout = host, port, timeout
        self.c = mqtt.Client(CallbackAPIVersion.VERSION2, client_id=client_id, protocol=mqtt.MQTTv311)
        self.c.reconnect_delay_set(1, 2)
        self.connected = False
        self.c.on_connect = lambda cl, u, f, rc, p=None: setattr(self, "connected", rc == 0)
        self.c.on_disconnect = lambda cl, u, f, rc, p=None: setattr(self, "connected", False)
        try:
            self.c.connect_async(host, port, 10)
        except OSError:
            pass
        self.c.loop_start()

    def wait_connected(self, s=5.0):
        t0 = time.time()
        while not self.connected and time.time() - t0 < s:
            time.sleep(0.05)
        return self.connected

    def __call__(self, msg):
        if not self.connected:
            return False
        body = json.dumps(msg, sort_keys=True, separators=(",", ":"))
        info = self.c.publish(topic_of(msg), body, qos=1, retain=True)
        try:
            info.wait_for_publish(self.timeout)
        except (RuntimeError, ValueError):
            return False
        return info.is_published()

    def close(self):
        self.c.loop_stop()
        self.c.disconnect()


class ServerBridge:
    """Feeds a Server from the broker. The persistent session means messages published while this bridge is offline
    are queued by the broker (QoS 1) and delivered on reconnect - the 'server down' case."""

    SUBS = [("plant/+/+/+/condition", 1), ("plant/route/+/condition", 1)]

    def __init__(self, server, client_id="pcm-server", host=HOST, port=PORT):
        self.server, self.host, self.port = server, host, port
        self.lock = threading.Lock()
        self.count = 0
        self.c = mqtt.Client(CallbackAPIVersion.VERSION2, client_id=client_id, protocol=mqtt.MQTTv5)
        self.c.on_connect = self._on_connect
        self.c.on_message = self._on_message
        self.c.on_subscribe = self._on_subscribe
        self.c.on_disconnect = lambda cl, u, f, rc, p=None: setattr(self, "connected", False)
        self.connected = False

    def _on_connect(self, cl, u, flags, rc, props=None):
        self.connected = False
        if not rc.is_failure:
            cl.subscribe(self.SUBS)

    def _on_subscribe(self, cl, u, mid, codes, props=None):
        # 'connected' means subscribed and confirmed (SUBACK): before that the broker would not forward anything,
        # and a box message sent in that moment reaches nobody (the first live test lost seq 1 this way)
        self.connected = all(not c.is_failure for c in codes)

    def _on_message(self, cl, u, m):
        if not m.payload:                    # an empty retained payload only clears a topic
            return
        msg = json.loads(m.payload.decode("utf-8"))
        with self.lock:
            self.server.receive(msg)        # retained copies and resends are dropped there by (point, box, seq)
            self.count += 1

    def start(self):
        props = Properties(PacketTypes.CONNECT)
        props.SessionExpiryInterval = 3600   # broker keeps the session (and queued QoS 1 messages) for 1 h
        self.c.connect(self.host, self.port, 10, clean_start=False, properties=props)
        self.c.loop_start()
        t0 = time.time()
        while not self.connected and time.time() - t0 < 5:
            time.sleep(0.05)
        return self.connected

    def stop(self):
        self.c.loop_stop()
        self.c.disconnect()
        self.connected = False


def clear_retained(prefix_topics, host=HOST, port=PORT):
    """Remove retained messages (an empty retained payload deletes them) - used before a test run."""
    c = mqtt.Client(CallbackAPIVersion.VERSION2, client_id="pcm-clear", protocol=mqtt.MQTTv311)
    c.connect(host, port, 10)
    c.loop_start()
    for t in prefix_topics:
        c.publish(t, b"", qos=1, retain=True).wait_for_publish(3)
    c.loop_stop(); c.disconnect()
