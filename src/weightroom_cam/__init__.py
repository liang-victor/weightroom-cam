"""Webcam bar tracking for home-gym squats."""

from __future__ import annotations

import argparse
from pathlib import Path

from weightroom_cam.depth import DEFAULT_DEPTH_THRESHOLD


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="weightroom-cam")
    commands = parser.add_subparsers(dest="command", required=True)

    demo = commands.add_parser("demo-videos", help="write generated calibration and set videos")
    demo.add_argument("folder", type=Path)

    analyse = commands.add_parser("analyse", help="analyse a Set video against a calibration video")
    analyse.add_argument("calibration", type=Path, help="video whose first Rep is at true depth")
    analyse.add_argument("set", type=Path, help="video of the Set to analyse")
    analyse.add_argument(
        "--threshold",
        type=float,
        default=DEFAULT_DEPTH_THRESHOLD,
        help="Depth Threshold as a fraction (default %(default)s)",
    )

    args = parser.parse_args(argv)
    if args.command == "demo-videos":
        _demo_videos(args.folder)
    else:
        _analyse(args.calibration, args.set, args.threshold)


def _demo_videos(folder: Path) -> None:
    from weightroom_cam.synth import SquatScript, squat_motion, write_video

    folder.mkdir(parents=True, exist_ok=True)
    write_video(folder / "calibration.avi", squat_motion(SquatScript(rep_depths=[1.0])))
    write_video(folder / "set.avi", squat_motion(SquatScript(rep_depths=[1.0, 0.97, 0.85])))
    print(f"Wrote {folder / 'calibration.avi'} and {folder / 'set.avi'}")


def _analyse(calibration_video: Path, set_video: Path, threshold: float) -> None:
    from weightroom_cam.pipeline import analyse_set, calibrate_from_video

    calibration = calibrate_from_video(calibration_video)
    result = analyse_set(set_video, calibration, threshold)
    print(
        f"Rack Height {result.rack_height:.0f} px; {len(result.reps)} reps; Depth Threshold {threshold:.0%}"
    )
    for n, r in enumerate(result.reps, 1):
        verdict = "deep" if r.depth.reached_depth else "SHORT"
        print(f"  Rep {n}: {r.depth.max_fraction:6.1%}  {verdict}")
