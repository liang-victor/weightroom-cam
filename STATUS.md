# Status

Webcam coach for home-gym squats: live depth cue, bar velocity, acceleration and bar path from a side-on 30 fps webcam.

Updated: 2026-12-05 · State: working

## Where I left off
- Steps 1–4 of the MVP are built and tested on generated footage only (60 tests). They're in a stack of PRs: #6 (live Session and audio cues) → #7 (Set Report, plate scale, Training Log) → #8 (browser UI). Step 1 is on `main`.
- No real webcam, `winsound` audio or real browser has been tried yet: the WSL dev box has none of them.
- Accuracy at 30 fps: velocity ±5–6%, peak acceleration ±25% ([docs/accuracy.md](docs/accuracy.md)).
- `serve` used to hang on shutdown while a browser was streaming video; that's fixed in #8.

## Next
- [ ] Review the PR stack #6 → #7 → #8 and merge it bottom-up into `main`.
- [ ] Step 5 (#5) on the gym laptop: follow [docs/gym-setup.md](docs/gym-setup.md) and bring back clips from `data/clips/`.
- [ ] Turn real clips into test fixtures; tune the tracker's colour range (not yet configurable), the Depth Threshold and smoothing.
- [ ] Design voice control (deferred; see [docs/roadmap.md](docs/roadmap.md)).

## Recent
- 2026-12-05: Design grilling (glossary, ADR 0001, roadmap, issues #1–#5); built Steps 1–4 test-first; repo public with noreply email.

## Blocked on / open questions
- Step 5 needs the gym laptop, the real webcam and a fluorescent sticker on the sleeve end.
- Calibration uses the first rep of the calibration Set. Is that right for a multi-rep empty-bar warm-up?
