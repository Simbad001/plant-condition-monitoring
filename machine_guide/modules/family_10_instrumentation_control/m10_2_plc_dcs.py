"""Machine 10.2 - PLC and DCS hardware (example base: modular PLC in a steel control cabinet 800 x 2000 x 600 mm, CPU on a
backplane, 24 V DC power supply 20 A (two in parallel through a redundancy module, example), 16 I/O cards (about 400 channels), Profinet to the field, cabinet filter fan; no
specific make assumed).  Sensors and transmitters: see 10.1.  Safety PLC and safety functions: see 10.3.  UPS feeding the
cabinet: see 9.5.

Feature-level simulation with noise (system diagnostics read from the controller and a cabinet monitor, averaged per day;
example values):
  psu     24 V supply ripple rise (mV) - power supply capacitor ageing
  cabT    cabinet temperature above the ambient model (K) - fan stopped or filter clogged
  io      I/O channel diagnostic events per day (wire break, out of range, channel fault) - I/O card channel failure
  comm    communication errors per hour (CRC, retries, lost frames) - cable, connector, switch or EMC problem
  scan    CPU cycle (scan) time rise (%) - program growth, overload, task overrun
  batt    backup battery / buffer voltage drop (%) - retentive memory and clock at risk on power loss
  clock   controller clock drift (s per day) - time sync (NTP / PTP) lost
  hum     cabinet relative humidity rise (% points) - condensation, corrosion of contacts and boards
Gap fixes 27 Dec (audit item 18 / P2-09; drawn after the type sensor, so the old results stay the same):
  unauth  program or firmware checksum changes per week with no matching approved change record (count) - unauthorised
          change or intrusion (IEC 62443 change control; the controller's checksum / change log is compared with the
          change register)
  share   load-share imbalance between the two redundant 24 V supplies (% points from 50/50) - one supply failed or not
          sharing, so the redundancy is gone
Faults: power supply ageing, cabinet overtemperature, I/O channel failure, communication errors, cycle time overload,
backup battery low, clock drift, humidity / corrosion.
Hardware types (VALVES): modular PLC in a cabinet (base), redundant DCS controller (redundancy sync), remote I/O station
on Profinet (network latency; no CPU, battery or clock of its own), compact / micro PLC (output relay wear), PC-based
soft PLC / SCADA server (storage wear; no I/O cards).
Fault keys avoid the word "valve" (the re-check harness reserves it).  All values are *example* values.
Safety PLCs and safety functions are 10.3; nothing here replaces the proof tests of IEC 61511.  Simbad has no rules here.
Safety-related alerts (not raised to hide scatter; near-alert retest note where applicable): unapproved program / firmware change

Run:  python -I m10_2_plc_dcs.py
"""
import numpy as np

FAULTS = ["healthy", "psu_ageing", "cabinet_overtemp", "io_channel", "comm_errors", "cycle_overload", "backup_battery",
          "clock_drift", "humidity_corrosion", "program_change", "psu_redundancy"]
NEW = dict(unauth=0.8, share=12.0)          # gap-fix alerts: changes per week, % points (example, 4 x scatter)
NEW_OF = dict(unauth="program_change", share="psu_redundancy")
BASE_FAULTS = FAULTS[1:]
VALVES = {
    "modular":   dict(extra=None, drop=[]),
    "dcs_redundant": dict(extra="sync_loss", drop=[]),                                          # redundant controller pair
    "remote_io": dict(extra="net_latency", drop=["cycle_overload", "backup_battery", "clock_drift", "program_change"]),  # no own CPU
    "micro_plc": dict(extra="relay_wear", drop=["psu_redundancy"]),                             # compact PLC, relay outputs, one supply
    "soft_plc":  dict(extra="storage_wear", drop=["io_channel"]),                               # PC / server, I/O elsewhere
}
EXTRA = {
    "sync_loss":    dict(feat="sync", mode="add", alert=1.0, step=6.0, name="redundancy sync loss",
                         text="redundancy sync loss ({:+.1f} sync errors per day): check the sync link and the standby controller - a failover may not be bumpless"),
    "net_latency":  dict(feat="lat", mode="add", alert=1.0, step=6.0, name="network latency rise",
                         text="network latency rise ({:+.1f} ms update jitter): check switch load, topology and cable - watchdog trips follow"),
    "relay_wear":   dict(feat="relay", mode="add", alert=10.0, step=50.0, name="output relay wear",
                         text="output relay wear (switching time {:+.0f} %): exchange the relay or move the output to a solid-state module"),
    "storage_wear": dict(feat="disk", mode="add", alert=5.0, step=30.0, name="storage wear",
                         text="storage wear (SSD / disk health {:+.0f} % points used): back up, plan disk exchange - the server can stop"),
}
ALERT = dict(psu=30.0, cabT=4.0, io=3.0, comm=5.0, scan=8.0, batt=8.0, clock=0.5, hum=10.0)


