"""Recorded geometry and feedback shared by the desktop viewers."""

import json

import numpy as np

from geometry import build, graft_center, graft_tangent

LABELS = ("Reference", "Case A", "Case B", "Case C")
PRESETS = ("nominal", "mismatch", "gap", "narrowing")
PHASES = ("Prepared", "Aligned", "Anchored", "Closing")
DEFECTS = ("Select finding", "Aligned, open joint", "Opening mismatch", "Residual seam gap",
           "Lumen narrowing")
ANSWERS = (
    (1, 1, "The rims align and the completed seam has an open lumen."),
    (2, 1, "The opening is shorter than the graft mouth. Compare the heel and toe before closure."),
    (3, 2, "The near side has a residual gap after the other regions close."),
    (4, 3, "The graft lumen narrows near the seam despite an externally closed join. The inward load is staged."),
)
LOCATIONS = ("Select location", "Heel and toe", "Near-side seam", "Graft lumen near junction")


class Recording:
    def __init__(self, root, preset):
        with np.load(root / f"{preset}.npz") as archive:
            self.frames = archive["frames"]
            self.active = archive["active"]
            self.fps = int(archive["fps"])
            self.phases = archive["phases"]
            self.faces = [archive["target_faces"], archive["graft_faces"]]
            self.rims = archive["target_rim"], archive["graft_rim"]
            self.regions = archive["regions"]
            if "target_stitch_support" in archive:
                self.target_stitch_support = archive["target_stitch_support"]
                self.graft_stitch_support = archive["graft_stitch_support"]
            else:
                target, graft, _ = build(mismatch=preset == "mismatch", lifted_lip=preset == "gap")
                self.target_stitch_support = target.stitch_support
                self.graft_stitch_support = graft.stitch_support + len(target.points)
        self.stitch_indices = stitch_samples(self.frames[0, self.rims[0]])
        self.report = json.loads((root / f"{preset}.json").read_text()) if (
            root / f"{preset}.json").exists() else {}
        # This mask only affects USD render faces. Solver geometry and stored
        # section measurements remain unchanged.
        self.cutaway = []
        for faces, rim in zip(self.faces, self.rims):
            points = self.frames[0, faces].mean(axis=1)
            center = self.frames[0, rim].mean(axis=0)
            self.cutaway.append(faces[(points[:, 1] >= -0.06) |
                                      (np.abs(points[:, 0] - center[0]) > 6)])


def unit(vectors):
    return vectors / np.maximum(np.linalg.norm(vectors, axis=-1, keepdims=True), 1e-9)


def stitch_samples(rim):
    """Select evenly spaced visible stitches, including both anchor points."""
    heel, toe = int(np.argmin(rim[:, 0])), int(np.argmax(rim[:, 0]))
    indices = np.arange(len(rim))
    cycle = np.roll(indices, -heel)
    split = int(np.flatnonzero(cycle == toe)[0])
    samples = []
    for arc in (cycle[:split + 1], np.r_[cycle[split:], heel]):
        distances = np.r_[0, np.cumsum(np.linalg.norm(np.diff(rim[arc], axis=0), axis=1))]
        nearest = np.abs(distances[:, None] - np.linspace(0, distances[-1], 10)).argmin(axis=0)
        samples.extend(arc[nearest])
    return np.unique(samples)


def render_stitches(recording, frame):
    """Place each illustrated stitch across the seam using two moving wall anchors."""
    points = recording.frames[frame]
    indices = recording.stitch_indices
    indices = indices[recording.active[frame, indices] > 0.1]
    if not len(indices):
        return []
    rim = points[recording.rims[0]]
    a_rim = rim[indices]
    a_out = points[recording.target_stitch_support[indices]]
    b_rim, b_out = points[recording.graft_stitch_support[:, indices]]
    tangent = unit(rim[(indices + 1) % len(rim)] - rim[indices - 1])
    target_normal = unit(np.column_stack([np.zeros(len(indices)), a_rim[:, 1:]]))
    collar_tangent = unit(b_out - b_rim)
    graft_normal = unit(np.cross(tangent, collar_tangent))
    graft_outward = b_rim - points[recording.rims[1][indices]]
    sign = np.where(np.sum(graft_normal * graft_outward, axis=1) < 0, -1, 1)
    graft_normal *= sign[:, None]

    target_bite = a_rim + 0.64 * (a_out - a_rim) + 0.038 * target_normal
    graft_bite = b_rim + 0.62 * (b_out - b_rim) + 0.04 * graft_normal
    # Lift the bridge just enough to follow the outer shoulder of the lip.
    crown = 0.45 * a_rim + 0.55 * b_rim + 0.24 * unit(target_normal + graft_normal)
    bridge = np.stack([target_bite, 0.48 * target_bite + 0.52 * crown,
                       crown, 0.52 * crown + 0.48 * graft_bite, graft_bite], axis=1)
    knot = target_bite + 0.04 * target_normal
    tails = np.stack([knot - 0.085 * tangent + 0.03 * target_normal,
                      knot, knot + 0.085 * tangent + 0.04 * target_normal], axis=1)
    return [*bridge, *tails]

def feedback(recording, case, finding, region):
    expected_finding, expected_region, explanation = ANSWERS[case]
    correct = (finding, region) == (expected_finding, expected_region)
    labels = ("Sampled section area: {:.2f} mm²", "Opening mismatch: {:.2f} mm",
              "Near-side gap: {:.2f} mm", "Sampled section area: {:.2f} mm²")
    keys = ("lumen_min_mm2", "opening_axial_mismatch_mm", "near_side_gap_mm", "lumen_min_mm2")
    report = recording.report
    value = report.get("feedback_measurement") if case != 1 else None
    if value is None:
        value = report.get(keys[case])
    metric = labels[case].format(value) if value is not None else ""
    prefix = "Correct. " if correct else "Compare the highlighted region. "
    frame = int(report.get("feedback_frame", len(recording.frames) - 1))
    return f"{prefix}{explanation}\n{metric}", frame


def marks(recording, case, frame, revealed, guided):
    points = recording.frames[frame]
    a, b = (points[rim] for rim in recording.rims)
    stitches = render_stitches(recording, frame)
    guides = []
    if guided:
        center = graft_center(0) + [0, -2.1, 0]
        x = np.array([1, 0, 0])
        angle = np.linspace(0, np.pi / 4, 16)
        arc = center + 1.25 * np.column_stack((-np.cos(angle), np.zeros_like(angle), np.sin(angle)))
        upper = graft_center(18) + [0, 0, 1.7]
        guides = [
            np.array([center, center - 4 * x]),
            np.array([center, center - 4 * graft_tangent(0)]),
            arc,
            np.array([upper - x, upper + 3 * x]),
            np.array([[-8, 0, 2.1], [-4, 0, 2.1]]),
        ]
    highlight = []
    if revealed:
        if case in (1, 2):
            mask = recording.regions < 2 if case == 1 else recording.regions == 2
            highlight = np.stack([a[mask], b[mask]], axis=1)
        else:
            location = recording.report.get("lumen_min_location")
            if location:
                if location["branch"] == "graft":
                    center = graft_center(location["station_mm"])
                    normal = graft_tangent(location["station_mm"])
                else:
                    center = np.array([location["station_mm"], 0, 0])
                    normal = np.array([1, 0, 0])
                u = np.array([0, 1, 0])
                v = np.cross(normal, u)
                angle = np.linspace(0, 2 * np.pi, 41)
                highlight = [center + 1.85 * (np.cos(angle)[:, None] * u + np.sin(angle)[:, None] * v)]
    return stitches, guides, highlight
