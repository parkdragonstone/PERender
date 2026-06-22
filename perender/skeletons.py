"""Keypoint-set (skeleton) definitions.

Each :class:`KeypointSet` describes one pose format: the per-joint names,
the bones (edges) to draw, a distinct colour per joint, and the left/right
joint pairs used by the "swap left/right" tools (split into upper-limb and
lower-limb groups).
"""
from __future__ import annotations

import colorsys
from dataclasses import dataclass, field


def distinct_colors(n: int) -> list[tuple[int, int, int]]:
    """Return *n* visually distinct RGB colours by spreading the hue wheel."""
    colors: list[tuple[int, int, int]] = []
    for i in range(n):
        hue = (i * 0.61803398875) % 1.0  # golden-ratio hop -> well separated hues
        sat = 0.65 + 0.35 * ((i % 3) / 2.0)
        val = 1.0 - 0.25 * ((i % 2))
        r, g, b = colorsys.hsv_to_rgb(hue, sat, val)
        colors.append((int(r * 255), int(g * 255), int(b * 255)))
    return colors


@dataclass(frozen=True)
class KeypointSet:
    key: str
    label: str
    names: list[str]
    edges: list[tuple[int, int]]
    upper_pairs: list[tuple[int, int]]  # left/right arm (+hand) joint pairs
    lower_pairs: list[tuple[int, int]]  # left/right leg (+foot) joint pairs
    colors: list[tuple[int, int, int]] = field(default_factory=list)

    @property
    def count(self) -> int:
        return len(self.names)

    def color(self, idx: int) -> tuple[int, int, int]:
        if idx < len(self.colors):
            return self.colors[idx]
        return (255, 255, 255)


def _finalize(ks: KeypointSet) -> KeypointSet:
    if not ks.colors:
        object.__setattr__(ks, "colors", distinct_colors(len(ks.names)))
    return ks


# --------------------------------------------------------------------------
# Halpe 26
# --------------------------------------------------------------------------
HALPE26_NAMES = [
    "Nose", "LEye", "REye", "LEar", "REar",            # 0-4
    "LShoulder", "RShoulder", "LElbow", "RElbow",       # 5-8
    "LWrist", "RWrist", "LHip", "RHip",                 # 9-12
    "LKnee", "RKnee", "LAnkle", "RAnkle",               # 13-16
    "Head", "Neck", "Hip",                              # 17-19
    "LBigToe", "RBigToe", "LSmallToe", "RSmallToe",     # 20-23
    "LHeel", "RHeel",                                   # 24-25
]
HALPE26_EDGES = [
    (0, 1), (0, 2), (1, 3), (2, 4),
    (17, 18), (18, 19), (5, 18), (6, 18),
    (5, 7), (7, 9), (6, 8), (8, 10),
    (19, 11), (19, 12),
    (11, 13), (13, 15), (12, 14), (14, 16),
    (15, 20), (15, 24), (20, 22),
    (16, 21), (16, 25), (21, 23),
]
HALPE26 = _finalize(KeypointSet(
    key="halpe26", label="Halpe 26",
    names=HALPE26_NAMES, edges=HALPE26_EDGES,
    upper_pairs=[(5, 6), (7, 8), (9, 10)],
    lower_pairs=[(11, 12), (13, 14), (15, 16),
                 (20, 21), (22, 23), (24, 25)],
))