def simulate(fault="healthy", sev=1.0, seed=0, kind="modular"):
    rng = np.random.default_rng(seed)
    V = VALVES[kind]
    is_ = lambda f: fault == f
    psu = rng.normal(0, 5.0) + (150 * sev if is_("psu_ageing") else 0)
    cabT = rng.normal(0, 0.7) + (15 * sev if is_("cabinet_overtemp") else 1 * sev if is_("psu_ageing") else 0)
    io = abs(rng.normal(0, 0.5)) + (15 * sev if is_("io_channel") else 1 * sev if is_("humidity_corrosion") else 0)
    comm = abs(rng.normal(0, 1.0)) + (30 * sev if is_("comm_errors") else 3 * sev if is_("humidity_corrosion") else 0)
    scan = rng.normal(0, 1.0) + (40 * sev if is_("cycle_overload") else 0)
    batt = rng.normal(0, 1.0) + (40 * sev if is_("backup_battery") else 0)
    clock = abs(rng.normal(0, 0.1)) + (3 * sev if is_("clock_drift") else 0)
    hum = rng.normal(0, 2.0) + (35 * sev if is_("humidity_corrosion") else 0)
    sig = dict(psu=psu, cabT=cabT, io=io, comm=comm, scan=scan, batt=batt, clock=clock, hum=hum)
    if V["extra"]:                                                 # drawn last: base results unchanged
        E = EXTRA[V["extra"]]
        sgn = -1 if E["mode"] == "drop" else 1
        sig[E["feat"]] = rng.normal(0, E["alert"] / 4) + (sgn * E["step"] * sev if is_(V["extra"]) else 0)
    # gap-fix signals, drawn after everything else so the old results stay the same
    new = dict(unauth=abs(rng.normal(0, 0.2)) + (4 * sev if is_("program_change") else 0),
               share=abs(rng.normal(0, 3.0)) + (50 * sev if is_("psu_redundancy") else 0))
    for k, v in new.items():
        if NEW_OF[k] not in V["drop"]:
            sig[k] = v
    return sig


def features(sig):
    return dict(sig)


