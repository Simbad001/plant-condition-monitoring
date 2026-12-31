"""Machine 3.10 - Magnetic bearings and bearingless drives (example base: a turbo compressor on active magnetic
bearings (AMB), two radial bearings and one axial bearing, 12 000 rpm, 50 kg rotor share per radial bearing,
touchdown (backup) bearing radial clearance Cmin 250 um; no specific make assumed).

The bearing measures the machine itself: every AMB controller already has X/Y position probes at each radial
bearing, a Z probe at the axial bearing, and the commanded and measured coil currents. This module uses only what
the controller gives (plus its event log and its own built-in tests); no extra probes are added.

Two layers, both built on our earlier research sketch of an AMB loop:
  1. Signal level (one radial plane X/Y plus the axial bearing Z, logged at 10 kHz for 2 s): a lumped rotor, the
     linearised AMB force F = ki*i + ks*x (ki = force per ampere, ks = negative position stiffness), a PID position
     controller with a filtered D-term, power amplifiers with a current limit, differential position probes with a
     probe-pair sum, and touchdown-bearing contact at Cmin (stiffness and damping, no friction: dry backward whip on
     the backup bearing is NOT modelled). Changes against the research sketch: a small random static side load
     (process scatter, own random stream), a misalignment case (static side load plus a 2x force) and a coil fault
     (fewer effective turns in the Y coil, so less force per ampere).
  2. Controller trend and log values (own random stream, healthy scatter = alert / 4, the family rule):
       td     touchdown events in the controller event log (count; a healthy AMB logs none)
       clr    backup-bearing clearance growth in the controller's standstill clearance check (%)
       ups    UPS / ride-through test shortfall: hold-up time missing against the required time (%)
       flags  intermittent channel fault flags per day (sensor or coil cable, connector)
       rcoil  coil resistance change estimated by the amplifier from voltage and current (%)
       t_amp  amplifier heatsink temperature rise at the same load (K)
       t_coil coil temperature rise at the same current (K)
       cool   cooling flow drop (cooling gas or air through the bearings) (%)
       iz_st  axial static current change at the same speed and load (A) - thermal growth / axial drift
       sens   peak of the sensitivity function from the built-in sine-sweep test, rise against commissioning (%);
              computed from the same loop model (PID + amplifier + rotor), so a weaker loop shows here before it
              shows in running data. This is the ISO 14839-3 measurement (zone limits not verified, V-MB-2).
Faults: unbalance, misalignment (static side load), rub, sensor offset, sensor noise, sensor dead, cable or connector,
amplifier fault (current does not follow command), coil fault, amplifier overheating, coil overheating, cooling loss,
controller instability (incl. loss of stability margin), process surge, touchdown events, backup bearing wear,
UPS ride-through (power loss), thermal growth.
Not modelled (guide text only): rotor crack (research level), liquid or slug ingestion, base motion, self-sensing.

Orbit zones: Dmax/Cmin (largest shaft displacement over the touchdown clearance) A < 0.3, B 0.3-0.4, C 0.4-0.5,
D >= 0.5, quoted from an open paper that cites ISO 14839-2 (verify, V-MB-1). Health reaches 0.7 (yellow) at 0.4.
Order: standstill safety tests first (UPS, backup clearance), then the instrument (sensor, cable, amplifier, coil:
when it is broken the readings cannot be trusted), then the control loop, process and rotor, then the slow trends.
Safety-related alerts (not raised to hide scatter; near-alert retest note where a value can be re-measured):
UPS ride-through, backup bearing wear, cable or connector, touchdown events (any event in running), controller
instability, orbit zone C/D.
All machine values are *example* values. Simbad has no rules here.

HONEST NOTE: the simulator and the detector share the same author and assumptions. The score proves the code and the
rule order; it says nothing about field performance. No open AMB fault dataset could be downloaded.

Run:  python -I m3_10_magnetic_bearing.py      (needs numpy; about 1 min)
"""
import math
from functools import lru_cache
import numpy as np

