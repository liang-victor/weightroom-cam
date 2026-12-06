"""Video file in, analysed Set out."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np

from weightroom_cam.depth import (
    DEFAULT_DEPTH_THRESHOLD,
    DepthCalibration,
    RepDepth,
    assess_rep,
    calibrate,
)
from weightroom_cam.reps import Rep, segment_set
from weightroom_cam.tracking import ColourTracker, Tracker


@dataclass(frozen=True)
class Track:
    """Bar Marker position per frame; NaN where it wasn't found.

    Heights are pixels measured up from the bottom of the frame.
    """

    xs: np.ndarray
    heights: np.ndarray
    fps: float


@dataclass(frozen=True)
class RepResult:
    rep: Rep
    depth: RepDepth


@dataclass(frozen=True)
class SetAnalysis:
    rack_height: float
    reps: list[RepResult]


def track_video(path: Path, tracker: Tracker | None = None) -> Track:
    tracker = tracker or ColourTracker()
    capture = cv2.VideoCapture(str(path))
    if not capture.isOpened():
        raise FileNotFoundError(path)
    fps = capture.get(cv2.CAP_PROP_FPS) or 30.0
    xs, heights = [], []
    last = None
    while True:
        ok, frame = capture.read()
        if not ok:
            break
        found = tracker.locate(frame, near=last)
        if found is None:
            xs.append(np.nan)
            heights.append(np.nan)
        else:
            last = (found.x, found.y)
            xs.append(found.x)
            heights.append(frame.shape[0] - found.y)
    capture.release()
    return Track(np.array(xs), np.array(heights), fps)


def calibrate_from_video(path: Path, tracker: Tracker | None = None) -> DepthCalibration:
    """Depth Calibration from a video whose first Rep is taken to true depth."""
    track = track_video(path, tracker)
    segmentation = segment_set(track.heights, track.fps)
    if not segmentation.reps:
        raise ValueError(f"No rep found in calibration video {path}")
    return calibrate(track.heights, segmentation.reps[0])


def analyse_set(
    path: Path,
    calibration: DepthCalibration,
    threshold: float = DEFAULT_DEPTH_THRESHOLD,
    tracker: Tracker | None = None,
) -> SetAnalysis:
    track = track_video(path, tracker)
    segmentation = segment_set(track.heights, track.fps)
    reps = [
        RepResult(rep, assess_rep(track.heights, rep, calibration, threshold)) for rep in segmentation.reps
    ]
    return SetAnalysis(segmentation.rack_height, reps)
