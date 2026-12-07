# Weightroom Cam

A webcam coach for squats in a home gym. A side-on webcam tracks a bright sticker on the bar's sleeve end, plays a live audio cue when the squat is deep enough, and analyses bar velocity, acceleration and bar path after each set.

The domain language is defined in [GLOSSARY.md](GLOSSARY.md), the plan and deferred ideas are in [docs/roadmap.md](docs/roadmap.md), and decisions are recorded in [docs/adr/](docs/adr/).

## Status

Steps 1–4 of the MVP are built: colour tracking, rep detection, Depth Fraction, a live Session with Depth Calibration and audio cues, a Set Report after each Set, and a browser UI ([roadmap](docs/roadmap.md)). Nothing has been tested on real footage yet; that's Step 5 on the gym laptop. How accurate each measure is at 30 fps: [docs/accuracy.md](docs/accuracy.md).

## Try it

Requires [uv](https://docs.astral.sh/uv/).

```bash
uv sync
uv run weightroom-cam demo-videos demo/          # write generated calibration and set videos
uv run weightroom-cam analyse demo/calibration.avi demo/set.avi
```

```
Rack Height 520 px; 3 reps; Depth Threshold 95%
  Rep 1: 100.0%  deep
  Rep 2:  97.0%  deep
  Rep 3:  85.0%  SHORT
```

The first rep of the calibration video must be taken to true depth. It sets the Depth Line.

### In the browser (recommended)

```bash
uv run weightroom-cam serve                    # webcam 0, then open http://localhost:8000
uv run weightroom-cam serve --lan              # also reachable from your phone on home Wi-Fi
uv run weightroom-cam serve --video demo/session.avi --realtime
```

The page shows:
- the live camera, with the Depth Line, Depth Threshold and a Depth Fraction bar drawn on it
- buttons to accept or redo a calibration, reuse a saved one, set the bar weight, and start or end a Set
- the current Set's reps as they finish
- a Set Report with a Bar Path plot after each Set

Audio cues play from the laptop, not the browser. `--lan` has no login, so use it only on a network you trust.

### In the terminal

```bash
uv run weightroom-cam live                     # webcam 0, keyboard commands
uv run weightroom-cam live --video demo/session.avi --realtime
```

1. With the bar racked and still, the app learns Rack Height.
2. Calibrate: unrack the empty bar, squat once to true depth, rerack. The app saves the bottom frame to `data/calibration_bottom.jpg` and asks you to accept it (`y`) or redo it (`r`). `u` reuses the last saved calibration instead.
3. Optionally type `w 100` to set the bar weight, so Peak Force can be worked out.
4. Lift. A high tone sounds when a rep reaches the Depth Threshold, and a low buzz sounds if a rep turns around before reaching it.
5. After you rerack, the Set Report prints:

```
Set: 3 reps, 100 kg, Depth Threshold 95%
  rep   depth         at depth   down     up    mean v    peak v    peak a   peak F
    1    100%  deep      0.30s   1.2s   0.9s      0.59      0.93       2.9    1273N
    2     97%  deep      0.20s   1.2s   0.9s      0.57      0.89       2.8    1262N
    3     85%  SHORT     0.00s   1.2s   0.9s      0.50      0.79       2.5    1229N
  (velocities m/s, accelerations m/s²)
```

Scale comes from the 450 mm plate, measured while the loaded bar sits still in the rack. Until a plate is seen, speeds are in px/s.

Everything goes under `data/`, which is gitignored:
- `training.sqlite`: the Training Log
- `clips/`: one clip per Set, plus its Bar Path plot as SVG
- `calibration.json`: the last confirmed calibration

### Settings

An optional `weightroom-cam.toml` in the folder you run from sets defaults. Command-line flags override it.

```toml
threshold = 0.95          # Depth Threshold
camera = 0
exposure = -7             # manual exposure, driver units; omit for auto
plate_diameter_mm = 450
# mm_per_px = 3.3         # fixed Scale instead of measuring the plate
clips = true
data_dir = "data"
```

Sound plays through Windows' built-in `winsound`. Elsewhere (e.g. WSL) the cue is a terminal bell plus text. At exit, the app prints the cue latency measured from frame capture. That figure doesn't include camera or driver buffering.

## Develop

```bash
uv run pytest
uv run ruff check . && uv run ruff format --check .
```

The tests run against generated footage (`weightroom_cam.synth`), which has known ground truth. Real footage arrives in Step 5: see [docs/gym-setup.md](docs/gym-setup.md).
