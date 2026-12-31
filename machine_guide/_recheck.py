"""Re-check of all machine modules: main test set, fresh random cases (severity 0.3-1.0) and a mild sweep (0.12-0.45)."""
import sys, re, numpy as np
import os, glob
_here = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [_here] + sorted(glob.glob(os.path.join(_here, 'modules', 'family_*')))
from _fault_key import fault_key
import m1_1_centrifugal_pump as a, m1_2_pd_pump as b, m1_3_fan as c, m1_4_axial_fan as d, m1_5_centrifugal_compressor as e, m1_6_screw_compressor as f6, m1_7_recip_compressor as g7, m1_8_vacuum_pump as h8, m1_9_agitator as i9, m1_10_decanter as j10, m2_1_induction_motor as k21, m2_2_mv_motor as l22, m2_3_synchronous_motor as m23, m2_4_dc_motor as n24, m2_5_steam_turbine as o25, m2_6_gas_turbine as p26, m2_7_engine as q27, m2_8_hydraulic_motor as r28, m3_1_rolling_bearing as s31, m3_2_plain_bearing as t32, m3_3_gearbox as u33, m3_4_planetary as v34, m3_5_worm_gearbox as w35, m3_6_coupling as x36, m3_7_belt_drive as y37, m3_8_chain_drive as z38, m3_9_spindle as z39, m3_10_magnetic_bearing as z310, m4_1_shell_tube_hx as hx41, m4_2_plate_hx as hx42, m4_3_air_cooler as hx43, m4_4_cooling_tower as ct44, m4_5_boiler as bo45, m4_6_fired_heater as fh46, m5_1_pressure_vessel as pv51, m5_2_storage_tank as st52, m5_3_column_reactor as cr53, m5_4_filter_strainer as fs54, m6_1_process_piping as pp61, m6_2_control_valve as cv62, m6_3_onoff_valve as ov63, m6_4_safety_relief_valve as sr64, m6_5_steam_trap as st65, m6_6_compressed_air as ca66, m7_1_belt_conveyor as bc71, m7_2_screw_conveyor as sc72, m7_3_bucket_elevator as be73, m7_4_crane_hoist as ch74, m7_5_robot_arm as ra75, m7_5b_inspection_robot as ir75, m7_6_forklift_agv as fa76, m8_1_cnc_machine as cn81, m8_2_press as pr82, m8_3_injection_moulding as im83, m8_4_extruder as ex84, m8_5_rolls as rl85, m8_6_hydraulic_unit as hp86, m9_1_power_transformer as tr91, m9_2_switchgear as sw92, m9_3_vfd as vf93, m9_4_cables as cb94, m9_5_ups_battery as up95, m10_1_sensors as se101, m10_2_plc_dcs as pl102, m10_3_sis as si103

def base_of(feats):
    return {k: np.mean([r[k] for r in feats], axis=0) for k in feats[0]}

W1 = {"healthy": "none", "unbalance": "unbalance", "misalignment": "misalignment", "looseness": "looseness",
      "outer_race": "outer race", "inner_race": "inner race", "rolling_element": "rolling element", "cavitation": "cavitation"}
B1 = base_of([a.features(a.simulate("healthy", seed=x)[1], 25600) for x in range(5)])
W2 = {"healthy": "none", "suction_valve": "suction valve", "discharge_valve": "discharge valve",
      "packing_wear": "uniform flow loss", "cavitation": "cavitation", "knock": "knock"}
B2 = base_of([b.features(*b.simulate("healthy", seed=x)) for x in range(5)])
mods = {
 "1.1 centrifugal pump": (W1, lambda f, s, sd, pl: a.detect(a.simulate(f, s, seed=sd)[1], 25600, B1)),
 "1.2 PD pump": (W2, lambda f, s, sd, pl: b.detect(b.features(*b.simulate(f, s, pl, seed=sd)), B2), ),
}
for name, m in (("1.3 fan", c), ("1.4 axial fan", d), ("1.6 screw compressor", f6)):
    B = base_of([m.features(*m.simulate("healthy", seed=x)) for x in range(5)])
    mods[name] = (m.WANT, lambda f, s, sd, pl, m=m, B=B: m.detect(m.features(*m.simulate(f, s, seed=sd)), B))
