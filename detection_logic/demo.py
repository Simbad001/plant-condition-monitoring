"""Demo: current logic (module detect() on every sample, mean-of-5 baseline) vs the cm_engine upgrade,
on time series built from the modules' own simulate() - 3 modules x 5 scenarios x 10 seeds.

Scenarios (one sample = one day, example):
  healthy  200 samples of healthy noise                         -> false alarms
  spike    100 healthy samples, one sample at t=50 has +6 x alert on one feature (transient, EMI or bad test)
  ramp     150 samples, fault grows from sev 0 at t=30 to sev 1.2 at t=150 (slow wear)
  step     100 samples, fault appears at t=50 with sev 0.6 (sudden)
  sensor   100 healthy samples, from t=50 one sensor freezes at baseline + 3 x alert (stuck, plausible value)
Run:  python -I -B demo.py      (small: about 50 k detect() calls)
"""
import json
import os
import sys

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from cm_engine import CMEngine, CONFIG, LADDER   # noqa: E402

DEMO = {
    "m9_5_ups_battery":    dict(ramp="battery_ageing", step="loose_connector", spike="fcur", sensor="vspread"),
    "m8_6_hydraulic_unit": dict(ramp="filter_clog", step="water_ingress", spike="iso", sensor="dpf"),
    "m7_4_crane_hoist":    dict(ramp="brake_wear", step="limit_fault", spike="stop", sensor="gbx"),
}
SEEDS = range(10)
T_CROSS = {}
LINES = []


def say(s=""):
    print(s); LINES.append(s)


def series(scn, fault_ramp, fault_step):
    if scn == "healthy":
        return [("healthy", 0.0)] * 200, None
    if scn in ("spike", "sensor"):
        return [("healthy", 0.0)] * 100, 50
    if scn == "ramp":
        return [("healthy", 0.0) if t < 30 else (fault_ramp, 1.2 * (t - 30) / 120) for t in range(150)], 30
    return [("healthy", 0.0) if t < 50 else (fault_step, 0.6) for t in range(100)], 50


def raises(flags):
    return sum(1 for a, b in zip([False] + flags[:-1], flags) if b and not a)


