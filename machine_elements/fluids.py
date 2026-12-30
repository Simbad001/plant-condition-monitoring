"""Oil viscosity against temperature, water and air properties, and a unit converter."""
import math

# ---------------------------------------------------------------- oil viscosity (Walther / ASTM D341)


def walther_constants(nu40, nu100):
    """A and B of the Walther equation  log10(log10(nu + 0.7)) = A - B log10(T),  T in kelvin, nu in mm^2/s,
    fitted through the two catalogue points at 40 C and 100 C."""
    if not (nu40 > nu100 > 0):
        raise ValueError("need nu40 > nu100 > 0")
    t1, t2 = math.log10(313.15), math.log10(373.15)
    y1, y2 = math.log10(math.log10(nu40 + 0.7)), math.log10(math.log10(nu100 + 0.7))
    B = (y1 - y2) / (t2 - t1)
    return y1 + B * t1, B


def oil_viscosity(nu40, nu100, temp_c):
    """Kinematic viscosity (mm^2/s) at temp_c. Good above about 2 mm^2/s and between the pour point and
    about 150 C; the plain 0.7 offset of ASTM D341 is used (no low-viscosity correction terms)."""
    A, B = walther_constants(nu40, nu100)
    return 10 ** (10 ** (A - B * math.log10(temp_c + 273.15))) - 0.7


def oil_temperature_for(nu40, nu100, nu_target):
    """Temperature (C) at which the oil has viscosity nu_target (inverse of oil_viscosity)."""
    A, B = walther_constants(nu40, nu100)
    return 10 ** ((A - math.log10(math.log10(nu_target + 0.7))) / B) - 273.15


# ISO 3448 viscosity grades: mid-point viscosity at 40 C, limits +-10 % (VERIFY)
ISO_VG = [2, 3, 5, 7, 10, 15, 22, 32, 46, 68, 100, 150, 220, 320, 460, 680, 1000, 1500, 2200, 3200]


def vg_limits(grade):
    if grade not in ISO_VG:
        raise ValueError("not an ISO VG grade")
    return 0.9 * grade, 1.1 * grade


# ---------------------------------------------------------------- water and air


def water_density(temp_c):
    """Air-free water at 1 atm, kg/m^3, 0..40 C (Tanaka et al. 2001, Metrologia 38:301)."""
    a1, a2, a3, a4, a5 = -3.983035, 301.797, 522528.9, 69.34881, 999.974950
    t = temp_c
    return a5 * (1 - (t + a1) ** 2 * (t + a2) / (a3 * (t + a4)))


def water_viscosity(temp_c):
    """Dynamic viscosity of water, Pa s, 0..100 C, about 2.5 % (Vogel form, mu = A 10^(B/(T - C)),
    A = 2.414e-5 Pa s, B = 247.8 K, C = 140 K)."""
    return 2.414e-5 * 10 ** (247.8 / (temp_c + 273.15 - 140))


R_AIR = 287.05    # J/(kg K), dry air


def air_density(temp_c, pressure_pa=101325.0):
    """Dry air as an ideal gas, kg/m^3."""
    return pressure_pa / (R_AIR * (temp_c + 273.15))


def air_viscosity(temp_c):
    """Dynamic viscosity of air, Pa s (Sutherland: mu0 = 1.716e-5 at 273.15 K, S = 110.4 K)."""
    T = temp_c + 273.15
    return 1.716e-5 * (T / 273.15) ** 1.5 * (273.15 + 110.4) / (T + 110.4)


def air_sound_speed(temp_c):
    """Speed of sound in dry air, m/s, c = sqrt(1.4 R T)."""
    return math.sqrt(1.4 * R_AIR * (temp_c + 273.15))


# ---------------------------------------------------------------- unit converter
G0 = 9.80665                 # m/s^2, standard gravity
INCH = 0.0254                # m
LBF = 4.4482216152605        # N
HP = 745.69987158227022      # W, mechanical horsepower
PSI = 6894.757293168361      # Pa
BAR = 1e5                    # Pa

_LINEAR = {
    ("mm/s", "in/s"): 1 / 25.4, ("g", "m/s2"): G0, ("rpm", "Hz"): 1 / 60, ("N", "lbf"): 1 / LBF,
    ("kW", "hp"): 1000 / HP, ("bar", "psi"): BAR / PSI, ("mm", "in"): 1 / 25.4, ("kN", "lbf"): 1000 / LBF,
    ("Nm", "lbf ft"): 1 / (LBF * 0.3048), ("cSt", "mm2/s"): 1.0, ("MPa", "psi"): 1e6 / PSI,
}
UNITS = sorted({u for pair in _LINEAR for u in pair} | {"C", "F", "K"})


def convert(value, frm, to):
    """convert(10, 'mm/s', 'in/s'); temperatures 'C', 'F', 'K'."""
    if frm == to:
        return float(value)
    temps = {"C": lambda c: c, "F": lambda f: (f - 32) * 5 / 9, "K": lambda k: k - 273.15}
    if frm in temps and to in temps:
        c = temps[frm](value)
        return {"C": c, "F": c * 9 / 5 + 32, "K": c + 273.15}[to]
    if (frm, to) in _LINEAR:
        return value * _LINEAR[(frm, to)]
    if (to, frm) in _LINEAR:
        return value / _LINEAR[(to, frm)]
    raise ValueError(f"no conversion {frm} -> {to}")
