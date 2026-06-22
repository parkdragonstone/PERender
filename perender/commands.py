"""QUndoCommand subclasses powering Ctrl+Z / Ctrl+Y.

Every edit to the pose data goes through one of these so it can be undone
and redone via the application's :class:`QUndoStack`.
"""
from __future__ import annotations

import numpy as np
from PySide6.QtGui import QUndoCommand

from .data_model import PoseData


class MoveKeypointCommand(QUndoCommand):
    """Move a single keypoint from ``old_pos`` to ``new_pos``."""

    def __init__(self, data: PoseData, frame_i: int, track_i: int,
                 kp_i: int, old_pos, new_pos, on_change=None):
        super().__init__(f"Move keypoint {kp_i}")
        self.data = data
        self.frame_i = frame_i
        self.track_i = track_i
        self.kp_i = kp_i
        self.old_pos = np.asarray(old_pos, dtype=np.float32).copy()
        self.new_pos = np.asarray(new_pos, dtype=np.float32).copy()
        self.on_change = on_change

    def _apply(self, pos):
        t = self.data.frame(self.frame_i).tracks[self.track_i]
        t.keypoints[self.kp_i] = pos
        self.data.recompute_bbox(self.frame_i, self.track_i)
        if self.on_change:
            self.on_change(self.frame_i)

    def redo(self):
        self._apply(self.new_pos)

    def undo(self):
        self._apply(self.old_pos)


class SwapLRCommand(QUndoCommand):
    """Swap left/right keypoints (and their scores) for a set of index pairs."""

    def __init__(self, data: PoseData, frame_i: int, track_i: int,
                 pairs: list[tuple[int, int]], text: str, on_change=None):
        super().__init__(text)
        self.data = data
        self.frame_i = frame_i
        self.track_i = track_i
        self.pairs = pairs
        self.on_change = on_change

    def _swap(self):
        t = self.data.frame(self.frame_i).tracks[self.track_i]
        n = len(t.keypoints)
        for a, b in self.pairs:
            if a < n and b < n:
                t.keypoints[[a, b]] = t.keypoints[[b, a]]
                t.scores[[a, b]] = t.scores[[b, a]]
        if self.on_change:
            self.on_change(self.frame_i)

    def redo(self):
        self._swap()

    def undo(self):
        self._swap()  # swapping twice restores the original
