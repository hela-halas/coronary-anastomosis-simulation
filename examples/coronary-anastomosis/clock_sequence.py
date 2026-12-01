"""Correspondence and timing for the clockwise stitch demonstration."""

import numpy as np

HOURS = (12, *range(1, 12))
START = 37
STEP = 11
PULL = 8
FRAMES = START + 12 * STEP + 31
VISIBLE = 0.1


def locations(rim):
    """Return matching rim indices clockwise in a top view with proximal up."""
    x, y = rim[:, :2].T
    u = -(x - (x.max() + x.min()) / 2) / (np.ptp(x) / 2)
    v = y / np.abs(y).max()
    angle = np.arctan2(v, u)
    desired = np.arange(12) * np.pi / 6
    difference = np.angle(np.exp(1j * (angle[:, None] - desired)))
    anchors = np.abs(difference).argmin(axis=0)
    groups = np.abs(difference).argmin(axis=1)
    return anchors, groups


def starts(groups):
    return START + STEP * groups


def activation(frame, groups, omitted):
    # The illustrative needle passes first, then the matching constraint pulls.
    t = np.clip((frame - starts(groups) - 2) / PULL, 0, 1)
    return t * t * (3 - 2 * t) * ~omitted
