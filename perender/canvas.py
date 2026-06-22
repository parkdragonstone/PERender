"""Interactive pose canvas.

A :class:`QGraphicsView` showing the current video frame with the skeleton
overlay painted on top.  Supports:

* mouse wheel        -> zoom in / out (anchored under the cursor)
* right-button drag  -> pan
* left-click + drag  -> move the keypoint under the cursor
* hover              -> tooltip naming the keypoint
"""
from __future__ import annotations

import numpy as np
from PySide6.QtCore import Qt, QPointF, QRectF, Signal
from PySide6.QtGui import (QBrush, QColor, QFont, QImage, QPainter, QPen,
                           QPixmap)
from PySide6.QtWidgets import (QGraphicsPixmapItem, QGraphicsScene,
                               QGraphicsView, QToolTip)

from .data_model import Frame
from .skeletons import KeypointSet

_HIT_RADIUS_PX = 12.0   # screen-space pick tolerance
_KP_RADIUS = 5.0        # keypoint dot radius in image pixels (scaled by zoom)


class PoseCanvas(QGraphicsView):
    keypoint_moved = Signal(int, int, object, object)  # track_i, kp_i, old, new
    keypoint_picked = Signal(int, int)                 # track_i, kp_i
    track_picked = Signal(int)                         # track_i
    files_dropped = Signal(list)                       # list[str] of paths

    def __init__(self, parent=None):
        super().__init__(parent)
        self._scene = QGraphicsScene(self)
        self.setScene(self._scene)
        self._pixmap_item = QGraphicsPixmapItem()
        self._scene.addItem(self._pixmap_item)

        self.setAcceptDrops(True)
        self.setRenderHint(QPainter.Antialiasing)
        self.setTransformationAnchor(QGraphicsView.AnchorUnderMouse)
        self.setResizeAnchor(QGraphicsView.AnchorViewCenter)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setMouseTracking(True)
        self.setBackgroundBrush(QColor("#0f1322"))
        self.setFrameShape(QGraphicsView.NoFrame)

        self.frame: Frame | None = None
        self.kpset: KeypointSet | None = None
        self.selected_track: int = -1
        self.selected_kp: int = -1

        self._hover: tuple[int, int] | None = None
        self._drag: dict | None = None
        self._panning = False
        self._pan_start = QPointF()
        self._fitted = False

    # ------------------------------------------------------------------
    def set_image(self, rgb: np.ndarray | None):
        if rgb is None:
            self._pixmap_item.setPixmap(QPixmap())
            return
        h, w = rgb.shape[:2]
        img = QImage(rgb.data, w, h, 3 * w, QImage.Format_RGB888)
        self._pixmap_item.setPixmap(QPixmap.fromImage(img.copy()))
        self._scene.setSceneRect(QRectF(0, 0, w, h))
        if not self._fitted:
            self.fitInView(self._pixmap_item, Qt.KeepAspectRatio)
            self._fitted = True

    def set_pose(self, frame: Frame | None, kpset: KeypointSet | None):
        self.frame = frame
        self.kpset = kpset
        self.viewport().update()

    def set_selection(self, track_i: int, kp_i: int = -1):
        self.selected_track = track_i
        self.selected_kp = kp_i
        self.viewport().update()

    def reset_view(self):
        self._fitted = False
        if not self._pixmap_item.pixmap().isNull():
            self.fitInView(self._pixmap_item, Qt.KeepAspectRatio)
            self._fitted = True

    # ------------------------------------------------------------------
    # overlay painting
    # ------------------------------------------------------------------
    def drawForeground(self, painter: QPainter, rect: QRectF):
        if self.frame is None or self.kpset is None:
            return
        scale = self.transform().m11() or 1.0
        painter.setRenderHint(QPainter.Antialiasing, True)

        for ti, track in enumerate(self.frame.tracks):
            sel = (ti == self.selected_track)
            self._draw_bbox(painter, track, ti, sel, scale)
            self._draw_bones(painter, track, scale)
            self._draw_keypoints(painter, track, ti, sel, scale)

    def _draw_bbox(self, painter, track, ti, sel, scale):
        x1, y1, x2, y2 = track.bbox
        color = QColor("#5d5fef") if sel else QColor(255, 255, 255, 120)
        pen = QPen(color, (2.5 if sel else 1.5) / scale)
        painter.setPen(pen)
        painter.setBrush(Qt.NoBrush)
        painter.drawRect(QRectF(x1, y1, x2 - x1, y2 - y1))

        # ID label
        font = QFont("Segoe UI", max(int(13 / scale), 1))
        font.setBold(True)
        painter.setFont(font)
        label = f"ID {track.track_id}"
        fm_h = 20 / scale
        fm_w = (len(label) * 9 + 10) / scale
        painter.setBrush(QBrush(color if sel else QColor(0, 0, 0, 160)))
        painter.setPen(Qt.NoPen)
        painter.drawRect(QRectF(x1, y1 - fm_h, fm_w, fm_h))
        painter.setPen(QColor("#ffffff"))
        painter.drawText(QRectF(x1 + 3 / scale, y1 - fm_h, fm_w, fm_h),
                         Qt.AlignVCenter | Qt.AlignLeft, label)

    def _draw_bones(self, painter, track, scale):
        kp = track.keypoints
        n = len(kp)
        for a, b in self.kpset.edges:
            if a >= n or b >= n:
                continue
            if _missing(kp[a]) or _missing(kp[b]):
                continue
            r, g, bl = self.kpset.color(a)
            painter.setPen(QPen(QColor(r, g, bl, 200), 2.0 / scale))
            painter.drawLine(QPointF(*kp[a]), QPointF(*kp[b]))

    def _draw_keypoints(self, painter, track, ti, sel, scale):
        kp = track.keypoints
        rad = _KP_RADIUS / scale
        for i, (x, y) in enumerate(kp):
            if _missing(kp[i]):
                continue
            r, g, b = self.kpset.color(i)
            is_hover = self._hover == (ti, i)
            is_sel = sel and i == self.selected_kp
            painter.setBrush(QBrush(QColor(r, g, b)))
            if is_sel:
                painter.setPen(QPen(QColor("#ffffff"), 2.5 / scale))
            elif is_hover:
                painter.setPen(QPen(QColor("#ffe600"), 2.0 / scale))
            else:
                painter.setPen(QPen(QColor(0, 0, 0, 180), 1.0 / scale))
            rr = rad * (1.6 if (is_sel or is_hover) else 1.0)
            painter.drawEllipse(QPointF(x, y), rr, rr)

    # ------------------------------------------------------------------
    # interaction
    # ------------------------------------------------------------------
    def wheelEvent(self, event):
        factor = 1.15 if event.angleDelta().y() > 0 else 1 / 1.15
        self.scale(factor, factor)

    def mousePressEvent(self, event):
        if event.button() == Qt.RightButton:
            self._panning = True
            self._pan_start = event.position()
            self.setCursor(Qt.ClosedHandCursor)
            event.accept()
            return
        if event.button() == Qt.LeftButton:
            hit = self._hit_test(event.position())
            if hit is not None:
                ti, ki = hit
                track = self.frame.tracks[ti]
                self.selected_track, self.selected_kp = ti, ki
                self.track_picked.emit(ti)
                self.keypoint_picked.emit(ti, ki)
                self._drag = {
                    "track_i": ti, "kp_i": ki,
                    "old": track.keypoints[ki].copy(),
                }
                self.viewport().update()
                event.accept()
                return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self._panning:
            delta = event.position() - self._pan_start
            self._pan_start = event.position()
            self.horizontalScrollBar().setValue(
                int(self.horizontalScrollBar().value() - delta.x()))
            self.verticalScrollBar().setValue(
                int(self.verticalScrollBar().value() - delta.y()))
            event.accept()
            return
        if self._drag is not None:
            pt = self.mapToScene(event.position().toPoint())
            track = self.frame.tracks[self._drag["track_i"]]
            track.keypoints[self._drag["kp_i"]] = [pt.x(), pt.y()]
            self.viewport().update()
            event.accept()
            return
        # hover
        hit = self._hit_test(event.position())
        if hit != self._hover:
            self._hover = hit
            self.viewport().update()
        if hit is not None:
            name = self.kpset.names[hit[1]] if hit[1] < len(self.kpset.names) else str(hit[1])
            QToolTip.showText(event.globalPosition().toPoint(),
                              f"{name}  (#{hit[1]}, ID {self.frame.tracks[hit[0]].track_id})",
                              self)
        else:
            QToolTip.hideText()
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.RightButton and self._panning:
            self._panning = False
            self.setCursor(Qt.ArrowCursor)
            event.accept()
            return
        if event.button() == Qt.LeftButton and self._drag is not None:
            d = self._drag
            self._drag = None
            track = self.frame.tracks[d["track_i"]]
            new = track.keypoints[d["kp_i"]].copy()
            if not np.allclose(new, d["old"]):
                self.keypoint_moved.emit(d["track_i"], d["kp_i"], d["old"], new)
            event.accept()
            return
        super().mouseReleaseEvent(event)

    # ------------------------------------------------------------------
    # drag & drop directly onto the canvas
    # ------------------------------------------------------------------
    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()
        else:
            super().dragEnterEvent(event)

    def dragMoveEvent(self, event):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()
        else:
            super().dragMoveEvent(event)

    def dropEvent(self, event):
        if event.mimeData().hasUrls():
            paths = [u.toLocalFile() for u in event.mimeData().urls()]
            self.files_dropped.emit(paths)
            event.acceptProposedAction()
        else:
            super().dropEvent(event)

    # ------------------------------------------------------------------
    def _hit_test(self, view_pos) -> tuple[int, int] | None:
        if self.frame is None:
            return None
        scene_pt = self.mapToScene(view_pos.toPoint())
        scale = self.transform().m11() or 1.0
        tol = _HIT_RADIUS_PX / scale
        best = None
        best_d = tol
        for ti, track in enumerate(self.frame.tracks):
            for ki, (x, y) in enumerate(track.keypoints):
                if _missing(track.keypoints[ki]):
                    continue
                d = ((x - scene_pt.x()) ** 2 + (y - scene_pt.y()) ** 2) ** 0.5
                if d <= best_d:
                    best_d = d
                    best = (ti, ki)
        return best


def _missing(pt) -> bool:
    return float(pt[0]) == 0.0 and float(pt[1]) == 0.0
