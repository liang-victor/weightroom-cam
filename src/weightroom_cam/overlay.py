"""Drawing the Session's live state onto the camera image for the browser."""

from __future__ import annotations

import cv2
import numpy as np

from weightroom_cam.session import Session
from weightroom_cam.tracking import Point

DEPTH_LINE_BGR = (90, 90, 255)  # red-ish: the line to get below
THRESHOLD_BGR = (60, 200, 255)  # amber: the Depth Threshold
STANDING_BGR = (200, 200, 200)
MARKER_BGR = (255, 200, 60)
GOOD_BGR = (110, 210, 60)


def annotate(image: np.ndarray, found: Point | None, session: Session) -> np.ndarray:
    """A copy of `image` with the Depth Line, Depth Threshold, the tracked
    marker and a live Depth Fraction bar drawn on."""
    out = image.copy()
    h = out.shape[0]
    calibration = session.calibration

    if calibration is not None:
        threshold_height = calibration.standing_height - session.threshold * (
            calibration.standing_height - calibration.depth_line
        )
        _dashed_line(out, h - calibration.depth_line, DEPTH_LINE_BGR, 3)
        _dashed_line(out, h - threshold_height, THRESHOLD_BGR, 2)
        _dashed_line(out, h - calibration.standing_height, STANDING_BGR, 1)

    if found is not None:
        centre = (round(found.x), round(found.y))
        cv2.circle(out, centre, 16, MARKER_BGR, 2, cv2.LINE_AA)
        if calibration is not None:
            _fraction_bar(out, calibration.fraction(h - found.y), session.threshold)

    label = {"calibrating": "CALIBRATING", "awaiting_confirmation": "CHECK CALIBRATION"}.get(session.mode)
    if label:
        cv2.putText(out, label, (20, 40), cv2.FONT_HERSHEY_SIMPLEX, 1.0, (0, 0, 0), 5, cv2.LINE_AA)
        cv2.putText(out, label, (20, 40), cv2.FONT_HERSHEY_SIMPLEX, 1.0, (255, 255, 255), 2, cv2.LINE_AA)
    return out


def _dashed_line(image: np.ndarray, y: float, colour: tuple[int, int, int], thickness: int) -> None:
    y = round(y)
    if not 0 <= y < image.shape[0]:
        return
    for x in range(0, image.shape[1], 24):
        cv2.line(image, (x, y), (min(x + 14, image.shape[1] - 1), y), colour, thickness, cv2.LINE_AA)


def _fraction_bar(image: np.ndarray, fraction: float, threshold: float) -> None:
    """Vertical bar at the right edge: fills downward as the bar descends."""
    h, w = image.shape[:2]
    top, bottom, x0, x1 = int(h * 0.1), int(h * 0.9), w - 50, w - 20
    span = bottom - top
    cv2.rectangle(image, (x0, top), (x1, bottom), (40, 40, 40), -1)
    level = top + int(span * min(max(fraction, 0.0), 1.1) / 1.1)
    colour = GOOD_BGR if fraction >= threshold else THRESHOLD_BGR
    cv2.rectangle(image, (x0, top), (x1, level), colour, -1)
    mark = top + int(span * threshold / 1.1)
    cv2.line(image, (x0 - 6, mark), (x1 + 6, mark), (255, 255, 255), 2)
    text = f"{fraction:.0%}"
    cv2.putText(image, text, (x0 - 70, level + 8), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 0, 0), 4, cv2.LINE_AA)
    cv2.putText(image, text, (x0 - 70, level + 8), cv2.FONT_HERSHEY_SIMPLEX, 0.8, colour, 2, cv2.LINE_AA)
