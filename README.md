# PERender — Pose Estimation Editor

A native **desktop** application (PySide6 / Qt) for reviewing and manually
correcting pose-estimation results, then exporting the edited result back to a
`.pkl` file.

The UI follows a clean admin-dashboard layout: a dark workflow sidebar, a top
action bar, a central video canvas, and a right-hand tools panel.

## Features

- **Drag & drop or browse** to load a video (`.mp4/.avi/.mov/.mkv`) and a pose
  `.pkl` file.
- **Keypoint Set is chosen first** — the pose upload stays disabled until you
  pick one of: **Halpe 26, OpenPose 25, COCO 17, COCO WholeBody 133**.
- **Editing**
  - Left-click + drag a keypoint to move it.
  - **Swap Upper-limb L/R** and **Swap Lower-limb L/R** buttons fix left/right
    confusion for the selected player in one click.
  - **Ctrl+Z** undo / **Ctrl+Y** redo for every edit.
- **Navigation & view**
  - **← / →** step one frame; timeline slider and play/pause.
  - **Mouse wheel** zoom (under cursor); **right-click drag** to pan.
- **Visualization**
  - Every keypoint has a distinct colour; bones drawn between them.
  - **Bounding box + player ID** drawn per track.
  - **Hover a keypoint** to see its name, index and player ID.
- **Export** the edited pose to a new `.pkl` (same structure as the input).

## Setup

The app is cross-platform (Windows, macOS, Linux) — it only depends on
PySide6, OpenCV and NumPy.

**Windows**

```powershell
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
```

**macOS / Linux**

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
```

> Note: `requirements.txt` pins PySide6 **6.8 LTS on Windows** (6.11 failed to
> load its Qt DLLs on the original machine, `WinError 127`); macOS/Linux use a
> current release automatically via environment markers.

## Run

**Windows** — `run_perender.bat`, or:

```powershell
.venv\Scripts\python.exe run.py
```

**macOS / Linux** — `./run.sh` (run `chmod +x run.sh` once), or:

```bash
.venv/bin/python run.py
```

(equivalently `python -m perender`)

## Keyboard / mouse

| Action | Windows / Linux | macOS |
| --- | --- | --- |
| Prev / next frame | `←` `→` or `D` `F` | same |
| Play / pause | `Space` | `Space` |
| Undo / redo | `Ctrl+Z` / `Ctrl+Y` | `Cmd+Z` / `Cmd+Shift+Z` |
| Save (overwrite .pkl) | `Ctrl+S` | `Cmd+S` |
| Zoom / pan | wheel / right-drag | same |
| Move keypoint | left-drag a point | same |

## Workflow

1. Pick a **Keypoint Set** (right panel).
2. **Upload Video** and **Upload Pose** (buttons or drag & drop).
3. Navigate frames, select a player, and correct keypoints.
4. **Export .pkl** (top-right).

## Expected `.pkl` format

A list of per-frame dicts:

```python
[{"frame_idx": int,
  "tracks": [{"track_id": int,
              "keypoints": ndarray(N, 2) float32,   # x, y
              "scores":    ndarray(N,)  float32,
              "bbox":      ndarray(4,)  float32}]},  # x1, y1, x2, y2
 ...]
```

## Project layout

```
perender/
  app.py           # QApplication bootstrap + stylesheet
  main_window.py   # dashboard layout, workflow, shortcuts
  canvas.py        # zoom / pan / pick / hover pose canvas
  data_model.py    # load / edit / save .pkl
  commands.py      # undo/redo commands (move, L/R swap)
  skeletons.py     # keypoint-set definitions (names, edges, colours, L/R pairs)
  video_loader.py  # OpenCV random-access frame reader
  style.qss        # dashboard theme
run.py             # launcher
```
