"""Machine 8.5 - Paper and printing rolls (example base: paper machine press and dryer section rolls - press roll with
polyurethane cover, 900 mm shell, 8 m face, 1200 m/min paper speed, steam-heated dryer cylinders 1.8 m with rotary siphons,
press felts, doctor blades; roll bearings see 3.1; no specific make assumed).

Feature-level simulation with noise (online vibration system on the roll bearings, nip profile, shell temperature scanner,
felt meter; example values):
  brg     roll bearing envelope level vs baseline (dB)
  x1      once-per-turn (1x) vibration rise (mm/s) - unbalance or bow
  bar     vibration at the cover barring frequency (dB) - cover wear / polygon pattern
  nip     nip load imbalance across the width (% points, front vs back)
  shellT  dryer shell temperature drop vs baseline (K) - condensate flooding from a siphon fault
  doctor  doctor blade chatter / streak events per shift (count)
  felt    press felt permeability loss (%) - felt filling
Faults: roll bearing damage, unbalance or bow, cover wear (barring), nip imbalance, siphon fault (condensate flooding),
doctor blade wear, felt filling.
Roll types (VALVES): press and dryer section (base), calender / suction roll, printing cylinder, corrugator roll, tissue Yankee.
Fault keys avoid the word "valve" (the re-check harness reserves it).  All values are *example* values.
Yankee dryers are pressure vessels (see 5.1); safety-related alerts are not raised to hide scatter.

Run:  python -I m8_5_rolls.py
"""
import numpy as np

FAULTS = ["healthy", "bearing_damage", "unbalance_bow", "cover_wear", "nip_imbalance", "siphon_fault", "doctor_blade",
          "felt_filling"]
BASE_FAULTS = FAULTS[1:]
X1_ALERT = 1.0       # 1x vibration alert (mm/s); 27 Dec wide sweep (2 x 300, fresh + mild): 0.8 -> 1.0 cut wrong 58 -> 0 (one healthy scatter seed), cost ~580 later mild unbalance finds
VALVES = {
    "press_dryer":      dict(extra=None, drop=[]),
    "calender_suction": dict(extra="suction_seal", drop=["siphon_fault"]),                  # no steam cylinders
    "printing":         dict(extra="register", drop=["siphon_fault", "felt_filling"]),      # offset / gravure cylinder
    "corrugator":       dict(extra="flute_wear", drop=["felt_filling"]),                    # steam-heated corrugating rolls
    "yankee":           dict(extra="shell_thinning", drop=[]),                              # tissue Yankee: pressure vessel
}
EXTRA = {
    "suction_seal":   dict(feat="suct", mode="drop", alert=8.0, step=30.0, name="suction box seal wear",
                           text="suction box seal wear (roll vacuum {:.0f} % down): check seal strips and loading, vacuum pump"),
    "register":       dict(feat="reg", mode="add", alert=0.05, step=0.2, name="register error",
                           text="register error ({:+.2f} mm between colours): check cylinder bearings, gears and web tension"),
    "flute_wear":     dict(feat="flute", mode="add", alert=0.05, step=0.2, name="flute wear",
                           text="flute wear (flute height {:+.2f} mm lower): plan roll regrind or recoat - board strength drops"),
    "shell_thinning": dict(feat="shell", mode="add", alert=0.3, step=1.2, name="Yankee shell thinning",
                           text="Yankee shell thinning ({:+.1f} mm below last survey): recheck thickness at once, the allowed steam pressure may have to drop (pressure vessel, see 5.1)"),
}


def simulate(fault="healthy", sev=1.0, seed=0, kind="press_dryer"):
    rng = np.random.default_rng(seed)
    V = VALVES[kind]
    is_ = lambda f: fault == f
    brg = rng.normal(0, 1.0) + (12 * sev if is_("bearing_damage") else 0)
    x1 = rng.normal(0, 0.2) + (3 * sev if is_("unbalance_bow") else 0.3 * sev if is_("cover_wear") else 0)
    bar = rng.normal(0, 1.0) + (12 * sev if is_("cover_wear") else 0)
    nip = rng.normal(0, 1.0) + (10 * sev if is_("nip_imbalance") else 1.5 * sev if is_("cover_wear") else 0)
    shellT = rng.normal(0, 1.0) + (15 * sev if is_("siphon_fault") else 0)
    doctor = abs(rng.normal(0, 0.3)) + (5 * sev if is_("doctor_blade") else 0)
    felt = rng.normal(0, 1.5) + (20 * sev if is_("felt_filling") else 0)
    sig = dict(brg=brg, x1=x1, bar=bar, nip=nip, shellT=shellT, doctor=doctor, felt=felt)
    if V["extra"]:                                                 # drawn last: base results unchanged
        E = EXTRA[V["extra"]]
        sgn = -1 if E["mode"] == "drop" else 1
        sig[E["feat"]] = rng.normal(0, E["alert"] / 4) + (sgn * E["step"] * sev if is_(V["extra"]) else 0)
    return sig


def features(sig):
    return dict(sig)


def detect(sig, base, kind="press_dryer"):
    V = VALVES[kind]
    ch = lambda k: sig[k] - base[k]
    h = {"brg": 1 - 0.3 * ch("brg") / 4, "x1": 1 - 0.3 * ch("x1") / X1_ALERT, "bar": 1 - 0.3 * ch("bar") / 4,
         "nip": 1 - 0.3 * abs(ch("nip")) / 4, "shellT": 1 - 0.3 * ch("shellT") / 4, "doctor": 1 - 0.3 * ch("doctor") / 1.5,
         "felt": 1 - 0.3 * ch("felt") / 6}
    off = {"siphon_fault": "shellT", "felt_filling": "felt"}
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
        elif h.get("shellT", 1) < 0.7:
            fault = f"siphon fault, condensate flooding (shell {ch('shellT'):+.0f} K colder): check siphon, differential pressure and steam trap (6.5)"
        elif h["brg"] < 0.7:
            fault = f"roll bearing damage (envelope {ch('brg'):+.0f} dB): confirm the defect frequency (3.1), plan the roll change"
        elif h["bar"] < 0.7:
            fault = f"cover wear, barring (barring frequency {ch('bar'):+.0f} dB): regrind or recover the roll before marks show in the sheet"
        elif h["x1"] < 0.7:
            fault = f"unbalance or bow (1x vibration {ch('x1'):+.1f} mm/s): check roll balance and straightness, look for a loose cover"
        elif h["nip"] < 0.7:
            fault = f"nip imbalance (front/back load {ch('nip'):+.0f} % points apart): check loading cylinders, crown and roll alignment"
        elif h["doctor"] < 0.7:
            fault = f"doctor blade wear ({sig['doctor']:.0f} chatter or streak events per shift): change the blade, check loading and oscillation"
        elif h.get("felt", 1) < 0.7:
            fault = f"felt filling (felt permeability {ch('felt'):+.0f} % lower): increase felt cleaning, plan felt change"
        else:
            fault = "unclear: analyst review"
    return dict(health=round(health, 2), fault=fault, worst=min(h, key=h.get))


def baseline(n=5, kind="press_dryer"):
    runs = [features(simulate("healthy", seed=s, kind=kind)) for s in range(n)]
    return {k: float(np.mean([x[k] for x in runs])) for k in runs[0]}


WANT = {"healthy": "none", "bearing_damage": "roll bearing damage", "unbalance_bow": "unbalance or bow",
        "cover_wear": "cover wear", "nip_imbalance": "nip imbalance", "siphon_fault": "siphon fault",
        "doctor_blade": "doctor blade wear", "felt_filling": "felt filling"}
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
