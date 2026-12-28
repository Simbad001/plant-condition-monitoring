"""Machine 1.7 - reciprocating compressor (one double-acting cylinder, crosshead type).

Simulates crank-angle resolved cylinder pressures (head end HE and crank end CE), valve cover
temperatures, rod drop, packing temperature, crosshead and cylinder accelerometers and frame
velocity; then detects the fault. All values are *example* values.
Gap fix 27 Dec (audit item 16; drawn after the old signals so the old results stay the same): cylinder and packing
lubricator divider-block cycle time (the no-flow switch alarms when one cycle takes too long).
Safety-related alerts (not raised to hide scatter; near-alert retest note where applicable): liquid carry-over, packing leak (gas release), crosshead, frame

Run:  python -I m1_7_recip_compressor.py
"""
import numpy as np

RPM = 990.0
F1 = RPM / 60                       # 16.5 Hz
BORE, STROKE, ROD, CONROD = 0.20, 0.15, 0.05, 0.30   # m
A_HE = np.pi / 4 * BORE ** 2
A_CE = A_HE - np.pi / 4 * ROD ** 2
VS_HE, VS_CE = A_HE * STROKE, A_CE * STROKE
CL_HE, CL_CE = 0.15, 0.17           # clearance, fraction of swept volume
PS, PD, N_POLY = 3.0, 9.0, 1.30     # bar absolute, polytropic exponent
SPD = 20                            # accelerometer samples per crank degree
REVS = 10
REVERSAL = (25.0, 205.0)            # crank angles of rod load reversal (example)

FAULTS = ["healthy", "suction_valve", "discharge_valve", "rings", "rider_band", "packing",
          "crosshead", "liquid", "frame", "lubricator"]
LUBE_ALERT = 25.0   # % longer divider-block cycle time (example; scatter about 6 %)
VALVES = ["HE suction", "HE discharge", "CE suction", "CE discharge"]


def piston_x(theta):
    r, l = STROKE / 2, CONROD
    return r * (1 - np.cos(theta)) + l - np.sqrt(l ** 2 - (r * np.sin(theta)) ** 2)


def volumes(theta):
    x = piston_x(theta)
    return CL_HE * VS_HE + A_HE * x, CL_CE * VS_CE + A_CE * (STROKE - x)


def cycle(ps, pd, n, leak):
    """Pressure of both ends over one revolution, 1 degree steps. leak: dict of per-degree leak factors."""
    th = np.radians(np.arange(361))
    vh, vc = volumes(th)
    p = np.array([pd, ps])
    out = np.zeros((3, 2, 360))
    for rev in range(3):                       # three turns so the cycle settles
        for i in range(360):
            v_old, v_new = np.array([vh[i], vc[i]]), np.array([vh[i + 1], vc[i + 1]])
            p = p * (v_old / v_new) ** n
            p = p + leak["s"] * (ps - p) + leak["d"] * (pd - p)
            q = leak["r"] * (p[0] - p[1])
            p = p + np.array([-q, q * A_HE / A_CE])
            p = np.clip(p, ps, pd)
            out[rev, :, i] = p
    return out[-1], vh[:360], vc[:360]


def burst(n, amp, rng, f=0.08):
    t = np.arange(n)
    return amp * np.exp(-t / (n / 5)) * np.sin(2 * np.pi * f * t + rng.uniform(0, 6.28))


