"""Machine 7.3 - Bucket elevator (example base: centrifugal-discharge belt bucket elevator, 30 m lift, belt 3.0 m/s,
4.5 L buckets every 350 mm, 75 % fill, grain 0.75 t/m3, head pulley 800 mm, gravity take-up at the boot; drive see 2.1 / 3.3).

Feature-level simulation with noise (hazard-monitoring sensors as used on grain / cement elevators, drive data):
  slip    head-to-tail speed difference from the boot speed sensor (%)
  rub     hottest belt-alignment / rub sensor rise above casing (K)
  miss    missing bucket pulses per 1000 (count) - bucket pass sensor at the head
  brg     hottest head or boot bearing temperature rise (K)
  amps    motor current vs baseline (%)
  thru    discharged throughput vs baseline (%) - from a scale or bin level
  boot    boot high-level switch trips per hour (count)
  takeup  take-up travel vs baseline (mm)
Faults: belt slip, belt misalignment (rubbing), bucket damage or loss, bearing wear, boot choke, back-legging (material falls
back down the leg), belt stretch.
Elevator types (VALVES): centrifugal belt (base), continuous belt, chain, high-temperature, ATEX grain.
Fault keys avoid the word "valve" (the re-check harness reserves it).  All values are *example* values.
Safety-related alerts (not raised to hide scatter; near-alert retest note added): belt slip, belt misalignment / rubbing, bearing wear (ignition sources for dust explosions), boot choke
Simbad has no rules here; hazard monitoring per ATEX / NFPA 61 practice (verify), capacity per DIN 15201 / CEMA practice.

Run:  python -I m7_3_bucket_elevator.py
"""
import numpy as np

FAULTS = ["healthy", "belt_slip", "misalign", "bucket_damage", "bearing_wear", "boot_choke", "backlegging", "belt_stretch"]
BASE_FAULTS = FAULTS[1:]
BOOT_HINT = 0.7     # boot level rise (trips/h) below the alarm that still points to a choke; 27 Dec sweep with split 2: wrong 190 -> 0 (0.5 gave 10)
AMPS_SPLIT = 2.0     # 27 Dec sweep (2 x 300 per fault, all types, fresh + mild): 4 % -> 2 % cut unclear 1095 -> 430; needs BOOT_HINT
VALVES = {
    "centrifugal": dict(extra=None, drop=[]),
    "continuous":  dict(extra="inlet_wear", drop=[]),                              # slow, buckets touch, gravity discharge
    "chain":       dict(extra="chain_elong", drop=["belt_slip", "belt_stretch"]),  # sprockets: no slip, chain wears instead
    "high_temp":   dict(extra="belt_temp", drop=[]),                               # hot clinker / steel-cord belt
    "atex_grain":  dict(extra="casing_dust", drop=[]),                             # dust explosion zone 20/21 inside
}
EXTRA = {
    "inlet_wear":  dict(feat="liner", mode="drop", alert=2.0, step=8.0, name="inlet liner wear",
                        text="inlet liner wear ({:.1f} mm thinner at the loading leg): reline before material cuts the casing"),
    "chain_elong": dict(feat="elong", mode="add", alert=1.0, step=3.0, name="chain elongation",
                        text="chain elongation ({:+.1f} % pitch growth): measure over 10 links, replace chain and sprockets at about 2-3 %"),
    "belt_temp":   dict(feat="beltT", mode="add", alert=10.0, step=40.0, name="belt overheating",
                        text="belt overheating ({:+.0f} K at the head): feed too hot for the belt grade - cool feed or check belt rating"),
    "casing_dust": dict(feat="cdust", mode="add", alert=3.0, step=12.0, name="casing dust leak",
                        text="casing dust leak ({:+.0f} dB outside the leg): seal casing doors and joints - dust layer is an ignition risk (ATEX)"),
}


