"""Machine 9.1 - Power transformer (example base: oil-immersed 20 MVA, 110/20 kV, ONAN/ONAF cooling, on-load tap changer
(OLTC), conservator with Buchholz relay, condenser bushings on the HV side; no specific make assumed).
Switchgear: see 9.2.  Cables and busbars: see 9.4.  Cooling fans and oil pumps: see 1.3 and 1.1.

Feature-level simulation with noise (online DGA monitor, oil moisture sensor, top-oil and load from SCADA, bushing monitor,
OLTC drive monitor; averaged per day; example values):
  h2      dissolved hydrogen rise (ppm) - partial discharge, also arcing
  c2h2    dissolved acetylene rise (ppm) - arcing (high-energy discharge)
  c2h4    dissolved ethylene rise (ppm) - thermal fault in oil (hot metal, above about 300 C)
  co      dissolved carbon monoxide rise (ppm) - overheated paper insulation (cellulose)
  moist   water in oil rise (ppm)
  topT    top-oil temperature above the load model (K) - cooling fault (fans, pumps, radiators)
  tand    bushing tan delta rise (% points) - bushing insulation fault
  oltc    OLTC drive torque / switching time signature change (%) - tap changer contact or mechanism wear
  fur     2-furfuraldehyde (2-FAL) in oil rise (mg/kg, yearly lab test) - paper ageing (gap fix 27 Dec, audit item 15)
  buch    gas collected in the Buchholz relay (ml, online gas-in-relay sensor) - gas alarm (gap fix 27 Dec)
          (both drawn after the old signals and the type extra, so old results stay the same)
Faults: partial discharge, arcing, thermal fault in oil, paper overheating, moisture, cooling fault, bushing fault,
tap changer wear, paper ageing (furans), Buchholz gas.  Winding movement after a through-fault is found by the offline
frequency response analysis (FRA, IEC 60076-18) only: catalogue row (inspection), not simulated.
Transformer types (VALVES): oil-immersed ONAN/ONAF with OLTC (base), generator step-up OFAF (oil pump flow),
rectifier / furnace transformer (harmonic heating), sealed distribution transformer (tank pressure; no OLTC, plain
bushings), dry-type cast resin (electrical partial discharge; no oil, no OLTC, no condenser bushings).
Fault keys avoid the word "valve" (the re-check harness reserves it).  All values are *example* values.
Gas limits follow the idea of IEC 60599 / IEEE C57.104 (rate of rise vs the unit's own baseline; verify).  Simbad has no rules here.
Safety-related alerts (not raised to hide scatter; near-alert retest note where applicable): acetylene (arcing), Buchholz gas

Run:  python -I m9_1_power_transformer.py
"""
import numpy as np

FAULTS = ["healthy", "partial_discharge", "arcing", "thermal_oil", "paper_overheat", "moisture", "cooling_fault",
          "bushing_fault", "tapchanger_wear", "paper_ageing", "buchholz_gas"]
BASE_FAULTS = FAULTS[1:]
VALVES = {
    "oil_onan":  dict(extra=None, drop=[]),
    "gsu_ofaf":  dict(extra="pump_flow", drop=[]),                                           # forced oil, pumps
    "rectifier": dict(extra="harmonics", drop=[]),                                           # converter / furnace duty
    "sealed":    dict(extra="tank_pressure", drop=["tapchanger_wear", "bushing_fault", "buchholz_gas"]),  # hermetic, no OLTC, no conservator
    "dry_type":  dict(extra="resin_pd", drop=["partial_discharge", "arcing", "thermal_oil", "paper_overheat",
                                              "moisture", "tapchanger_wear", "bushing_fault", "paper_ageing",
                                              "buchholz_gas"]),  # no oil
}
EXTRA = {
    "pump_flow":     dict(feat="flow", mode="drop", alert=8.0, step=35.0, name="oil pump flow loss",
                          text="oil pump flow loss (forced oil flow {:.0f} % down): check pump, flow indicator and valves - the unit must be derated"),
    "harmonics":     dict(feat="thd", mode="add", alert=3.0, step=12.0, name="harmonic overheating",
                          text="harmonic overheating (current distortion {:+.0f} % points): check converter filters, derate by the K-factor"),
    "tank_pressure": dict(feat="tankp", mode="add", alert=5.0, step=20.0, name="tank pressure rise",
                          text="tank pressure rise ({:+.0f} kPa in the sealed tank): gas from an internal fault or overload - take an oil sample at once"),
    "resin_pd":      dict(feat="pd", mode="add", alert=50.0, step=300.0, name="resin partial discharge",
                          text="resin partial discharge ({:+.0f} pC): cracks or voids in the cast resin - plan an offline PD test (IEC 60270)"),
}
CO_HINT = 100.0    # ppm CO rise that turns a furan finding into paper overheating starting (ranking; sweep 27 Dec: off 2 wrong, 50 -> 583, 75 -> 48, 100 -> 0)
ALERT = dict(h2=50.0, c2h2=2.0, c2h4=20.0, co=150.0, moist=5.0, topT=5.0, tand=0.15, oltc=8.0, fur=0.2, buch=25.0)


