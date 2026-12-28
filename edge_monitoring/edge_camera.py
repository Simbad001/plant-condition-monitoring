r"""Cameras for edge monitoring (28 Dec 2026).

Step 3 of the camera plan: a fixed thermal camera judged by boxes drawn on its image.
  ThermalAdapter  the same interface as a machine-guide Adapter (feats / judge / reference / reference_from), so an
                  ordinary EdgeNode runs it: reference per band, sensor check, condition message, outbox, NFC tag.
                  Feature per box = hottest pixel in the box minus the background temperature (the "rise").
                  Judging = how much hotter than its own normal rise each box runs.
  CameraNode      an EdgeNode that also keeps a masked snapshot on the box when it raises an alert. Only the boxes are
                  kept in the snapshot: everything outside them is set to the background value, so a person walking past
                  is never stored or sent. The message names the snapshot; the picture itself is fetched on request.
  thermal_frame   a synthetic 80 x 60 thermal image of a motor (body, drive-end bearing, cable lug in the terminal box)
                  with background, noise and an optional warm person outside the boxes.

Step 1 (photo on a route reading) lives in edge.py: PortableMeter.reading(..., photo=...) and Server.receive.

Limits: synthetic images; the alert limits below are planning values, not a standard, and still to be checked;
emissivity is taken as correct (shiny metal reads too cold).
"""
import hashlib

import numpy as np

from edge import EdgeNode, r4

H, W = 60, 80                       # a small radiometric core (80 x 60 pixels)

# box -> (x0, y0, x1, y1), pixel corners, end exclusive. "background" is a patch of wall: its median is the reference
# temperature, so a hot afternoon lifts every reading together and does not look like a fault.
BOXES = {
    "background": (2, 48, 14, 58),
    "motor body": (20, 24, 48, 42),
    "drive-end bearing": (52, 26, 64, 38),
    "cable lug": (26, 10, 36, 20),
}
ALERT_K = {"motor body": 10.0, "drive-end bearing": 10.0, "cable lug": 10.0}    # K above the normal rise: health 0.7
ABS_MAX_C = {"drive-end bearing": 90.0, "cable lug": 90.0}                    # absolute limit, whatever the rise


def _spot(x0, y0, sigma):
    yy, xx = np.mgrid[0:H, 0:W]
    return np.exp(-((xx - x0) ** 2 + (yy - y0) ** 2) / (2 * sigma ** 2))


def thermal_frame(ambient=20.0, bearing_extra=0.0, lug_extra=0.0, person=False, seed=0, noise=0.3):
    """Temperatures in deg C. Healthy motor: body about 18 K over ambient, bearing 6 K over the body, lug 4 K over it.
    bearing_extra / lug_extra = extra heating from a fault, in K."""
    rng = np.random.default_rng(seed)
    img = np.full((H, W), float(ambient))
    x0, y0, x1, y1 = BOXES["motor body"]
    img[y0:y1, x0:x1] += 18.0 + np.linspace(0, 2.0, x1 - x0)[None, :]         # warmer towards the drive end
    img += (24.0 + bearing_extra) * _spot(58, 32, 2.5)                          # bearing housing
    img += (22.0 + lug_extra) * _spot(31, 15, 1.5)                              # cable lug
    if person:
        img += 14.0 * (_spot(70, 10, 5.0) > 0.25)                               # someone walking past, outside every box
    img += rng.normal(0, noise, img.shape)
    return {"image": img}


def _box(img, name):
    x0, y0, x1, y1 = BOXES[name]
    return img[y0:y1, x0:x1]


class ThermalAdapter:
    """Thermal camera behind the machine-adapter interface."""

    def __init__(self, label="thermal camera", boxes=BOXES, alert_k=ALERT_K, abs_max=ABS_MAX_C):
        self.label = label
        self.boxes, self.alert_k, self.abs_max = boxes, alert_k, abs_max

    def raw(self, fault="healthy", sev=1.0, seed=0):
        extra = {"healthy": {}, "bearing": {"bearing_extra": 25.0 * sev}, "lug": {"lug_extra": 25.0 * sev}}[fault]
        return thermal_frame(seed=seed, **extra)

    def feats(self, raw):
        img = raw["image"]
        bg = float(np.median(_box(img, "background")))
        f = {name: float(np.max(_box(img, name))) - bg for name in self.boxes if name != "background"}
        f["background"] = bg
        return f

    def judge(self, raw, ref):
        f = self.feats(raw)
        worst, worst_h = "normal", 1.0
        for name, k in self.alert_k.items():
            excess = f[name] - ref[name]
            h = min(1.0, max(0.0, 1.0 - 0.3 * excess / k))
            text = f"{name} running {excess:.1f} K hotter than its normal rise"
            peak = f[name] + f["background"]
            if name in self.abs_max and peak > self.abs_max[name] and h > 0.5:
                h, text = 0.5, f"{name} at {peak:.0f} deg C, above its absolute limit of {self.abs_max[name]:.0f}"
            if h < worst_h:
                worst, worst_h = text, h
        if worst_h >= 0.7:
            worst = "normal"
        return dict(health=worst_h, fault=worst)

    def reference(self, seeds):
        return self.reference_from([self.raw("healthy", 1.0, seed=s) for s in seeds])

    def reference_from(self, raws):
        runs = [self.feats(r) for r in raws]
        return {k: r4(np.mean([x[k] for x in runs])) for k in runs[0] if k != "background"}


def masked_snapshot(img, boxes=BOXES, margin=2):
    """8-bit picture of the boxes only (0.5 K per step from the background value); everything else is blanked."""
    bg = float(np.median(_box(img, "background")))
    keep = np.zeros(img.shape, bool)
    for name, (x0, y0, x1, y1) in boxes.items():
        if name != "background":
            keep[max(0, y0 - margin):y1 + margin, max(0, x0 - margin):x1 + margin] = True
    pic = np.where(keep, img, bg)
    q = np.clip(np.round((pic - bg) / 0.5), 0, 255).astype(np.uint8)
    return q, keep


class CameraNode(EdgeNode):
    """Thermal camera box. Same message as every edge box, plus 'snapshot' (a name, never the picture) on an alert."""

    def __init__(self, label_id, area, keep_snapshots=50, **kw):
        super().__init__(label_id, "thermal camera", None, area, adapter=ThermalAdapter(), **kw)
        self.snapshots = {}             # name -> dict(pixels=uint8 array, sha256, bytes)
        self.keep_snapshots = keep_snapshots

    def measure(self, raw, band, t):
        msg = super().measure(raw, band, t)
        if msg is None:
            return None
        if msg["status"] == "alert":
            q, _ = masked_snapshot(raw["image"])
            name = f"{self.point}-{msg['seq']:06d}.thm"
            self.snapshots[name] = dict(pixels=q, sha256=hashlib.sha256(q.tobytes()).hexdigest()[:16], bytes=int(q.nbytes))
            while len(self.snapshots) > self.keep_snapshots:
                self.snapshots.pop(next(iter(self.snapshots)))
            msg["snapshot"] = name
            msg["raw"] = "masked snapshot kept on box, send on request"
        return msg

    def fetch_snapshot(self, name):
        """What the server gets when someone opens the alert: the masked 8-bit picture."""
        return self.snapshots.get(name)
