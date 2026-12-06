# Weightroom Cam

A webcam coach for squats in a home gym. A side-on webcam tracks a bright sticker on the bar's sleeve end, plays a live audio cue when the squat is deep enough, and analyses bar velocity, acceleration and bar path after each set.

The domain language is defined in [GLOSSARY.md](GLOSSARY.md), the plan and deferred ideas are in [docs/roadmap.md](docs/roadmap.md), and decisions are recorded in [docs/adr/](docs/adr/).

## Status

**Step 1 of the MVP is done** ([#1](https://github.com/liang-victor/weightroom-cam/issues/1)). That covers colour tracking, rep detection and Depth Fraction, all on video files. There's no live camera, no audio and no UI yet.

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

## Develop

```bash
uv run pytest
uv run ruff check . && uv run ruff format --check .
```

The tests run against generated footage (`weightroom_cam.synth`), which has known ground truth. Real footage arrives in Step 5.
