"""Advisory layer: NAMUR NE 107 status, ISA-18.2 style priority, escalation ladder and alarm record
(acknowledge, shelve, escalate when overdue, one record per machine = flood control).
Ladder roles and response times are *example* values - set them in the plant's alarm philosophy."""

NE107 = {"F": "failure", "C": "check function", "S": "out of specification", "M": "maintenance required", "N": "normal"}
NE107_ORDER = "FCSMN"            # most severe first (usual NE 107 display order)

LADDER = {   # priority -> who answers first, respond within (hours), next step
    "Urgent": dict(who="shift manager + safety officer (operator makes the machine safe at once)", hours=0.25,
                   next="emergency work order; restart only after a safety retest"),
    "High":   dict(who="CM engineer (condition-monitoring engineer)", hours=4,
                   next="maintenance planner raises a work order within 24 h"),
    "Medium": dict(who="CM engineer", hours=72, next="maintenance planner books it into the next planned stop"),
    "Low":    dict(who="CM engineer weekly review list", hours=168, next="watch the trend; no work order yet"),
}
UP = {"Low": "Medium", "Medium": "High", "High": "Urgent", "Urgent": "Urgent"}
SENSOR_WHO = "I&C technician (instrument and control) - check the sensor, see 10.1"


def worse(a, b):
    return a if NE107_ORDER.index(a) <= NE107_ORDER.index(b) else b


def priority(criticality, status, safety, time_to_alarm=None, kind="machine"):
    """Consequence x urgency (risk-based, ISO 55000 / ISA-18.2 rationalisation idea)."""
    cons = {"A": 3, "B": 2, "C": 1}[criticality] + (1 if safety else 0)
    if status == "N":
        return None, 0
    if kind == "sensor":
        urg = 2 if safety else 1
    elif kind == "trend":
        urg = 1
    elif status == "F":
        urg = 3
    elif safety or (time_to_alarm is not None and time_to_alarm <= 14):
        urg = 2
    else:
        urg = 1
    score = cons * urg
    p = "Urgent" if score >= 9 else "High" if score >= 6 else "Medium" if score >= 2 else "Low"
    return p, score


class AlarmRecord:
    """One open record per machine (consequential names are added to 'related', not raised again)."""
    _n = 0

    def __init__(self, machine, t, name, status, prio, kind, conf=None, action="", retest="", tta=None,
                 hours_per_sample=24.0):
        AlarmRecord._n += 1
        self.id = f"R{AlarmRecord._n:04d}"
        self.machine, self.kind, self.opened, self.name = machine, kind, t, name
        self.status, self.priority, self.conf = status, prio, conf
        self.action, self.retest, self.tta = action, retest, tta
        self.hps = hours_per_sample
        self.related, self.log = [], [(t, f"opened: {name}, NE 107 {status}, priority {prio}")]
        self.acked, self.shelved_until, self.closed = None, None, None
        self.due_h = t * self.hps + LADDER[prio]["hours"]

    @property
    def who(self):
        return SENSOR_WHO if self.kind == "sensor" else LADDER[self.priority]["who"]

    def update(self, t, name, status, prio, conf=None, tta=None):
        if name != self.name and name not in self.related and name not in ("none", "unclear"):
            self.related.append(name)
        if prio and prio != self.priority and list(LADDER).index(prio) < list(LADDER).index(self.priority):
            self.log.append((t, f"priority up {self.priority} -> {prio} (NE 107 {status})"))
            self.priority = prio
            self.due_h = t * self.hps + LADDER[prio]["hours"]
            self.acked = None                          # a higher priority needs a new acknowledgement
        self.status, self.conf, self.tta = status, conf, tta

    def ack(self, t, who):
        self.acked = (t, who); self.log.append((t, f"acknowledged by {who}"))

    def shelve(self, t, until_t, reason):
        self.shelved_until = until_t; self.log.append((t, f"shelved until t={until_t}: {reason}"))

    def check_overdue(self, t_hours):
        if self.closed is None and self.acked is None and t_hours > self.due_h and self.priority != "Urgent":
            old = self.priority
            self.priority = UP[old]
            self.due_h = t_hours + LADDER[self.priority]["hours"]
            self.log.append((t_hours / self.hps, f"not acknowledged in time: escalated {old} -> {self.priority}"))
            return True
        return False

    def close(self, t, why):
        self.closed = t; self.log.append((t, f"closed: {why}"))

    def as_dict(self):
        return dict(id=self.id, machine=self.machine, kind=self.kind, opened=self.opened, name=self.name,
                    status=f"{self.status} ({NE107[self.status]})", priority=self.priority, who=self.who,
                    respond_within_h=LADDER[self.priority]["hours"], next=LADDER[self.priority]["next"],
                    action=self.action, safety_retest=self.retest, confidence=self.conf,
                    time_to_alarm=self.tta, related=self.related, closed=self.closed)