def simulate(fault="healthy", sev=1.0, end=0, seed=0):
    """end: 0 = head end, 1 = crank end (for valve faults)."""
    rng = np.random.default_rng(seed)
    ps = PS * (1 + rng.normal(0, 0.004))
    pd = PD * (1 + rng.normal(0, 0.004))
    n = N_POLY + rng.normal(0, 0.005)
    leak = {"s": np.zeros(2), "d": np.zeros(2), "r": 0.0}
    if fault == "suction_valve":
        leak["s"][end] = 0.002 * sev
    if fault == "discharge_valve":
        leak["d"][end] = 0.001 * sev
    if fault == "rings":
        leak["r"] = 0.002 * sev
    p, vh, vc = cycle(ps, pd, n, leak)
    p = p * (1 + rng.normal(0, 0.002, p.shape))

    T = np.array([45.0, 112.0, 45.0, 114.0]) + rng.normal(0, 1.0, 4)
    if fault == "suction_valve":
        T[2 * end] += 25 * sev
    if fault == "discharge_valve":
        T[2 * end + 1] += 25 * sev
    if fault == "rings":
        T[[1, 3]] += 8 * sev
    rod_drop = rng.normal(0, 10) + (800 * sev if fault == "rider_band" else 0)     # um change from new
    T_pack = 60 + rng.normal(0, 1.0) + (25 * sev if fault == "packing" else 0)
    v1x = 2.0 * (1 + rng.normal(0, 0.05)) * (1 + 2 * sev if fault == "frame" else 1)  # mm/s frame

    # crank-angle resolved accelerometers (g)
    ns = 360 * SPD
    xh = rng.normal(0, 0.05, (REVS, ns))
    cyl = rng.normal(0, 0.05, (REVS, ns))
    for k in range(REVS):
        for a in REVERSAL:
            amp = 0.3 + (3 * sev if fault == "crosshead" else 0)
            i0 = int(a * SPD) + rng.integers(-SPD, SPD)
            xh[k, i0:i0 + 6 * SPD] += burst(6 * SPD, amp * rng.uniform(0.8, 1.2), rng)
        for e in range(2):                      # valve opening impacts on the cylinder
            for j in np.nonzero(np.diff((p[e] <= ps * 1.0005).astype(int)) == 1)[0][:1]:
                cyl[k, j * SPD:j * SPD + 4 * SPD] += burst(4 * SPD, 0.4, rng, 0.12)
        if fault == "liquid" and rng.uniform() < 0.8:
            i0 = int(150 * SPD) + rng.integers(-3 * SPD, 3 * SPD)
            cyl[k, i0:i0 + 5 * SPD] += burst(5 * SPD, 4 * sev, rng, 0.12)
    lube = 30 * (1 + rng.normal(0, 0.06)) * (1 + 1.0 * sev if fault == "lubricator" else 1)   # s per divider cycle
    return dict(p=p, vh=vh, vc=vc, T=T, rod_drop=rod_drop, T_pack=T_pack, v1x=v1x, xh=xh, cyl=cyl,
                ps=ps, pd=pd, lube=lube)


def n_fit(p, v, ps, pd, compress):
    dv = np.diff(np.r_[v, v[0]])
    m = (p > ps * 1.12) & (p < pd * 0.88) & ((dv < 0) if compress else (dv > 0))
    if m.sum() < 4:
        return np.nan
    return float(-np.polyfit(np.log(v[m]), np.log(p[m]), 1)[0])


def window_rms(x, a, w=10):
    i0, i1 = int((a - 2) * SPD), int((a + w) * SPD)
    return float(np.sqrt(np.mean(x[:, i0:i1] ** 2)))


def features(sig):
    f = {}
    for e, (name, v) in enumerate((("he", sig["vh"]), ("ce", sig["vc"]))):
        f["nc_" + name] = n_fit(sig["p"][e], v, sig["ps"], sig["pd"], True)
        f["ne_" + name] = n_fit(sig["p"][e], v, sig["ps"], sig["pd"], False)
    for i, k in enumerate(("T_hs", "T_hd", "T_cs", "T_cd")):
        f[k] = float(sig["T"][i])
    f["rod_drop"] = float(sig["rod_drop"])
    f["T_pack"] = float(sig["T_pack"])
    f["v1x"] = float(sig["v1x"])
    f["xh"] = float(np.mean([window_rms(sig["xh"], a) for a in REVERSAL]))
    f["liq"] = window_rms(sig["cyl"], 147, 14)
    f["lube"] = float(sig["lube"])
    return f