def detect(sig, base, kind="modular"):
    V = VALVES[kind]
    ch = lambda k: sig[k] - base[k]
    h = {k: 1 - 0.3 * ch(k) / a for k, a in ALERT.items()}
    off = {"psu_ageing": "psu", "cabinet_overtemp": "cabT", "io_channel": "io", "comm_errors": "comm",
           "cycle_overload": "scan", "backup_battery": "batt", "clock_drift": "clock", "humidity_corrosion": "hum"}
    h.update({k: 1 - 0.3 * ch(k) / a for k, a in NEW.items() if k in sig})
    for f in V["drop"]:
        h.pop(off.get(f), None)                                    # gap-fix features are not measured when dropped
    if V["extra"]:
        E = EXTRA[V["extra"]]
        c = ch(E["feat"])
        h[E["feat"]] = 1 - 0.3 * (-c if E["mode"] == "drop" else c) / E["alert"]
    h = {k: float(np.clip(v, 0, 1)) for k, v in h.items()}
    health = min(h.values())
    g = lambda k: h.get(k, 1.0)
    fault = "none"
    if health < 0.7:
        if V["extra"] and h[EXTRA[V["extra"]]["feat"]] < 0.7:
            E = EXTRA[V["extra"]]
            c = ch(E["feat"])
            fault = E["text"].format(-c if E["mode"] == "drop" else c)
        elif g("unauth") < 0.7:
            rt = " (near the alert: compare the checksum with the master copy again at once to confirm)" if ch("unauth") < 1.5 * NEW["unauth"] else ""
            fault = (f"program or firmware changed without a change record ({ch('unauth'):+.1f} unapproved checksum changes per week): "
                     f"compare with the approved master copy, find who changed what and why (change control, IEC 62443), check "
                     f"for intrusion before restoring{rt}")
        elif g("share") < 0.7:
            fault = (f"redundant 24 V supply lost or not sharing (load share {ch('share'):+.0f} % points off 50/50): exchange the failed "
                     f"supply, check its fuse and the redundancy module - the next supply failure stops the controller")
        elif g("psu") < 0.7:
            fault = f"power supply ageing (24 V ripple {ch('psu'):+.0f} mV): plan power supply exchange, check its temperature and load"
        elif g("hum") < 0.7:
            fault = f"humidity / corrosion (cabinet humidity {ch('hum'):+.0f} % points): check door seals, cabinet heater and cable entries, look for corroded contacts"
        elif g("io") < 0.7:
            fault = f"I/O channel failure ({ch('io'):+.0f} channel diagnostic events per day): check field wiring and the card, plan card exchange"
        elif g("comm") < 0.7:
            fault = f"communication errors ({ch('comm'):+.0f} errors per hour): check cables, connectors, shield earthing and switch ports"
        elif g("scan") < 0.7:
            fault = f"cycle time overload (scan time {ch('scan'):+.0f} %): review program changes and task load - watchdog trips follow"
        elif g("cabT") < 0.7:
            fault = f"cabinet overtemperature ({ch('cabT'):+.0f} K above the model): clean or change the fan filter, check the fan and door cooling"
        elif g("batt") < 0.7:
            fault = f"backup battery low (buffer voltage {ch('batt'):.0f} % down): exchange the battery with power on, back up the program first"
        elif g("clock") < 0.7:
            fault = f"clock drift ({ch('clock'):+.1f} s per day): restore time sync (NTP / PTP) - event sequences get the wrong order"
        else:
            fault = "unclear: analyst review"
    return dict(health=round(health, 2), fault=fault, worst=min(h, key=h.get))


def baseline(n=5, kind="modular"):
    runs = [features(simulate("healthy", seed=s, kind=kind)) for s in range(n)]
    return {k: float(np.mean([x[k] for x in runs])) for k in runs[0]}


WANT = {"healthy": "none", "psu_ageing": "power supply ageing", "cabinet_overtemp": "cabinet overtemperature",
        "io_channel": "I/O channel failure", "comm_errors": "communication errors", "cycle_overload": "cycle time overload",
        "backup_battery": "backup battery low", "clock_drift": "clock drift", "humidity_corrosion": "humidity / corrosion",
        "program_change": "program or firmware changed", "psu_redundancy": "redundant 24 V supply"}
WANT_ALL = dict(WANT, **{k: v["name"] for k, v in EXTRA.items()})


def faults_for(kind):
    V = VALVES[kind]
    return ["healthy"] + [f for f in BASE_FAULTS if f not in V["drop"]] + ([V["extra"]] if V["extra"] else [])


if __name__ == "__main__":
    base = baseline()
    cases = [("healthy", 1)] + [(f, s) for f in FAULTS[1:] for s in (0.3, 1.0)]
    ok = miss = 0; hok = False   # named faults, mild faults missed, healthy case clean
    print(f"{'true condition':<20}{'sev':>4}  {'health':>6}  {'worst':<6} detected")
    for f, s in cases:
        r = detect(features(simulate(f, s, seed=99)), base)
        print(f"{f:<20}{s:>4}  {r['health']:>6}  {r['worst']:<6} {r['fault']}")
        good = bool(WANT[f] in r["fault"])
        if f == "healthy":
            hok = good
        else:
            ok += good; miss += (not good) and s < 0.5 and r["fault"] == "none"
    print(f"\nnamed {ok} of {len(cases) - 1} faults; {miss} mild faults still rated healthy; healthy case {'rated healthy' if hok else 'FALSE ALARM'}")
    E = [k for k, v in EXTRA.items() if WANT_ALL[k] not in v["text"]]
    print("type names missing from their messages:", E or "none")
