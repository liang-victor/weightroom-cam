"""Frame sources: webcam or video file."""

from __future__ import annotations

import sys
import time
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np


@dataclass(frozen=True)
class Frame:
    image: np.ndarray
    captured_at: float  # time.perf_counter() when the frame was read
    fps: float


def read_frames(path: Path, *, realtime: bool = False) -> Iterator[Frame]:
    """Frames of a video file; with `realtime`, paced at the file's frame rate."""
    capture = cv2.VideoCapture(str(path))
    if not capture.isOpened():
        raise FileNotFoundError(path)
    fps = capture.get(cv2.CAP_PROP_FPS) or 30.0
    start = time.perf_counter()
    n = 0
    try:
        while True:
            if realtime:
                delay = start + n / fps - time.perf_counter()
                if delay > 0:
                    time.sleep(delay)
            ok, image = capture.read()
            if not ok:
                return
            yield Frame(image, time.perf_counter(), fps)
            n += 1
    finally:
        capture.release()


def read_camera(
    index: int = 0,
    *,
    width: int = 1280,
    height: int = 720,
    fps: float = 30.0,
    exposure: float | None = None,
) -> Iterator[Frame]:
    """Frames from a webcam until the caller stops iterating.

    `exposure` is passed to the driver as-is (on Windows/DirectShow it's a
    log2 of seconds, e.g. -7 for ~1/128 s); None leaves auto exposure on.
    """
    backend = cv2.CAP_DSHOW if sys.platform == "win32" else cv2.CAP_ANY
    capture = cv2.VideoCapture(index, backend)
    if not capture.isOpened():
        raise RuntimeError(f"Could not open camera {index}")
    capture.set(cv2.CAP_PROP_FRAME_WIDTH, width)
    capture.set(cv2.CAP_PROP_FRAME_HEIGHT, height)
    capture.set(cv2.CAP_PROP_FPS, fps)
    # Keep the driver from queueing stale frames: latency matters for the Depth Cue.
    capture.set(cv2.CAP_PROP_BUFFERSIZE, 1)
    if exposure is not None:
        capture.set(cv2.CAP_PROP_AUTO_EXPOSURE, 0.25)  # "manual" for DirectShow
        capture.set(cv2.CAP_PROP_EXPOSURE, exposure)
    actual_fps = capture.get(cv2.CAP_PROP_FPS) or fps
    try:
        while True:
            ok, image = capture.read()
            if not ok:
                return
            yield Frame(image, time.perf_counter(), actual_fps)
    finally:
        capture.release()
