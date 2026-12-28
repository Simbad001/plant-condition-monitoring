"""Type layer for machine modules written before types were added (families 1-5).

A machine type (e.g. a canned-motor pump or a gear pump) keeps the module's own base model unchanged and
  - drops the base faults that cannot happen on that type (they are not simulated in its tests), and
  - adds type-specific sensors and faults, read as a change against the type's own healthy baseline.
Type-specific checks run first; if none is yellow the module's own result is returned unchanged.

Extra sensor spec:  dict(feat, mode, alert, step, name, text)
  mode  'db'   change in dB (ratio sensors: vibration, current, torque)
        'pct'  rise in %          'drop' fall in %          'add'  absolute change (K, mm, bar, ppm, deg)
  alert change at which health reaches 0.7 (yellow).  Healthy scatter is alert / 4 (alert = 4 x scatter).
  step  true change at severity 1.0 (same units).
  name  text the fault name contains (used by the tests);  text  message, '{}' gets the measured change.
Extra sensors use their own random stream (seed + 1 000 000), so the base results stay exactly as before.
"""
import re
from _fault_key import fault_key
import numpy as np


def _measure(spec, fault, sev, seed, k):
    rng = np.random.default_rng(seed + 1_000_000 + 7919 * k)
    ch = rng.normal(0, spec["alert"] / 4)
    if fault == spec["fault"]:
        ch += spec["step"] * sev
    return ch


class Machine:
    def __init__(self, base_run, base_want, types):
        """base_run(fault, sev, seed) -> module result dict; base_want = module WANT; types = {type: dict(drop, extra)}"""
        self.base_run, self.base_want, self.types = base_run, base_want, types
        self.want_all = dict(base_want)
        for ty, t in types.items():                      # catch typos: every dropped fault must exist in the module
            bad = [f for f in t.get("drop", []) if f not in base_want]
            assert not bad, f"type {ty}: unknown dropped fault(s) {bad}"
        for t in types.values():
            for e in t.get("extra", []):
                self.want_all[e["fault"]] = e["name"]

    def faults_for(self, ty):
        t = self.types[ty]
        return (["healthy"] + [f for f in self.base_want if f != "healthy" and f not in t.get("drop", [])]
                + [e["fault"] for e in t.get("extra", [])])

    def run(self, fault, sev, seed, ty):
        t = self.types[ty]
        r = dict(self.base_run(fault if fault in self.base_want else "healthy", sev, seed))
        # the base model named a fault this type cannot have: only when no allowed fault is named and the dropped
        # fault's name matches as a whole word (so "during" does not match "ring")
        allowed = [self.base_want[f] for f in self.base_want if f != "healthy" and f not in t.get("drop", [])]
        if not any(w in r["fault"] for w in allowed):
            for f in t.get("drop", []):
                if re.search("(?<![a-z])" + re.escape(self.base_want[f]) + "(?![a-z])", r["fault"]):
                    r["fault"] = f"unclear: analyst review (pattern looks like {self.base_want[f]}, which a {ty.replace('_', ' ')} cannot have)"
                    break
        hs = []
        for k, e in enumerate(t.get("extra", [])):
            ch = _measure(e, fault, sev, seed, k)        # baseline of a change sensor is zero by construction
            hs.append((float(np.clip(1 - 0.3 * ch / e["alert"], 0, 1)), e, ch))
        if hs:
            h, e, ch = min(hs, key=lambda x: x[0])
            if h < 0.7:
                r["fault"] = e["text"].format(ch)
            r["health"] = round(min(r.get("health", 1.0), h), 2)
        return r


def check(machines, out=print):
    """Run every type of every machine through the _recheck.py protocol. machines = {name: Machine}."""
    grand = dict(main=0, mainn=0, ok=0, n=0, green=0, unclear=0, wrong=0, mild=0)
    for name, M in machines.items():
        out(f"== {name}")
        for ty in M.types:
            names = M.faults_for(ty)
            run = lambda f, s, sd: M.run(f, s, sd, ty)
            main = [("healthy", 1)] + [(f, s) for f in names[1:] for s in (0.3, 1.0)]
            mok = mmiss = 0; hok = True
            for f, s in main:
                r = run(f, s, 99)
                if f == "healthy":
                    hok = r["fault"] == "none"; continue
                good = fault_key(r["fault"], M.want_all) == f
                mok += good; mmiss += (not good) and s < 0.5 and r["fault"] == "none"
            line = f"  {ty:<20} main named {mok:>2} of {len(main) - 1:<2} faults, {mmiss} mild still healthy" + ("" if hok else ", FALSE ALARM")
            for label, lo, hi, n0, rs in (("fresh", 0.3, 1.0, 200, 7), ("mild", 0.12, 0.45, 500, 11)):
                rng = np.random.default_rng(rs)
                ok = green = unclear = wrong = 0
                for i in range(48):
                    f = names[i % len(names)] if lo == 0.3 else names[1 + i % (len(names) - 1)]
                    s = float(rng.uniform(lo, hi)); rng.integers(0, 3)
                    r = run(f, s, n0 + i)
                    if fault_key(r["fault"], M.want_all) == f: ok += 1
                    elif r["fault"] == "none" and f != "healthy": green += 1
                    elif "unclear" in r["fault"]: unclear += 1
                    else:
                        wrong += 1; out(f"     WRONG {ty} {f} sev {s:.2f} -> {r['fault']}")
                line += f" | {label}: named {ok:>2} green {green:>2} unclear {unclear} wrong {wrong}"
                if label == "fresh":
                    grand["ok"] += ok; grand["n"] += 48; grand["green"] += green; grand["unclear"] += unclear; grand["wrong"] += wrong
                else:
                    grand["mild"] += ok; grand["wrong"] += wrong
            grand["main"] += mok; grand["mainn"] += len(main) - 1
            out(line)
    out(f"\nTOTAL: main {grand['main']}/{grand['mainn']}; fresh named {grand['ok']}/{grand['n']}, green {grand['green']}, "
        f"unclear {grand['unclear']}; mild named {grand['mild']}/{grand['n']}; wrong (all) {grand['wrong']}")
