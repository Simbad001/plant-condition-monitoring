"""Checks the shared health cases against the edge box (edge_monitoring/edge.py). Run: python -I check_shared_cases.py
PlantPulse checks the same file with its own test (src/monitoring/shared-cases.test.ts)."""
import json
import math
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent.parent / "edge_monitoring"))
import edge as E                                      # noqa: E402


class FixedHealth:
    """Stands in for a machine module: every reading gets the health under test."""
    label = "shared case"

    def __init__(self):
        self.health = None

    def feats(self, raw):
        return {"x": 1.0}

    def reference_from(self, raws):
        return {"x": 1.0}

    def judge(self, raw, ref):
        h = self.health
        if h is None or not math.isfinite(h) or h < 0 or h > 1:
            raise ValueError("no valid health")
        return dict(health=h, fault="normal" if h >= E.ALERT_HEALTH else "test fault")


cases = json.loads((HERE / "health-status.json").read_text(encoding="utf-8"))["health"]
ad = FixedHealth()
node = E.EdgeNode("SC1", "shared case", None, "T", adapter=ad)
node.refs["normal"] = dict(features={"x": 1.0}, date=E.stamp(0))
bad = 0
for i, c in enumerate(cases):
    ad.health = c["health"]
    raw = {"x": 1.0 + i * 0.01}                       # a changing value, so the stuck-sensor check stays quiet
    m = node.measure(raw, "normal", i)
    got = m["status"] if m["status"] in ("ok", "alert") else None
    ok = got == c["edge"]
    bad += not ok
    print(f"{'ok  ' if ok else 'FAIL'} health {c['health']!s:>6} -> {got!s:>5} (expected {c['edge']}; {c['why']})")
print(f"\n{len(cases) - bad} passed, {bad} failed")
sys.exit(1 if bad else 0)