def run(eng, cur_base, scn, seed, d, trace=False):
    ad = eng.ad
    eng.reset()
    plan, t0 = series(scn, d["ramp"], d["step"])
    true = d["ramp"] if scn == "ramp" else d["step"] if scn == "step" else "healthy"
    want = ad.want[true]
    cur, upg, rows, cb = [], [], [], []
    stuck = None
    for t, (f, sev) in enumerate(plan):
        sd = 20_000 + 1000 * seed + t
        sig = ad.simulate(f, max(sev, 0.0), sd) if f != "healthy" else ad.simulate("healthy", 1.0, sd)
        if scn == "spike" and t == t0:
            sig[d["spike"]] += 6 * min(ad.alert[d["spike"]].values())
        if scn == "sensor" and t >= t0:
            stuck = stuck if stuck is not None else eng.base[d["sensor"]] + 3 * min(ad.alert[d["sensor"]].values())
            sig[d["sensor"]] = stuck
        rc = ad.detect(sig, cur_base)                                   # current logic, as it is today
        rb = ad.detect(sig, eng.base)                                   # current rules + robust baseline (third arm)
        retest = (lambda f=f, sev=sev, sd=sd: ad.simulate(f, max(sev, 0.0), 900_000 + sd) if f != "healthy"
                  else ad.simulate("healthy", 1.0, 900_000 + sd))
        if scn == "sensor" and t >= t0:
            retest = (lambda base=retest: dict(base(), **{d["sensor"]: stuck}))
        o = eng.step(sig, t, retest=retest)
        cur.append((rc["fault"] != "none", ad.short_name(rc["fault"]), rc))
        cb.append(rb["fault"] != "none")
        upg.append(o)
        if trace:
            rows.append(dict(t=t, sev=round(sev, 3), sig=sig, cur=rc, o=o))
    # metrics
    cflag = [c[0] for c in cur]
    uconf = [o["source"] == "machine" and o["status"] in "MSF" for o in upg]
    uwarn = [o["source"] == "trend" for o in upg]
    m = dict(cb_raises=raises(cb), cur_raises=raises(cflag), upg_raises=raises(uconf), upg_warns=raises(uwarn),
             retests=sum(1 for o in upg for e in o["events"] if "retest" in e),
             retests_failed=sum(1 for o in upg for e in o["events"] if "did not repeat" in e),
             sensor_records=sum(1 for r in eng.all_records() if r.kind == "sensor"))
    if t0 is not None and scn in ("ramp", "step"):
        def first(cond):
            return next((t - t0 for t in range(t0, len(plan)) if cond(t)), None)
        m.update(cur_pre=raises(cflag[:t0]), upg_pre=raises(uconf[:t0]),
                 cur_first=first(lambda t: cflag[t]),
                 cur_first_ok=first(lambda t: cflag[t] and want in cur[t][2]["fault"]),
                 upg_warn_ok=first(lambda t: (uwarn[t] or uconf[t]) and want in upg[t]["name"]),
                 upg_conf_ok=first(lambda t: uconf[t] and want in upg[t]["name"]),
                 cur_chatter=raises(cflag[t0:]), upg_chatter=raises(uconf[t0:]),
                 cb_pre=raises(cb[:t0]), cb_first=first(lambda t: cb[t]), cb_chatter=raises(cb[t0:]))
        ca = [t for t in range(t0, len(plan)) if cflag[t]]
        ua = [t for t in range(t0, len(plan)) if uconf[t]]
        m["cur_name_ok"] = sum(want in cur[t][2]["fault"] for t in ca) / len(ca) if ca else None
        m["upg_name_ok"] = sum(want in upg[t]["name"] for t in ua) / len(ua) if ua else None
        m["cur_samples_alarmed"] = len(ca); m["upg_samples_alarmed"] = len(ua)
        tc = next((t for t in range(t0, len(plan)) if uconf[t] and want in upg[t]["name"]), None)
        m["conf_at_confirm"] = upg[tc]["confidence"]["value"] if tc is not None and upg[tc]["confidence"] else None
        if scn == "ramp":
            tx = T_CROSS[d["ramp"]]
            m["x_cb_first"] = (t0 + m["cb_first"] - tx) if m["cb_first"] is not None else None
            m["x_cur_first"] = (t0 + m["cur_first"] - tx) if m["cur_first"] is not None else None
            m["x_upg_warn"] = (t0 + m["upg_warn_ok"] - tx) if m["upg_warn_ok"] is not None else None
            m["x_upg_conf"] = (t0 + m["upg_conf_ok"] - tx) if m["upg_conf_ok"] is not None else None
    if scn == "sensor":
        m["cur_wrong_after"] = sum(cflag[t0:])
        m["upg_alarm_after"] = sum(uconf[t0:])
        m["sensor_found_after"] = next((t - t0 for t in range(t0, len(plan)) if upg[t]["invalid"]), None)
    return m, rows, eng


def mean(xs):
    xs = [x for x in xs if x is not None]
    return round(sum(xs) / len(xs), 2) if xs else None