def simulate(fault="healthy", sev=1.0, seed=0, kind="oil_onan"):
    rng = np.random.default_rng(seed)
    V = VALVES[kind]
    is_ = lambda f: fault == f
    h2 = rng.normal(0, 8) + (300 * sev if is_("partial_discharge") else 60 * sev if is_("arcing") else 0)
    c2h2 = abs(rng.normal(0, 0.3)) + (15 * sev if is_("arcing") else 0)
    c2h4 = rng.normal(0, 3) + (120 * sev if is_("thermal_oil") else 5 * sev if is_("paper_overheat") else 4 * sev if is_("arcing") else 0)
    co = rng.normal(0, 25) + (800 * sev if is_("paper_overheat") else 30 * sev if is_("thermal_oil") else 0)
    moist = rng.normal(0, 1.0) + (25 * sev if is_("moisture") else 0)
    topT = rng.normal(0, 1.0) + (18 * sev if is_("cooling_fault") else 1 * sev if is_("thermal_oil") else 0)
    tand = rng.normal(0, 0.03) + (0.8 * sev if is_("bushing_fault") else 0.03 * sev if is_("moisture") else 0)
    oltc = rng.normal(0, 2.0) + (30 * sev if is_("tapchanger_wear") else 0)
    sig = dict(h2=h2, c2h2=c2h2, c2h4=c2h4, co=co, moist=moist, topT=topT, tand=tand, oltc=oltc)
    if V["extra"]:                                                 # drawn last: base results unchanged
        E = EXTRA[V["extra"]]
        sgn = -1 if E["mode"] == "drop" else 1
        sig[E["feat"]] = rng.normal(0, E["alert"] / 4) + (sgn * E["step"] * sev if is_(V["extra"]) else 0)
    # gap-fix signals (27 Dec), drawn after everything else so the old results stay the same
    if "paper_ageing" not in V["drop"]:
        sig["fur"] = rng.normal(0, 0.05) + (1.5 * sev if is_("paper_ageing") else 0.3 * sev if is_("paper_overheat") else 0)
    if "buchholz_gas" not in V["drop"]:
        sig["buch"] = abs(rng.normal(0, 5)) + (150 * sev if is_("buchholz_gas") else 0)
    return sig


def features(sig):
    return dict(sig)


def detect(sig, base, kind="oil_onan"):
    V = VALVES[kind]
    ch = lambda k: sig[k] - base[k]
    h = {k: 1 - 0.3 * ch(k) / a for k, a in ALERT.items() if k in sig}
    off = {"partial_discharge": "h2", "arcing": "c2h2", "thermal_oil": "c2h4", "paper_overheat": "co",
           "moisture": "moist", "bushing_fault": "tand", "tapchanger_wear": "oltc", "paper_ageing": "fur",
           "buchholz_gas": "buch"}
    for f in V["drop"]:
        h.pop(off[f], None)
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
        elif g("c2h2") < 0.7:
            rt = " (near the alert: repeat the oil sample at once to confirm)" if ch('c2h2') < 1.5 * ALERT['c2h2'] else ""
            fault = f"arcing (acetylene {ch('c2h2'):+.1f} ppm): high-energy discharge - resample at once, check the Buchholz relay, plan an outage{rt}"
        elif g("buch") < 0.7:
            rt = " (near the alert: read the gas volume again and sample the relay gas at once to confirm)" if ch('buch') < 1.5 * ALERT['buch'] else ""
            fault = (f"Buchholz gas collecting ({ch('buch'):+.0f} ml in the relay, little fault gas in the oil): most likely air - "
                     f"take a gas sample from the relay and analyse it, look for a leak on the suction side of the oil pumps or "
                     f"after oil filling; after a Buchholz trip do not re-energise before the gas is analysed{rt}")
        elif g("c2h4") < 0.7:
            fault = f"thermal fault in oil (ethylene {ch('c2h4'):+.0f} ppm): hot metal or bad joint - check the Duval triangle zone, resample within a week"
        elif g("h2") < 0.7:
            fault = f"partial discharge (hydrogen {ch('h2'):+.0f} ppm, little other gas): resample, plan an electrical PD test"
        elif g("co") < 0.7:
            fault = f"paper overheating (carbon monoxide {ch('co'):+.0f} ppm): check the CO2/CO ratio and furans, check load and cooling"
        elif g("fur") < 0.7 and CO_HINT and ch("co") > CO_HINT:
            fault = (f"paper overheating starting (carbon monoxide {ch('co'):+.0f} ppm with furans {ch('fur'):+.2f} mg/kg): check the "
                     f"CO2/CO ratio, load and cooling - fresh paper damage, not only slow ageing")
        elif g("fur") < 0.7:
            fault = (f"paper ageing (2-FAL furan {ch('fur'):+.2f} mg/kg, CO normal): the paper is losing strength - estimate DP, "
                     f"check load history and hot-spot temperature, plan life assessment")
        elif g("tand") < 0.7:
            fault = f"bushing fault (tan delta {ch('tand'):+.2f} % points): moisture or partial breakdown in the bushing - offline test, plan exchange"
        elif g("oltc") < 0.7:
            fault = f"tap changer wear (drive signature {ch('oltc'):+.0f} %): inspect OLTC contacts and mechanism, check the diverter oil"
        elif g("moist") < 0.7:
            fault = f"moisture (water in oil {ch('moist'):+.0f} ppm): check breather silica gel and gaskets, plan oil drying"
        elif g("topT") < 0.7:
            fault = f"cooling fault (top oil {ch('topT'):+.0f} K above the load model): check fans, pumps and radiator valves"
        else:
            fault = "unclear: analyst review"
    return dict(health=round(health, 2), fault=fault, worst=min(h, key=h.get))


def baseline(n=5, kind="oil_onan"):
    runs = [features(simulate("healthy", seed=s, kind=kind)) for s in range(n)]
    return {k: float(np.mean([x[k] for x in runs])) for k in runs[0]}


WANT = {"healthy": "none", "partial_discharge": "partial discharge", "arcing": "arcing", "thermal_oil": "thermal fault in oil",
        "paper_overheat": "paper overheating", "moisture": "moisture", "cooling_fault": "cooling fault",
        "bushing_fault": "bushing fault", "tapchanger_wear": "tap changer wear", "paper_ageing": "paper ageing",
        "buchholz_gas": "Buchholz gas"}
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