CFG = dict(rpm=12000, m=50.0, mz=100.0, ki=200.0, ks=1.0e6, kiz=400.0, ksz=1.0e6,
           Kp=1.5e4, Ki=3.0e5, Kd=30.0, Kpz=7.5e3, Kiz=1.5e5, Kdz=30.0,
           Imax=8.0, cmin=250e-6, cmin_ax=250e-6, e0=2.0e-6, R=0.05, thrust=1000.0)
# Why these EXAMPLE numbers (checked twice):
#  ki*Kp - ks = 200*1.5e4 - 1e6 = 2.0e6 N/m net bearing stiffness; with 50 kg the rigid suspension mode is
#  sqrt(2e6/50) = 200 rad/s = 31.8 Hz, well below 1x = 12 000/60 = 200 Hz (the rotor runs above it).
#  ki*Kd = 6000 N s/m damping -> damping ratio 6000 / (2*sqrt(2e6*50)) = 0.30.
#  e0 = 2 um residual eccentricity = balance grade G2.5 at 200 Hz (2.5 mm/s / 1257 rad/s = 2.0 um).
#  Cmin = 250 um touchdown radial clearance (the 0.25 mm gap of a published motor-compressor example).
#  Static gravity current = m*g/ki = 50*9.81/200 = 2.45 A in the Y axis.
FS = 10000      # Hz, controller log rate (1x = 200 Hz, 5x = 1 kHz, HF noise band 2-4.5 kHz)
T = 2.0         # s recorded
T_SETTLE = 0.3  # s simulated first and thrown away
SIDE_SD = 15.0  # N, day-to-day static side load scatter (process) -> 15/200 = 0.075 A static current scatter

FAULTS = ["healthy", "unbalance", "misalignment", "rub", "sensor_offset", "sensor_noise", "sensor_dead",
          "cable_connector", "amplifier", "coil_fault", "amp_overheat", "coil_overheat", "cooling_loss",
          "instability", "surge", "touchdown", "backup_wear", "ups_fault", "thermal_growth"]
DYNAMIC = ("unbalance", "misalignment", "rub", "sensor_offset", "sensor_noise", "sensor_dead", "amplifier",
           "coil_fault", "instability", "surge")      # faults that change the 10 kHz signals
# Trend alerts (example): alert = 4 x the assumed healthy scatter (family rule); scatter = alert / 4
ALERT = dict(clr=20.0, ups=10.0, flags=2.0, rcoil=3.0, t_amp=4.0, t_coil=6.0, cool=10.0, iz_st=0.2, sens=12.0)
STATIC_ALERT = 0.3      # A static coil current shift with the rotor centred = 4 x 0.075 A scatter
ZONE_ALERT = 0.4        # Dmax/Cmin, zone B/C (V-MB-1)
SENS_SD = 0.03          # repeatability of the built-in sensitivity test (3 %, example)


# ---------------------------------------------------------------- signal level
def _loop_params(fault, sev):
    kd_fac = 1 - 1.05 * sev if fault == "instability" else 1.0     # sev 0.3: damping ratio 0.30 -> 0.21
    amp_gain = 1 - 0.5 * sev if fault == "amplifier" else 1.0      # current delivered per current commanded
    ki_fac = 1 - 0.25 * sev if fault == "coil_fault" else 1.0      # force per ampere of the Y coil (shorted turns)
    return kd_fac, amp_gain, ki_fac