def main():
    results, traces = {}, {}
    say("cm_engine demo - simulated data only, example limits.  One sample = one day (example).")
    say(f"Seeds per scenario: {len(SEEDS)}.  Current logic = module detect() on every sample with the module's mean-of-5 baseline.")
    say("Upgrade = validity gate + median/MAD baseline (100 runs) + 3-of-5 persistence, clear at health >= 0.8 for 3 samples"
        " + immediate retest for safety features + EWMA/trend warning (alert expected within 30 samples).")
    for mod, d in DEMO.items():
        eng = CMEngine(mod, CONFIG[mod])
        cur_base = eng.ad.module_baseline()
        say(); say("=" * 100)
        say(f"{CONFIG[mod]['machine']}  (criticality {CONFIG[mod]['criticality']} example; safety features "
            f"{sorted(CONFIG[mod]['safety'])})")
        say("alerts found by probing detect(): " + ", ".join(f"{k} {min(v.values()):g}" for k, v in eng.ad.alert.items()))
        # day on which the noise-free ramp crosses the alert of the fault's main feature
        import numpy as np
        h0 = [eng.ad.simulate("healthy", 1.0, 30_000 + i) for i in range(40)]
        f1 = [eng.ad.simulate(d["ramp"], 1.0, 30_000 + i) for i in range(40)]
        r1 = {k: (np.mean([x[k] for x in f1]) - np.mean([x[k] for x in h0])) / min(a.values()) for k, a in eng.ad.alert.items()}
        kmax = max(r1, key=r1.get)
        T_CROSS[d["ramp"]] = 30 + 120 / 1.2 * (1.0 / r1[kmax])
        big = [eng.ad.simulate("healthy", 1.0, 50_000 + i) for i in range(2000)]
        ref = {k: float(np.median([x[k] for x in big])) for k in eng.ad.alert}
        ref_mean = {k: float(np.mean([x[k] for x in big])) for k in eng.ad.alert}
        say("baseline error in alert units vs a 2000-run reference - current mean-of-5 vs 2000-run mean | robust median-of-100 vs 2000-run median:")
        say("   " + ", ".join(f"{k} {(cur_base[k] - ref_mean[k]) / min(a.values()):+.2f} | {(eng.base[k] - ref[k]) / min(a.values()):+.2f}"
                              for k, a in eng.ad.alert.items()))
        res = {}
        for scn in ("healthy", "spike", "ramp", "step", "sensor"):
            ms = [run(eng, cur_base, scn, s, d)[0] for s in SEEDS]
            agg = {k: (mean([m[k] for m in ms]) if k not in ("cur_raises", "upg_raises", "upg_warns", "retests",
                       "retests_failed", "sensor_records", "cur_pre", "upg_pre", "cur_chatter", "upg_chatter", "cb_raises", "cb_pre", "cb_chatter",
                       "cur_wrong_after", "upg_alarm_after") else sum(m[k] for m in ms)) for k in ms[0]}
            agg["n_missing_upg_conf"] = sum(1 for m in ms if m.get("upg_conf_ok", 0) is None) if scn in ("ramp", "step") else None
            res[scn] = agg
            label = {"ramp": d["ramp"], "step": d["step"], "spike": "spike on " + d["spike"],
                     "sensor": d["sensor"] + " sensor stuck", "healthy": "healthy noise"}[scn]
            say(f"\n-- {scn}: {label}")
            if scn in ("healthy", "spike"):
                say(f"   alarm raises (sum over {len(SEEDS)} runs): current {agg['cur_raises']}, upgrade {agg['upg_raises']}"
                    f" (+ trend warnings {agg['upg_warns']}); current rules + robust baseline {agg['cb_raises']}; safety retests run {agg['retests']}, of which not repeated {agg['retests_failed']}")
            elif scn in ("ramp", "step"):
                say(f"   false raises before onset: current {agg['cur_pre']}, upgrade {agg['upg_pre']}, current rules + robust baseline {agg['cb_pre']}")
                say(f"   delay from onset (mean samples): current first alarm {agg['cur_first']}, current first correct name "
                    f"{agg['cur_first_ok']}; upgrade first warning/alarm with correct name {agg['upg_warn_ok']}, "
                    f"confirmed alarm {agg['upg_conf_ok']} (runs never confirmed: {agg['n_missing_upg_conf']})")
                say(f"   raises after onset (chatter, sum): current {agg['cur_chatter']}, upgrade {agg['upg_chatter']}, current rules + robust baseline {agg['cb_chatter']}")
                say(f"   correct name share of alarmed samples: current {agg['cur_name_ok']}, upgrade {agg['upg_name_ok']};"
                    f" mean confidence when confirmed {agg['conf_at_confirm']}")
                if scn == "ramp":
                    say(f"   noise-free change crosses the alert at t={T_CROSS[d['ramp']]:.0f}; relative to that day (negative = before): "
                        f"current first alarm {agg['x_cur_first']}, current rules + robust baseline {agg['x_cb_first']}, upgrade warning {agg['x_upg_warn']}, upgrade confirmed {agg['x_upg_conf']}")
                say(f"   safety retests run {agg['retests']}, not repeated {agg['retests_failed']}")
            else:
                say(f"   samples after the freeze with a machine fault named: current {agg['cur_wrong_after']} of "
                    f"{50 * len(SEEDS)}; upgrade machine alarms {agg['upg_alarm_after']}; sensor record opened after "
                    f"{agg['sensor_found_after']} samples (mean), sensor records {agg['sensor_records']}")
        results[mod] = res
        # one record example per module: step scenario seed 0
        _, _, e0 = run(eng, cur_base, "step", 0, d)
        say("\n   escalation record (step scenario, seed 0):")
        for r in e0.all_records()[:2]:
            for k, v in r.as_dict().items():
                say(f"     {k:<17} {v}")
            for t, txt in r.log[:6]:
                say(f"     log t={t:<6} {txt}")
        # worked trace on 7.4 brake ramp
        if mod == "m7_4_crane_hoist":
            _, rows, e1 = run(eng, cur_base, "ramp", 0, d, trace=True)
            traces["brake_ramp_seed0"] = []
            say("\n   worked trace: 7.4 brake wear ramp, seed 0, t = 40..80 (stop = stopping-distance change in mm)")
            say(f"   {'t':>3} {'sev':>5} {'stop':>6} {'r':>5} | {'current logic':<38} | {'EWMA':>5} {'to alert':>9} "
                f"{'status':<7} {'prio':<7} upgrade")
            for row in rows[40:81]:
                o, rc = row["o"], row["cur"]
                ch = row["sig"]["stop"] - e1.base["stop"]
                w = o["warn"]
                ta = (f"{w['to_alert']['mid']:.0f}({w['to_alert']['low']:.0f}-{w['to_alert']['high']:.0f})"
                      if w and w["to_alert"] else "-")
                ctext = eng.ad.short_name(rc["fault"])
                if "near the alert" in rc["fault"]:
                    ctext += " +retest note"
                utext = o["name"] if o["status"] != "N" else "normal"
                if o["events"]:
                    utext += " | " + "; ".join(o["events"])
                say(f"   {row['t']:>3} {row['sev']:>5.2f} {ch:>+6.1f} {ch / 10:>5.2f} | {ctext:<38} | "
                    f"{o['ewma']['stop']:>5.2f} {ta:>9} {o['status']:<7} {str(o['priority']):<7} {utext}")
                traces["brake_ramp_seed0"].append(dict(t=row["t"], sev=row["sev"], change=round(ch, 1),
                                                       r=round(ch / 10, 2), ewma=o["ewma"]["stop"], current=ctext, status=o["status"],
                                                       priority=o["priority"], name=o["name"], source=o["source"],
                                                       to_alert=(None if not (w and w["to_alert"]) else [round(w['to_alert'][x], 1) for x in ("mid", "low", "high")]),
                                                       conf=o["confidence"], events=o["events"], tta=o["time_to_alarm"]))
            say("\n   records of that run:")
            for r in e1.all_records():
                say(f"     {r.id} {r.kind:<7} opened t={r.opened} '{r.name}' priority {r.priority} who: {r.who}")
                for t, txt in r.log:
                    say(f"        t={t}: {txt}")
            # escalation when nobody acknowledges: take the first record and step the clock
            r = e1.all_records()[0]
            r2 = type(r)(r.machine, 0, "example: hoist gear wear", "M", "Medium", "machine", None, "oil analysis", "", None)
            say("\n   escalation without acknowledgement (example record, Medium, opened t=0 h):")
            for h in (24, 80, 90, 200):
                up = r2.check_overdue(h)
                say(f"     t={h:>4} h  overdue -> escalated: {up};  priority now {r2.priority}, who: {r2.who}")
            r2.ack(200 / 24, "CM engineer"); say(f"     acknowledged at 200 h; further escalation: {r2.check_overdue(400)}")
    say(); say("ladder (example): " + "; ".join(f"{p}: {v['who']} within {v['hours']} h" for p, v in LADDER.items()))
    with open(os.path.join(HERE, "demo_output.txt"), "w", encoding="utf-8") as fh:
        fh.write("\n".join(LINES) + "\n")
    with open(os.path.join(HERE, "demo_results.json"), "w", encoding="utf-8") as fh:
        json.dump(dict(results=results, traces=traces), fh, indent=1, default=str)


if __name__ == "__main__":
    main()
