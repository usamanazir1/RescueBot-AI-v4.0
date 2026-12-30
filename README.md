# RescueBot AI v4.0

### Autonomous Search and Rescue Simulator

![Python 3.12](https://img.shields.io/badge/Python-3.12-blue) ![Windows 11](https://img.shields.io/badge/Platform-Windows%2011-0078D6) ![MIT License](https://img.shields.io/badge/License-MIT-green) ![Academic Project](https://img.shields.io/badge/Type-Academic%20Project-lightgrey)

**Fall 2026 Semester Project** · BS Artificial Intelligence  
**Instructor** — Dr Muzammil Ur Rehman  
**Subject** — Robotics |
**Section** — 7th-1M

## Group Members

**Section** — 7th-1M

| Roll number | Name |
| --- | --- |
| F23BARIN1M01233 | Usama Nazir |
| F23BARIN1M01043 | Sameer Ahmed |
| F23BARIN1M01018 | Zainab Syed |
| F23BARIN1M01047 | M. Umair |
| F23BARIN1M01036 | Hassan Ali |

One or two robots search a partially mapped disaster site. A virtual camera supplies scene images to YOLOX-Tiny. A person detection adds a destination to the robot's shared map. The same model powers two independent tools for analyzing local photos and tracking people in recorded video. All three modes work without physical robotics hardware or a webcam.

![Live dashboard with two robots, planned routes, battery status and event log](docs/mission.png)

## Contents

- [Group Members](#group-members)
- [Quick Start](#start-on-windows-11-with-vs-code)
- [Features](#features)
- [1. Mission and Virtual Camera](#1-mission-and-virtual-camera)
- [2. Images](#2-images)
- [3. Video](#3-video)
- [Controls](#controls)
- [How Decisions Are Made](#how-decisions-are-made)
- [Understanding the Results](#understanding-the-results)
- [Technology Stack](#technology-stack)
- [Project Structure](#project-structure)
- [Testing and Troubleshooting](#project-files-and-troubleshooting)
- [Model and Asset Credits](#model-and-asset-credits)
- [License](#license)

## Features

- **Autonomous multi-robot search** with a shared occupancy map, frontier exploration, priority-based victim selection and battery-aware return-to-base charging.
- **Virtual camera + YOLOX-Tiny inference** over synthetic disaster scenes, with a cached or fresh inference mode and a per-cell audit CSV.
- **Planner comparison** of A*, BFS and Dijkstra on identical maps, with background analytics and PDF report export.
- **Standalone image analysis** with confidence tuning, annotated output, per-person crops and a detection CSV.
- **Standalone video tracking** with short-term ID assignment, peak and estimated headcount, annotated MP4 export and per-frame CSV.
- **Mission history** in SQLite, live dashboard, thermal overlay, offline speech announcements and a reproducible test suite.



## Start on Windows 11 with VS Code

1. Install 64-bit Python 3.12 with the Python launcher. Install VS Code with Microsoft's Python and Python Debugger extensions.
2. Extract the ZIP to a writable folder, for example `E:\Projects\RescueBot-AI-v4.0`. Open the folder containing `main.py` using **File → Open Folder**.
3. Choose **Terminal → New Terminal**. In PowerShell run the commands below. Internet access is needed for the initial package installation.

```powershell
py -3.12 --version
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe main.py
```

The commands use the project's own Python directly. No activation or PowerShell policy changes are required. On later runs use only the last command or press **F5** and select **RescueBot AI**. For editor autocomplete use **Ctrl+Shift+P → Python: Select Interpreter** and select the project's `.venv`.

**Alternative launcher** — double-click `run.bat` in the extracted folder. It will create the environment if needed, install the packages on its first run and start the simulator. After installation, missions run locally without a network connection or API key.

## 1. Mission and virtual camera

1. Leave **Random 1–30** selected and press **Space**. Use the upper + or − buttons before starting to choose the scenario population manually. Click the count to return to random. Robots are never given the population as a stopping target.
2. Watch **Virtual Camera**. The default **Last hit** view holds the latest person detection, including the unit, map cell, tick and confidence. Before the first hit it shows the latest scan. Click **Last hit** to switch to the newest scanned cell. Colored crosses on the map show simulated critical (red), injured (yellow), stable (blue) and assisted (green) states.
3. The lower + and − controls change speed. Click an unoccupied mapped floor cell to simulate temporary debris. The robots can keep moving after detected and assisted counts match because other cells may still be unexplored.
4. When the mission finishes, check the reachable floor tally, then open **Analytics**. Wait for all three runs to finish and click **Export PDF** for a report with the comparison. **History** lists completed missions.

### How YOLO controls the robot

The simulation uses a discrete virtual camera. It presents an image for each newly observed floor cell using nine synthetic views from `assets/scenes.png`. Six show a person and three are empty. The world builder assigns these views to the map. The camera knows which cell it is inspecting, so each box can be associated with that cell. It does not estimate depth or render a continuous 3D environment.

YOLOX processes BGR pixels padded to 416 × 416 through OpenCV DNN. A COCO person score above 40% after filtering and non-maximum suppression (IoU threshold 0.45) adds the cell to the detected set. Robots then choose destinations from those observations. An empty result does not create a rescue target. A missed person can remain undiscovered. The tests include a forced empty detector to verify that hidden victim coordinates cannot bypass inference.

**Cache on** runs YOLO once for each distinct scene in the mission and reuses results for identical pixels. Tap **C** or click the cache button for fresh inference on each newly surveyed floor cell from that point forward. Fresh mode is slower, particularly at high playback speed. The audit CSV lists every cell, unit, tick, scene, box count, highest confidence and whether inference ran again. The model detects people only. Priority labels are supplied by the scenario after detection. They are not medical predictions.

## 2. Images

Select **Images** or press **4**. Click **Try sample** for the bundled synthetic scene sheet, or **Open image** for a JPG, PNG, BMP or WebP. The count and boxes show detected people. Adjust confidence in 5% steps to rerun the photo. **Save image + crops** writes an annotated JPEG, a separate unannotated crop for each box and a detection CSV. **Open results** opens the saved folder on Windows.

![Image analysis](docs/image.png)

## 3. Video

Select **Video** or press **5**. Choose a local MP4, AVI, MOV, MKV or M4V. Codec support depends on OpenCV. **Open video** previews the input. **Open + export** processes a file and saves a silent annotated MP4 plus a per-frame CSV. You can also click **Export video** after preview finishes to run it again. Adjust confidence before opening the file.

Use **Pause** or **Space** to pause and resume. Leaving the tab pauses a running file. Return and resume to finish. Stop ends processing and can leave a partial export. The optional camera buttons preview a local webcam without recording. Stop one source before opening another.

![Video tracking and estimated count](docs/video.png)

The tracker assigns temporary IDs using one-to-one box overlap with a 0.27 cutoff. Tracks expire after a gap of more than ten frames. **People in frame** is the current count. **Peak people** is the largest simultaneous count. The total IDs estimate how many people appeared. Crossings, motion, re-entry and occlusion can cause duplicate or swapped IDs. Results are not identity recognition or an exact unique headcount.

Media exports are stored in timestamped folders under `output/media/`. The images and video frames are processed locally. Use authorized media and keep private outputs out of public repositories. This is an academic simulation. It has not been validated for emergency operations.

![Comparison of three planners and the current mission graph](docs/analytics.png)

[Open a sample PDF with the comparison table](docs/sample-report.pdf)

## Controls

| Key or button | Action |
| --- | --- |
| Space | Start, pause, resume or repeat a finished mission |
| S | Cycle through Earthquake, Fire emergency, Collapse, Industrial and Random terrain |
| A | Cycle through A*, BFS and Dijkstra |
| B | Toggle one or two units |
| R / New map | Generate a new seed |
| Replay | Reset to the same seed |
| T / V | Toggle thermal view / offline voice |
| + or − | Change speed from 0.5× to 8× |
| 1 / 2 / 3 / 4 / 5 | Mission, Analytics, History, Images, Video |
| C | Toggle reuse of identical camera results in Mission |
| P | Export a PDF snapshot |
| Esc | Quit |

Changing the map, planner or team during an unfinished run pauses it. Repeat the same action to discard the run. Other tabs pause the mission. Return to Mission and press Space to resume.

## How decisions are made

- **Sensing.** Both robots reveal cells in a four-cell radius and share one occupancy map. The thermal overlay highlights unassisted detections. Sensing uses distance and can pass through walls in this simplified model.
- **Coordination.** Each tick, a robot selects a reachable detected victim, with critical cases first, then injured, then stable, using distance to break ties. It reserves its goal for that tick. Otherwise it selects a known free cell bordering unknown space, balancing distance, risk, separation from other goals and how much new area it can reveal.
- **Planning.** Robots move horizontally or vertically through mapped cells. Fire, walls and temporary debris are impassable. A* uses Manhattan distance. A* and Dijkstra charge 1 per normal move, 4 in smoke and 7 in striped risk zones. BFS counts every move as 1. The planner runs again on each tick. Temporary debris can also appear automatically every 29 ticks.
- **Power.** Capacity is 160 units. Normal movement costs 1 energy unit and entering smoke or risk costs 2. When remaining power falls to the known home distance plus a 16-unit reserve, a robot returns using shortest-step BFS in economy mode at 1 unit per move. Charging restores 20 units per tick.
- **Stopping rule.** The robots finish only when no known floor reachable from base borders unknown space and every detected victim has been assisted. Temporary debris cannot hide a frontier permanently. Sensing every reachable cell does not require driving over each cell. There is no fixed victim target or mission timeout. Background benchmark replays have a 3,000-tick guard.
- **Simulation scope.** The grid uses classical search and rule-based coordination. Units can occupy the same cell. Fire and smoke are fixed within each map. Assistance represents arrival at the victim, without physical extraction.

## Understanding the results

Analytics runs three new missions using the current scenario, seed and team size. Each planner receives the same initial map. Manual clicks are excluded and automatic debris follows the routes, so later conditions can differ. The graph shows the current interactive mission. Its assistance series is the percentage of currently detected victims assisted. This percentage may drop as new victims are detected. Moves count total grid steps across both units. Nodes count route-search expansions, including return paths. Time sums elapsed route-search milliseconds and excludes inference, rendering and frontier selection. Machine load affects timing. Map coverage includes every observed cell, even walls. A run can finish below 100% coverage.

In the bundled sample PDF, Earthquake seed 2027 with two robots and A* yielded 16 detections and 16 assists. The sensors mapped all 381 reachable floor cells using 8 distinct camera images and 373 reused results. Coverage over all 600 map cells was 92.3%. The sample is one reproducible test case. New launches pick a random seed.

## Technology Stack

| Layer | Tools |
| --- | --- |
| Language | Python 3.12 |
| Desktop UI | Pygame 2.6 |
| Detection & video | OpenCV DNN + YOLOX-Tiny ONNX (`opencv-python-headless`) |
| Data & plotting | NumPy, Matplotlib |
| Reports | ReportLab |
| Speech | pyttsx3 (Windows SAPI) |
| Persistence | SQLite (standard library) |

## Project Structure

```text
RescueBot-AI-v4.0/
├── main.py                  # Pygame dashboard, input, speech and background jobs
├── engine.py                # Maps, pathfinding, sensors, team logic and comparisons
├── camera.py                # Virtual views, model calls and per-cell evidence
├── vision.py                # OpenCV ONNX detector, tracker, file I/O and exports
├── records.py               # SQLite history and PDF generation
├── tests.py                 # Automated checks
├── requirements.txt         # Python dependencies
├── run.bat                  # One-click Windows launcher
├── assets/scenes.png        # Nine synthetic camera scenes (6 with people, 3 empty)
├── models/                  # YOLOX-Tiny ONNX model and its Apache-2.0 license
├── docs/                    # Screenshots and a sample analytics PDF
└── output/                  # Generated at runtime (excluded from Git)
```

## Project files and troubleshooting

| File | Purpose |
| --- | --- |
| `main.py` | Resizable Pygame window, dashboard, input, speech and background jobs |
| `camera.py` | Virtual views, model calls and per-cell evidence |
| `vision.py` | OpenCV ONNX detector, tracker, file input, crops and video export |
| `engine.py` | Maps, pathfinding, sensors, team logic and comparisons |
| `records.py` | SQLite history and PDF generation with ReportLab, NumPy and Matplotlib |
| `tests.py` | Full-area search, custom counts, 30 scenario combinations, routing, charging and model smoke test |
| `output/` | Created automatically for completed runs, PDF snapshots and local history |

Run checks with `.\.venv\Scripts\python.exe tests.py`. Finished missions generate `output/run-N.pdf` and `output/run-N-camera.csv` plus a row in `output/missions.sqlite`. Manual snapshots use a timestamp. History displays the ten most recent runs. Keep the window open until the PDF save message appears.

If the Python launcher reports a missing version, run `py -0p` and install Python 3.12 if absent. For missing packages repeat the install command from the project folder. If speech is unavailable, check the Windows speech voice and audio output. The mission log works with speech disabled. For GitHub, upload the extracted source files and the assets, docs and models folders together so the screenshots render. Exclude local environments and generated output.


## Model and asset credits

The nine fictional training scenes were generated for this project. Screenshots and the sample report show application runs, not a field accuracy study.

The unmodified [YOLOX-Tiny ONNX model](https://github.com/Megvii-BaseDetection/YOLOX/releases/download/0.1.1rc0/yolox_tiny.onnx) comes from [Megvii-BaseDetection / YOLOX](https://github.com/Megvii-BaseDetection/YOLOX), release 0.1.1rc0, under the [Apache 2.0 license](models/LICENSE-YOLOX.txt). The model is pretrained. No project-specific model training is claimed.

SHA-256 of the included model is `427cc366d34e27ff7a03e2899b5e3671425c262ea2291f88bb942bc1cc70b0f7`.

## License

The project source code is released under the [MIT License](LICENSE). The bundled pretrained YOLOX-Tiny ONNX model is separately licensed under Apache 2.0; see [models/LICENSE-YOLOX.txt](models/LICENSE-YOLOX.txt).