def simulate_wave(fault="healthy", sev=1.0, seed=1, c=CFG):
    """Logged controller signals (position in um, current in A) at FS for T seconds."""
    rng = np.random.default_rng(seed)
    n_set = int(T_SETTLE * FS)
    N = int(T * FS) + n_set
    dt = 1.0 / FS
    w = 2 * np.pi * c["rpm"] / 60
    ph = rng.uniform(0, 2 * np.pi)
    m, mz, ki, ks, kiz, ksz = c["m"], c["mz"], c["ki"], c["ks"], c["kiz"], c["ksz"]
    Kp, Ki, Kd = c["Kp"], c["Ki"], c["Kd"]
    Kpz, Kiz, Kdz = c["Kpz"], c["Kiz"], c["Kdz"]
    cmin, cax, Imax = c["cmin"], c["cmin_ax"], c["Imax"]
    g = 9.81
    fturb = rng.standard_normal((N, 3)) * np.array([15.0, 15.0, 30.0])     # process / turbulence force, N
    pnoise = rng.standard_normal((N, 3)) * 0.1e-6                          # probe noise, m
    anoise = rng.standard_normal((N, 3)) * 0.01                            # amplifier current ripple, A
    fnoise = rng.standard_normal(N)                                        # extra draws for the sensor noise fault
    rs = np.random.default_rng(seed + 2_000_000)                           # own stream: older draws unchanged
    side_x, side_y = rs.normal(0, SIDE_SD, 2)
    e = c["e0"]
    kd_fac, amp_gain, ki_fac = _loop_params(fault, sev)
    imax = Imax * (1 - 0.4 * sev) if fault == "amplifier" else Imax
    wall = None
    surge_r = surge_z = 0.0
    turb_fac = 1.0
    f2x = 0.0
    if fault == "unbalance":
        e = c["e0"] + 8e-6 * sev                         # sev 1: 10 um (about G12.5)
    elif fault == "rub":
        e = 6e-6                                          # rub is usually secondary to raised vibration
        wall = 6e-6 * (1 - 0.5 * sev)                     # seal surface below the rotor: sev 0.3 -> 5.1 um, 1 -> 3 um
    elif fault == "surge":
        surge_r, surge_z = 250.0 * sev, 1500.0 * sev      # N radial / axial swing at the surge frequency
        turb_fac = 1 + 3 * sev
    elif fault == "misalignment":
        side_x += 300.0 * sev                             # N static pull of a misaligned coupling (sev 0.3: 90 N = 0.45 A)
        f2x = 40.0 * sev                                  # N rotating at 2x
    f_surge = 2.0                                         # Hz EXAMPLE surge cycle (set by system volume)
    off = 40e-6 * sev if fault == "sensor_offset" else 0.0
    sn = 5e-6 * sev if fault == "sensor_noise" else 0.0
    tau = 1 / (2 * np.pi * 1000.0)                        # D-term low-pass, 1 kHz
    a_d = dt / (tau + dt)
    x = y = z = 0.0
    vx = vy = vz = 0.0
    Ix = 0.0
    Iy = -(m * g / (ki * ki_fac)) / Ki                    # integral preset to carry the weight
    Iz = -(c["thrust"] / kiz) / Kiz                       # and the steady process thrust (pushes -z)
    dfx = dfy = dfz = 0.0
    sx_p = sy_p = sz_p = 0.0
    FT, PN, AN, FN = fturb.tolist(), pnoise.tolist(), anoise.tolist(), fnoise.tolist()
    rows = []
    for k in range(N):
        t = k * dt
        fturb_k = FT[k]; pnoise_k = PN[k]; anoise_k = AN[k]; fn_k = FN[k]
        sx = x + pnoise_k[0] + off + sn * fn_k            # sensor faults are on the X probe pair only
        sy = y + pnoise_k[1]
        sz = z + pnoise_k[2]
        sx_ctrl = sx
        if fault == "sensor_dead":
            sx_ctrl = x + pnoise_k[0]                     # controller switched to the redundant X probe (assumed)
        dfx += a_d * ((sx_ctrl - sx_p) / dt - dfx); sx_p = sx_ctrl
        dfy += a_d * ((sy - sy_p) / dt - dfy); sy_p = sy
        dfz += a_d * ((sz - sz_p) / dt - dfz); sz_p = sz
        Ix += sx_ctrl * dt; Iy += sy * dt; Iz += sz * dt
        icx = -(Kp * sx_ctrl + Ki * Ix + Kd * kd_fac * dfx)
        icy = -(Kp * sy + Ki * Iy + Kd * kd_fac * dfy)
        icz = -(Kpz * sz + Kiz * Iz + Kdz * dfz)
        iax = min(max(amp_gain * icx + anoise_k[0], -imax), imax)
        iay = min(max(amp_gain * icy + anoise_k[1], -imax), imax)
        iaz = min(max(icz + anoise_k[2], -Imax), Imax)
        fx = ki * iax + ks * x + m * e * w * w * math.cos(w * t + ph) + turb_fac * fturb_k[0] + side_x
        fy = ki * ki_fac * iay + ks * y - m * g + m * e * w * w * math.sin(w * t + ph) + turb_fac * fturb_k[1] + side_y
        fz = kiz * iaz + ksz * z - c["thrust"] + turb_fac * fturb_k[2]
        if f2x:
            fx += f2x * math.cos(2 * (w * t + ph)); fy += f2x * math.sin(2 * (w * t + ph))
        if surge_r:
            s = 1 - 2 * ((t * f_surge) % 1.0)              # saw-tooth: flow builds up, then breaks down
            fy += surge_r * s
            fz += surge_z * math.copysign(1.0, s)          # thrust reverses each half cycle
        if wall is not None and y < -wall:                 # seal rub below the rotor
            fn = 5e7 * (-wall - y)
            fy += fn
            fx -= 0.2 * fn                                 # friction opposes the surface speed w*R (+x at bottom)
        r = math.hypot(x, y)
        if r > cmin:                                       # touchdown bearing contact
            vr = (vx * x + vy * y) / r
            fn = max(1e8 * (r - cmin) + 2.8e4 * vr, 0.0)   # contact stiffness + damping (about 20 % critical)
            fx -= fn * x / r; fy -= fn * y / r
            vt = (-vx * y + vy * x) / r                    # tangential contact damping stands in for backup drag
            fx -= 2.8e4 * vt * (-y / r); fy -= 2.8e4 * vt * (x / r)
        if abs(z) > cax:
            fz -= max(1e8 * (abs(z) - cax) + 4e4 * vz * math.copysign(1.0, z), 0.0) * math.copysign(1.0, z)
        vx += fx / m * dt; vy += fy / m * dt; vz += fz / mz * dt
        x += vx * dt; y += vy * dt; z += vz * dt
        xm = sx
        sumx = pnoise_k[0] * 0.3 + off + sn * fn_k        # probe-pair sum: blind to rotor motion, sees probe faults
        if fault == "sensor_dead":
            xm = 0.005e-6 * fn_k; sumx = 0.005e-6 * fn_k   # channel output stuck at zero
        rows.append((xm, sy, sz, sumx, pnoise_k[1] * 0.3, icx, icy, icz, iax, iay, iaz))
    out = np.array(rows)[n_set:]
    um = 1e6
    return dict(fs=FS, rpm=c["rpm"], x=out[:, 0] * um, y=out[:, 1] * um, z=out[:, 2] * um,
                sum_x=out[:, 3] * um, sum_y=out[:, 4] * um,
                ix_cmd=out[:, 5], iy_cmd=out[:, 6], iz_cmd=out[:, 7], ix=out[:, 8], iy=out[:, 9], iz=out[:, 10])


