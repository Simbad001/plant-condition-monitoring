"""Machine 1.5 Centrifugal compressor (fluid-film bearings, proximity probes): simulate and detect.

Plug-in module for the plant core: detect(...) returns health 0..1 and a named fault.
Main ideas: X and Y probes are combined into one complex signal x + jy, so the spectrum shows
FORWARD (positive) and REVERSE (negative) whirl (full spectrum). Oil whirl is forward at ~0.43x and
follows speed; a rub gives an exact 1/2x with odd half orders; misalignment raises 2x; axial position
shows thrust wear; slow pressure swings show surge; polytropic efficiency shows fouling.

All machine values are EXAMPLES from the guide (15,000 rpm, pressure ratio 3.0, air k = 1.4).
Gap fixes 27 Dec (audit item 13; drawn after the old signals so the old results stay the same): suction scrubber level
(liquid carry-over, which also cools the discharge), lube oil header pressure, lube oil filter differential pressure
and seal oil differential pressure over the reference gas (base machine taken with oil film seals, example; the dry
gas seal, integrally geared and plant air types drop the seal oil fault).
Safety-related alerts (not raised to hide scatter; near-alert retest note where applicable): thrust wear, surge, rub, liquid carry-over, lube oil header pressure, seal oil differential
Limits are rules of thumb.

Run:  python m1_5_centrifugal_compressor.py      (needs numpy)
"""
import numpy as np

CFG = dict(rpm=15000, pr=3.0, T1=303.15, k=1.4, eta=0.80, p2=4.0)
ALERT = dict(lvl=10.0, hdr=0.15, seal=0.08, fdp=0.2)   # % scrubber level, bar, bar, bar - example alerts (4 x scatter)
FS, T = 8192, 2.0          # probe waveform: 1x = 250 Hz, 0.5 Hz resolution
FSP, TP = 10, 120.0         # process data: 10 Hz for 2 min


def simulate(fault="healthy", sev=1.0, seed=1, c=CFG):
    """Returns dict: x, y (um), axial (um, change from set point), p2 series (bar), T1, T2 (K), pr.
    fault: healthy, unbalance, misalignment, oil_whirl, rub, thrust_wear, surge, fouling."""
    rng = np.random.default_rng(seed)
    f1 = c["rpm"] / 60
    t = np.arange(int(FS * T)) / FS
    w = 2 * np.pi * f1 * t
    ph = rng.uniform(0, 2 * np.pi)
    # healthy: forward elliptical 1x orbit ~12 um p-p, small 2x
    z = 6.0 * np.exp(1j * (w + ph)) + 1.5 * np.exp(-1j * (w + ph)) + 0.6 * np.exp(2j * w)
    if fault == "unbalance":
        z += 18 * sev * np.exp(1j * (w + ph + 0.2))
    elif fault == "misalignment":
        z += 9 * sev * (np.exp(2j * w + 0.5j) + 0.6 * np.exp(-2j * w))   # 2x forward + reverse: banana / figure-8
    elif fault == "oil_whirl":
        fr = 0.43 + 0.01 * rng.standard_normal()
        z += 14 * sev * np.exp(1j * 2 * np.pi * fr * f1 * t + 1j * rng.uniform(0, 6))
    elif fault == "rub":
        z += 6 * sev * (np.exp(0.5j * w) + 0.5 * np.exp(1.5j * w) + 0.3 * np.exp(2.5j * w)) + 4 * sev * np.exp(-1j * w)
    z += 0.4 * (rng.standard_normal(t.size) + 1j * rng.standard_normal(t.size))
    tp = np.arange(int(FSP * TP)) / FSP
    axial = 2 * rng.standard_normal() + (150 * sev if fault == "thrust_wear" else 0)
    p2 = c["p2"] + 0.01 * rng.standard_normal(tp.size)
    if fault == "surge":
        p2 += 0.25 * sev * np.sign(np.sin(2 * np.pi * 0.7 * tp)) * (np.sin(2 * np.pi * 0.7 * tp) ** 2)
        axial += 40 * sev * rng.standard_normal()
    eta = c["eta"] - (0.05 * sev if fault == "fouling" else 0) + 0.002 * rng.standard_normal()
    T2 = c["T1"] * np.exp((c["k"] - 1) / c["k"] * np.log(c["pr"]) / eta) + 0.3 * rng.standard_normal()
    if fault == "fouling":
        z += 4 * sev * np.exp(1j * (w + ph))      # deposits also add a little unbalance
    # gap-fix signals, drawn last so the old signals keep their random numbers
    lvl = 30 + rng.normal(0, 2.5) + (50 * sev if fault == "carry_over" else 0)        # % scrubber level
    if fault == "carry_over":
        T2 -= 6 * sev                                   # liquid droplets evaporate: discharge cooler than expected
    hdr = 2.0 + rng.normal(0, 0.04) - (0.6 * sev if fault == "lube_header" else 0)    # bar g lube oil header
    seal = 0.5 + rng.normal(0, 0.02) - (0.3 * sev if fault == "seal_oil" else 0)      # bar seal oil over reference gas
    fdp = 0.3 + rng.normal(0, 0.05) + (0.8 * sev if fault == "oil_filter" else 0)     # bar across duty lube filter
    return dict(x=z.real, y=z.imag, axial=axial, p2=p2, T1=c["T1"], T2=T2, pr=c["pr"], lvl=lvl, hdr=hdr, seal=seal, fdp=fdp)


