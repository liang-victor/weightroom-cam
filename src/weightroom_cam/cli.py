"""Command line entry point: `weightroom-cam`."""

from __future__ import annotations

import argparse
import logging
import queue
import sys
import threading
from pathlib import Path

import cv2

from weightroom_cam.config import load_config, with_overrides
from weightroom_cam.report import SetReport


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="weightroom-cam")
    commands = parser.add_subparsers(dest="command", required=True)

    demo = commands.add_parser("demo-videos", help="write generated calibration, set and session videos")
    demo.add_argument("folder", type=Path)

    analyse = commands.add_parser("analyse", help="analyse a Set video against a calibration video")
    analyse.add_argument("calibration", type=Path, help="video whose first Rep is at true depth")
    analyse.add_argument("set", type=Path, help="video of the Set to analyse")
    _threshold_arg(analyse)

    live = commands.add_parser("live", help="run a live Session with audio cues")
    source = live.add_mutually_exclusive_group()
    source.add_argument("--camera", type=int, help="webcam index (default 0)")
    source.add_argument("--video", type=Path, help="play a video file instead of the webcam")
    live.add_argument("--realtime", action="store_true", help="pace --video at its frame rate")
    live.add_argument("--exposure", type=float, help="manual camera exposure, driver units (e.g. -7)")
    live.add_argument("--data", type=str, dest="data_dir", help="folder for saved data (default data)")
    live.add_argument("--mm-per-px", type=float, dest="mm_per_px", help="fixed scale; skips the plate")
    live.add_argument("--plate-mm", type=float, dest="plate_diameter_mm", help="plate diameter (default 450)")
    live.add_argument("--no-clips", action="store_false", dest="clips", default=None, help="don't save clips")
    _threshold_arg(live)

    args = parser.parse_args(argv)
    if args.command == "demo-videos":
        _demo_videos(args.folder)
    elif args.command == "analyse":
        _analyse(args.calibration, args.set, args.threshold or load_config().threshold)
    else:
        _live(args)