def _band_rms(v, fs, lo, hi):
    V = np.fft.rfft(v - v.mean())
    f = np.fft.rfftfreq(v.size, 1 / fs)
    V[(f < lo) | (f > hi)] = 0
    return float(np.sqrt(np.mean(np.fft.irfft(V, v.size) ** 2)))


def touchdown_events(x, y, cmin_um, fs, thr=0.9, gap_s=0.05):
    """Separate excursions of the measured orbit radius above thr*Cmin (gap >= gap_s between events)."""
    over = np.hypot(x, y) >= thr * cmin_um
    n, last = 0, -10 ** 9
    for i in np.flatnonzero(over):
        if i - last > gap_s * fs:
            n += 1
        last = i
    return n


def wave_features(sig, c=CFG):
    fs = sig["fs"]; f1 = sig["rpm"] / 60
    x, y = sig["x"], sig["y"]
    zc = (x - x.mean()) + 1j * (y - y.mean())             # full spectrum: + forward, - backward whirl
    n = zc.size
    Z = np.fft.fftshift(np.fft.fft(zc * np.hanning(n))) * 2 / n
    fq = np.fft.fftshift(np.fft.fftfreq(n, 1 / fs))
    A = np.abs(Z)

    def at(f0, tol=1.0):
        mk = np.abs(fq - f0) <= tol
        return float(A[mk].max()) if mk.any() else 0.0
    d1x = at(f1); rev1x = at(-f1); d2x = at(2 * f1) + at(-2 * f1)
    harm = sum(at(k * f1) + at(-k * f1) for k in range(2, 6))
    sub = at(0.5 * f1) + at(-0.5 * f1) + at(f1 / 3) + at(-f1 / 3)
    Ap = A.copy()
    mask = (np.abs(fq) < 10) | (np.abs(fq) > 1500)
    for k in range(1, 8):
        for d in (k * f1, k * f1 / 2, k * f1 / 3):
            mask |= np.abs(np.abs(fq) - d) < 3
    Ap[mask] = 0
    i_ns = int(np.argmax(Ap)); nsync = float(Ap[i_ns]); f_ns = float(fq[i_ns])
    q = n // 4
    if abs(f_ns) > 0:
        b1 = _band_rms(x[:q], fs, abs(f_ns) - 5, abs(f_ns) + 5)
        b2 = _band_rms(x[-q:], fs, abs(f_ns) - 5, abs(f_ns) + 5)
        growth = b2 / max(b1, 1e-9)
    else:
        growth = 1.0
    ix, iy, iz = sig["ix"], sig["iy"], sig["iz"]
    trk = []
    for i_m, i_c in ((ix, sig["ix_cmd"]), (iy, sig["iy_cmd"])):
        ok_ = np.abs(i_c) < 0.95 * c["Imax"]               # clipping at the nominal limit is a symptom, not the fault
        trk.append(float(np.mean(np.abs(i_m - i_c)[ok_])) if ok_.mean() > 0.5 else 0.0)
    imax_seen = max(np.abs(ix).max(), np.abs(iy).max())
    clip = float(np.mean((np.abs(ix) >= 0.999 * imax_seen) | (np.abs(iy) >= 0.999 * imax_seen)))
    return dict(
        d1x=d1x, rev1x=rev1x, d2x=d2x, harm=harm, sub=sub, nsync=nsync, f_ns=f_ns, growth=growth,
        lf_i=_band_rms(iy, fs, 0.5, 10) + _band_rms(iz, fs, 0.5, 10),
        lf_z=_band_rms(sig["z"], fs, 0.5, 10),
        hf_x=_band_rms(x, fs, 2000, 4500), hf_i=_band_rms(ix, fs, 2000, 4500),
        std_x=float(np.std(x)), std_ix=float(np.std(ix)),
        sum_mean=float(np.mean(sig["sum_x"])), sum_std=float(np.std(sig["sum_x"])),
        ix_mean=float(ix.mean()), iy_mean=float(iy.mean()),
        track=max(trk), clip=clip,
        dmax=float(np.hypot(x, y).max()),
        td_orbit=touchdown_events(x, y, c["cmin"] * 1e6, fs),
    )


