r"""Reference bytes for the NFC condition record, made by edge.py itself (28 Dec 2026).

Prints JSON: for each fixed case the condition dict (as edge.py builds it in EdgeNode._tag_update), the condition
record text, the NDEF message bytes and the whole tag image (NfcTag.image) in hex. run_live_tests.js builds the same
records with modules/mqtt-live.js and compares byte for byte. edge.py is only imported, never changed.

Run: python -I ndef_cond_check.py
"""
import json
import sys
from pathlib import Path

EDGE = Path(__file__).resolve().parents[3] / "edge_monitoring"
sys.path.insert(0, str(EDGE))
import edge  # noqa: E402


def cond_from(msg, ref):
    """The same expression as EdgeNode._tag_update (ref = dict(features=..., date=...) or None)."""
    return dict(t=msg["time"], s=msg["status"], h=msg["health"], f=msg["fault"][:120], b=msg["band"],
                rd=ref["date"] if ref else None, ref=ref["features"] if ref else None, m=msg["chapter"])


def message(point, status, health, fault, ref_date="2027-01-04T00:00", band="normal", chapter="3.3 gearbox", time="2027-01-04T05:00"):
    return dict(id=point, machine=point[:-2], chapter=chapter, area="A", box=point[:-2] + "-B1", seq=6, time=time, band=band,
                status=status, health=health, fault=fault, ref_date=ref_date, source="edge",
                topic=f"plant/A/{point[:-2]}/{point}/condition", raw=None)


GEAR_REF = {"rms": 0.1234, "kurtosis": 3.012, "crest": 4.5, "mesh_amp": 1.0, "sideband_x": 27.2, "tiny": 1e-05,
            "small": 0.0001, "big": 1e16, "large": 123456.0, "neg": -0.5, "negzero": -0.0, "third": 0.1 + 0.2,
            "fm4": 2.718e-07, "e15": 1e15}
CASES = [
    ("ok with reference", "GB103P1", message("GB103P1", "ok", 0.93, "healthy"), dict(features=GEAR_REF, date="2027-01-04T00:00")),
    ("health exactly 1.0", "PU101P1", message("PU101P1", "ok", 1.0, "healthy", chapter="1.1 centrifugal pump"), dict(features={"a": 2.0, "b": 0.0}, date="2027-01-04T00:00")),
    ("sensor fault, no health, no reference", "MO102P1", message("MO102P1", "sensor_fault", None, "sensor fault: signal is flat (broken cable or lost sensor supply)", ref_date=None, chapter="2.1 induction motor"), None),
    ("non-ASCII fault text", "TR105P1", message("TR105P1", "alert", 0.41, "Öl-Temperatur 92 °C über Grenze – prüfen ✓ \U0001F525 \"quoted\" back\\slash\ttab", chapter="9.1 power transformer"), dict(features={"oil_temp_C": 61.5}, date="2027-01-04T00:00")),
    ("fault longer than 120 characters (cut by _tag_update)", "CV104P1", message("CV104P1", "alert", 0.05, "x" * 100 + "ä" * 40 + "tail", chapter="7.1 belt conveyor"), dict(features={"v": 1.5}, date="2027-01-04T00:00")),
    ("no_reference band", "GB103P1", message("GB103P1", "no_reference", None, "no normal reference for band 'high': record one before judging", ref_date=None, band="high"), None),
    ("long record (payload over 255 bytes, TLV over 254)", "GB103P1", message("GB103P1", "alert", 0.13, "pitting / distributed flank damage on the pinion (input) (sideband energy x27.2)"),
     dict(features={f"feature_{i:02d}": 0.001 * (i + 1) * 3.7 for i in range(16)}, date="2027-01-04T00:00")),
]

out = []
for name, point, msg, ref in CASES:
    cond = cond_from(msg, ref)
    tag = edge.NfcTag(point)
    img = tag.image(cond)
    texts = [f"URN:PCM:{point}", edge.COND_PREFIX + json.dumps(cond, sort_keys=True, separators=(",", ":"))]
    ndef = b"".join(edge._text_record(t, i == 0, i == len(texts) - 1) for i, t in enumerate(texts))
    assert ndef in img
    back = edge.NfcTag.read(img + bytes(16))
    out.append(dict(name=name, point=point, msg=msg, ref=ref["features"] if ref else None, cond=cond, cond_text=texts[1],
                    ndef_hex=ndef.hex(), image_hex=img.hex(), read_back=[back[0], back[1] == cond],
                    id_only_hex=edge.NfcTag(point).image(None).hex()))
print(json.dumps(out, sort_keys=True, ensure_ascii=True))