Be = base_of([e.features(e.simulate("healthy", seed=x)) for x in range(5)])
B7 = g7.baseline()
mods["1.7 recip compressor"] = (g7.WANT, lambda f, s, sd, pl: g7.detect(g7.features(g7.simulate(f, s, pl % 2, seed=sd)), B7))
B8 = h8.baseline()
mods["1.8 vacuum pump"] = (h8.WANT, lambda f, s, sd, pl: h8.detect(h8.features(h8.simulate(f, s, seed=sd)), B8))
B9 = i9.baseline()
mods["1.9 agitator"] = (i9.WANT, lambda f, s, sd, pl: i9.detect(i9.features(i9.simulate(f, s, seed=sd)), B9))
B10 = j10.baseline()
mods["1.10 decanter centrifuge"] = (j10.WANT, lambda f, s, sd, pl: j10.detect(j10.features(j10.simulate(f, s, seed=sd)), B10))
B21 = k21.baseline()
mods["2.1 induction motor"] = (k21.WANT, lambda f, s, sd, pl: k21.detect(k21.features(k21.simulate(f, s, seed=sd)), B21))
B22 = l22.baseline()
mods["2.2 MV motor"] = (l22.WANT, lambda f, s, sd, pl: l22.detect(l22.features(l22.simulate(f, s, seed=sd)), B22))
B23 = m23.baseline()
mods["2.3 synchronous motor"] = (m23.WANT, lambda f, s, sd, pl: m23.detect(m23.features(m23.simulate(f, s, seed=sd)), B23))
B24 = n24.baseline()
mods["2.4 DC motor"] = (n24.WANT, lambda f, s, sd, pl: n24.detect(n24.features(n24.simulate(f, s, seed=sd)), B24))
B25 = o25.baseline()
mods["2.5 steam turbine"] = (o25.WANT, lambda f, s, sd, pl: o25.detect(o25.features(o25.simulate(f, s, seed=sd)), B25))
B26 = p26.baseline()
mods["2.6 gas turbine"] = (p26.WANT, lambda f, s, sd, pl: p26.detect(p26.features(p26.simulate(f, s, seed=sd)), B26))
B27 = q27.baseline()
def run27(f, s, sd, pl):
    sig = q27.simulate(f, s, seed=sd)
    r = q27.detect(q27.features(sig), B27)
    if f in ("misfire", "injector", "knock") and q27.WANT[f] in r["fault"] and not re.search(rf"cylinder {sig['k'] + 1}\b", r["fault"]):
        r["fault"] = "wrong cylinder: " + r["fault"].replace(q27.WANT[f], "X")
    return r