@lru_cache(maxsize=4096)
def _dyn(fault, sev, seed):
    """Waveform features, cached: the trend faults reuse the healthy waveform of the same seed."""
    return tuple(sorted(wave_features(simulate_wave(fault, sev, seed)).items()))


def sens_peak(kd_fac=1.0, amp_gain=1.0, ki_fac=1.0, c=CFG):
    """Peak of the sensitivity function |S| = |1/(1+L)| of the radial loop (PID with filtered D, amplifier gain,
    rotor mass on the negative magnet stiffness, one sample of delay). What the built-in sine sweep measures."""
    w = np.logspace(0, 4.5, 4000) * 2 * np.pi
    s = 1j * w
    tau = 1 / (2 * np.pi * 1000.0)
    C = c["Kp"] + c["Ki"] / s + c["Kd"] * kd_fac * s / (tau * s + 1)
    L = amp_gain * ki_fac * c["ki"] * C * np.exp(-s / FS) / (c["m"] * s ** 2 - c["ks"])
    return float(np.max(np.abs(1 / (1 + L))))


S0 = sens_peak()        # healthy loop: about 3.57 (11 dB) at about 32 Hz


# ---------------------------------------------------------------- simulate / features / detect (module pattern)
def simulate(fault="healthy", sev=1.0, seed=0):
    """Returns the controller's features: waveform analysis of a 2 s snapshot + trend and log values."""
    dyn = dict(_dyn(fault if fault in DYNAMIC else "healthy", float(sev) if fault in DYNAMIC else 1.0, int(seed)))
    rng = np.random.default_rng(seed + 3_000_000)          # trend values: own stream, fixed draw order
    is_ = lambda f: fault == f
    sd = {k: a / 4 for k, a in ALERT.items()}
    clr = rng.normal(0, sd["clr"]) + (60 * sev if is_("backup_wear") else 0)
    ups = rng.normal(0, sd["ups"]) + (60 * sev if is_("ups_fault") else 0)
    flags = abs(rng.normal(0, sd["flags"])) + (10 * sev if is_("cable_connector") else 0)
    rcoil = rng.normal(0, sd["rcoil"]) - (12 * sev if is_("coil_fault") else 0)
    t_amp = rng.normal(0, sd["t_amp"]) + (15 * sev if is_("amp_overheat") else 4 * sev if is_("cooling_loss") else 0)
    t_coil = rng.normal(0, sd["t_coil"]) + (25 * sev if is_("coil_overheat") else 10 * sev if is_("cooling_loss")
                                             else 5 * sev if is_("coil_fault") else 0)
    cool = rng.normal(0, sd["cool"]) + (40 * sev if is_("cooling_loss") else 0)
    iz_st = rng.normal(0, sd["iz_st"]) + (0.8 * sev if is_("thermal_growth") else 0)
    kd, ag, kf = _loop_params(fault, sev)
    sens = 100 * (sens_peak(kd, ag, kf) * (1 + rng.normal(0, SENS_SD)) / S0 - 1)
    n_td = max(1, round(6 * sev)) if is_("touchdown") else 0  # sev 0.3: 2 events, 1.0: 6 events
    td = dyn["td_orbit"] + n_td
    return dict(dyn, clr=clr, ups=ups, flags=flags, rcoil=rcoil, t_amp=t_amp, t_coil=t_coil, cool=cool,
                iz_st=iz_st, sens=sens, td=td)


