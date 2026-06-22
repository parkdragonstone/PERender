"""Pose data container: loads, edits and exports the ``.pkl`` pose results.

The on-disk format (matching the demo) is a ``list`` of per-frame dicts::

    [{"frame_idx": int,
      "tracks": [{"track_id": int,
                  "keypoints": ndarray(N, 2) float32,
                  "scores":    ndarray(N,) float32,
                  "bbox":      ndarray(4,) float32}]}, ...]
"""
from __future__ import annotations

import pickle
from dataclasses import dataclass

import numpy as np


@dataclass
class Track:
    track_id: int
    keypoints: np.ndarray  # (N, 2) float32
    scores: np.ndarray     # (N,) float32
    bbox: np.ndarray       # (4,) float32  -> x1, y1, x2, y2


@dataclass
class Frame:
    frame_idx: int
    tracks: list[Track]


class PoseData:
    def __init__(self, frames: list[Frame], num_keypoints: int):
        self.frames = frames
        self.num_keypoints = num_keypoints

    # ---- loading -------------------------------------------------------
    @classmethod
    def load(cls, path: str) -> "PoseData":
        with open(path, "rb") as f:
            raw = pickle.load(f)
        if not isinstance(raw, list):
            raise ValueError("Unexpected pkl format: top level is not a list")

        frames: list[Frame] = []
        num_kp = 0
        for i, fr in enumerate(raw):
            frame_idx = int(fr.get("frame_idx", i))
            tracks: list[Track] = []
            for t in fr.get("tracks", []):
                kp = np.asarray(t["keypoints"], dtype=np.float32).reshape(-1, 2)
                sc = np.asarray(t.get("scores", np.ones(len(kp))),
                                dtype=np.float32).reshape(-1)
                bb = np.asarray(t.get("bbox", _bbox_from_kp(kp)),
                                dtype=np.float32).reshape(-1)
                num_kp = max(num_kp, len(kp))
                tracks.append(Track(int(t.get("track_id", 0)), kp, sc, bb))
            frames.append(Frame(frame_idx, tracks))
        return cls(frames, num_kp)

    # ---- saving --------------------------------------------------------
    def save(self, path: str) -> None:
        out = []
        for fr in self.frames:
            out.append({
                "frame_idx": int(fr.frame_idx),
                "tracks": [{
                    "track_id": int(t.track_id),
                    "keypoints": t.keypoints.astype(np.float32),
                    "scores": t.scores.astype(np.float32),
                    "bbox": t.bbox.astype(np.float32),
                } for t in fr.tracks],
            })
        with open(path, "wb") as f:
            pickle.dump(out, f)

    # ---- access --------------------------------------------------------
    def __len__(self) -> int:
        return len(self.frames)

    def frame(self, i: int) -> Frame:
        return self.frames[i]

    def recompute_bbox(self, frame_i: int, track_i: int) -> None:
        t = self.frames[frame_i].tracks[track_i]
        t.bbox = _bbox_from_kp(t.keypoints)


def _bbox_from_kp(kp: np.ndarray) -> np.ndarray:
    valid = kp[(kp[:, 0] != 0) | (kp[:, 1] != 0)]
    if len(valid) == 0:
        return np.zeros(4, dtype=np.float32)
    x1, y1 = valid.min(axis=0)
    x2, y2 = valid.max(axis=0)
    return np.array([x1, y1, x2, y2], dtype=np.float32)
