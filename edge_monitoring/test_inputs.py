r"""Tests for edge_inputs.py (28 Dec 2026). Run: python -I test_inputs.py

Modbus: a small Modbus TCP server written for this test (127.0.0.1:5021) holds the registers; the edge box
reads them over TCP with pymodbus - two independent implementations of the protocol.
phyphox: a stand-in HTTP server answers like the phyphox remote-access interface (format from the phyphox
documentation, not yet checked against a real phone: still to be checked).
"""
import json
import socket
import socketserver
import struct
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import edge as E                                      # noqa: E402
import edge_inputs as I                               # noqa: E402

PASS, FAIL = [], []
MB_PORT, PH_PORT = 5021, 8091


def check(name, cond, info=""):
    (PASS if cond else FAIL).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}" + ("" if cond else f": {info}"), flush=True)


# ---------------------------------------------------------------- Modbus TCP device (own small server)
class ModbusDevice:
    """A minimal Modbus TCP server written for this test (independent of pymodbus, which is the reader):
    MBAP header + function 3 (read holding registers), 4 (read input registers), 6 (write one), 16 (write many).
    Addresses outside the 200 registers get exception 2 (illegal data address); unknown functions exception 1."""

    def __init__(self, port, size=200):
        self.port, self.size = port, size
        self.hr = [0] * size
        self.ir = self.hr                      # input registers mirror the holding registers here
        self.srv = None
        self.thread = None
        self.requests = 0
        self.conns = set()

    def _handle(self, req):
        tid, pid, _len, unit, fc = struct.unpack(">HHHBB", req[:8])
        body = req[8:]

        def reply(pdu):
            return struct.pack(">HHHB", tid, pid, len(pdu) + 1, unit) + pdu

        def exc(code):
            return reply(bytes([fc | 0x80, code]))
        self.requests += 1
        if fc in (3, 4):
            addr, n = struct.unpack(">HH", body[:4])
            if n < 1 or n > 125 or addr + n > self.size:
                return exc(2)
            regs = (self.hr if fc == 3 else self.ir)[addr:addr + n]
            return reply(bytes([fc, 2 * n]) + struct.pack(f">{n}H", *regs))
        if fc == 6:
            addr, v = struct.unpack(">HH", body[:4])
            if addr >= self.size:
                return exc(2)
            self.hr[addr] = v
            return reply(bytes([fc]) + body[:4])
        if fc == 16:
            addr, n, nb = struct.unpack(">HHB", body[:5])
            if addr + n > self.size:
                return exc(2)
            self.hr[addr:addr + n] = struct.unpack(f">{n}H", body[5:5 + nb])
            return reply(bytes([fc]) + body[:4])
        return exc(1)

    def start(self):
        dev = self

        class H(socketserver.BaseRequestHandler):
            def handle(self):
                dev.conns.add(self.request)
                buf = b""
                while True:
                    try:
                        data = self.request.recv(1024)
                    except OSError:
                        return
                    if not data:
                        return
                    buf += data
                    while len(buf) >= 6:
                        n = struct.unpack(">H", buf[4:6])[0] + 6
                        if len(buf) < n:
                            break
                        self.request.sendall(dev._handle(buf[:n]))
                        buf = buf[n:]

        socketserver.ThreadingTCPServer.allow_reuse_address = True
        self.srv = socketserver.ThreadingTCPServer(("127.0.0.1", self.port), H)
        self.srv.daemon_threads = True
        self.thread = threading.Thread(target=self.srv.serve_forever, daemon=True)
        self.thread.start()

    def stop(self):
        """Really gone: stop listening AND cut every open connection (shutdown() alone keeps them alive)."""
        self.srv.shutdown(); self.srv.server_close(); self.thread.join(5)
        for c in list(self.conns):
            try:
                c.shutdown(socket.SHUT_RDWR); c.close()
            except OSError:
                pass
        self.conns.clear()

    def set(self, reg, values):
        values = list(values)
        self.hr[reg:reg + len(values)] = values


