"""Evidence file per case: what was measured, what it was compared with, what was decided and why, with a sha256 that
anyone can recompute later to show the file was not changed.

Canonical JSON (what the sha256 is taken over), the same as RFC 8785 for the values used here:
- object keys sorted by UTF-16 code units, no spaces, no line breaks
- numbers written as JavaScript writes them (1.0 -> 1, 1e-7 -> 1e-7, 1e21 -> 1e+21); NaN and infinity refused
- strings escaped as JSON.stringify does (only quote, backslash and control characters); text kept as UTF-8
The sha256 field itself is left out before hashing. PlantPulse src/monitoring/evidence.ts gives the same hash.
"""
import hashlib
import html
import json
import math
import re
from decimal import Decimal

FORMAT = "condition-evidence"
VERSION = 1
_HEX64 = re.compile(r"^[0-9a-f]{64}$")


def es_number(x):
    """A float as JavaScript's Number.prototype.toString writes it (ECMA-262 Number::toString)."""
    x = float(x)
    if not math.isfinite(x):
        raise ValueError("NaN or infinity cannot go into the evidence file")
    if x == 0:
        return "0"
    if x < 0:
        return "-" + es_number(-x)
    t = Decimal(repr(x)).normalize().as_tuple()            # shortest round-trip digits, as JavaScript picks them
    s = "".join(map(str, t.digits))
    k = len(s)
    n = t.exponent + k                                     # value = 0.s x 10^n
    if k <= n <= 21:
        return s + "0" * (n - k)
    if 0 < n <= 21:
        return s[:n] + "." + s[n:]
    if -6 < n <= 0:
        return "0." + "0" * (-n) + s
    e = n - 1
    return (s[0] + ("." + s[1:] if k > 1 else "")) + "e" + ("+" if e >= 0 else "-") + str(abs(e))


def canonical(v):
    if v is None:
        return "null"
    if v is True:
        return "true"
    if v is False:
        return "false"
    if isinstance(v, int):
        if abs(v) > 2 ** 53:
            raise ValueError("whole number too large to be read back the same in JavaScript")
        return es_number(v)
    if isinstance(v, float):
        return es_number(v)
    if isinstance(v, str):
        return json.dumps(v, ensure_ascii=False)
    if isinstance(v, (list, tuple)):
        return "[" + ",".join(canonical(i) for i in v) + "]"
    if isinstance(v, dict):
        for k in v:
            if not isinstance(k, str):
                raise ValueError("object keys must be text")
        keys = sorted(v, key=lambda k: k.encode("utf-16-be", "surrogatepass"))
        return "{" + ",".join(json.dumps(k, ensure_ascii=False) + ":" + canonical(v[k]) for k in keys) + "}"
    raise ValueError(f"cannot put a {type(v).__name__} into the evidence file")


def sha256_hex(data):
    if isinstance(data, str):
        data = data.encode("utf-8")
    return hashlib.sha256(data).hexdigest()


def photo_entry(name, data):
    return dict(name=name, sha256=sha256_hex(data))


def build_evidence(case_id, machine, created_at, decision, readings=(), baseline=None, point=None, marks=None,
                   thresholds=None, provenance=(), edge_messages=(), photos=(), change_db=None):
    """Puts one case together. If a baseline and at least one reading are given, the last reading is compared with the
    baseline (baseline.compare) and the comparison is stored too, so the file shows the numbers behind the decision."""
    from baseline import compare, DEFAULT_CHANGE_DB
    if not str(case_id).strip() or not str(machine).strip():
        raise ValueError("case id and machine are needed")
    if not isinstance(decision, dict) or not decision.get("status"):
        raise ValueError("decision needs at least a status")
    for m in edge_messages:
        s = m.get("seq")
        if not (isinstance(s, int) and not isinstance(s, bool) and s >= 1) or not m.get("machine") or not m.get("point"):
            raise ValueError("each edge message needs machine, point and seq (a whole number from 1)")
    for p in photos:
        if not p.get("name") or not _HEX64.match(str(p.get("sha256", ""))):
            raise ValueError("each photo needs a name and a sha256 of 64 lower-case hex digits")
    ev = dict(format=FORMAT, version=VERSION, case_id=str(case_id), machine=str(machine), created_at=created_at,
              decision=dict(decision), readings=list(readings), thresholds=dict(thresholds or {}),
              provenance=list(provenance), edge_messages=[dict(m) for m in edge_messages], photos=[dict(p) for p in photos])
    if point:
        ev["point"] = point
    if marks is not None:
        ev["marks"] = list(marks)
    if baseline is not None:
        ev["baseline"] = baseline
        if readings:
            cd = change_db if change_db is not None else ev["thresholds"].get("change_db", DEFAULT_CHANGE_DB)
            ev["comparison"] = compare(baseline, list(readings)[-1], cd)
    canonical(ev)                                          # refuse NaN, odd types etc. now, not at sealing time
    return ev


def seal(ev):
    body = {k: v for k, v in ev.items() if k != "sha256"}
    return dict(body, sha256=sha256_hex(canonical(body)))


def verify(ev):
    body = {k: v for k, v in ev.items() if k != "sha256"}
    actual = sha256_hex(canonical(body))
    return dict(ok=ev.get("sha256") == actual, stored=ev.get("sha256"), actual=actual)


# ---------------------------------------------------------------- printable report
def _n(v, d=4):
    if v is None:
        return "-"
    if isinstance(v, bool):
        return "yes" if v else "no"
    if isinstance(v, (int, float)):
        return es_number(float(f"{v:.{d}g}"))
    return str(v)


def _md(s):
    return html.escape(str(s), quote=False).replace("|", "\\|").replace("\n", " ")


