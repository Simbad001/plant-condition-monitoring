"""Test the pump module (1.1) on real bearing recordings.

The module's own detect() names the bearing fault; nothing in the module is changed. Only its settings are adapted:
the test bearing's geometry (SKF 6205-2RS JEM) and speed. The recordings are sampled at 12 kHz, so filters that reach 10 kHz are cut at 5.5 kHz.
Data: Case Western Reserve University Bearing Data Center (not included; the copy used was github.com/s-whynot/CWRU-dataset).
Run:  python bearing_module_on_real_data.py <folder with Normal/ and 12k_Drive_End_Bearing_Fault_Data/>
Result of 27 Dec 2026: see README.md in this folder.
"""
import collections, glob, importlib.util, os, re, sys
import numpy as np
import scipy.io as sio
import scipy.signal as ss

here = os.path.dirname(os.path.abspath(__file__))
path = os.path.join(here, "..", "machine_guide", "modules", "family_01_pumps_compressors", "m1_1_centrifugal_pump.py")
spec = importlib.util.spec_from_file_location("pump", path); pump = importlib.util.module_from_spec(spec); spec.loader.exec_module(pump)
FS = 12000
_butter = pump.butter
pump.butter = lambda n, w, kind, fs, output: _butter(n, [w[0], min(w[1], 0.458 * fs)], kind, fs=fs, output=output)
cfg = lambda rpm: dict(rpm=rpm, vanes=6, n_balls=9, d=7.94, D=39.04, phi=0.0)
SPEED = [1797, 1772, 1750, 1730]


def load(f, healthy):
    m = sio.loadmat(f)
    num = re.search(r"(\d+)", os.path.basename(f)).group(1).zfill(3)
    keys = [k for k in m if k.endswith("DE_time")]
    x = m[([k for k in keys if num in k] or keys)[0]].ravel()
    load_hp = int(re.search(r"_(\d)\.mat", f).group(1))
    rpm = [float(m[k].ravel()[0]) for k in m if k.endswith("RPM")]
    if healthy:                                   # these files are sampled at 48 kHz
        x = ss.decimate(x, 4)
    return x, (rpm[0] if rpm else SPEED[load_hp]), load_hp


root = sys.argv[1]
healthy = {}
for f in sorted(glob.glob(os.path.join(root, "Normal", "*.mat"))):
    x, rpm, hp = load(f, True); healthy[hp] = (x, rpm)
half = lambda x: len(x) // 2
W = 2 * FS                                        # the module works on 2 s windows
wins = lambda x: [x[i:i + W] for i in range(0, len(x) - W + 1, W)]
base = {}
for hp, (x, rpm) in healthy.items():              # baseline = first half of the healthy recording at the same load
    r = [pump.features(w, FS, cfg(rpm)) for w in wins(x[:max(W, half(x))])]
    base[hp] = {k: float(np.mean([q[k] for q in r])) for k in r[0]}
table = collections.defaultdict(collections.Counter)
for hp, (x, rpm) in healthy.items():
    for w in wins(x[-max(W, half(x)):]):
        table["healthy (windows)"][pump.detect(w, FS, base[hp], cfg(rpm))["fault"]] += 1
for f in sorted(glob.glob(os.path.join(root, "12k_Drive_End_Bearing_Fault_Data", "**", "*.mat"), recursive=True)):
    kind = os.path.relpath(f, os.path.join(root, "12k_Drive_End_Bearing_Fault_Data")).split(os.sep)[0]
    x, rpm, hp = load(f, False)
    names = collections.Counter(pump.detect(w, FS, base[hp], cfg(rpm))["fault"] for w in wins(x))
    table[{"OR": "outer race", "IR": "inner race", "B": "rolling element"}[kind]][names.most_common(1)[0][0]] += 1
for k, v in table.items():
    print(f"{k:<20}{sum(v.values()):>4}  " + ", ".join(f"{n}: {c}" for n, c in v.most_common()))
