r"""Checks reliability.py against docs/shared-cases/reliability.json (the same file PlantPulse checks in
src/monitoring/reliability-shared.test.ts).
Run: python -I test_shared_cases.py   -> one line per check and "N passed, M failed"."""
import json
import math
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from make_cases import FN, get                       # noqa: E402

DATA = json.loads((HERE.parent / "docs" / "shared-cases" / "reliability.json").read_text(encoding="utf-8"))
PASS, FAIL = [], []


def same(a, b, rel=1e-6, where=""):
    """Numbers to rel (with a 1e-12 floor near zero), everything else exactly; returns the first difference or None."""
    if isinstance(a, bool) or isinstance(b, bool) or a is None or b is None or isinstance(a, str):
        return None if a == b else f"{where}: {a!r} != {b!r}"
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        ok = abs(a - b) <= max(rel * abs(b), 1e-12)
        return None if ok else f"{where}: {a!r} != {b!r}"
    if isinstance(a, dict) and isinstance(b, dict):
        if set(a) != set(b):
            return f"{where}: keys {sorted(a)} != {sorted(b)}"
        for k in b:
            d = same(a[k], b[k], rel, f"{where}.{k}")
            if d:
                return d
        return None
    if isinstance(a, list) and isinstance(b, list):
        if len(a) != len(b):
            return f"{where}: length {len(a)} != {len(b)}"
        for i, (x, y) in enumerate(zip(a, b)):
            d = same(x, y, rel, f"{where}[{i}]")
            if d:
                return d
        return None
    return f"{where}: type {type(a).__name__} != {type(b).__name__}"


def check(name, diff):
    (FAIL if diff else PASS).append(name)
    print(f"{'FAIL' if diff else 'ok  '}  {name}{': ' + diff if diff else ''}")


def run(fn, *args):
    """A crash is a failed check, not the end of the run."""
    try:
        return fn(*args), None
    except Exception as e:                              # noqa: BLE001
        return None, f"crashed with {type(e).__name__}: {e}"


for c in DATA["cases"]:
    got, err = run(lambda: json.loads(json.dumps(FN[c["fn"]](*c["args"]))))   # same shape as the JSON
    check(f"case {c['fn']}: {c['why']}", err or same(got, c["expect"]))

for r in DATA["references"]:
    got, err = run(lambda: float(get(FN[r["fn"]](*r["args"]), r["path"])))
    ok = err is None and abs(got - r["value"]) <= r["tol"] * abs(r["value"]) + (1e-12 if r["tol"] == 0 else 0)
    check(f"reference {r['fn']} {r['path'] or 'value'} = {r['value']} ({r['source']})",
          None if ok else (err or f"got {got!r}"))

for m in DATA["monteCarlo"]:
    sim = FN["monteCarlo"](*m["args"])
    for key, (fn, args, path) in m["compare"].items():
        exact = get(FN[fn](*args), path)
        ok = abs(sim[key] - exact) <= m["tol"] * abs(exact)
        check(f"Monte Carlo {key}: {m['why']} ({sim[key]:.6g} vs {exact:.6g})", None if ok else "outside tolerance")

print(f"\n{len(PASS)} passed, {len(FAIL)} failed")
sys.exit(1 if FAIL else 0)