def features(s, c=CFG):
    f1 = c["rpm"] / 60
    z = s["x"] + 1j * s["y"]
    n = z.size
    Z = np.fft.fftshift(np.fft.fft(z * np.hanning(n))) * 2 / n * 2      # full spectrum, peak amplitude (radius)
    fq = np.fft.fftshift(np.fft.fftfreq(n, 1 / FS))
    at = lambda order, w=1.5: float(np.abs(Z[np.abs(fq - order * f1) < w]).max())
    sub = (fq > 0.38 * f1) & (fq < 0.49 * f1)
    eta = (c["k"] - 1) / c["k"] * np.log(s["pr"]) / np.log(s["T2"] / s["T1"])
    pp = float(np.max(np.hypot(s["x"], s["y"])) * 2)                   # orbit size, um p-p (approx.)
    return dict(f1=at(1), r1=at(-1), f2=at(2) + at(-2), whirl=float(np.abs(Z[sub]).max()),
                half=at(0.5) + at(1.5) + at(2.5), axial=abs(s["axial"]), psw=float(np.std(s["p2"])),
                eta=float(eta), pp=pp, lvl=s["lvl"], hdr=s["hdr"], seal=s["seal"], fdp=s["fdp"])


def detect(sig, base):
    r = {k: sig[k] / max(base[k], 1e-9) for k in ("f1", "f2", "whirl", "half", "psw")}
    eta_drop = (base["eta"] - sig["eta"]) * 100
    ax = sig["axial"] - base["axial"]
    h = dict(f1=1 - (r["f1"] - 1) / 3, f2=1 - (r["f2"] - 1) / 3, whirl=1 - (r["whirl"] - 1) / 5,
             half=1 - (r["half"] - 1) / 5, psw=1 - (r["psw"] - 1) / 5, axial=1 - ax / 250, eta=1 - eta_drop / 5)
    c = dict(lvl=sig["lvl"] - base["lvl"], hdr=base["hdr"] - sig["hdr"], seal=base["seal"] - sig["seal"],
             fdp=sig["fdp"] - base["fdp"])                # change in the bad direction
    h.update({k: 1 - 0.3 * c[k] / a for k, a in ALERT.items()})
    rt = lambda k, what: f" (near the alert: repeat the {what} at once to confirm)" if c[k] < 1.5 * ALERT[k] else ""
    h = {k: float(np.clip(v, 0, 1)) for k, v in h.items()}
    health = min(h.values())
    fault = "none"
    # naming thresholds sit where each feature's health reaches 0.7 (yellow), so a yellow light always gets a name
    if health < 0.7:
        if c["lvl"] > ALERT["lvl"]:
            fault = (f"liquid carry-over risk (suction scrubber level {c['lvl']:+.0f} %, apparent efficiency {-eta_drop:+.1f} pts "
                     f"from a cooler discharge): drain the scrubber, check level control and dump line - liquid slugs break impellers"
                     f"{rt('lvl', 'level reading with the gauge glass')}")
        elif c["hdr"] > ALERT["hdr"]:
            fault = (f"lube oil header pressure low ({c['hdr']:.2f} bar down): check the running pump, pressure control, cooler, "
                     f"and that the auxiliary pump starts - trip on the low-low switch{rt('hdr', 'header pressure reading')}")
        elif c["seal"] > ALERT["seal"]:
            fault = (f"seal oil differential low ({c['seal']:.2f} bar down over reference gas): check seal oil pumps, overhead tank "
                     f"level, reference gas line - process gas can escape to the bearings and outside{rt('seal', 'seal oil dp reading')}")
        elif r["psw"] > 2.5:
            fault = "surge: check anti-surge valve and controller, flow and process"
        elif ax > 75:
            fault = "thrust bearing wear: axial position drift (check thrust pad temperatures, balance piston)"
        elif r["whirl"] > 2.5 and r["whirl"] > r["half"]:
            fault = "oil whirl: forward sub-synchronous ~0.43x (check bearing clearance, oil temperature)"
        elif r["half"] > 2.5:
            fault = "rub: exact 1/2x with 1 1/2x and 2 1/2x (check clearances, thermal bow)"
        elif r["f2"] > 1.9 and r["f2"] > r["f1"]:
            fault = "misalignment: 2x forward and reverse (check thermal growth, pipe strain)"
        elif c["fdp"] > ALERT["fdp"]:
            fault = f"lube oil filter dp high ({c['fdp']:+.2f} bar): change over to the clean filter, renew the element, check oil cleanliness"
        elif eta_drop > 1.5:
            fault = "fouling: polytropic efficiency drop (plan wash or cleaning)"
        elif r["f1"] > 1.8:
            fault = "unbalance: 1x rise (check for fouling or erosion first)"
        else:
            fault = "unclear: analyst review"
    return dict(health=round(health, 2), fault=fault, eta=round(sig["eta"], 3), orbit_um_pp=round(sig["pp"], 1),
                worst_feature=min(h, key=h.get))