def features(sig):
    return dict(sig)


def zone(dmax_um, cmin_um):
    """Orbit zone from Dmax/Cmin. Boundaries 0.3/0.4/0.5 quoted from an open paper - verify (V-MB-1)."""
    r = dmax_um / cmin_um
    return ("A" if r < 0.3 else "B" if r < 0.4 else "C" if r < 0.5 else "D"), round(r, 3)


def detect(ft, base, c=CFG):
    ratio = {k: ft[k] / max(base[k], 1e-9) for k in ("d1x", "harm", "sub", "nsync", "lf_i", "lf_z", "hf_x", "hf_i")}
    h = {k: float(np.clip(1 - (ratio[k] - 1) / 3, 0, 1)) for k in ratio}   # 0.7 at x1.9, 0 at x4 (EXAMPLE)
    zn, zr = zone(ft["dmax"], c["cmin"] * 1e6)
    h["zone"] = float(np.clip(1 - 0.3 * (zr - 0.3) / (ZONE_ALERT - 0.3), 0, 1))   # 1 up to 0.3, 0.7 at 0.4 (B/C)
    ch = {k: ft[k] - base[k] for k in ALERT}
    for k, a in ALERT.items():
        v = abs(ch[k]) if k in ("rcoil", "iz_st") else ch[k]
        h[k] = float(np.clip(1 - 0.3 * v / a, 0, 1))
    dstat = math.hypot(ft["ix_mean"] - base["ix_mean"], ft["iy_mean"] - base["iy_mean"])
    h["static"] = float(np.clip(1 - 0.3 * dstat / STATIC_ALERT, 0, 1))
    n_td = int(ft["td"])
    h["td"] = 1.0 if n_td == 0 else float(np.clip(0.7 - 0.1 * n_td, 0, 1))  # any touchdown in running is yellow
    # instrument checks (absolute, their healthy values are near zero)
    sum_shift = abs(ft["sum_mean"] - base["sum_mean"])
    s_dead = ft["std_x"] < 0.05 * base["std_x"] and ft["std_ix"] > 0.3 * base["std_ix"]
    s_off = sum_shift > max(5.0, 6 * base["sum_mean_sd"])            # um; EXAMPLE 5 um
    s_noise = ft["sum_std"] > 3 * base["sum_std"]
    amp = ft["track"] > max(0.1, 5 * base["track"])                   # A mean |measured - commanded|; EXAMPLE 0.1 A
    health = min(h.values())
    if s_dead or s_off or s_noise or amp:
        health = min(health, 0.5)
    g = lambda k: h[k]
    near = lambda k, what: f" (near the alert: {what} at once to confirm)" if ch[k] < 1.5 * ALERT[k] else ""
    tdn = f"; {n_td} touchdown events logged - backup bearing life used" if n_td else ""
    zt = f"; orbit zone {zn} (Dmax/Cmin {zr})" + (" - stop and find the cause" if zn == "D" else "") if zn in "CD" else ""
    fault = "none"
    if health < 0.7:
        if g("ups") < 0.7:
            fault = (f"UPS ride-through short (hold-up test {ch['ups']:.0f} % below the required time): battery or "
                     f"DC-link capacitors - on a power loss the rotor may drop at speed onto the backup bearings"
                     + near("ups", "repeat the ride-through test"))
        elif g("clr") < 0.7:
            fault = (f"backup bearing wear (standstill clearance check {ch['clr']:+.0f} % over commissioning): plan "
                     f"backup bearing exchange - a worn set may not survive the next drop"
                     + near("clr", "repeat the clearance check"))
        elif s_dead:
            fault = "sensor dead: X channel flat while coil currents still move (cable, probe or electronics)" + tdn
        elif s_noise:
            fault = "sensor noise: probe-pair sum noisy, rotor 1x unchanged (probe, cable screen, earthing)" + tdn
        elif s_off:
            fault = f"sensor offset/drift: probe-pair sum moved {sum_shift:.0f} um (the rotor really sits off-centre)" + tdn
        elif g("flags") < 0.7:
            fault = (f"cable or connector fault (intermittent channel fault flags {ch['flags']:+.1f} per day): check plugs, "
                     f"screens and strain relief of sensor and coil cables - an open coil cable can drop the rotor"
                     + near("flags", "read the fault counter again after one day"))
        elif amp:
            fault = "amplifier fault: coil current does not follow the command" + \
                    (" and hits its limit" if ft["clip"] > 0.01 else "") + tdn + zt
        elif g("rcoil") < 0.7:
            fault = (f"coil fault (coil resistance {ch['rcoil']:+.1f} %, coil {ch['t_coil']:+.1f} K): shorted turns or "
                     f"insulation damage - measure insulation resistance, plan coil repair")
        elif ft["growth"] > 3 and ratio["nsync"] > 3:
            fault = f"controller instability: growing non-synchronous oscillation at {abs(ft['f_ns']):.0f} Hz" + tdn + zt
        elif ratio["lf_z"] > 3 and ratio["lf_i"] > 3:
            fault = "process surge: low-frequency axial and radial load swings (below 10 Hz)" + tdn + zt
        elif ratio["nsync"] > 10 and ft["nsync"] > ft["d1x"]:
            # added in the research sketch AFTER a first self-check run (so that score was optimistic): a saturated oscillation shows no
            # growth inside the record; a self-excited non-synchronous line stronger than 1x is the sign
            fault = f"controller instability: non-synchronous oscillation at {abs(ft['f_ns']):.0f} Hz stronger than 1x" + tdn + zt
        elif (ratio["harm"] > 2.5 or ratio["sub"] > 2.5) and \
                ft["rev1x"] / max(ft["d1x"], 1e-9) > max(0.1, 3 * base["rev1x"] / max(base["d1x"], 1e-9)):
            fault = "rub: 1x harmonics/sub-harmonics with backward whirl" + tdn + zt
        elif n_td:
            fault = (f"touchdown events: {n_td} in the log with no cause in the orbit snapshot - check the event log "
                     f"(speed at each event, power dips, process upsets) and the drop count against the maker allowance")
        elif g("cool") < 0.7:
            fault = (f"cooling loss (bearing cooling flow {ch['cool']:.0f} % down, coil {ch['t_coil']:+.1f} K, amplifier "
                     f"{ch['t_amp']:+.1f} K): check cooling gas or air path, filter and fan")
        elif g("t_coil") < 0.7:
            fault = (f"coil overheating (coil {ch['t_coil']:+.1f} K at the same current, cooling normal): insulation "
                     f"ageing - check the bias current setting, plan an insulation test")
        elif g("t_amp") < 0.7:
            fault = (f"amplifier overheating (heatsink {ch['t_amp']:+.1f} K at the same load): clean the cabinet filter "
                     f"and fan, check the cabinet temperature")
        elif g("static") < 0.7:
            fault = (f"misalignment or side load (static coil current moved {dstat:.2f} A with the rotor centred, "
                     f"2x x{ft['d2x'] / max(base['d2x'], 1e-9):.1f}): check coupling alignment and pipe forces")
        elif g("iz_st") < 0.7:
            fault = (f"thermal growth or axial drift (axial static current {ch['iz_st']:+.2f} A at the same speed and "
                     f"load): check warm-up, axial sensor target and thrust balance")
        elif ratio["d1x"] > 1.9:
            fault = "unbalance" + zt
        elif ratio["nsync"] > 1.9 or g("sens") < 0.7:
            fault = (f"controller instability (stability margin down: sensitivity peak {ch['sens']:+.0f} % in the "
                     f"built-in test, non-synchronous peak x{ratio['nsync']:.1f}): check controller settings, "
                     f"repeat the sine-sweep test")
        else:
            fault = "unclear: analyst review" + zt
    return dict(health=round(health, 2), fault=fault, zone=zn, d_over_cmin=zr, touchdowns=n_td,
                worst=min(h, key=h.get))


