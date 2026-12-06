"""Finding the Bar Marker in a frame."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

import cv2
import numpy as np


@dataclass(frozen=True)
class Point:
    """Image coordinates in pixels (y grows downward)."""

    x: float
    y: float


class Tracker(Protocol):
    def locate(self, frame: np.ndarray, near: tuple[float, float] | None = None) -> Point | None:
        """Bar Marker position in `frame`, or None if it isn't visible.

        `near` is the last known position; when several candidates are
        visible, the one closest to it wins.
        """
        ...


@dataclass
class ColourTracker:
    """Tracks a bright, saturated sticker by colour.

    Hue is OpenCV's 0-179 scale; the default range suits fluorescent green.
    """

    hue_range: tuple[int, int] = (35, 85)
    min_saturation: int = 110
    min_value: int = 110
    min_area_px: int = 12

    def locate(self, frame: np.ndarray, near: tuple[float, float] | None = None) -> Point | None:
        hsv = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV)
        h, s, v = cv2.split(hsv)
        in_hue = (h >= self.hue_range[0]) & (h <= self.hue_range[1])
        mask = (in_hue & (s >= self.min_saturation) & (v >= self.min_value)).astype(np.uint8)
        mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))

        count, _labels, stats, centroids = cv2.connectedComponentsWithStats(mask)
        blobs = [i for i in range(1, count) if stats[i, cv2.CC_STAT_AREA] >= self.min_area_px]
        if not blobs:
            return None
        if near is None:
            best = max(blobs, key=lambda i: stats[i, cv2.CC_STAT_AREA])
        else:
            best = min(blobs, key=lambda i: np.hypot(*(centroids[i] - near)))

        return self._refine(s, in_hue, stats[best])

    def _refine(self, saturation: np.ndarray, in_hue: np.ndarray, stat: np.ndarray) -> Point:
        """Sub-pixel centre: saturation-weighted centroid around the blob.

        Anti-aliased and motion-blurred edges are partly marker-coloured, so
        weighting by how saturated they are recovers the true centre better
        than the binary mask's centroid.
        """
        pad = 3
        x0 = max(stat[cv2.CC_STAT_LEFT] - pad, 0)
        y0 = max(stat[cv2.CC_STAT_TOP] - pad, 0)
        x1 = min(stat[cv2.CC_STAT_LEFT] + stat[cv2.CC_STAT_WIDTH] + pad, saturation.shape[1])
        y1 = min(stat[cv2.CC_STAT_TOP] + stat[cv2.CC_STAT_HEIGHT] + pad, saturation.shape[0])
        sat = saturation[y0:y1, x0:x1].astype(np.float32)
        floor = float(np.median(sat[~in_hue[y0:y1, x0:x1]])) if (~in_hue[y0:y1, x0:x1]).any() else 0.0
        weight = np.clip(sat - floor - 15, 0, None) * in_hue[y0:y1, x0:x1]
        ys, xs = np.mgrid[y0:y1, x0:x1]
        total = weight.sum()
        return Point(float((weight * xs).sum() / total), float((weight * ys).sum() / total))