mods["2.7 engine"] = (q27.WANT, run27)
B28 = r28.baseline()
mods["2.8 hydraulic motor"] = (r28.WANT, lambda f, s, sd, pl: r28.detect(r28.features(r28.simulate(f, s, seed=sd)), B28))
B31 = s31.baseline()
mods["3.1 rolling bearing"] = (s31.WANT, lambda f, s, sd, pl: s31.detect(s31.features(s31.simulate(f, s, seed=sd)), B31))
B32 = t32.baseline()
mods["3.2 plain bearing"] = (t32.WANT, lambda f, s, sd, pl: t32.detect(t32.features(t32.simulate(f, s, seed=sd)), B32))
B33 = u33.baseline()
mods["3.3 gearbox"] = (u33.WANT, lambda f, s, sd, pl: u33.detect(u33.features(u33.simulate(f, s, seed=sd)), B33))
B34 = v34.baseline()
mods["3.4 planetary gearbox"] = (v34.WANT, lambda f, s, sd, pl: v34.detect(v34.features(v34.simulate(f, s, seed=sd)), B34))
B35 = w35.baseline()
mods["3.5 worm gearbox"] = (w35.WANT, lambda f, s, sd, pl: w35.detect(w35.features(w35.simulate(f, s, seed=sd)), B35))
B36 = x36.baseline()
mods["3.6 coupling"] = (x36.WANT, lambda f, s, sd, pl: x36.detect(x36.features(x36.simulate(f, s, seed=sd)), B36))
B37 = y37.baseline()
mods["3.7 belt drive"] = (y37.WANT, lambda f, s, sd, pl: y37.detect(y37.features(y37.simulate(f, s, seed=sd)), B37))
B38 = z38.baseline()
mods["3.8 chain drive"] = (z38.WANT, lambda f, s, sd, pl: z38.detect(z38.features(z38.simulate(f, s, seed=sd)), B38))
B39 = z39.baseline()
mods["3.9 spindle"] = (z39.WANT, lambda f, s, sd, pl: z39.detect(z39.features(z39.simulate(f, s, seed=sd)), B39))
B310 = z310.baseline()
mods["3.10 magnetic bearing"] = (z310.WANT, lambda f, s, sd, pl: z310.detect(z310.features(z310.simulate(f, s, seed=sd)), B310))
B41 = hx41.baseline()
mods["4.1 shell-and-tube HX"] = (hx41.WANT, lambda f, s, sd, pl: hx41.detect(hx41.features(hx41.simulate(f, s, seed=sd)), B41))
B42 = hx42.baseline()
mods["4.2 plate HX"] = (hx42.WANT, lambda f, s, sd, pl: hx42.detect(hx42.features(hx42.simulate(f, s, seed=sd)), B42))
B43 = hx43.baseline()
mods["4.3 air cooler"] = (hx43.WANT, lambda f, s, sd, pl: hx43.detect(hx43.features(hx43.simulate(f, s, seed=sd)), B43))
B44 = ct44.baseline()
mods["4.4 cooling tower"] = (ct44.WANT, lambda f, s, sd, pl: ct44.detect(ct44.features(ct44.simulate(f, s, seed=sd)), B44))
B45 = bo45.baseline()
mods["4.5 boiler"] = (bo45.WANT, lambda f, s, sd, pl: bo45.detect(bo45.features(bo45.simulate(f, s, seed=sd)), B45))
B46 = fh46.baseline()
mods["4.6 fired heater"] = (fh46.WANT, lambda f, s, sd, pl: fh46.detect(fh46.features(fh46.simulate(f, s, seed=sd)), B46))
B51 = pv51.baseline()
mods["5.1 pressure vessel"] = (pv51.WANT, lambda f, s, sd, pl: pv51.detect(pv51.features(pv51.simulate(f, s, seed=sd)), B51))
B52 = st52.baseline()
mods["5.2 storage tank"] = (st52.WANT, lambda f, s, sd, pl: st52.detect(st52.features(st52.simulate(f, s, seed=sd)), B52))
B53 = cr53.baseline()
mods["5.3 column and reactor"] = (cr53.WANT, lambda f, s, sd, pl: cr53.detect(cr53.features(cr53.simulate(f, s, seed=sd)), B53))
B54 = fs54.baseline()
mods["5.4 filter and strainer"] = (fs54.WANT, lambda f, s, sd, pl: fs54.detect(fs54.features(fs54.simulate(f, s, seed=sd)), B54))
B61 = pp61.baseline()
mods["6.1 process piping"] = (pp61.WANT, lambda f, s, sd, pl: pp61.detect(pp61.features(pp61.simulate(f, s, seed=sd)), B61))
B62 = cv62.baseline()
mods["6.2 control valve"] = (cv62.WANT, lambda f, s, sd, pl: cv62.detect(cv62.features(cv62.simulate(f, s, seed=sd)), B62))
B63 = ov63.baseline()
mods["6.3 on/off valve"] = (ov63.WANT, lambda f, s, sd, pl: ov63.detect(ov63.features(ov63.simulate(f, s, seed=sd)), B63))
B64 = sr64.baseline()
mods["6.4 safety relief valve"] = (sr64.WANT, lambda f, s, sd, pl: sr64.detect(sr64.features(sr64.simulate(f, s, seed=sd)), B64))
B65 = st65.baseline()
mods["6.5 steam trap"] = (st65.WANT, lambda f, s, sd, pl: st65.detect(st65.features(st65.simulate(f, s, seed=sd)), B65))
B66 = ca66.baseline()
mods["6.6 compressed-air network"] = (ca66.WANT, lambda f, s, sd, pl: ca66.detect(ca66.features(ca66.simulate(f, s, seed=sd)), B66))
B71 = bc71.baseline()
mods["7.1 belt conveyor"] = (bc71.WANT, lambda f, s, sd, pl: bc71.detect(bc71.features(bc71.simulate(f, s, seed=sd)), B71))
B72 = sc72.baseline()
mods["7.2 screw conveyor"] = (sc72.WANT, lambda f, s, sd, pl: sc72.detect(sc72.features(sc72.simulate(f, s, seed=sd)), B72))
B73 = be73.baseline()
mods["7.3 bucket elevator"] = (be73.WANT, lambda f, s, sd, pl: be73.detect(be73.features(be73.simulate(f, s, seed=sd)), B73))
B74 = ch74.baseline()
mods["7.4 crane and hoist"] = (ch74.WANT, lambda f, s, sd, pl: ch74.detect(ch74.features(ch74.simulate(f, s, seed=sd)), B74))
B75 = ra75.baseline()
mods["7.5a robot arm"] = (ra75.WANT, lambda f, s, sd, pl: ra75.detect(ra75.features(ra75.simulate(f, s, seed=sd)), B75))
B75b = ir75.baseline()
mods["7.5b inspection robot"] = (ir75.WANT, lambda f, s, sd, pl: ir75.detect(ir75.features(ir75.simulate(f, s, seed=sd)), B75b))
B76 = fa76.baseline()
mods["7.6 forklift and AGV"] = (fa76.WANT, lambda f, s, sd, pl: fa76.detect(fa76.features(fa76.simulate(f, s, seed=sd)), B76))
B81 = cn81.baseline()
mods["8.1 CNC machine tool"] = (cn81.WANT, lambda f, s, sd, pl: cn81.detect(cn81.features(cn81.simulate(f, s, seed=sd)), B81))
B82 = pr82.baseline()
mods["8.2 press"] = (pr82.WANT, lambda f, s, sd, pl: pr82.detect(pr82.features(pr82.simulate(f, s, seed=sd)), B82))
B83 = im83.baseline()
mods["8.3 injection moulding"] = (im83.WANT, lambda f, s, sd, pl: im83.detect(im83.features(im83.simulate(f, s, seed=sd)), B83))
B84 = ex84.baseline()
mods["8.4 extruder"] = (ex84.WANT, lambda f, s, sd, pl: ex84.detect(ex84.features(ex84.simulate(f, s, seed=sd)), B84))
B85 = rl85.baseline()
mods["8.5 paper and printing rolls"] = (rl85.WANT, lambda f, s, sd, pl: rl85.detect(rl85.features(rl85.simulate(f, s, seed=sd)), B85))
B86 = hp86.baseline()
mods["8.6 hydraulic power unit"] = (hp86.WANT, lambda f, s, sd, pl: hp86.detect(hp86.features(hp86.simulate(f, s, seed=sd)), B86))
B91 = tr91.baseline()
mods["9.1 power transformer"] = (tr91.WANT, lambda f, s, sd, pl: tr91.detect(tr91.features(tr91.simulate(f, s, seed=sd)), B91))
B92 = sw92.baseline()
mods["9.2 switchgear and breaker"] = (sw92.WANT, lambda f, s, sd, pl: sw92.detect(sw92.features(sw92.simulate(f, s, seed=sd)), B92))
B93 = vf93.baseline()
mods["9.3 variable-frequency drive"] = (vf93.WANT, lambda f, s, sd, pl: vf93.detect(vf93.features(vf93.simulate(f, s, seed=sd)), B93))
B94 = cb94.baseline()
mods["9.4 cables and busbars"] = (cb94.WANT, lambda f, s, sd, pl: cb94.detect(cb94.features(cb94.simulate(f, s, seed=sd)), B94))
B95 = up95.baseline()
mods["9.5 UPS and battery bank"] = (up95.WANT, lambda f, s, sd, pl: up95.detect(up95.features(up95.simulate(f, s, seed=sd)), B95))
B101 = se101.baseline()
mods["10.1 sensors and transmitters"] = (se101.WANT, lambda f, s, sd, pl: se101.detect(se101.features(se101.simulate(f, s, seed=sd)), B101))
B102 = pl102.baseline()
mods["10.2 PLC and DCS hardware"] = (pl102.WANT, lambda f, s, sd, pl: pl102.detect(pl102.features(pl102.simulate(f, s, seed=sd)), B102))
B103 = si103.baseline()
mods["10.3 safety instrumented system"] = (si103.WANT, lambda f, s, sd, pl: si103.detect(si103.features(si103.simulate(f, s, seed=sd)), B103))
mods["1.5 centrifugal compressor"] = (e.WANT, lambda f, s, sd, pl: e.detect(e.features(e.simulate(f, s, seed=sd)), Be))

