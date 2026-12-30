"""Writes docs/shared-cases/bearings.json and fatigue.json: inputs and the values this package gives for them.
PlantPulse (TypeScript) must reproduce every value to 1e-6 relative. The values are checked against hand
calculations and published examples in test_bearings.py, test_fits_fluids.py and test_fatigue.py; rerun this
script only after those tests pass.  Run: python -I make_shared_cases.py"""
import json
import math
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import bearings as B          # noqa: E402
import fits as FI             # noqa: E402
import fluids as FL           # noqa: E402
import fatigue as F           # noqa: E402
from signals_for_tests import make_series, make_signal   # noqa: E402

OUT = HERE.parent / "docs" / "shared-cases"


def row(**o):
    base = dict(bearing_id="x", designation="6205", base_designation="6205", manufacturer="example", bearing_type="deep groove ball",
                d_mm=25, D_mm=52, B_mm=15, T_mm=None, C_kN=14.8, C0_kN=7.8, z=9, dw_mm=7.94, dm_mm=39.04,
                contact_angle_deg=0, geometry_kind="published", source="CWRU / example", bpfo=None, bpfi=None, bsf=None)
    base.update(o)
    return base


def bearing_cases():
    norm = ["6205-2RS C3", "Rillenkugellager 6205.2RS", "6205ZZ", "Rillenkugellager 6206 2ZRNR", "7205 BE", "7205AC",
            "NU 206 E", "60/22", "6022", "Spindellager 7000 C/UL"]
    factors = [dict(bpfo=7.2, bpfi=9.8, bsf=3.1, bore=25, od=52), dict(bpfo=3.585, bpfi=5.415, bsf=None, bore=None, od=None),
               dict(bpfo=4.0, bpfi=3.0, bsf=None, bore=None, od=None)]
    rows = [row(), row(geometry_kind="estimated"), row(geometry_kind="not_available"), row(geometry_kind="cross_ref"),
            row(geometry_kind="published_factors", z=None, dw_mm=None, dm_mm=None, bpfo=7.2, bpfi=9.8, bsf=3.1),
            row(geometry_kind="published_factors", d_mm=None, D_mm=None, z=None, dw_mm=None, dm_mm=None, bpfo=3.585, bpfi=5.415)]
    match_rows = [row(bearing_id="e", geometry_kind="estimated"), row(bearing_id="p"), row(bearing_id="w", d_mm=22)]
    geo = [dict(z=9, dw=7.94, dm=39.04, alpha=0, rpm=1797, band=4, why="CWRU 6205 drive end, 1797 rpm"),
           dict(z=16, dw=0.331 * 25.4, dm=2.815 * 25.4, alpha=15.17, rpm=2000, band=3, why="NASA IMS Rexnord ZA-2115, 2000 rpm"),
           dict(z=8, dw=6.746, dm=28.50, alpha=0, rpm=1750, band=5, why="CWRU 6203 fan end")]
    est = [dict(d=40, D=60, width=3, type="Thrust needle", alpha=None, designation="Axial-Nadelkranz AXK 4060"),
           dict(d=10, D=26, width=8, type="Angular contact ball", alpha=None, designation="Spindellager 7000 C/UL"),
           dict(d=25, D=52, width=15, type="Deep groove ball", alpha=None, designation="6205"),
           dict(d=50, D=90, width=23, type="Tapered roller", alpha=None, designation="30210"),
           dict(d=20, D=35, width=10, type="Thrust ball", alpha=None, designation="51104")]
    ang = ["7000 C/UL", "B7005-E-T-P4S", "HCB7005-C", "7205 BE", "7206 AC", "7206", "7006", "6205"]
    rat = [dict(z=9, dw=7.94, dm=39.04, d=25, D=52, alpha=0, type="Deep groove ball", designation="6205", width=15),
           dict(z=14, dw=9.0, dm=70.0, d=50, D=90, alpha=0, type="Cylindrical roller", designation="NU210", width=20)]
    l10 = [dict(C=14.8, P=1.0, rpm=3000, roller=False), dict(C=20, P=2, rpm=6000, roller=False),
           dict(C=50, P=5, rpm=1500, roller=True), dict(C=14.8, P=0, rpm=3000, roller=False)]
    aiso = [dict(kind=k, kappa=ka, ec=ec, cu=cu, P=P) for k, ka, ec, cu, P in [
        ("radial ball", 1.0, 0.5, 0.335, 1.0), ("radial ball", 0.3, 0.5, 0.335, 1.0), ("radial ball", 0.6, 0.8, 0.335, 0.5),
        ("radial ball", 6.0, 1.0, 0.335, 0.2), ("radial roller", 2.0, 0.5, 4.0, 10.0), ("radial roller", 0.2, 0.3, 4.0, 10.0),
        ("thrust ball", 1.5, 0.6, 1.0, 2.0), ("thrust roller", 1.5, 0.6, 5.0, 8.0), ("radial ball", 0.05, 0.5, 0.335, 1.0),
        ("radial ball", 4.0, 1.0, 0.335, 0.35)]]
    for c in aiso:
        v, notes = B.a_iso(c["kind"], c["kappa"], c["ec"], c["cu"], c["P"])
        c.update(a_iso=v, notes=len(notes))
    nu1 = [dict(rpm=r, dm=d, nu1=B.rated_viscosity(r, d)) for r, d in [(3000, 38.5), (500, 100), (999, 100), (1000, 100), (10, 200)]]
    mod = [dict(C=14.8, P=1.0, rpm=3000, roller=False, reliability=99, nu=20, dm=38.5, ec=0.5, cu=0.335),
           dict(C=14.8, P=1.0, rpm=3000, roller=False, reliability=95, nu=None, dm=None, ec=None, cu=None),
           dict(C=100, P=12, rpm=800, roller=True, reliability=90, nu=68, dm=80, ec=0.4, cu=12)]
    for c in mod:
        r = B.modified_life_hours(c["C"], c["P"], c["rpm"], c["roller"], c["reliability"], c["nu"], c["dm"], c["ec"], c["cu"])
        c.update(L10h=r["L10h"], a1=r["a1"], a_iso=r["a_iso"], Lnmh=r["Lnmh"])
    duty_blocks = [[10, 1500, 4.0], [5, 3000, 2.0], [1, 750, 8.0]]
    return dict(
        about="Bearings, fits, fluids and units. Shared by machine_elements (Python) and PlantPulse (TypeScript); both must agree "
              "to 1e-6 relative. Lengths mm, loads kN, speed rpm, tolerances um, viscosity mm2/s.",
        normalize=[dict(name=n, out=B.normalize_designation(n)) for n in norm],
        factors=[dict(c, out=B.geometry_from_factors(c["bpfo"], c["bpfi"], c["bsf"], c["bore"], c["od"])) for c in factors],
        records=[dict(row=r, out=B.bearing_record(r)) for r in rows],
        best_match=[dict(name="6205-2RS C3", bore=25, rows=match_rows, id="p"),
                    dict(name="6205", bore=25, rows=[row(d_mm=22)], id=None)],
        fault=[dict(g, out=B.fault_frequencies(g["z"], g["dw"], g["dm"], g["alpha"], g["rpm"], g["band"])) for g in geo],
        estimate=[dict(e, out=B.estimate_geometry(e["d"], e["D"], e["width"], e["type"], e["alpha"], e["designation"])) for e in est],
        contact_angle=[dict(name=a, out=B.contact_angle_from_designation(a)) for a in ang],
        ratings=[dict(r, out=B.estimate_ratings(r["z"], r["dw"], r["dm"], r["d"], r["D"], r["alpha"], r["type"], r["designation"], r["width"])) for r in rat],
        l10=[dict(c, hours=B.l10_hours(c["C"], c["P"], c["rpm"], c["roller"])) for c in l10],
        a1=[dict(reliability=r, a1=a) for r, a in B.A1_TABLE],
        nu1=nu1, a_iso=aiso, modified=mod,
        duty=dict(stand=dict(rpm=12000, load=1.5), customer=dict(rpm=6000, load=1.0), p=3,
                  factor=B.acceleration_factor(12000, 1.5, 6000, 1.0, 3),
                  blocks=duty_blocks, ref=dict(rpm=1500, load=4.0),
                  equivalent_hours=B.equivalent_reference_hours(duty_blocks, 1500, 4.0, 3),
                  equivalent_load=B.equivalent_load(duty_blocks, 3)),
        it=[dict(size=s, grade=g, value=FI.it_value(s, g)[0], source=FI.it_value(s, g)[1], formula=FI.it_formula(s, g))
            for s, g in [(50, 7), (50, 6), (25, 7), (2, 6), (120, 8), (400, 11), (50, 12), (10, 14)]],
        fits=[dict(size=s, hole=h, shaft=sh, out=FI.fit(s, h, sh)) for s, h, sh in
              [(50, "H7", "g6"), (50, "H7", "k6"), (25, "H7", "p6"), (50, "K7", "h6"), (50, "N7", "h6"), (50, "M8", "h7"),
               (50, "P7", "h6"), (100, "G7", "h6"), (30, "H8", "f7"), (80, "JS7", "js6"), (2, "K7", "h6"), (60, "E9", "d9"),
               (200, "N9", "m6"), (40, "H7", "n6"), (65, "H6", "e8")]],
        clearance=[dict(c, out=FI.residual_clearance(**c)) for c in [
            dict(c0_um=20, d=25, D=52, shaft_interference_um=10, dT_inner_outer=10),
            dict(c0_um=35, d=50, D=90, shaft_interference_um=20, housing_interference_um=8, dT_inner_outer=5, F=60.0, E=80.0,
                 d_bore_shaft=20, D_housing_outer=130)]],
        viscosity=[dict(nu40=a, nu100=b, t=t, nu=FL.oil_viscosity(a, b, t)) for a, b, t in
                   [(46, 6.8, 70), (68, 8.7, 60), (220, 19.0, 80), (32, 5.4, 20), (460, 30.5, 100)]],
        viscosity_inverse=[dict(nu40=46, nu100=6.8, nu=20, t=FL.oil_temperature_for(46, 6.8, 20))],
        water=[dict(t=t, rho=FL.water_density(t), mu=FL.water_viscosity(t)) for t in (4, 20, 40)],
        air=[dict(t=t, p=p, rho=FL.air_density(t, p), mu=FL.air_viscosity(t), c=FL.air_sound_speed(t)) for t, p in
             [(20, 101325), (0, 101325), (40, 90000)]],
        units=[dict(v=v, frm=a, to=b, out=FL.convert(v, a, b)) for v, a, b in
               [(10, "mm/s", "in/s"), (1, "in/s", "mm/s"), (1, "g", "m/s2"), (3000, "rpm", "Hz"), (100, "N", "lbf"),
                (7.5, "kW", "hp"), (100, "C", "F"), (-40, "F", "C"), (6, "bar", "psi"), (300, "K", "C"), (1, "lbf", "N")]],
    )


