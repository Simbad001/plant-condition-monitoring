"""Type (variant) check: runs every type of a module (pipe types, valve types, ...) through the same tests as
_recheck.py - main test (seed 99, severity 0.3 and 1.0), 48 fresh cases (0.3-1.0) and 48 mild cases (0.12-0.45).
Usage:  python -I _variant_check.py m6_1_process_piping PIPES pipe
        (module name, name of the type dict in the module, keyword the module's functions take)
"""
import sys, importlib, numpy as np
import os, glob
_here = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [_here] + sorted(glob.glob(os.path.join(_here, 'modules', 'family_*')))
from _fault_key import fault_key
modname, dictname, kw = sys.argv[1:4]
m = importlib.import_module(modname)
types = getattr(m, dictname)
want = getattr(m, "WANT_ALL", m.WANT)
tot = dict(main=0, mainn=0, ok=0, green=0, unclear=0, wrong=0, mild=0)
for ty in types:
    base = m.baseline(**{kw: ty})
    run = lambda f, s, sd: m.detect(m.features(m.simulate(f, s, seed=sd, **{kw: ty})), base, **{kw: ty})
    names = m.faults_for(ty)
    main = [("healthy", 1)] + [(f, s) for f in names[1:] for s in (0.3, 1.0)]
    res = [(f, s, run(f, s, 99)["fault"]) for f, s in main]
    mok = sum(fault_key(r, want) == f for f, s, r in res if f != "healthy")              # faults named (by fault key)
    mmiss = sum(s < 0.5 and r == "none" for f, s, r in res if f != "healthy")           # mild faults still rated healthy
    line = f"{ty:<14} main named {mok:>2} of {len(main) - 1:<2} faults, {mmiss} mild still healthy" + ("" if res[0][2] == "none" else ", FALSE ALARM")
    for label, lo, hi, n0, rs in (("fresh", 0.3, 1.0, 200, 7), ("mild", 0.12, 0.45, 500, 11)):
        rng = np.random.default_rng(rs)
        ok = green = unclear = wrong = 0
        for i in range(48):
            f = names[i % len(names)] if lo == 0.3 else names[1 + i % (len(names) - 1)]
            s = float(rng.uniform(lo, hi)); rng.integers(0, 3)
            r = run(f, s, n0 + i)
            if fault_key(r["fault"], want) == f: ok += 1
            elif r["fault"] == "none" and f != "healthy": green += 1
            elif "unclear" in r["fault"]: unclear += 1
            else:
                wrong += 1; print(f"   WRONG {ty} {f} sev {s:.2f} -> {r['fault']}")
        line += f" | {label}: named {ok:>2} green {green:>2} unclear {unclear} wrong {wrong}"
        if label == "fresh":
            tot["ok"] += ok; tot["green"] += green; tot["unclear"] += unclear; tot["wrong"] += wrong
        else:
            tot["mild"] += ok; tot["wrong"] += wrong
    tot["main"] += mok; tot["mainn"] += len(main) - 1
    print(line)
n = len(types)
print(f"\nAll {n} types: main {tot['main']}/{tot['mainn']}; fresh named {tot['ok']}/{48 * n}, green {tot['green']}, "
      f"unclear {tot['unclear']}; mild named {tot['mild']}/{48 * n}; wrong (all) {tot['wrong']}")
