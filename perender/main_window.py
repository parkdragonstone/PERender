"""Main application window: dashboard layout + workflow wiring."""
from __future__ import annotations

import os

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QAction, QKeySequence, QShortcut, QUndoStack
from PySide6.QtWidgets import (QComboBox, QFileDialog, QFrame, QHBoxLayout,
                               QLabel, QListWidget, QListWidgetItem,
                               QMainWindow, QMessageBox, QPushButton, QSlider,
                               QVBoxLayout, QWidget)

from .canvas import PoseCanvas
from .commands import MoveKeypointCommand, SwapLRCommand
from .data_model import PoseData
from .skeletons import KEYPOINT_SETS, KeypointSet
from .video_loader import VideoLoader

VIDEO_EXTS = (".mp4", ".avi", ".mov", ".mkv", ".m4v")
POSE_EXTS = (".pkl", ".pickle")


def _cls(widget, name: str):
    widget.setProperty("class", name)
    return widget


def _repolish(widget):
    widget.style().unpolish(widget)
    widget.style().polish(widget)


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("PERender — Pose Estimation Editor")
        self.resize(1500, 940)
        self.setAcceptDrops(True)

        self.video: VideoLoader | None = None
        self.pose: PoseData | None = None
        self.pose_path: str | None = None
        self.kpset: KeypointSet | None = None
        self.frame_idx = 0
        self.undo_stack = QUndoStack(self)
        self._play_timer = QTimer(self)
        self._play_timer.timeout.connect(self._tick_play)

        self._build_ui()
        self._build_shortcuts()
        self._update_workflow()

    # ==================================================================
    # UI construction
    # ==================================================================
    def _build_ui(self):
        root = QWidget(objectName="root")
        self.setCentralWidget(root)
        outer = QHBoxLayout(root)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        outer.addWidget(self._build_sidebar())

        center = QWidget()
        cl = QVBoxLayout(center)
        cl.setContentsMargins(0, 0, 0, 0)
        cl.setSpacing(0)
        cl.addWidget(self._build_topbar())

        body = QWidget()
        bl = QHBoxLayout(body)
        bl.setContentsMargins(18, 18, 18, 18)
        bl.setSpacing(16)

        self.canvas = PoseCanvas()
        self.canvas.keypoint_moved.connect(self._on_keypoint_moved)
        self.canvas.track_picked.connect(self._on_track_picked)
        self.canvas.files_dropped.connect(self._handle_dropped_paths)
        bl.addWidget(self.canvas, stretch=1)
        bl.addWidget(self._build_rightpanel())

        cl.addWidget(body, stretch=1)
        cl.addWidget(self._build_timeline())
        outer.addWidget(center, stretch=1)

        self.statusBar().showMessage("Ready — start by choosing a keypoint set.")

    def _build_sidebar(self) -> QWidget:
        bar = QFrame(objectName="sidebar")
        bar.setFixedWidth(240)
        lay = QVBoxLayout(bar)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)

        lay.addWidget(QLabel("PERender", objectName="logo"))
        lay.addWidget(QLabel("Pose Estimation Editor", objectName="logoSub"))
        lay.addWidget(QLabel("WORKFLOW", objectName="stepTitle"))

        self.step_labels = []
        steps = ["1.  Select Keypoint Set", "2.  Upload Video",
                 "3.  Upload Pose (.pkl)", "4.  Edit Keypoints",
                 "5.  Export (.pkl)"]
        for s in steps:
            lbl = QLabel(s)
            _cls(lbl, "stepItem")
            lay.addWidget(lbl)
            self.step_labels.append(lbl)

        lay.addStretch(1)
        help_lbl = QLabel(
            "Wheel: zoom\nRight-drag: pan\n←/→ or D/F: prev/next frame\n"
            "Space: play / pause\nCtrl+Z / Ctrl+Y: undo / redo\n"
            "Ctrl+S: save (overwrite .pkl)\nLeft-drag a point: move")
        help_lbl.setStyleSheet("color:#8a93c6; font-size:11px; padding:16px 20px;")
        lay.addWidget(help_lbl)
        return bar

    def _build_topbar(self) -> QWidget:
        bar = QFrame(objectName="topbar")
        bar.setFixedHeight(64)
        lay = QHBoxLayout(bar)
        lay.setContentsMargins(20, 0, 20, 0)
        lay.setSpacing(10)

        lay.addWidget(QLabel("Keypoint Editor", objectName="pageTitle"))
        lay.addSpacing(16)
        self.video_chip = _cls(QLabel("No video"), "fileChip")
        self.pose_chip = _cls(QLabel("No pose"), "fileChip")
        lay.addWidget(self.video_chip, 0, Qt.AlignVCenter)
        lay.addWidget(self.pose_chip, 0, Qt.AlignVCenter)
        lay.addStretch(1)

        self.undo_btn = QPushButton("↶ Undo")
        self.redo_btn = QPushButton("↷ Redo")
        self.undo_btn.clicked.connect(self.undo_stack.undo)
        self.redo_btn.clicked.connect(self.undo_stack.redo)
        self.undo_stack.canUndoChanged.connect(self.undo_btn.setEnabled)
        self.undo_stack.canRedoChanged.connect(self.redo_btn.setEnabled)
        self.undo_btn.setEnabled(False)
        self.redo_btn.setEnabled(False)
        lay.addWidget(self.undo_btn)
        lay.addWidget(self.redo_btn)

        self.export_btn = _cls(QPushButton("⤓  Export .pkl"), "success")
        self.export_btn.clicked.connect(self._export)
        self.export_btn.setEnabled(False)
        lay.addWidget(self.export_btn)
        return bar

    def _build_rightpanel(self) -> QWidget:
        panel = QWidget()
        panel.setFixedWidth(300)
        lay = QVBoxLayout(panel)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(16)

        # --- keypoint set card ---
        c1, c1l = self._card("KEYPOINT SET")
        c1l.addWidget(self._hint("Choose the format before uploading pose."))
        self.set_combo = QComboBox()
        self.set_combo.addItem("— Select keypoint set —", None)
        for key, ks in KEYPOINT_SETS.items():
            self.set_combo.addItem(f"{ks.label}  ({ks.count})", key)
        self.set_combo.currentIndexChanged.connect(self._on_set_changed)
        c1l.addWidget(self.set_combo)
        lay.addWidget(c1)

        # --- upload card ---
        c2, c2l = self._card("UPLOAD")
        self.video_btn = _cls(QPushButton("🎬  Upload Video"), "primary")
        self.video_btn.clicked.connect(self._pick_video)
        self.pose_btn = _cls(QPushButton("📊  Upload Pose (.pkl)"), "primary")
        self.pose_btn.clicked.connect(self._pick_pose)
        self.pose_btn.setEnabled(False)
        c2l.addWidget(self.video_btn)
        c2l.addWidget(self.pose_btn)
        c2l.addWidget(self._hint("…or drag & drop files onto the window."))
        lay.addWidget(c2)

        # --- edit tools card ---
        c3, c3l = self._card("EDIT TOOLS")
        c3l.addWidget(self._hint("Swap left/right joints for the selected ID."))
        self.swap_upper_btn = _cls(QPushButton("⇄  Swap Upper-limb L/R"), "swap")
        self.swap_lower_btn = _cls(QPushButton("⇄  Swap Lower-limb L/R"), "swap")
        self.swap_upper_btn.clicked.connect(lambda: self._swap("upper"))
        self.swap_lower_btn.clicked.connect(lambda: self._swap("lower"))
        self.swap_upper_btn.setEnabled(False)
        self.swap_lower_btn.setEnabled(False)
        c3l.addWidget(self.swap_upper_btn)
        c3l.addWidget(self.swap_lower_btn)
        reset_btn = QPushButton("⊡  Reset view (fit)")
        reset_btn.clicked.connect(lambda: self.canvas.reset_view())
        c3l.addWidget(reset_btn)
        lay.addWidget(c3)

        # --- players card ---
        c4, c4l = self._card("PLAYERS (this frame)")
        self.track_list = QListWidget()
        self.track_list.setFixedHeight(150)
        self.track_list.currentRowChanged.connect(self._on_track_row)
        c4l.addWidget(self.track_list)
        lay.addWidget(c4)

        lay.addStretch(1)
        return panel

    def _build_timeline(self) -> QWidget:
        bar = QFrame(objectName="topbar")
        bar.setFixedHeight(64)
        lay = QHBoxLayout(bar)
        lay.setContentsMargins(20, 0, 20, 0)
        lay.setSpacing(12)

        self.prev_btn = QPushButton("◀")
        self.next_btn = QPushButton("▶")
        self.play_btn = QPushButton("⏵ Play")
        self.prev_btn.setFixedWidth(44)
        self.next_btn.setFixedWidth(44)
        self.prev_btn.clicked.connect(lambda: self._goto(self.frame_idx - 1))
        self.next_btn.clicked.connect(lambda: self._goto(self.frame_idx + 1))
        self.play_btn.clicked.connect(self._toggle_play)

        self.slider = QSlider(Qt.Horizontal)
        self.slider.setEnabled(False)
        self.slider.valueChanged.connect(self._on_slider)

        self.frame_info = QLabel("— / —", objectName="frameInfo")
        self.frame_info.setFixedWidth(110)
        self.frame_info.setAlignment(Qt.AlignCenter)

        for w in (self.prev_btn, self.next_btn, self.play_btn,
                  self.slider, self.frame_info):
            lay.addWidget(w)
        lay.setStretchFactor(self.slider, 1)
        return bar

    # ---- small builders ----
    def _card(self, title: str):
        card = _cls(QFrame(), "card")
        lay = QVBoxLayout(card)
        lay.setContentsMargins(16, 14, 16, 14)
        lay.setSpacing(10)
        lay.addWidget(_cls(QLabel(title), "cardTitle"))
        return card, lay

    def _hint(self, text: str) -> QLabel:
        return _cls(QLabel(text), "hint")

    def _build_shortcuts(self):
        undo = self.undo_stack.createUndoAction(self, "Undo")
        undo.setShortcut(QKeySequence.Undo)        # Ctrl+Z
        redo = self.undo_stack.createRedoAction(self, "Redo")
        redo.setShortcuts([QKeySequence.Redo,
                           QKeySequence("Ctrl+Y")])  # Ctrl+Y
        self.addAction(undo)
        self.addAction(redo)

        # frame navigation: arrows + D (back) / F (forward)
        for key in (Qt.Key_Left, Qt.Key_D):
            sc = QShortcut(QKeySequence(key), self)
            sc.setContext(Qt.ApplicationShortcut)
            sc.activated.connect(lambda: self._goto(self.frame_idx - 1))
        for key in (Qt.Key_Right, Qt.Key_F):
            sc = QShortcut(QKeySequence(key), self)
            sc.setContext(Qt.ApplicationShortcut)
            sc.activated.connect(lambda: self._goto(self.frame_idx + 1))

        # Ctrl+S: overwrite the uploaded pkl in place
        save = QShortcut(QKeySequence.Save, self)
        save.setContext(Qt.ApplicationShortcut)
        save.activated.connect(self._save_in_place)

        # Space: play / pause
        play_sc = QShortcut(QKeySequence(Qt.Key_Space), self)
        play_sc.setContext(Qt.ApplicationShortcut)
        play_sc.activated.connect(self._toggle_play)

    # ==================================================================
    # workflow / state
    # ==================================================================
    def _on_set_changed(self, _idx):
        key = self.set_combo.currentData()
        self.kpset = KEYPOINT_SETS[key] if key else None
        self.pose_btn.setEnabled(self.kpset is not None)
        if self.pose is not None:
            self._validate_pose_count()
        self.canvas.set_pose(
            self.pose.frame(self.frame_idx) if self.pose else None, self.kpset)
        self._refresh()
        self._update_workflow()

    def _update_workflow(self):
        done = [self.kpset is not None, self.video is not None,
                self.pose is not None, self.pose is not None,
                self.pose is not None and self.video is not None]
        # active step = first not-done, else last
        active = next((i for i, d in enumerate(done) if not d), len(done) - 1)
        for i, lbl in enumerate(self.step_labels):
            _cls(lbl, "stepItemActive" if i == active else "stepItem")
            _repolish(lbl)
        has_sel = self.pose is not None and self.canvas.selected_track >= 0
        self.swap_upper_btn.setEnabled(has_sel)
        self.swap_lower_btn.setEnabled(has_sel)
        self.export_btn.setEnabled(self.pose is not None)

    # ==================================================================
    # file loading
    # ==================================================================
    def _pick_video(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Select video", "",
            "Video (*.mp4 *.avi *.mov *.mkv *.m4v)")
        if path:
            self._load_video(path)

    def _pick_pose(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Select pose pkl", "", "Pose (*.pkl *.pickle)")
        if path:
            self._load_pose(path)

    def _load_video(self, path: str):
        try:
            if self.video:
                self.video.release()
            self.video = VideoLoader(path)
        except Exception as e:
            QMessageBox.critical(self, "Video error", str(e))
            return
        self.video_chip.setText(os.path.basename(path))
        self._setup_slider()
        self.canvas.reset_view()
        self._goto(0, force=True)
        self.statusBar().showMessage(
            f"Loaded video: {self.video.width}x{self.video.height}, "
            f"{self.video.frame_count} frames")
        self._update_workflow()

    def _load_pose(self, path: str):
        if self.kpset is None:
            QMessageBox.warning(self, "Select keypoint set",
                                "Please choose a keypoint set first.")
            return
        try:
            self.pose = PoseData.load(path)
        except Exception as e:
            QMessageBox.critical(self, "Pose error", str(e))
            return
        self.pose_path = path
        self.undo_stack.clear()
        self.pose_chip.setText(os.path.basename(path))
        self._validate_pose_count()
        self._setup_slider()
        self._goto(self.frame_idx, force=True)
        self.statusBar().showMessage(
            f"Loaded pose: {len(self.pose)} frames, "
            f"{self.pose.num_keypoints} keypoints")
        self._update_workflow()

    def _validate_pose_count(self):
        if self.pose and self.kpset and \
                self.pose.num_keypoints != self.kpset.count:
            QMessageBox.warning(
                self, "Keypoint count mismatch",
                f"The pose file has {self.pose.num_keypoints} keypoints but "
                f"'{self.kpset.label}' expects {self.kpset.count}.\n\n"
                "Display will still work; names/colours follow the selected "
                "set. Pick the matching set for correct labels.")

    def _setup_slider(self):
        n = self._total_frames()
        self.slider.blockSignals(True)
        self.slider.setEnabled(n > 0)
        self.slider.setRange(0, max(0, n - 1))
        self.slider.blockSignals(False)

    def _total_frames(self) -> int:
        vals = []
        if self.video:
            vals.append(self.video.frame_count)
        if self.pose:
            vals.append(len(self.pose))
        return max(vals) if vals else 0

    # ==================================================================
    # frame navigation
    # ==================================================================
    def _goto(self, idx: int, force: bool = False):
        n = self._total_frames()
        if n == 0:
            return
        idx = max(0, min(idx, n - 1))
        if idx == self.frame_idx and not force:
            return
        self.frame_idx = idx
        self._refresh()

    def _refresh(self):
        n = self._total_frames()
        # image
        if self.video:
            self.canvas.set_image(self.video.get_frame(self.frame_idx))
        # pose
        frame = None
        if self.pose and self.frame_idx < len(self.pose):
            frame = self.pose.frame(self.frame_idx)
        self.canvas.set_pose(frame, self.kpset)
        # slider + label
        self.slider.blockSignals(True)
        self.slider.setValue(self.frame_idx)
        self.slider.blockSignals(False)
        self.frame_info.setText(f"{self.frame_idx + 1} / {n}" if n else "— / —")
        self._refresh_tracklist(frame)

    def _refresh_tracklist(self, frame):
        self.track_list.blockSignals(True)
        self.track_list.clear()
        if frame:
            for ti, t in enumerate(frame.tracks):
                item = QListWidgetItem(f"●  Player ID {t.track_id}")
                self.track_list.addItem(item)
            if 0 <= self.canvas.selected_track < self.track_list.count():
                self.track_list.setCurrentRow(self.canvas.selected_track)
        self.track_list.blockSignals(False)

    def _on_slider(self, value):
        self._goto(value)

    def _toggle_play(self):
        if self._play_timer.isActive():
            self._play_timer.stop()
            self.play_btn.setText("⏵ Play")
        elif self._total_frames() > 0:
            fps = self.video.fps if self.video else 30.0
            self._play_timer.start(int(1000 / max(fps, 1)))
            self.play_btn.setText("⏸ Pause")

    def _tick_play(self):
        if self.frame_idx >= self._total_frames() - 1:
            self._goto(0, force=True)  # loop back to the start
            return
        self._goto(self.frame_idx + 1)

    # ==================================================================
    # editing
    # ==================================================================
    def _on_keypoint_moved(self, track_i, kp_i, old, new):
        cmd = MoveKeypointCommand(self.pose, self.frame_idx, track_i, kp_i,
                                  old, new, on_change=self._on_edit_applied)
        self.undo_stack.push(cmd)

    def _on_track_picked(self, track_i):
        self.canvas.selected_track = track_i
        self.track_list.blockSignals(True)
        if track_i < self.track_list.count():
            self.track_list.setCurrentRow(track_i)
        self.track_list.blockSignals(False)
        self._update_workflow()

    def _on_track_row(self, row):
        self.canvas.set_selection(row, -1)
        self._update_workflow()

    def _swap(self, which: str):
        if self.pose is None or self.kpset is None:
            return
        ti = self.canvas.selected_track
        frame = self.pose.frame(self.frame_idx)
        if not (0 <= ti < len(frame.tracks)):
            QMessageBox.information(self, "No player selected",
                                    "Select a player (ID) first.")
            return
        pairs = (self.kpset.upper_pairs if which == "upper"
                 else self.kpset.lower_pairs)
        text = f"Swap {which}-limb L/R"
        cmd = SwapLRCommand(self.pose, self.frame_idx, ti, pairs, text,
                            on_change=self._on_edit_applied)
        self.undo_stack.push(cmd)

    def _on_edit_applied(self, frame_i):
        # An undo/redo may target a different frame: jump there to show it.
        if frame_i != self.frame_idx:
            self.frame_idx = frame_i
        self._refresh()

    # ==================================================================
    # export
    # ==================================================================
    def _save_in_place(self):
        """Ctrl+S — overwrite the originally uploaded .pkl."""
        if self.pose is None:
            return
        if not self.pose_path:
            self._export()  # nothing to overwrite yet -> fall back to Save As
            return
        try:
            self.pose.save(self.pose_path)
        except Exception as e:
            QMessageBox.critical(self, "Save error", str(e))
            return
        self.statusBar().showMessage(
            f"Saved (overwrote): {self.pose_path}", 4000)

    def _export(self):
        if self.pose is None:
            return
        default = "edited_pose.pkl"
        if self.pose_chip.text() not in ("No pose", ""):
            base = os.path.splitext(self.pose_chip.text())[0]
            default = f"{base}_edited.pkl"
        path, _ = QFileDialog.getSaveFileName(
            self, "Export pose pkl", default, "Pose (*.pkl)")
        if not path:
            return
        try:
            self.pose.save(path)
        except Exception as e:
            QMessageBox.critical(self, "Export error", str(e))
            return
        self.statusBar().showMessage(f"Exported: {path}")
        QMessageBox.information(self, "Exported",
                                f"Saved edited pose to:\n{path}")

    # ==================================================================
    # drag & drop
    # ==================================================================
    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dropEvent(self, event):
        paths = [u.toLocalFile() for u in event.mimeData().urls()]
        self._handle_dropped_paths(paths)
        event.acceptProposedAction()

    def _handle_dropped_paths(self, paths):
        """Shared by the window and the canvas drop targets."""
        for path in paths:
            ext = os.path.splitext(path)[1].lower()
            if ext in VIDEO_EXTS:
                self._load_video(path)
            elif ext in POSE_EXTS:
                if self.kpset is None:
                    QMessageBox.warning(
                        self, "Select keypoint set",
                        "Choose a keypoint set before uploading pose.")
                else:
                    self._load_pose(path)

    def closeEvent(self, event):
        if self.video:
            self.video.release()
        super().closeEvent(event)