def simulate(fault="healthy", sev=1.0, seed=0, kind="centrifugal"):
    rng = np.random.default_rng(seed)
    V = VALVES[kind]
    is_ = lambda f: fault == f
    slip = abs(rng.normal(0, 0.3)) + (5 * sev if is_("belt_slip") else 1.0 * sev if is_("boot_choke") else 0)
    rub = abs(rng.normal(0, 2.0)) + (30 * sev if is_("misalign") else 0)
    miss = abs(rng.normal(0, 0.5)) + (10 * sev if is_("bucket_damage") else 0)
    brg = abs(rng.normal(0, 2.0)) + (30 * sev if is_("bearing_wear") else 0)
    amps = rng.normal(0, 2.0) + (20 * sev if is_("boot_choke") else 12 * sev if is_("backlegging") else -6 * sev if is_("belt_slip")
                                 else 3 * sev if is_("bearing_wear") else 0)
    thru = rng.normal(0, 1.5) + (-15 * sev if is_("boot_choke") else -15 * sev if is_("backlegging") else -8 * sev if is_("belt_slip")
                                 else -3 * sev if is_("bucket_damage") else 0)
    boot = abs(rng.normal(0, 0.3)) + (6 * sev if is_("boot_choke") else 0)
    takeup = rng.normal(0, 4.0) + (50 * sev if is_("belt_stretch") else 0)
    sig = dict(slip=slip, rub=rub, miss=miss, brg=brg, amps=amps, thru=thru, boot=boot, takeup=takeup)
    if V["extra"]:                                                 # drawn last: base results unchanged
        E = EXTRA[V["extra"]]
        sgn = -1 if E["mode"] == "drop" else 1
        sig[E["feat"]] = rng.normal(0, E["alert"] / 4) + (sgn * E["step"] * sev if is_(V["extra"]) else 0)
    return sig


def features(sig):
    return dict(sig)


def detect(sig, base, kind="centrifugal"):
    V = VALVES[kind]
    ch = lambda k: sig[k] - base[k]
    h = {"slip": 1 - 0.3 * ch("slip") / 1.2, "rub": 1 - 0.3 * ch("rub") / 8, "miss": 1 - 0.3 * ch("miss") / 2.5,
         "brg": 1 - 0.3 * ch("brg") / 8, "amps": 1 - 0.3 * abs(ch("amps")) / 8, "thru": 1 - 0.3 * (-ch("thru")) / 5,
         "boot": 1 - 0.3 * ch("boot") / 1.5, "takeup": 1 - 0.3 * ch("takeup") / 15}
    off = {"belt_slip": "slip", "belt_stretch": "takeup"}
    for f in V["drop"]:
        h.pop(off[f], None)
    if V["extra"]:
        E = EXTRA[V["extra"]]
        c = ch(E["feat"])
        h[E["feat"]] = 1 - 0.3 * (-c if E["mode"] == "drop" else c) / E["alert"]
    h = {k: float(np.clip(v, 0, 1)) for k, v in h.items()}
    health = min(h.values())
    fault = "none"
    if health < 0.7:
        if V["extra"] and h[EXTRA[V["extra"]]["feat"]] < 0.7:
            E = EXTRA[V["extra"]]
            c = ch(E["feat"])
            fault = E["text"].format(-c if E["mode"] == "drop" else c)
        elif h["boot"] < 0.7:
            fault = f"boot choke ({sig['boot']:.0f} boot high-level trips per hour, current {ch('amps'):+.0f} %): cut feed, clear the boot - chokes cause belt slip and fires"
            if ch("boot") < 1.5 * 1.5:                             # safety: alert = 1.5 trips per hour
                fault += " (near the alert: repeat the boot level trip count at once to confirm)"
        elif h["miss"] < 0.7:
            fault = f"bucket damage or loss ({ch('miss'):.0f} missing buckets per 1000): inspect buckets and bolts - a loose bucket can jam the boot"
        elif h["rub"] < 0.7:
            fault = f"belt misalignment, rubbing ({ch('rub'):+.0f} K at the alignment sensor): re-track at head and tail pulley - rubbing is an ignition source"
            if ch("rub") < 1.5 * 8:                                # safety (ignition source): alert = 8 K
                fault += " (near the alert: repeat the alignment sensor reading at once to confirm)"
        elif h["brg"] < 0.7:
            fault = f"bearing wear (head/boot bearing {ch('brg'):+.0f} K): regrease, check vibration (3.1) - hot bearings ignite dust"
            if ch("brg") < 1.5 * 8:                                # safety (ignition source): alert = 8 K
                fault += " (near the alert: repeat the temperature reading at once to confirm)"
        elif h.get("slip", 1) < 0.7:
            fault = f"belt slip ({ch('slip'):+.1f} % head-to-tail speed difference): check take-up tension and pulley lagging"
            if ch("slip") < 1.5 * 1.2:                             # safety (friction heat): alert = 1.2 %
                fault += " (near the alert: repeat the speed comparison at once to confirm)"
        elif h.get("takeup", 1) < 0.7:
            fault = f"belt stretch (take-up {ch('takeup'):+.0f} mm): plan belt shortening / re-splice before the take-up runs out"
        elif h["thru"] < 0.7 or h["amps"] < 0.7:
            if BOOT_HINT and ch("boot") > BOOT_HINT and ch("thru") < -2:
                fault = f"boot choke starting (boot level rising {ch('boot'):+.1f} trips per hour, throughput {ch('thru'):+.0f} %): reduce feed, inspect the boot"
            elif ch("amps") > AMPS_SPLIT and ch("thru") < -2:
                fault = f"back-legging (throughput {ch('thru'):+.0f} %, current {ch('amps'):+.0f} %): material falls back down - check belt speed, discharge throat and head pulley lagging"
            else:
                fault = "unclear: analyst review"
        else:
            fault = "unclear: analyst review"
    return dict(health=round(health, 2), fault=fault, worst=min(h, key=h.get))