SEG_PARTS = [dict(seed=11, n=4096, fs=1024, sines=[[1.0, 50, 0.0], [0.5, 120, 1.0]], noise=0.3),
             dict(seed=12, n=4096, fs=1024, sines=[[2.5, 50, 0.3], [1.2, 120, 0.2]], noise=0.7),
             dict(seed=13, n=4096, fs=1024, sines=[[1.0, 50, 0.0], [0.5, 120, 1.0]], noise=0.3, spike_p=0.01, spike_h=4.0)]


def fatigue_cases():
    rng = F.Mulberry32(42)
    rnd = [rng.random() for _ in range(5)]
    nrm = [rng.normal() for _ in range(3)]
    astm = [-2, 1, -3, 5, -1, 3, -4, 4, -2]
    sig = dict(seed=5, n=3000, fs=1000, sines=[[1.0, 37, 0.2], [0.4, 151, 0.0]], noise=0.5)
    x = make_signal(sig)
    rf = F.rainflow(x)
    sn_cases = [dict(m=5, sa_ref=200, n_ref=2e6, n_knee=1e7, m2=None), dict(m=5, sa_ref=200, n_ref=2e6, n_knee=1e7, m2=9),
                dict(m=3, sa_ref=1, n_ref=1, n_knee=None, m2=None)]
    for c in sn_cases:
        sn = F.SNCurve(c["m"], c["sa_ref"], c["n_ref"], c["n_knee"], c["m2"])
        c["sa"] = [300, 200, 150, 120, 100, 50]
        c["N"] = [None if math.isinf(sn.cycles(s)) else sn.cycles(s) for s in c["sa"]]
        c["sa_knee"] = sn.sa_knee
    ms = [dict(sa=100, sm=s, su=600, goodman=F.goodman(100, s, 600), gerber=F.gerber(100, s, 600)) for s in (0, 150, 300, -100, 590)]
    # PSD: two rectangular bands on a 1 Hz grid
    f = list(range(0, 501))
    G = [(1.0 if 40 <= v <= 60 else 0.0) + (0.2 if 200 <= v <= 260 else 0.0) for v in f]
    p = F.spectral_moments(f, G)
    co = F.dirlik_coefficients(p)
    T = 3600.0
    spec = dict(f=f, G=G, T=T, moments=p, dirlik=list(co),
                damage=[dict(m=m, n_knee=nk, m2=m2, sa_ref=10.0, n_ref=1e6,
                             nb=None if nk else F.damage_narrowband(p, F.SNCurve(m, 10.0, 1e6), T),
                             dirlik=F.damage_dirlik(p, F.SNCurve(m, 10.0, 1e6, nk, m2), T))
                        for m, nk, m2 in [(3, None, None), (5, None, None), (5, 1e7, None), (5, 1e7, 9)]],
                pdf=[dict(S=s, p=float(F.dirlik_pdf([s], p)[0])) for s in (0.5, 2.0, 5.0, 10.0)])
    herm = []
    for sk, ku in [(0, 4), (0, 6), (0.5, 5), (-0.3, 4.5), (0, 3), (0, 10)]:
        c = F.hermite_coefficients(sk, ku)
        herm.append(dict(skew=sk, kurt=ku, h=None if c is None else list(c),
                         lam={str(m): F.nongaussian_lambda(sk, ku, m) for m in (3, 5, 8)}))
    wsig = dict(seed=21, n=4096, fs=1024, sines=[[1.0, 64, 0.0]], noise=0.2)
    wf, wG = F.welch_psd(make_signal(wsig), 1024, 256)
    welch = dict(signal=wsig, nperseg=256, idx=[0, 1, 16, 17, 64, 128], G=[float(wG[i]) for i in [0, 1, 16, 17, 64, 128]],
                 moments=F.spectral_moments(wf, wG))
    series = make_series(SEG_PARTS)
    sn_rel = F.SNCurve(5)
    segs = F.segment_signal(series, 1024, 1.0, 1.5, 1.0)
    bys = F.damage_by_segments(series, 1024, sn_rel, None, segs)
    sn_st = F.SNCurve(5, 100.0, 2e6, 1e7, 9)
    bys_g = F.damage_by_segments(series, 1024, sn_st, 40.0, segs)
    forced = [F.segment_damage(series[a:b], 1024, sn_rel, None, method=mth) for (a, b) in segs[2:3] for mth in ("rainflow", "dirlik", "dirlik+lambda")]
    sd = [s["damage"] for s in bys["segments"]]
    du = [s["duration"] for s in bys["segments"]]
    rng_c = dict(damages=sd, durations=du, s=0.25, n_boot=500, seed=3, horizon=3600.0,
                 q=F.damage_range(sd, du, 0.25, 500, 3, 3600.0))
    rng_c0 = dict(damages=[1.0, 2.0, 3.0], durations=[1.0, 1.0, 2.0], s=0.0, n_boot=400, seed=9, horizon=None,
                  q=F.damage_range([1.0, 2.0, 3.0], [1.0, 1.0, 2.0], 0.0, 400, 9))
    tr = F.FatigueTracker(sn_st, gain=40.0, design_damage=0.5)
    checkpoints = []
    for k in range(0, len(series), 1500):
        s = tr.feed(series[k:k + 1500])
        checkpoints.append(dict(samples=s["samples"], damage=s["damage"], closed=s["closed"], used=s["used"], full_cycles=s["full_cycles"]))
    Hf, Hm = [10.0, 100.0, 300.0], [2.0, 5.0, 1.0]
    Gs, dropped = F.stress_psd(f, G, Hf, Hm)
    return dict(
        about="Fatigue: rainflow (ASTM E1049 four-point), S-N, mean stress, spectral moments, Dirlik, Hermite non-Gaussian "
              "correction, Welch PSD, segments, bootstrap range and live tracker. Shared by machine_elements (Python) and "
              "PlantPulse (TypeScript); agreement 1e-6 relative. Test signals come from signals_for_tests.make_signal.",
        mulberry32=dict(seed=42, random=rnd, normal=nrm),
        astm=dict(series=astm, cycles=[list(c) for c in F.rainflow(astm)],
                  totals={"3": 0.5, "4": 1.5, "6": 0.5, "8": 1.0, "9": 0.5}),
        signal=dict(spec=sig, turning_points=len(F.turning_points(x)), cycles=len(rf),
                    full=sum(1 for c in rf if c[2] == 1.0),
                    damage_m3=F.miner(rf, F.SNCurve(3)), damage_m5=F.miner(rf, F.SNCurve(5)),
                    damage_goodman=F.miner(rf, F.SNCurve(5, 100.0, 1e6), "goodman", 400.0, 50.0),
                    damage_gerber=F.miner(rf, F.SNCurve(5, 100.0, 1e6), "gerber", 400.0, 50.0)),
        sn=sn_cases, mean_stress=ms, spectral=spec, hermite=herm, welch=welch,
        segments=dict(parts=SEG_PARTS, window_s=1.0, rms_ratio=1.5, kurt_jump=1.0, bounds=[list(s) for s in segs],
                      relative=dict(m=5, total=bys["total"], label=bys["label"],
                                    parts=[dict(method=s["method"], damage=s["damage"], kurt=s["kurt"], skew=s["skew"]) for s in bys["segments"]]),
                      stress=dict(gain=40.0, sn=dict(m=5, sa_ref=100.0, n_ref=2e6, n_knee=1e7, m2=9), total=bys_g["total"], label=bys_g["label"]),
                      forced=[dict(method=r["method"], damage=r["damage"], lam=r["lam"]) for r in forced]),
        damage_range=[rng_c, rng_c0],
        tracker=dict(gain=40.0, design=0.5, chunk=1500, checkpoints=checkpoints, batch=bys_g_batch(series, sn_st)),
        transfer=dict(h_freq=Hf, h_mag=Hm, idx=[5, 50, 100, 250, 300, 400], Gs=[float(Gs[i]) for i in [5, 50, 100, 250, 300, 400]],
                      dropped=dropped),
    )


def bys_g_batch(series, sn):
    return F.miner(F.rainflow([v * 40.0 for v in series]), sn)


def clean(o):
    if isinstance(o, float):
        if math.isinf(o) or math.isnan(o):
            return None
        return o
    if isinstance(o, dict):
        return {str(k): clean(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [clean(v) for v in o]
    if hasattr(o, "item"):
        return clean(o.item())
    return o


if __name__ == "__main__":
    for name, fn in (("bearings.json", bearing_cases), ("fatigue.json", fatigue_cases)):
        txt = json.dumps(clean(fn()), indent=1, ensure_ascii=False)
        (OUT / name).write_text(txt + "\n", encoding="utf-8")
        print("wrote", OUT / name, len(txt), "bytes")