def detect(sig, base):
    d = {k: sig[k] - base[k] for k in sig}
    r = {k: sig[k] / max(base[k], 1e-9) for k in ("xh", "liq", "v1x")}
    dT = [d["T_hs"], d["T_hd"], d["T_cs"], d["T_cd"]]
    r_lube = sig["lube"] / base["lube"]
    TH_N = 0.03                                     # change in the fitted exponent that turns yellow
    h = {"liq": 1 - (r["liq"] - 1) / 5, "xh": 1 - (r["xh"] - 1) / 5, "v1x": 1 - (r["v1x"] - 1) / 3,
         "rod": 1 - abs(d["rod_drop"]) / 1000, "pack": 1 - d["T_pack"] / 30,
         "valveT": 1 - max(dT) / 30, "lube": 1 - 0.3 * (r_lube - 1) * 100 / LUBE_ALERT}
    for k in ("nc_he", "ne_he", "nc_ce", "ne_ce"):
        h[k] = 1 - abs(d[k]) / (TH_N / 0.3)
    h = {k: float(np.clip(v, 0, 1)) for k, v in h.items()}
    health = min(h.values())
    fault = "none"
    if health < 0.7:
        ends = []
        for e, nm in ((0, "he"), (1, "ce")):
            dc, de = d["nc_" + nm], d["ne_" + nm]
            ends.append((dc, de))
        hot = int(np.argmax(dT))
        if r["liq"] > 2.5:
            fault = "liquid in cylinder (impacts during compression): STOP, check separator and drains"
        elif r["xh"] > 2.5:
            fault = "crosshead / pin looseness (impacts at rod load reversal)"
        elif (r_lube - 1) * 100 > LUBE_ALERT:
            fault = (f"cylinder lubricator no-flow (divider block cycle time {(r_lube - 1) * 100:+.0f} %): check the lubricator "
                     f"pump, divider block and check lines now - cylinder and rod seals run dry and wear fast")
        elif abs(d["rod_drop"]) > 300:
            fault = "rider band wear (rod drop)"
        elif all(abs(dc) + abs(de) > TH_N for dc, de in ends) or                 (min(d["T_hd"], d["T_cd"]) > 4.5 and abs(d["T_hd"] - d["T_cd"]) < 4 and max(dT) < 9):
            fault = "piston ring leak (both ends change, no single hot valve)"
        elif any(abs(dc) + abs(de) > TH_N for dc, de in ends) or max(dT) > 9:
            e = max((0, 1), key=lambda i: abs(ends[i][0]) + abs(ends[i][1]))
            dc, de = ends[e]
            if abs(dc) + abs(de) > TH_N:
                kind = "suction" if (de - dc) > 0 else "discharge"
            else:                                   # p-V weak: take the hottest valve
                e, kind = hot // 2, ("suction" if hot % 2 == 0 else "discharge")
            fault = f"{kind} valve leak, {'head' if e == 0 else 'crank'} end"
        elif max(dT) > 9:
            fault = f"{VALVES[hot]} valve hot: valve leak (p-V not conclusive)"
        elif d["T_pack"] > 9:
            fault = "packing leak (packing temperature / vent flow)"
        elif r["v1x"] > 1.9:
            fault = "frame / foundation: high 1x, check anchor bolts and grout"
        else:
            fault = "unclear: analyst review"
    return dict(health=round(health, 2), fault=fault, worst=min(h, key=h.get),
                n=[round(sig[k], 3) for k in ("nc_he", "ne_he", "nc_ce", "ne_ce")])


def baseline(n=5):
    runs = [features(simulate("healthy", seed=s)) for s in range(n)]
    return {k: float(np.mean([x[k] for x in runs])) for k in runs[0]}


WANT = {"healthy": "none", "suction_valve": "suction valve", "discharge_valve": "discharge valve",
        "rings": "ring", "rider_band": "rider band", "packing": "packing", "crosshead": "crosshead",
        "liquid": "liquid", "frame": "frame", "lubricator": "lubricator no-flow"}

if __name__ == "__main__":
    base = baseline()
    print("Baseline exponents (comp/exp HE, comp/exp CE):",
          [round(base[k], 3) for k in ("nc_he", "ne_he", "nc_ce", "ne_ce")])
    cases = [("healthy", 1, 0)] + [(f, s, (1 if s > 0.5 else 0)) for f in FAULTS[1:] for s in (0.3, 1.0)]
    ok = miss = 0; hok = False   # named faults, mild faults missed, healthy case clean
    print(f"\n{'true condition':<16}{'sev':>4} end  {'health':>6}  detected")
    for f, s, e in cases:
        r = detect(features(simulate(f, s, e, seed=99)), base)
        print(f"{f:<16}{s:>4} {'HE' if e == 0 else 'CE'}  {r['health']:>6}  {r['fault']}   n={r['n']}")
        good = WANT[f] in r["fault"]
        if "valve" in f and good:
            good = ("head" if e == 0 else "crank") in r["fault"]
        good = bool(good)
        if f == "healthy":
            hok = good
        else:
            ok += good; miss += (not good) and s < 0.5 and r["fault"] == "none"
    print(f"\nnamed {ok} of {len(cases) - 1} faults; {miss} mild faults still rated healthy; healthy case {'rated healthy' if hok else 'FALSE ALARM'}")
