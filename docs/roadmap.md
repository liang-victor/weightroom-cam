# Roadmap

Each step is tracked as a GitHub issue. Terms are defined in [GLOSSARY.md](../GLOSSARY.md), and decisions are recorded in [docs/adr/](adr/).

## MVP: squat, side view, live depth cue

| Step | What | Issue |
|---|---|---|
| 1 | Generated test videos, colour tracker, rep detection, Depth Fraction | [#1](https://github.com/liang-victor/weightroom-cam/issues/1) |
| 2 | Live loop with Depth Calibration and audio cues | [#2](https://github.com/liang-victor/weightroom-cam/issues/2) |
| 3 | Post-set analysis and storage | [#3](https://github.com/liang-victor/weightroom-cam/issues/3) |
| 4 | FastAPI web page with live video | [#4](https://github.com/liang-victor/weightroom-cam/issues/4) |
| 5 | Home-gym trial on the Windows laptop and real footage | [#5](https://github.com/liang-victor/weightroom-cam/issues/5) |

### Settled design (summary)

- **Stack:** Python 3.13, `uv`, OpenCV, NumPy/SciPy, FastAPI and pytest. Development happens in WSL2 against video files; the app runs on a Windows laptop (i5-10610U, integrated graphics, 16 GB).
- **Camera:** a side (sagittal) view only, from a 30 fps webcam.
- **Tracking:** a bright sticker on the sleeve end, tracked by colour, behind an interface so an ArUco tracker can be added later. See [bar-marker-options.md](bar-marker-options.md).
- **Depth:** judged from bar height against a per-Session Depth Calibration, not from pose estimation ([ADR 0001](adr/0001-depth-from-bar-height.md)).
- **Depth Threshold:** one configurable threshold (default 95%) decides the live Depth Cue, the post-set "reached depth" verdict and Time at Depth.
- **Analysis timing:** the Depth Cue and the Short Rep tone are live; everything else is computed after the Set, on a smoothed signal.
- **Set boundaries:** detected automatically from Rack Height and stillness, with a keyboard override.
- **Scale:** from a 450 mm plate detected while the bar is at rest, with a manual override in config. Until scale is known, velocities are in px/s.
- **Bar weight:** optional, typed at the keyboard; force is shown only when it's known.
- **UI:** one Python process serves a browser page (live video and summaries); audio plays from Python. Localhost by default, with a `--lan` option.
- **Storage:** SQLite for metrics and one clip per Set, under the gitignored `data/` folder.

## Deferred: for later investigation

- **Voice control**: start and end Sets by voice, and set the bar weight. Candidates: offline speech recognition with Vosk or whisper.cpp. Open problems are background noise (plates clanging, music) and choosing command words. Planned as its own design session once the MVP works.
- **Bar Path quality**: research what counts as a good squat bar path before adding drift metrics (furthest forward and back, distance from the starting point). Look at the Bar Path plots from real Sets first.
- **Pose estimation for a true depth check** (hip crease below the top of the knee): MediaPipe or YOLO-pose. Problems: the rack safeties can block the view of the hips and knees, and the CPU is limited. It would complement the bar-height check, not replace it ([ADR 0001](adr/0001-depth-from-bar-height.md)).
- **Frontal view** (from the front or back): bar tilt and knee cave. This needs its own feature set.
- **Other exercises**: bench press and deadlift. Each needs its own rep detection and checks (a deadlift has no depth check, for example).
- **ArUco marker tracking or scale**: depends on what we learn from real footage ([bar-marker-options.md](bar-marker-options.md)).
- **Markerless plate tracking**: a fallback for when no sticker is on the bar.
- **A better camera**: higher frame rate (60–120 fps) and manual exposure, for more trustworthy acceleration readings.