WANT = {"healthy": "none", "unbalance": "unbalance", "misalignment": "misalignment", "oil_whirl": "oil whirl",
        "rub": "rub", "thrust_wear": "thrust", "surge": "surge", "fouling": "fouling", "carry_over": "liquid carry-over",
        "lube_header": "lube oil header pressure", "seal_oil": "seal oil differential", "oil_filter": "lube oil filter dp"}
FAULTS = list(WANT)


def baseline(n=5):
    runs = [features(simulate("healthy", seed=s)) for s in range(n)]
    return {k: float(np.mean([x[k] for x in runs])) for k in runs[0]}

if __name__ == "__main__":
    runs = [features(simulate("healthy", seed=s)) for s in range(5)]
    base = {k: float(np.mean([x[k] for x in runs])) for k in runs[0]}
    print(f"Baseline: polytropic efficiency {base['eta']:.3f}, orbit {base['pp']:.1f} um p-p")
    cases = [("healthy", 1)] + [(f, s) for f in list(WANT)[1:] for s in (0.3, 1.0)]
    ok = miss = 0; hok = False   # named faults, mild faults missed, healthy case clean
    print(f"\n{'true condition':<14}{'sev':>4}  {'health':>6}  {'orbit':>6}  {'eta':>6}  detected")
    for f, s in cases:
        r = detect(features(simulate(f, s, seed=99)), base)
        print(f"{f:<14}{s:>4}  {r['health']:>6}  {r['orbit_um_pp']:>6}  {r['eta']:>6}  {r['fault']}")
        good = bool(WANT[f] in r["fault"])
        if f == "healthy":
            hok = good
        else:
            ok += good; miss += (not good) and s < 0.5 and r["fault"] == "none"
    print(f"\nnamed {ok} of {len(cases) - 1} faults; {miss} mild faults still rated healthy; healthy case {'rated healthy' if hok else 'FALSE ALARM'}")
