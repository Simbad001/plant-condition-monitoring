"""cm_engine - prototype upgrade of the detect -> evaluate -> escalate chain.

Wraps any machine module of machine_guide read-only (simulate / features / detect / baseline) and adds:
sensor-validity gate, robust baseline, persistence with hysteresis, safety retest, EWMA / CUSUM trend with
time-to-alarm, diagnosis confidence, NAMUR NE 107 status, ISA-18.2 style priority and an escalation record.
Simulated data only; all limits are example values.
"""
from .engine import CMEngine
from .advisory import LADDER, NE107, AlarmRecord, priority

# Example configuration for the three demo modules (criticality and safety flags are *example* values;
# the safety features follow each module's docstring, 8.6 relief is an example choice).
CONFIG = {
    "m9_5_ups_battery": dict(machine="9.5 UPS and battery bank", criticality="A",
                             safety={"fcur", "conn", "xfer"}, process={"room overtemperature"},
                             stop={"thermal runaway"}),
    "m8_6_hydraulic_unit": dict(machine="8.6 hydraulic power unit", criticality="B",
                                safety={"relief"}, process=set(), stop=set()),
    "m7_4_crane_hoist": dict(machine="7.4 overhead crane and hoist", criticality="A",
                             safety={"stop", "rope", "hook", "over", "limit"}, process={"overload use"},
                             stop={"limit switch fault"}),
}