def baseline(n=5, kind="centrifugal"):
    runs = [features(simulate("healthy", seed=s, kind=kind)) for s in range(n)]
    return {k: float(np.mean([x[k] for x in runs])) for k in runs[0]}


WANT = {"healthy": "none", "belt_slip": "belt slip", "misalign": "belt misalignment", "bucket_damage": "bucket damage",
        "bearing_wear": "bearing wear", "boot_choke": "boot choke", "backlegging": "back-legging", "belt_stretch": "belt stretch"}
WANT_ALL = dict(WANT, **{k: v["name"] for k, v in EXTRA.items()})


def faults_for(kind):
    V = VALVES[kind]
    return ["healthy"] + [f for f in BASE_FAULTS if f not in V["drop"]] + ([V["extra"]] if V["extra"] else [])


if __name__ == "__main__":
    base = baseline()
    cases = [("healthy", 1)] + [(f, s) for f in FAULTS[1:] for s in (0.3, 1.0)]
    ok = miss = 0; hok = False   # named faults, mild faults missed, healthy case clean
    print(f"{'true condition':<16}{'sev':>4}  {'health':>6}  {'worst':<6} detected")
    for f, s in cases:
        r = detect(features(simulate(f, s, seed=99)), base)
        print(f"{f:<16}{s:>4}  {r['health']:>6}  {r['worst']:<6} {r['fault']}")
        good = bool(WANT[f] in r["fault"])
        if f == "healthy":
            hok = good
        else:
            ok += good; miss += (not good) and s < 0.5 and r["fault"] == "none"
    print(f"\nnamed {ok} of {len(cases) - 1} faults; {miss} mild faults still rated healthy; healthy case {'rated healthy' if hok else 'FALSE ALARM'}")
    E = [k for k, v in EXTRA.items() if WANT_ALL[k] not in v["text"]]
    print("type names missing from their messages:", E or "none")
