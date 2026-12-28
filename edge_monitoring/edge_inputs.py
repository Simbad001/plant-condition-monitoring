r"""Real inputs for the edge box, stage 1 (28 Dec 2026).

ModbusSource      reads channels from a Modbus TCP device (PLC, gateway, transmitter) with pymodbus 3.x.
                  Channel kinds:
                    "ma420"  register = loop current in microamps (0..24000). 4 mA -> eng_min, 20 mA -> eng_max.
                             Below 3.6 mA or above 21 mA = broken wire or failed transmitter -> NaN (the edge box
                             then reports a sensor fault). Limits after NAMUR NE 43 (still to be checked against the standard).
                    "int16"  signed register x scale + offset.
                    "uint16" unsigned register x scale + offset.
                  No answer from the device -> every channel NaN, so the box reports "no reading", never a
                  machine fault.
PhyphoxSource     reads the phone's accelerometer through the phyphox app's remote access (HTTP, same Wi-Fi):
                  GET http://<phone>:<port>/get?accX&accY&accZ&acc_time -> JSON buffers. Returns the last
                  `seconds` of one axis plus the sample rate measured from the time stamps.
PhoneVibration    judging for a phone accelerometer signal (no machine-guide module fits it): RMS, crest factor,
                  kurtosis and three frequency bands against the machine's own reference. A phone samples a few
                  hundred times a second, so this is for trends (unbalance, looseness, a change), not bearing faults.

Run the tests: python -I test_inputs.py
"""
import json
import urllib.request

import numpy as np

NE43_LOW_UA, NE43_HIGH_UA = 3600, 21000


# ---------------------------------------------------------------- Modbus
class ModbusSource:
    def __init__(self, host, port, channels, device_id=1, timeout=2.0):
        """channels: list of dict(name, register, kind, table='holding'|'input', eng_min, eng_max, scale, offset)."""
        self.host, self.port, self.device_id, self.timeout = host, port, device_id, timeout
        self.channels = channels
        self.client = None
        self.last_error = None

    def _client(self):
        from pymodbus.client import ModbusTcpClient
        if self.client is None:
            self.client = ModbusTcpClient(self.host, port=self.port, timeout=self.timeout, retries=0)
        if not self.client.connected:
            self.client.connect()
        return self.client

    @staticmethod
    def convert(ch, reg):
        k = ch["kind"]
        if k == "ma420":
            ua = int(reg)
            if ua < NE43_LOW_UA or ua > NE43_HIGH_UA:
                return float("nan")
            return ch["eng_min"] + (ua - 4000) / 16000 * (ch["eng_max"] - ch["eng_min"])
        if k == "int16":
            v = int(reg) - 65536 if int(reg) >= 32768 else int(reg)
            return v * ch.get("scale", 1.0) + ch.get("offset", 0.0)
        if k == "uint16":
            return int(reg) * ch.get("scale", 1.0) + ch.get("offset", 0.0)
        raise ValueError(f"unknown channel kind {k}")

    @staticmethod
    def encode(ch, value):
        """The register value a device would hold for an engineering value (used by tests and the stand-in device)."""
        k = ch["kind"]
        if k == "ma420":
            ua = 4000 + (value - ch["eng_min"]) / (ch["eng_max"] - ch["eng_min"]) * 16000
            return int(min(max(round(ua), 0), 24000))
        v = round((value - ch.get("offset", 0.0)) / ch.get("scale", 1.0))
        if k == "int16":
            v = min(max(v, -32768), 32767)
            return v + 65536 if v < 0 else v
        return int(min(max(v, 0), 65535))

    def read(self):
        """dict name -> engineering value; NaN where the channel is broken or the device does not answer.
        A failed read is tried once more on a fresh connection (a device that restarted drops old connections)."""
        out = self._read_once()
        if self.last_error is not None:
            out = self._read_once()
        return out

    def _read_once(self):
        out = {}
        try:
            c = self._client()
            for ch in self.channels:
                fn = c.read_input_registers if ch.get("table") == "input" else c.read_holding_registers
                r = fn(ch["register"], count=1, device_id=self.device_id)
                if r.isError():
                    raise IOError(f"Modbus error at register {ch['register']}: {r}")
                out[ch["name"]] = self.convert(ch, r.registers[0])
            self.last_error = None
        except Exception as e:                     # no answer, refused, timeout: every channel unknown
            self.last_error = f"{type(e).__name__}: {e}"
            if self.client is not None:
                self.client.close()
            out = {ch["name"]: float("nan") for ch in self.channels}
        return out

    def close(self):
        if self.client is not None:
            self.client.close()


