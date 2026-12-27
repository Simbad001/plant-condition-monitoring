"""Read-only adapter around one machine module of the machine guide (../../machine_guide).

It imports the module, never changes it, and never writes bytecode into the guide folder.
It finds each feature's alert value by probing the module's own detect() (only 7 of 64 modules
have an ALERT dict; the others write the alerts into the health formula), and it maps every
feature to the fault name the module gives when only that feature is raised.
"""
import csv
import glob
import importlib
import os
import sys

import numpy as np

GUIDE = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "machine_guide"))


class ModuleAdapter:
    def __init__(self, modname, kind=None, kw="kind", guide_dir=GUIDE):
        sys.dont_write_bytecode = True                 # no __pycache__ written into the guide folder
        for d in [guide_dir] + sorted(glob.glob(os.path.join(guide_dir, "modules", "family_*"))):
            if d not in sys.path:
                sys.path.insert(0, d)
        self.guide_dir = guide_dir
        self.name = modname
        self.m = importlib.import_module(modname)
        types = getattr(self.m, "VALVES", None)
        self.kind = kind or (next(iter(types)) if types else None)
        self.kw = {kw: self.kind} if self.kind else {}
        self.want = dict(getattr(self.m, "WANT_ALL", self.m.WANT))
        self.chapter = modname[1:].split("_")[0] + "." + modname[1:].split("_")[1].rstrip("b")
        self.alert = {}      # feature -> {+1: alert, -1: alert}
        self.feat_name = {}  # feature -> short fault name when only this feature is raised

    # --- the module's own pieces, unchanged ---
    def simulate(self, fault="healthy", sev=1.0, seed=0):
        return self.m.features(self.m.simulate(fault, sev, seed=seed, **self.kw))

    def detect(self, sig, base):
        return self.m.detect(sig, base, **self.kw)

    def module_baseline(self):
        return self.m.baseline(**self.kw)              # mean of 5 healthy runs (current logic)

    # --- helpers ---
    def short_name(self, text):
        if text == "none":
            return "none"
        if text.startswith("unclear"):
            return "unclear"
        hits = [(text.find(v), -len(v), v) for v in self.want.values() if v != "none" and v in text]
        return min(hits)[2] if hits else text.split(" (")[0]

    def probe(self, base, scale):
        """Find the alert of every feature (smallest change that makes the module name a fault with
        this feature as the worst one), in both directions.  Bisection on the module's detect()."""
        for k in base:
            for sgn in (1, -1):
                s0 = max(scale.get(k, 0.0), 1e-6 * max(1.0, abs(base[k])), 1e-9)
                hi, found = s0 * 0.01, False
                for _ in range(80):
                    sig = dict(base); sig[k] = base[k] + sgn * hi
                    r = self.detect(sig, base)
                    if r["fault"] != "none" and r["worst"] == k:
                        found = True
                        break
                    hi *= 1.5
                if not found:
                    continue
                lo = 0.0
                for _ in range(40):
                    mid = 0.5 * (lo + hi)
                    sig = dict(base); sig[k] = base[k] + sgn * mid
                    r = self.detect(sig, base)
                    if r["fault"] != "none" and r["worst"] == k:
                        hi = mid
                    else:
                        lo = mid
                self.alert.setdefault(k, {})[sgn] = hi
                sig = dict(base); sig[k] = base[k] + sgn * 1.6 * hi
                self.feat_name.setdefault(k, self.short_name(self.detect(sig, base)["fault"]))
        return self.alert

    def ratio(self, sig, base):
        """Normalised change r = change / alert per feature (r = 1 is the alert, health 0.7)."""
        out = {}
        for k, a in self.alert.items():
            c = sig[k] - base[k]
            out[k] = max((sgn * c / v) for sgn, v in a.items())
        return out

    def catalogue_row(self, short):
        """Action and alarm text for a named fault from machine-catalogue.csv (read-only)."""
        if not hasattr(self, "_rows"):                 # read once (the file may be edited by others)
            path = os.path.join(self.guide_dir, "machine-catalogue.csv")
            try:
                with open(path, newline="", encoding="utf-8") as fh:
                    self._rows = [r for r in csv.DictReader(fh) if r.get("chapter") == self.chapter]
            except Exception:
                self._rows = []
        rows = self._rows
        s = short.lower()
        for r in rows:
            fm = (r.get("failure_mode") or "").lower()
            if fm and (s in fm or fm.split(" (")[0] in s):
                return r
        return {}