def baseline(n=5):
    runs = [features(simulate("healthy", seed=100 + s)) for s in range(n)]
    b = {k: float(np.mean([r[k] for r in runs])) for k in runs[0]}
    b["sum_mean_sd"] = float(np.std([r["sum_mean"] for r in runs]))
    return b


WANT = {"healthy": "none", "unbalance": "unbalance", "misalignment": "misalignment", "rub": "rub",
        "sensor_offset": "sensor offset", "sensor_noise": "sensor noise", "sensor_dead": "sensor dead",
        "cable_connector": "cable or connector", "amplifier": "amplifier fault", "coil_fault": "coil fault",
        "amp_overheat": "amplifier overheating", "coil_overheat": "coil overheating", "cooling_loss": "cooling loss",
        "instability": "controller instability", "surge": "surge", "touchdown": "touchdown events",
        "backup_wear": "backup bearing wear", "ups_fault": "UPS ride-through", "thermal_growth": "thermal growth"}

if __name__ == "__main__":
    import os, sys
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
    from _fault_key import fault_key
    base = baseline()
    print(f"healthy sensitivity peak of the loop model: {S0:.2f} ({20 * math.log10(S0):.1f} dB)")
    cases = [("healthy", 1)] + [(f, s) for f in FAULTS[1:] for s in (0.3, 1.0)]
    ok = miss = 0; hok = False   # named faults (scored by fault key), mild faults missed, healthy case clean
    print(f"{'true condition':<16}{'sev':>4}  {'health':>6} {'zone':>4} {'D/Cmin':>7} {'TD':>3}  {'worst':<7} detected")
    for f, s in cases:
        r = detect(features(simulate(f, s, seed=99)), base)
        print(f"{f:<16}{s:>4}  {r['health']:>6} {r['zone']:>4} {r['d_over_cmin']:>7} {r['touchdowns']:>3}  {r['worst']:<7} {r['fault']}")
        good = fault_key(r["fault"], WANT) == f
        if f == "healthy":
            hok = r["fault"] == "none"
        else:
            ok += good; miss += (not good) and s < 0.5 and r["fault"] == "none"
    print(f"\nnamed {ok} of {len(cases) - 1} faults; {miss} mild faults still rated healthy; healthy case {'rated healthy' if hok else 'FALSE ALARM'}")
    print("Simulator and detector share author and assumptions: this checks the code, not field performance.")
