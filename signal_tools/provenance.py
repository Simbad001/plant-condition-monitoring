"""Where each input value came from, and how sure a result can be.

Every value carries a tag:
  measured      read from the machine with a sensor or gauge
  catalogue     taken from a maker's catalogue or data sheet
  user-entered  typed in by a person (from a nameplate, a drawing, memory)
  estimated     worked out by a model or a rule of thumb
A result is only as strong as its weakest input, in that order (measured strongest, estimated weakest).
Same rules as PlantPulse src/monitoring/provenance.ts.
"""
TAGS = ("measured", "catalogue", "user-entered", "estimated")     # strongest first
RANK = {t: len(TAGS) - i for i, t in enumerate(TAGS)}            # measured 4 ... estimated 1


def sourced(name, value, tag, source, date=None):
    if tag not in RANK:
        raise ValueError(f"unknown tag '{tag}' for {name}: use one of {', '.join(TAGS)}")
    if not str(source).strip():
        raise ValueError(f"{name}: say where the value came from")
    out = dict(name=name, value=value, tag=tag, source=str(source).strip())
    if date:
        out["date"] = date
    return out


def weakest_tag(tags):
    tags = list(tags)
    if not tags:
        raise ValueError("no tags")
    for t in tags:
        if t not in RANK:
            raise ValueError(f"unknown tag '{t}'")
    return min(tags, key=lambda t: RANK[t])


def derive(name, fn, inputs, source=None):
    """Result of fn(value_1, value_2, ...) with the weakest input tag. The oldest input date is kept (ISO dates sort
    as text), and 'basis' lists every input with its tag, so the summary can name the weak one."""
    if not inputs:
        raise ValueError(f"{name}: no inputs")
    tag = weakest_tag(i["tag"] for i in inputs)
    weak = next(i for i in inputs if i["tag"] == tag)
    dates = sorted(i["date"] for i in inputs if i.get("date"))
    out = dict(name=name, value=fn(*[i["value"] for i in inputs]), tag=tag,
               source=source or "worked out from " + ", ".join(i["name"] for i in inputs),
               basis=[dict(name=i["name"], tag=i["tag"]) for i in inputs], weakest=weak["name"])
    if dates:
        out["date"] = dates[0]
    return out


def summary_line(v):
    """One plain sentence, e.g. 'BPFO counts as estimated (weakest input: ball count, estimated; inputs: 2 measured,
    1 catalogue, 1 estimated)' or 'shaft speed is measured: tacho on the motor, 2026-12-29'."""
    if "basis" not in v:
        return f"{v['name']} is {v['tag']}: {v['source']}" + (f", {v['date']}" if v.get("date") else "")
    counts = [f"{sum(1 for b in v['basis'] if b['tag'] == t)} {t}" for t in TAGS
              if any(b["tag"] == t for b in v["basis"])]
    return f"{v['name']} counts as {v['tag']} (weakest input: {v['weakest']}, {v['tag']}; inputs: {', '.join(counts)})"