# ---------------------------------------------------------------- phyphox stand-in
class Phone:
    def __init__(self):
        self.signal = I.phone_signal("healthy", seed=1)
        self.empty = False

    def handler(self):
        phone = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_GET(self):
                if self.path.startswith("/control"):
                    body = {"result": True}
                else:
                    sig = phone.signal
                    n = 0 if phone.empty else sig["acc"].size
                    t = (np.arange(n) / sig["fs"]).tolist()
                    body = {"buffer": {"accZ": {"size": 0, "updateMode": "full", "buffer": sig["acc"][:n].tolist()},
                                       "acc_time": {"size": 0, "updateMode": "full", "buffer": t}},
                            "status": {"session": "test", "measuring": True, "timedRun": False, "countDown": 0}}
                b = json.dumps(body).encode()
                self.send_response(200); self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)
        return H


def main():
    # ---------- conversions
    ma = dict(name="x", register=0, kind="ma420", eng_min=0.0, eng_max=100.0)
    check("4-20 mA: 4 mA = range start, 20 mA = range end, 12 mA = middle",
          (I.ModbusSource.convert(ma, 4000), I.ModbusSource.convert(ma, 20000), I.ModbusSource.convert(ma, 12000)) == (0.0, 100.0, 50.0))
    check("4-20 mA: 3.599 mA and 21.001 mA = broken wire (NaN); 3.6 and 21.0 mA still valid",
          np.isnan(I.ModbusSource.convert(ma, 3599)) and np.isnan(I.ModbusSource.convert(ma, 21001))
          and not np.isnan(I.ModbusSource.convert(ma, 3600)) and not np.isnan(I.ModbusSource.convert(ma, 21000)))
    i16 = dict(name="y", register=0, kind="int16", scale=0.1, offset=0.0)
    check("int16: -12.3 survives encode -> register -> convert", abs(I.ModbusSource.convert(i16, I.ModbusSource.encode(i16, -12.3)) + 12.3) < 1e-9)

    # ---------- live Modbus with the conveyor (CV104, 7.1)
    ch_cv, mod_cv = E.MACHINES["CV104"]
    ad = E.Adapter(ch_cv, mod_cv)
    samples = [ad.raw(f, 1.0, seed=s) for f in ("healthy", "idler_bearing", "mistracking", "lagging_wear") for s in range(3)]
    keys = list(samples[0])
    span = {k: float(np.ceil(2 * max(abs(x[k]) for x in samples) + 1)) for k in keys}
    channels = [dict(name=k, register=10 + i, kind="ma420", eng_min=-span[k], eng_max=span[k]) for i, k in enumerate(keys)]
    dev = ModbusDevice(MB_PORT); dev.start()
    src = I.ModbusSource("127.0.0.1", MB_PORT, channels)

    def put(raw):
        dev.set(10, [I.ModbusSource.encode(c, raw[c["name"]]) for c in channels])

    node = E.EdgeNode("CV104", ch_cv, mod_cv, "B")
    refs = []
    for s in range(5):
        put(ad.raw("healthy", 1.0, seed=70000 + s)); refs.append(src.read())
    node.record_reference_from("normal", refs, 0)
    check("Modbus: reference recorded from 5 healthy readings over TCP", len(node.refs["normal"]["features"]) == len(keys))

    agree = []
    t = 1
    for f in ("healthy", "idler_bearing", "mistracking"):
        raw = ad.raw(f, 1.0, seed=71000 + t)
        put(raw)
        m = node.measure(src.read(), "normal", t); t += 1
        direct = ad.judge(raw, node.refs["normal"]["features"])
        agree.append((f, m["status"], m["fault"].split(" (")[0], direct["fault"].split(" (")[0], m["health"], E.shown_health(direct["health"])))
    check("Modbus: healthy -> ok, idler bearing and mistracking -> alert with the right name",
          [a[1] for a in agree] == ["ok", "alert", "alert"] and "idler bearing" in agree[1][2] and "mistracking" in agree[2][2], agree)
    check("Modbus: same fault name and health within 0.05 as judging the unrounded values (4-20 mA rounding is harmless here)",
          all(a[2] == a[3] and abs(a[4] - a[5]) <= 0.05 for a in agree), agree)

    raw = ad.raw("healthy", 1.0, seed=72000); put(raw)
    dev.set(10, [2000])                                  # 2 mA on the first channel: wire broken
    m = node.measure(src.read(), "normal", t); t += 1
    check("Modbus: 2 mA on one channel -> sensor_fault naming that channel", m["status"] == "sensor_fault" and keys[0] in m["fault"], m["fault"])

    dev.stop()
    m = node.measure(src.read(), "normal", t); t += 1
    check("Modbus: device not answering -> sensor_fault, never a machine fault", m["status"] == "sensor_fault", m)
    check("Modbus: the reason is kept for the technician", src.last_error is not None, src.last_error)
    dev = ModbusDevice(MB_PORT); dev.start()
    put(ad.raw("healthy", 1.0, seed=72001))
    m = node.measure(src.read(), "normal", t); t += 1
    check("Modbus: device back -> readings judged again", m["status"] == "ok", m)

    put(ad.raw("healthy", 1.0, seed=72002))
    st = [node.measure(src.read(), "normal", t + k)["status"] for k in range(3)]; t += 3
    check("Modbus: the same registers 3 readings in a row -> 'frozen' sensor fault", st[2] == "sensor_fault", st)
    src.close(); dev.stop()

    # ---------- phyphox stand-in
    phone = Phone()
    httpd = ThreadingHTTPServer(("127.0.0.1", PH_PORT), phone.handler())
    th = threading.Thread(target=httpd.serve_forever, daemon=True); th.start()
    ps = I.PhyphoxSource(f"http://127.0.0.1:{PH_PORT}", axis="accZ", seconds=2.0)
    check("phyphox: start command accepted", ps.start() is True)
    r = ps.read()
    check("phyphox: sample rate measured from the time stamps (400 Hz in the stand-in)", abs(r["fs"] - 400) < 1, r["fs"])
    pv = I.PhoneVibration()
    pn = E.EdgeNode("FN201", "phone accelerometer", None, "C", adapter=pv)
    refs = []
    for s in range(5):
        phone.signal = I.phone_signal("healthy", seed=80000 + s); refs.append(ps.read())
    pn.record_reference_from("normal", refs, 0)
    res = {}
    for k, (kind, sev) in enumerate((("healthy", 1), ("unbalance", 1), ("looseness", 1), ("unbalance", 0.1))):
        phone.signal = I.phone_signal(kind, sev, seed=81000 + k)
        m = pn.measure(ps.read(), "normal", k + 1)
        res[f"{kind} {sev}"] = (m["status"], m["health"], m["fault"][:70])
    check("phyphox: healthy -> ok", res["healthy 1"][0] == "ok", res)
    check("phyphox: unbalance -> alert in the 10-50 Hz band (1x at 24.7 Hz)", res["unbalance 1"][0] == "alert" and "10-50 Hz" in res["unbalance 1"][2], res)
    check("phyphox: looseness -> alert", res["looseness 1"][0] == "alert", res)
    print(f"       (mild unbalance, severity 0.1: {res['unbalance 0.1']})")
    phone.empty = True
    m = pn.measure(ps.read(), "normal", 9)
    check("phyphox: measurement not started (empty buffer) -> sensor_fault", m["status"] == "sensor_fault", m)
    httpd.shutdown(); httpd.server_close()
    m = pn.measure(ps.read(), "normal", 10)
    check("phyphox: phone not reachable -> sensor_fault", m["status"] == "sensor_fault", m)

    print(f"\n{len(PASS)} passed, {len(FAIL)} failed")
    sys.exit(1 if FAIL else 0)


if __name__ == "__main__":
    main()