# ---------------------------------------------------------------- phyphox
class PhyphoxSource:
    def __init__(self, base_url, axis="accZ", seconds=2.0, timeout=3.0):
        self.base, self.axis, self.seconds, self.timeout = base_url.rstrip("/"), axis, seconds, timeout
        self.last_error = None

    def _get(self, path):
        with urllib.request.urlopen(self.base + path, timeout=self.timeout) as r:
            return json.loads(r.read().decode("utf-8"))

    def start(self):
        return self._get("/control?cmd=start").get("result", False)

    def read(self):
        """dict(acc=array, fs=Hz) of the last `seconds`; acc is empty (the box reports a sensor fault) on no answer."""
        try:
            j = self._get(f"/get?{self.axis}&acc_time")
            a = np.array([v for v in j["buffer"][self.axis]["buffer"] if v is not None], dtype=float)
            tt = np.array([v for v in j["buffer"]["acc_time"]["buffer"] if v is not None], dtype=float)
            n = min(len(a), len(tt))
            a, tt = a[-n:], tt[-n:]
            if n < 16:
                raise ValueError(f"only {n} samples in the phone buffer (is the measurement started?)")
            fs = (n - 1) / (tt[-1] - tt[0])
            keep = int(self.seconds * fs)
            self.last_error = None
            return dict(acc=a[-keep:], fs=float(fs))
        except Exception as e:
            self.last_error = f"{type(e).__name__}: {e}"
            return dict(acc=np.full(256, np.nan), fs=float("nan"))


# ---------------------------------------------------------------- judging a phone signal
class PhoneVibration:
    """Adapter for EdgeNode(adapter=PhoneVibration()). Features: rms, crest, kurtosis, band energy 1-10 Hz,
    10-50 Hz and 50 Hz up to the Nyquist limit (half the sample rate)."""

    label = "phone accelerometer (trend only)"
    ALARM = dict(rms=4.0, low=4.0, mid=4.0, high=4.0, crest=2.0, kurt=2.0)

    def feats(self, raw):
        a = np.asarray(raw["acc"], dtype=float)
        a = a - a.mean()
        fs = raw["fs"]
        n = a.size
        A = np.abs(np.fft.rfft(a * np.hanning(n))) * 2 / n
        f = np.fft.rfftfreq(n, 1 / fs)

        def band(lo, hi):
            return float(np.sqrt(np.sum(A[(f >= lo) & (f < hi)] ** 2)) + 1e-12)
        rms = float(np.sqrt(np.mean(a ** 2))) + 1e-12
        return dict(rms=rms, crest=float(np.max(np.abs(a)) / rms),
                    kurt=float(np.mean(a ** 4) / np.mean(a ** 2) ** 2),
                    low=band(1, 10), mid=band(10, 50), high=band(50, fs / 2))

    def reference_from(self, raws):
        runs = [self.feats(r) for r in raws]
        return {k: float(f"{np.mean([x[k] for x in runs]):.4g}") for k in runs[0]}

    def judge(self, raw, ref):
        ft = self.feats(raw)
        ratio = {k: ft[k] / max(ref[k], 1e-12) for k in self.ALARM}
        h = {k: float(np.clip(1 - (ratio[k] - 1) / (self.ALARM[k] - 1), 0, 1)) for k in self.ALARM}
        health = min(h.values())
        fault = "none"
        if health < 0.7:
            # the feature furthest past its own alarm (several can sit at health 0 together)
            worst = max(self.ALARM, key=lambda k: (ratio[k] - 1) / (self.ALARM[k] - 1))
            where = {"low": "1-10 Hz", "mid": "10-50 Hz", "high": f"50-{raw['fs'] / 2:.0f} Hz"}
            if worst in where:
                fault = (f"vibration up x{ratio[worst]:.1f} in the {where[worst]} band: check unbalance, looseness or "
                         f"misalignment with a proper vibration sensor (phone = trend only)")
            elif worst in ("crest", "kurt"):
                fault = (f"impacts in the signal ({worst} x{ratio[worst]:.1f}): check for knocking, looseness or a damaged "
                         f"bearing with a proper vibration sensor (phone = trend only)")
            else:
                fault = f"vibration level up x{ratio['rms']:.1f}: check with a proper vibration sensor (phone = trend only)"
        return dict(health=health, fault=fault)


def phone_signal(kind="healthy", sev=1.0, fs=400.0, seconds=2.0, seed=0, rpm=1480):
    """Stand-in phone signal for tests: shaft 1x line + 2x + noise; 'unbalance' raises 1x, 'looseness' adds
    harmonics and impacts."""
    rng = np.random.default_rng(seed)
    t = np.arange(int(fs * seconds)) / fs
    f1 = rpm / 60
    x = 0.05 * np.sin(2 * np.pi * f1 * t + rng.uniform(0, 6.3)) + 0.02 * np.sin(2 * np.pi * 2 * f1 * t)
    if kind == "unbalance":
        x += sev * 0.25 * np.sin(2 * np.pi * f1 * t)
    if kind == "looseness":
        for k in range(2, 7):
            x += sev * 0.05 * np.sin(2 * np.pi * k * f1 * t + k)
        x[(np.arange(t.size) % int(fs / f1)) == 0] += sev * 0.8
    x += 0.01 * rng.standard_normal(t.size)
    return dict(acc=x, fs=fs)

