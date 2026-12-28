"""Machine 2.3 - synchronous motor (6.6 kV, 4 MW, 4 poles, brushless exciter) plus a PM motor check.

Feature-level simulation (the values a monitoring system would log, with noise), not raw waveforms:
flux probe peak per pole, 1x vibration at low and high field current, field current and field
resistance, exciter field current ripple, rotor insulation resistance, run-up time of each start,
stator RTDs, and for a permanent-magnet motor on a drive, the back-EMF constant.
All values are *example* values.
Gap fixes 27 Dec (audit item 16; drawn after the old signals so the old results stay the same): online stator partial
discharge (largest phase, as in 2.2 - same 6.6 kV class) and the peak torsional oscillation of the shaft train during
each start (torque telemetry or air-gap torque from current and voltage; the pulsating torque of a synchronous start).
Safety-related alerts (not raised to hide scatter; near-alert retest note where applicable): shorted turns, rotor ground fault, stator partial discharge, start torsional

Run:  python -I m2_3_synchronous_motor.py
"""
import numpy as np

POLES = 4
F_LINE = 50.0
NS = 120 * F_LINE / POLES           # 1500 rpm, no slip
FAULTS = ["healthy", "shorted_turns", "exciter_diode", "rotor_ground", "damper_crack", "unbalance",
          "cooling", "pm_demag", "stator_pd", "start_torsional"]
ALERT = dict(pd=1.0, tors=10.0)   # PD ratio rise (x2 = alert, as 2.2: health 0.7 at ratio 2), % rise of peak start torque oscillation (example)


def simulate(fault="healthy", sev=1.0, seed=0):
    rng = np.random.default_rng(seed)
    flux = 1.0 + rng.normal(0, 0.01, POLES)                       # flux probe peak per pole (per unit)
    if fault == "shorted_turns":
        flux[1] -= 0.15 * sev
    v1 = 20 * (1 + rng.normal(0, 0.03))                           # um p-p at low field current
    dv_field = 1.0 + rng.normal(0, 0.5) + (12 * sev if fault == "shorted_turns" else 0)   # extra 1x at high field
    if fault == "unbalance":
        v1 *= 1 + 2 * sev
    v1_hi = v1 + dv_field
    If = 100 * (1 + rng.normal(0, 0.005)) * (1 + 0.08 * sev if fault == "shorted_turns" else 1)   # A
    Rf = 1.00 * (1 + rng.normal(0, 0.005)) * (1 - 0.08 * sev if fault == "shorted_turns" else 1)  # ohm, at 75 C
    ripple = 1.0 * (1 + rng.normal(0, 0.1)) + (8 * sev if fault == "exciter_diode" else 0)       # %
    R_ins = 5000 * np.exp(rng.normal(0, 0.1)) * (10 ** (-2.5 * sev) if fault == "rotor_ground" else 1)  # kohm, falls by decades
    t_start = 12.0 + rng.normal(0, 0.3) + (3 * sev if fault == "damper_crack" else 0)             # s
    rtd = 95 + rng.normal(0, 0.8) + (12 * sev if fault == "cooling" else 0)
    ke = 1.00 * (1 + rng.normal(0, 0.004)) * (1 - 0.10 * sev if fault == "pm_demag" else 1)        # PM motor, per unit
    # gap-fix signals, drawn last so the old signals keep their random numbers
    pd = float((100 * (1 + rng.normal(0, 0.08, 3))).max()) * (1 + 3 * sev if fault == "stator_pd" else 1)   # mV Qm, worst phase
    tors = 100 * (1 + rng.normal(0, 0.025)) * (1 + 0.4 * sev if fault == "start_torsional" else 1)        # % of baseline peak
    return dict(flux=flux, v1=v1, v1_hi=v1_hi, If=If, Rf=Rf, ripple=ripple, R_ins=R_ins, t_start=t_start,
                rtd=rtd, ke=ke, pd=pd, tors=tors)


def features(sig):
    fl = sig["flux"]
    return dict(flux_min=float(fl.min() / np.median(fl)), v1=sig["v1"], dv_field=sig["v1_hi"] - sig["v1"],
                If=sig["If"], Rf=sig["Rf"], ripple=sig["ripple"], logR=float(np.log10(sig["R_ins"])),
                t_start=sig["t_start"], rtd=sig["rtd"], ke=sig["ke"], pd=sig["pd"], tors=sig["tors"])