def report_lines(ev):
    """The report as (kind, text) lines, shared by the Markdown and the PDF writer. kind: h1, h2, p, row, head."""
    L = []
    d = ev["decision"]
    L.append(("h1", f"Evidence for case {ev['case_id']}"))
    L.append(("p", f"Machine {ev['machine']}" + (f", point {ev['point']}" if ev.get("point") else "") + f". File made {ev['created_at']}."))
    L.append(("h2", "Decision"))
    L.append(("p", f"Status: {d.get('status')}. " + (f"Diagnosis: {d['diagnosis']}. " if d.get("diagnosis") else "")
              + (f"Decided by {d['decided_by']}. " if d.get("decided_by") else "") + (d.get("note") or "")))
    if ev.get("thresholds"):
        L.append(("h2", "Thresholds used"))
        L.append(("head", ["name", "value"]))
        for k in sorted(ev["thresholds"]):
            L.append(("row", [k, _n(ev["thresholds"][k])]))
    c = ev.get("comparison")
    if c:
        L.append(("h2", "Latest reading against the baseline"))
        L.append(("p", "ratio = reading / baseline. dB = 20 log10(ratio): +6 dB means the level has doubled, -6 dB halved. "
                       f"A band counts as changed at {_n(c['change_db'])} dB or more either way. {c['summary']}."))
        L.append(("head", ["band", "baseline RMS", "reading RMS", "ratio", "dB", "changed"]))
        for r in c["rows"]:
            L.append(("row", [r["name"], _n(r["baseline"]), _n(r["now"]), _n(r["ratio"]), _n(r["db"], 3), _n(r["changed"])]))
    if ev.get("readings"):
        L.append(("h2", "Readings"))
        L.append(("p", "RMS = root mean square, the steady level of the signal. Crest = peak / RMS (about 1.4 for a pure "
                       "tone, higher with impacts). Kurtosis = 3 for random noise, higher when short impacts appear."))
        L.append(("head", ["label", "taken at", "overall RMS", "crest", "kurtosis"]))
        for r in ev["readings"]:
            L.append(("row", [r.get("label", ""), r.get("taken_at", ""), _n(r.get("overall_rms")), _n(r.get("crest")), _n(r.get("kurtosis"))]))
    if ev.get("marks"):
        L.append(("h2", "Fault frequencies checked"))
        L.append(("p", "For each frequency the highest spectrum line within the search band was taken. ratio = that line / the "
                       "median of the nearby lines (the noise floor); matched means the ratio reached the limit."))
        L.append(("head", ["name", "expected Hz", "found Hz", "amplitude", "ratio to floor", "matched"]))
        for m in ev["marks"]:
            L.append(("row", [m["name"], _n(m["hz"]), _n(m.get("found_hz")), _n(m.get("amplitude")), _n(m.get("ratio"), 3), _n(m.get("matched"))]))
    if ev.get("provenance"):
        from provenance import summary_line
        L.append(("h2", "Where the inputs came from"))
        for p in ev["provenance"]:
            L.append(("p", summary_line(p)))
    if ev.get("edge_messages"):
        L.append(("h2", "Edge box messages"))
        L.append(("head", ["machine", "point", "seq", "time"]))
        for m in ev["edge_messages"]:
            L.append(("row", [m["machine"], m["point"], str(m["seq"]), m.get("time", "")]))
    if ev.get("photos"):
        L.append(("h2", "Photos"))
        L.append(("head", ["name", "sha256"]))
        for p in ev["photos"]:
            L.append(("row", [p["name"], p["sha256"]]))
    L.append(("h2", "Check this file"))
    L.append(("p", "sha256 of the canonical JSON of the evidence file without its sha256 field: " + str(ev.get("sha256", "(not sealed)"))
              + ". Recompute it with signal_tools/evidence.py verify() or PlantPulse verifyEvidence(); a different value means the file was changed."))
    return L


def report_markdown(ev):
    out = []
    for kind, t in report_lines(ev):
        if kind == "h1":
            out += [f"# {_md(t)}", ""]
        elif kind == "h2":
            out += ["", f"## {_md(t)}", ""]
        elif kind == "p":
            out += [_md(t), ""]
        elif kind == "head":
            out += ["| " + " | ".join(_md(c) for c in t) + " |", "|" + "---|" * len(t)]
        else:
            out.append("| " + " | ".join(_md(c) for c in t) + " |")
    return "\n".join(out).rstrip() + "\n"


def report_pdf(ev, path):
    """PDF through matplotlib (installed here; reportlab is not). Plain text pages, A4, monospace tables."""
    import textwrap
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.backends.backend_pdf import PdfPages

    rows = []
    for kind, t in report_lines(ev):
        if kind in ("head", "row"):
            rows.append(("mono", "  ".join(str(c)[:22].ljust(14) for c in t)))
        elif kind == "h1":
            rows += [("h1", t), ("p", "")]
        elif kind == "h2":
            rows += [("p", ""), ("h2", t)]
        else:
            rows += [("p", w) for w in (textwrap.wrap(t, 95) or [""])]
    per_page = 58
    with PdfPages(path, metadata={"Title": f"Evidence {ev['case_id']}", "CreationDate": None}) as pdf:
        for start in range(0, len(rows), per_page):
            fig = plt.figure(figsize=(8.27, 11.69))
            y = 0.96
            for kind, t in rows[start:start + per_page]:
                size, weight, family = {"h1": (14, "bold", "sans-serif"), "h2": (11, "bold", "sans-serif"),
                                        "mono": (7, "normal", "monospace")}.get(kind, (8.5, "normal", "sans-serif"))
                fig.text(0.06, y, t, fontsize=size, fontweight=weight, family=family, va="top", parse_math=False)
                y -= 0.016
            pdf.savefig(fig)
            plt.close(fig)
    return path