# --------------------------------------------------------------------------
# OpenPose BODY_25
# --------------------------------------------------------------------------
OPENPOSE25_NAMES = [
    "Nose", "Neck", "RShoulder", "RElbow", "RWrist",   # 0-4
    "LShoulder", "LElbow", "LWrist", "MidHip",          # 5-8
    "RHip", "RKnee", "RAnkle", "LHip", "LKnee", "LAnkle",  # 9-14
    "REye", "LEye", "REar", "LEar",                     # 15-18
    "LBigToe", "LSmallToe", "LHeel",                    # 19-21
    "RBigToe", "RSmallToe", "RHeel",                    # 22-24
]
OPENPOSE25_EDGES = [
    (1, 0), (1, 2), (1, 5), (2, 3), (3, 4), (5, 6), (6, 7),
    (1, 8), (8, 9), (9, 10), (10, 11), (8, 12), (12, 13), (13, 14),
    (0, 15), (0, 16), (15, 17), (16, 18),
    (14, 19), (19, 20), (14, 21), (11, 22), (22, 23), (11, 24),
]
OPENPOSE25 = _finalize(KeypointSet(
    key="openpose25", label="OpenPose 25",
    names=OPENPOSE25_NAMES, edges=OPENPOSE25_EDGES,
    upper_pairs=[(2, 5), (3, 6), (4, 7)],
    lower_pairs=[(9, 12), (10, 13), (11, 14),
                 (22, 19), (23, 20), (24, 21)],
))

# --------------------------------------------------------------------------
# COCO 17
# --------------------------------------------------------------------------
COCO17_NAMES = [
    "Nose", "LEye", "REye", "LEar", "REar",
    "LShoulder", "RShoulder", "LElbow", "RElbow",
    "LWrist", "RWrist", "LHip", "RHip",
    "LKnee", "RKnee", "LAnkle", "RAnkle",
]
COCO17_EDGES = [
    (0, 1), (0, 2), (1, 3), (2, 4),
    (5, 6), (5, 7), (7, 9), (6, 8), (8, 10),
    (5, 11), (6, 12), (11, 12),
    (11, 13), (13, 15), (12, 14), (14, 16),
]
COCO17 = _finalize(KeypointSet(
    key="coco17", label="COCO 17",
    names=COCO17_NAMES, edges=COCO17_EDGES,
    upper_pairs=[(5, 6), (7, 8), (9, 10)],
    lower_pairs=[(11, 12), (13, 14), (15, 16)],
))


# --------------------------------------------------------------------------
# COCO-WholeBody 133
# --------------------------------------------------------------------------
def _build_wholebody() -> KeypointSet:
    names: list[str] = list(COCO17_NAMES)  # 0-16
    names += ["LBigToe", "LSmallToe", "LHeel",
              "RBigToe", "RSmallToe", "RHeel"]  # 17-22
    names += [f"Face_{i}" for i in range(68)]   # 23-90
    names += [f"LHand_{i}" for i in range(21)]  # 91-111
    names += [f"RHand_{i}" for i in range(21)]  # 112-132

    edges: list[tuple[int, int]] = list(COCO17_EDGES)
    edges += [(15, 17), (17, 18), (15, 19), (16, 20), (20, 21), (16, 22)]

    # hand chains: wrist(0) + 5 fingers of 4 joints each
    def hand_edges(base: int) -> list[tuple[int, int]]:
        e: list[tuple[int, int]] = []
        for finger in range(5):
            prev = base  # wrist
            for j in range(4):
                cur = base + 1 + finger * 4 + j
                e.append((prev, cur))
                prev = cur
        return e

    edges += hand_edges(91)
    edges += hand_edges(112)

    upper = [(5, 6), (7, 8), (9, 10)]
    upper += list(zip(range(91, 112), range(112, 133)))  # L/R hand joints
    lower = [(11, 12), (13, 14), (15, 16), (17, 20), (18, 21), (19, 22)]

    return _finalize(KeypointSet(
        key="coco_wholebody", label="COCO WholeBody 133",
        names=names, edges=edges, upper_pairs=upper, lower_pairs=lower,
    ))


COCO_WHOLEBODY = _build_wholebody()

KEYPOINT_SETS: dict[str, KeypointSet] = {
    ks.key: ks for ks in (HALPE26, OPENPOSE25, COCO17, COCO_WHOLEBODY)
}
DEFAULT_SET_KEY = "halpe26"


def get_set(key: str) -> KeypointSet:
    return KEYPOINT_SETS[key]