def _threshold_arg(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--threshold", type=float, help="Depth Threshold as a fraction (default 0.95)")


def _demo_videos(folder: Path) -> None:
    from weightroom_cam.synth import SquatScript, session_motion, squat_motion, write_video

    folder.mkdir(parents=True, exist_ok=True)
    write_video(folder / "calibration.avi", squat_motion(SquatScript(rep_depths=[1.0])))
    write_video(folder / "set.avi", squat_motion(SquatScript(rep_depths=[1.0, 0.97, 0.85])))
    write_video(
        folder / "session.avi",
        session_motion([SquatScript(rep_depths=[1.0]), SquatScript(rep_depths=[1.0, 0.97, 0.85])]),
        plate_radius=68.0,
    )
    print(f"Wrote calibration.avi, set.avi and session.avi to {folder}")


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


def set_summary(report: SetReport) -> str:
    """Per-Rep table for the terminal."""
    v_unit = "m/s" if report.units == "m" else "px/s"
    a_unit = "m/s²" if report.units == "m" else "px/s²"
    weight = f"{report.weight_kg:g} kg" if report.weight_kg else "weight not set"
    lines = [f"Set: {len(report.reps)} reps, {weight}, Depth Threshold {report.threshold:.0%}"]
    lines.append(
        f"  {'rep':>3}  {'depth':>6}  {'':5}  {'at depth':>8}  {'down':>5}  {'up':>5}"
        f"  {'mean v':>8}  {'peak v':>8}  {'peak a':>8}  {'peak F':>7}"
    )
    for n, r in enumerate(report.reps, 1):
        force = f"{r.peak_force_n:6.0f}N" if r.peak_force_n else f"{'—':>7}"
        lines.append(
            f"  {n:>3}  {r.max_fraction:6.0%}  {'deep' if r.reached_depth else 'SHORT':5}"
            f"  {r.time_at_depth_s:7.2f}s  {r.eccentric_s:4.1f}s  {r.concentric_s:4.1f}s"
            f"  {r.mean_concentric_velocity:8.2f}  {r.peak_concentric_velocity:8.2f}"
            f"  {r.peak_concentric_acceleration:8.1f}  {force}"
        )
    lines.append(f"  (velocities {v_unit}, accelerations {a_unit})")
    return "\n".join(lines)


LIVE_HELP = """\
Keys (type, then Enter):
  y  accept the proposed Depth Calibration    r  redo calibration
  u  reuse the last saved calibration         s / e  force a Set to start / end
  w <kg>  set bar weight (w alone clears it)  q  quit"""


def _live(args: argparse.Namespace) -> None:
    from weightroom_cam.audio import default_sink
    from weightroom_cam.live import RackHeightLearned, RepFinished, SetStarted
    from weightroom_cam.plots import bar_path_svg
    from weightroom_cam.session import (
        CalibrationFailed,
        CalibrationProposed,
        CalibrationStore,
        CueFired,
        ScaleMeasured,
        Session,
        SetAnalysed,
        WeightSet,
        run_session,
    )
    from weightroom_cam.tracking import ColourTracker
    from weightroom_cam.training_log import TrainingLog
    from weightroom_cam.video import read_camera, read_frames

    config = with_overrides(
        load_config(),
        threshold=args.threshold,
        camera=args.camera,
        exposure=args.exposure,
        data_dir=args.data_dir,
        mm_per_px=args.mm_per_px,
        plate_diameter_mm=args.plate_diameter_mm,
        clips=args.clips,
    )
    data = Path(config.data_dir)
    logging.basicConfig(level=logging.WARNING, format="%(message)s")
    frames = (
        read_frames(args.video, realtime=args.realtime)
        if args.video
        else read_camera(config.camera, exposure=config.exposure)
    )
    first = next(iter(frames))
    store = CalibrationStore(data / "calibration.json")
    session = Session(
        first.fps,
        default_sink(),
        threshold=config.threshold,
        store=store,
        log=TrainingLog(data / "training.sqlite"),
        clips_dir=data / "clips" if config.clips else None,
        mm_per_px=config.mm_per_px,
        plate_diameter_mm=config.plate_diameter_mm,
    )

    print(LIVE_HELP)
    if store.saved_at():
        print(f"A calibration from {store.saved_at()} is saved: press u to reuse it.")
    print("Calibrate: unrack the empty bar, squat once to true depth, rerack.")

    keys: queue.Queue[str] = queue.Queue()
    stop = threading.Event()

    def read_keys() -> None:
        for line in sys.stdin:
            if line.strip().lower() == "q":
                stop.set()
                return
            keys.put(line)

    threading.Thread(target=read_keys, daemon=True).start()
    latencies: list[float] = []
    rep_number = 0

    def show(event) -> None:
        nonlocal rep_number
        match event:
            case RackHeightLearned(height=h):
                print(f"Rack Height learned: {h:.0f} px")
            case SetStarted():
                rep_number = 0
                print("Set started")
            case RepFinished(max_fraction=f, reached_depth=deep):
                rep_number += 1
                print(f"  Rep {rep_number}: {f:.0%} {'deep' if deep else 'SHORT'}")
            case CueFired(latency_s=latency):
                latencies.append(latency)
            case ScaleMeasured(mm_per_px=scale):
                print(f"Scale from the plate: {scale:.2f} mm/px")
            case WeightSet(weight_kg=kg):
                print(f"Bar weight: {kg:g} kg" if kg else "Bar weight cleared")
            case SetAnalysed(report=report, clip=clip):
                print(set_summary(report))
                if clip:
                    svg = clip.with_suffix(".svg")
                    svg.write_text(bar_path_svg(report))
                    print(f"  clip {clip}, Bar Path {svg}")
            case CalibrationProposed(calibration=c, bottom_frame=image):
                path = data / "calibration_bottom.jpg"
                path.parent.mkdir(parents=True, exist_ok=True)
                cv2.imwrite(str(path), image)
                print(
                    f"Calibration: standing {c.standing_height:.0f} px, Depth Line {c.depth_line:.0f} px."
                    f" Check the bottom frame in {path}, then y to accept or r to redo."
                )
            case CalibrationFailed(reason=reason):
                print(f"Calibration failed: {reason}. Try the calibration Set again.")

    def until_stopped():
        yield first
        for frame in frames:
            if stop.is_set():
                return
            yield frame

    try:
        run_session(until_stopped(), session, ColourTracker(), on_event=show, commands=keys)
    except KeyboardInterrupt:
        pass
    if latencies:
        ms = sorted(x * 1000 for x in latencies)
        print(f"Cue latency after capture: median {ms[len(ms) // 2]:.0f} ms, worst {ms[-1]:.0f} ms")