for name in sorted(mods) if len(sys.argv) < 2 else [n for n in sorted(mods) if n.split()[0] == sys.argv[1] or (" " in sys.argv[1] and n.startswith(sys.argv[1]))]:
    want, run = mods[name]
    names = list(want)
    for label, lo, hi, n0 in (("fresh 0.3-1.0", 0.3, 1.0, 200), ("mild 0.12-0.45", 0.12, 0.45, 500)):
        rng = np.random.default_rng(7 if lo == 0.3 else 11)
        ok = green = unclear = wrong = 0
        for i in range(48):
            f = names[i % len(names)] if lo == 0.3 else names[1 + i % (len(names) - 1)]
            s = float(rng.uniform(lo, hi)); pl = int(rng.integers(0, 3))
            r = run(f, s, n0 + i, pl)
            where = (("head" if pl % 2 == 0 else "crank") + " end") if name.startswith("1.7") else f"plunger {pl + 1}"
            good = fault_key(r["fault"], want) == f and (where in r["fault"] if "valve" in f else True)
            if good: ok += 1
            elif r["fault"] == "none" and f != "healthy": green += 1
            elif "unclear" in r["fault"]: unclear += 1
            else:
                wrong += 1; print(f"   WRONG {name} {f} sev {s:.2f} {where} -> {r['fault']}")
        print(f"{name:<28} {label:<15} named {ok:>2}  still green {green:>2}  unclear {unclear}  wrong {wrong}")