def detect(sig, base):
    d_flux = (base["flux_min"] - sig["flux_min"]) * 100          # % one pole below the others
    d_dv = sig["dv_field"] - base["dv_field"]
    d_If = (sig["If"] / base["If"] - 1) * 100
    d_Rf = (1 - sig["Rf"] / base["Rf"]) * 100
    r_rip = sig["ripple"] / base["ripple"]
    d_logR = base["logR"] - sig["logR"]
    d_t = sig["t_start"] - base["t_start"]
    r_v1 = sig["v1"] / base["v1"]
    d_rtd = sig["rtd"] - base["rtd"]
    d_ke = (1 - sig["ke"] / base["ke"]) * 100
    h = {"flux": 1 - d_flux / 10, "dv": 1 - d_dv / 20, "If": 1 - abs(d_If) / 10, "Rf": 1 - abs(d_Rf) / 10,
         "rip": 1 - (r_rip - 1) / 5, "ins": 1 - d_logR / 2.33, "start": 1 - d_t / 4.5,
         "v1": 1 - (r_v1 - 1) / 3, "rtd": 1 - d_rtd / 15, "ke": 1 - d_ke / 10}
    d_pd = sig["pd"] / base["pd"] - 1                             # ratio rise of the worst-phase PD
    d_tors = (sig["tors"] / base["tors"] - 1) * 100               # % rise of the peak start torque oscillation
    h.update({"pd": 1 - 0.3 * d_pd / ALERT["pd"], "tors": 1 - 0.3 * d_tors / ALERT["tors"]})
    h = {k: float(np.clip(v, 0, 1)) for k, v in h.items()}
    health = min(h.values())
    fault = "none"
    if health < 0.7:
        if d_logR > 0.7:
            fault = "rotor (field) insulation falling: ground fault risk - check earth-fault relay, inspect field leads"
        elif d_pd > ALERT["pd"]:
            rt = " (near the alert: repeat the PD measurement at once to confirm)" if d_pd < 1.5 * ALERT["pd"] else ""
            fault = (f"stator partial discharge up (worst phase x{1 + d_pd:.1f}): stator insulation ageing or contamination - "
                     f"check humidity and cleanliness, plan offline PD and tan delta tests{rt}")
        elif d_tors > ALERT["tors"]:
            rt = " (near the alert: check the next start record at once to confirm)" if d_tors < 1.5 * ALERT["tors"] else ""
            fault = (f"start torsional oscillation up ({d_tors:+.0f} % peak torque at start): check the coupling elements and the "
                     f"train's torsional natural frequency, count starts against the shaft fatigue budget{rt}")
        elif d_flux > 3 or (d_dv > 6 and (d_Rf > 3 or d_If > 3)):
            fault = "field winding shorted turns (one pole weak on flux probe, 1x grows with field current)"
        elif r_rip > 2.5:
            fault = "exciter rotating rectifier fault (field ripple up): failed diode or fuse"
        elif d_ke > 3:
            fault = "PM motor demagnetisation (back-EMF constant down): check magnet temperature history"
        elif d_t > 1.35:
            fault = "damper (starting) winding damage: run-up time longer - inspect damper bars"
        elif r_v1 > 1.9:
            fault = "mechanical unbalance (1x up, independent of field current)"
        elif d_rtd > 4.5:
            fault = "stator temperature high: cooling (cooler, filters, fans) or overexcitation"
        elif d_dv > 6:
            fault = "1x sensitive to field current: possible shorted turns or thermal rotor asymmetry"
        else:
            fault = "unclear: analyst review"
    return dict(health=round(health, 2), fault=fault, worst=min(h, key=h.get))


def baseline(n=5):
    runs = [features(simulate("healthy", seed=s)) for s in range(n)]
    return {k: float(np.mean([x[k] for x in runs])) for k in runs[0]}


WANT = {"healthy": "none", "shorted_turns": "shorted turns", "exciter_diode": "rectifier", "rotor_ground": "ground",
        "damper_crack": "damper", "unbalance": "unbalance", "cooling": "cooling", "pm_demag": "demagnetisation",
        "stator_pd": "stator partial discharge", "start_torsional": "start torsional"}

if __name__ == "__main__":
    base = baseline()
    print(f"Synchronous speed {NS:.0f} rpm (no slip); baseline field current {base['If']:.1f} A, "
          f"field resistance {base['Rf']:.3f} ohm, start {base['t_start']:.1f} s")
    cases = [("healthy", 1)] + [(f, s) for f in FAULTS[1:] for s in (0.3, 1.0)]
    ok = miss = 0; hok = False   # named faults, mild faults missed, healthy case clean
    print(f"\n{'true condition':<16}{'sev':>4}  {'health':>6}  detected")
    for f, s in cases:
        r = detect(features(simulate(f, s, seed=99)), base)
        print(f"{f:<16}{s:>4}  {r['health']:>6}  {r['fault']}")
        good = bool(WANT[f] in r["fault"])
        if f == "healthy":
            hok = good
        else:
            ok += good; miss += (not good) and s < 0.5 and r["fault"] == "none"
    print(f"\nnamed {ok} of {len(cases) - 1} faults; {miss} mild faults still rated healthy; healthy case {'rated healthy' if hok else 'FALSE ALARM'}")
