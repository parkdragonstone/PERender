"""Random-access video frame reader backed by OpenCV, with a small cache."""
from __future__ import annotations

from collections import OrderedDict

import cv2
import numpy as np


class VideoLoader:
    def __init__(self, path: str, cache_size: int = 64):
        self.path = path
        self.cap = cv2.VideoCapture(path)
        if not self.cap.isOpened():
            raise IOError(f"Could not open video: {path}")
        self.frame_count = int(self.cap.get(cv2.CAP_PROP_FRAME_COUNT))
        self.width = int(self.cap.get(cv2.CAP_PROP_FRAME_WIDTH))
        self.height = int(self.cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
        self.fps = self.cap.get(cv2.CAP_PROP_FPS) or 30.0
        self._cache: OrderedDict[int, np.ndarray] = OrderedDict()
        self._cache_size = cache_size
        self._last_pos = -1

    def get_frame(self, idx: int) -> np.ndarray | None:
        """Return RGB frame ``idx`` as an (H, W, 3) uint8 array, or None."""
        idx = max(0, min(idx, self.frame_count - 1))
        if idx in self._cache:
            self._cache.move_to_end(idx)
            return self._cache[idx]

        # Avoid an expensive seek when reading sequentially.
        if idx != self._last_pos + 1:
            self.cap.set(cv2.CAP_PROP_POS_FRAMES, idx)
        ok, frame = self.cap.read()
        self._last_pos = idx
        if not ok or frame is None:
            return None
        frame = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        self._cache[idx] = frame
        if len(self._cache) > self._cache_size:
            self._cache.popitem(last=False)
        return frame

    def release(self) -> None:
        self.cap.release()
        self._cache.clear()
