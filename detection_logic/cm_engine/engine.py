"""CMEngine: wraps one machine module and runs the upgraded chain once per sample.

ISO 13374 layers:  data acquisition (the module's simulate/features)
                -> data manipulation (validity gate, robust baseline, change / alert ratio)
                -> state detection   (module detect() on cleaned data + persistence / hysteresis + safety retest)
                -> health assessment (module fault name, diagnosis confidence, NE 107 status)
                -> prognostics       (EWMA / CUSUM trend, time to alert and to alarm with an 80 % band)
                -> advisory          (priority, escalation record, action from machine-catalogue.csv)
The module's own rules decide the fault NAME; the engine decides WHEN to believe it and WHO acts.
"""
from collections import Counter, deque

import numpy as np

from .adapter import ModuleAdapter
from .advisory import AlarmRecord, NE107, priority, worse
from .blocks import Persistence, Trend, ValidityGate, confidence, robust_baseline


class CMEngine:
    def __init__(self, modname, cfg, kind=None, n_base=100, k=3, n=5, alarm_ratio=2.0, warn_horizon=30,
                 hours_per_sample=24.0):
        self.ad = ModuleAdapter(modname, kind)
        self.cfg = cfg
        self.base, self.scale = robust_baseline(self.ad, n_base)
        self.ad.probe(self.base, self.scale)
        self.k, self.n = k, n
        self.alarm_ratio, self.warn_horizon, self.hps = alarm_ratio, warn_horizon, hours_per_sample
        self.reset()

    def reset(self):
        """Fresh state for a new time series (baseline and probed alerts are kept)."""
        self.gate = ValidityGate(self.base, self.scale, self.ad.alert)
        self.pers = Persistence(k=self.k, n=self.n)
        self.trend = {f: Trend() for f in self.ad.alert}
        self.names = deque(maxlen=self.n)
        self.alarm_name, self.warn_feat, self.t_retest, self.f_latch = None, None, None, False
        self.record, self.sensor_record, self.closed = None, None, []

    # ------------------------------------------------------------------
    def _health(self, r):
        return {f: float(np.clip(1 - 0.3 * v, 0, 1)) for f, v in r.items()}

    def step(self, sig, t, retest=None, external_invalid=()):
        ad, cfg = self.ad, self.cfg
        out = dict(t=t, events=[])
        # 1 data manipulation: validity gate, substitute invalid readings by the baseline
        bad = self.gate.check(sig, external_invalid)
        clean = {f: (self.base[f] if f in bad else v) for f, v in sig.items()}
        r = ad.ratio(clean, self.base)
        hf = self._health(r)
        # 2 state detection: the module's own rules on cleaned data and the robust baseline
        raw = ad.detect(clean, self.base)
        rname = ad.short_name(raw["fault"])
        raw_alert = raw["fault"] != "none"
        for f, tr in self.trend.items():
            a = min(ad.alert[f].values())
            tr.update(r[f], r[f] * a / self.scale[f])
        ev = self.pers.update(raw_alert, raw["health"])
        retest_note = ""
        if not self.pers.active and raw_alert and raw["worst"] in cfg["safety"]:
            if retest is not None:                         # repeat the measurement at once
                raw2 = ad.detect({f: (self.base[f] if f in bad else v) for f, v in retest().items()}, self.base)
                if raw2["fault"] != "none" and raw2["worst"] == raw["worst"]:
                    self.pers.force(); ev = "raised"; self.t_retest = t
                    retest_note = "safety retest repeated the reading: confirmed at once"
                else:
                    retest_note = "safety retest did not repeat the reading: logged, no alarm"
                out["events"].append(retest_note)
            else:
                retest_note = "safety retest pending"
        self.names.append(rname)
        if ev == "raised":
            self.alarm_name = rname if raw_alert else self.alarm_name
        if self.pers.active and raw_alert and rname not in ("unclear",):
            cnt = Counter(x for x in self.names if x not in ("none", "unclear"))
            self.alarm_name = cnt.most_common(1)[0][0] if cnt else rname
        # 3 prognostics
        warn = None
        if self.pers.active:
            self.warn_feat = None
        else:
            self.f_latch = False
            wf = self.warn_feat                            # hysteresis: a warning stays until EWMA < 0.35
            if wf and (wf in bad or self.trend[wf].ewma < 0.35):
                self.warn_feat = None
            if self.warn_feat is None:
                best = None
                for f, tr in self.trend.items():
                    if f in bad or tr.ewma is None or tr.ewma < 0.5:
                        continue
                    tt = tr.time_to(1.0)
                    if tt and tt["mid"] <= self.warn_horizon and (best is None or tt["mid"] < best[1]["mid"]):
                        best = (f, tt)
                self.warn_feat = best[0] if best else None
            if self.warn_feat:
                f = self.warn_feat
                warn = dict(feature=f, name=ad.feat_name.get(f, f), to_alert=self.trend[f].time_to(1.0, t_min=0.0),
                            to_alarm=self.trend[f].time_to(self.alarm_ratio, t_min=0.0))
        # 4 health assessment and status
        name, kind, conf, tta, safety = "none", None, None, None, False
        if self.pers.active:
            name, kind = self.alarm_name or rname, "machine"
            own = [f for f in r if ad.feat_name.get(f) == name] or [raw["worst"]]
            fmax = max(own, key=lambda f: r[f])
            safety = any(f in cfg["safety"] for f in own)
            tt = self.trend[fmax].time_to(self.alarm_ratio)
            tta = None if tt is None else round(tt["mid"], 1)
            extra = 1 if (self.t_retest is not None and t - self.t_retest < self.n) else 0
            conf = confidence(name, hf, ad.feat_name, list(self.names), bool(bad), extra, self.k)
            if r[fmax] >= self.alarm_ratio or name in cfg.get("stop", ()):
                self.f_latch = True                        # F stays until the alarm clears (no F/M flicker)
            status = "F" if self.f_latch else \
                     "S" if name in cfg.get("process", ()) else "M"
        elif retest_note == "safety retest pending":
            status, name, kind, safety = "C", rname, "machine", True
        elif warn:
            status, name, kind = "M", warn["name"], "trend"
            safety = warn["feature"] in cfg["safety"]
            tta = round(warn["to_alarm"]["mid"], 1) if warn["to_alarm"] else None
        else:
            status = "N"
        prio, score = priority(cfg["criticality"], status, safety, tta, kind or "machine")
        meas = "C" if bad else "N"
        out.update(raw_current_rules=raw, name=name, status=status, measurement_status=meas,
                   overall=worse(status, meas), priority=prio, score=score, confidence=conf, invalid=bad,
                   warn=warn, health=round(min(hf.values()), 2),
                   ewma={f: round(tr.ewma, 2) for f, tr in self.trend.items()}, time_to_alarm=tta, safety=safety, source=kind)
        # 5 advisory: records (one per machine; sensor faults in their own record)
        self._records(t, out, ev)
        return out

    def _records(self, t, o, ev):
        ad, cfg = self.ad, self.cfg
        if o["status"] != "N" and o["name"] not in ("none",):
            row = ad.catalogue_row(o["name"])
            action = row.get("action") or "see module message"
            retest = ("repeat the measurement at once; after repair retest before release" if o["safety"] else "")
            if self.record is None:
                self.record = AlarmRecord(cfg["machine"], t, o["name"], o["status"], o["priority"], o["source"],
                                          o["confidence"], action, retest, o["time_to_alarm"], self.hps)
                o["events"].append(f"record {self.record.id} opened")
            else:
                if self.record.kind == "trend" and o["source"] == "machine":
                    self.record.kind = "machine"; self.record.log.append((t, "trend warning confirmed as alarm"))
                self.record.update(t, o["name"], o["status"], o["priority"], o["confidence"], o["time_to_alarm"])
        elif self.record is not None and o["status"] == "N":
            self.record.close(t, "back to normal (hysteresis: health >= 0.8 for 3 samples)" if ev == "cleared"
                              else "warning no longer supported by the trend")
            self.closed.append(self.record); self.record = None
        if o["invalid"]:
            safety = any(f in cfg["safety"] for f in o["invalid"])
            p, _ = priority(cfg["criticality"], "C", safety, kind="sensor")
            if self.sensor_record is None:
                f = ", ".join(f"{k}: {v}" for k, v in o["invalid"].items())
                blind = sorted({ad.feat_name.get(k, k) for k in o["invalid"]})
                self.sensor_record = AlarmRecord(cfg["machine"], t, f"sensor invalid ({f})", "C", p, "sensor",
                                                 None, "check sensor, cable and input card; until fixed the "
                                                 f"engine is blind to: {', '.join(blind)}", "", None, self.hps)
                o["events"].append(f"record {self.sensor_record.id} opened (sensor)")
        elif self.sensor_record is not None:
            self.sensor_record.close(t, "sensor valid again"); self.closed.append(self.sensor_record)
            self.sensor_record = None

    def all_records(self):
        return self.closed + [r for r in (self.record, self.sensor_record) if r is not None]
