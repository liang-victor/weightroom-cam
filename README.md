# Weightroom Cam

A webcam coach for squats in a home gym. A side-on webcam tracks a bright sticker on the bar's sleeve end, plays a live audio cue when the squat is deep enough, and analyses bar velocity, acceleration and bar path after each set.

The domain language is defined in [GLOSSARY.md](GLOSSARY.md), the plan and deferred ideas are in [docs/roadmap.md](docs/roadmap.md), and decisions are recorded in [docs/adr/](docs/adr/).

## Status

Steps 1–2 of the MVP are built: colour tracking, rep detection, Depth Fraction, and a live Session with Depth Calibration and audio cues ([roadmap](docs/roadmap.md)). There's no post-set analysis or browser UI yet, and nothing has been tested on real footage.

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

### Live

```bash
uv run weightroom-cam live                     # webcam 0
uv run weightroom-cam live --video demo/session.avi --realtime
```

1. With the bar racked and still, the app learns Rack Height.
2. Calibrate: unrack the empty bar, squat once to true depth, rerack. The app saves the bottom frame to `data/calibration_bottom.jpg` and asks you to accept it (`y`) or redo it (`r`). `u` reuses the last saved calibration instead.
3. Lift. A high tone sounds when a rep reaches the Depth Threshold, and a low buzz sounds if a rep turns around before reaching it.

Sound plays through Windows' built-in `winsound`. Elsewhere (e.g. WSL) the cue is a terminal bell plus text. At exit, the app prints the cue latency measured from frame capture. That figure doesn't include camera or driver buffering.

## Develop

```bash
uv run pytest
uv run ruff check . && uv run ruff format --check .
```

The tests run against generated footage (`weightroom_cam.synth`), which has known ground truth. Real footage arrives in Step 5.
