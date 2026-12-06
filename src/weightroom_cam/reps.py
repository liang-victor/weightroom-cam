"""Splitting a track of Bar Marker heights into Reps."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from scipy.signal import find_peaks, savgol_filter


@dataclass(frozen=True)
class Rep:
    """Phase boundaries of one Rep, as frame indices into the track.

    The Eccentric runs from `eccentric_start` to `eccentric_end`; the
    Concentric from `concentric_start` to `concentric_end`. Any pause at the
    bottom lies between `eccentric_end` and `concentric_start`.
    """

    eccentric_start: int
    eccentric_end: int
    concentric_start: int
    concentric_end: int
    bottom: int


@dataclass(frozen=True)
class SetSegmentation:
    rack_height: float
    reps: list[Rep]


def fill_gaps(heights: np.ndarray) -> np.ndarray:
    """Linearly interpolate frames where the Bar Marker wasn't found (NaN)."""
    heights = np.asarray(heights, dtype=float)
    seen = ~np.isnan(heights)
    if not seen.any():
        raise ValueError("Bar Marker never seen")
    idx = np.arange(len(heights))
    return np.interp(idx, idx[seen], heights[seen])


def segment_set(
    heights: np.ndarray,
    fps: float,
    *,
    min_descent_px: float = 40.0,
    still_tolerance_px: float = 3.0,
) -> SetSegmentation:
    """Find Rack Height and the Reps in a track of Bar Marker heights.

    `heights` are pixels measured upward, one per frame, NaN where the Bar
    Marker wasn't found. The track must start with the bar resting in the rack.
    A Rep is any dip of at least `min_descent_px` below the surrounding
    standing position.
    """
    filled = fill_gaps(heights)
    window = max(5, round(fps * 0.2) | 1)
    smooth = savgol_filter(filled, window, 2) if len(filled) > window else filled

    velocity = savgol_filter(filled, window, 2, deriv=1) if len(filled) > window else np.gradient(filled)
    rack_height = _rack_height(smooth, still_tolerance_px)

    bottoms, _ = find_peaks(-smooth, prominence=min_descent_px)
    reps = []
    for k, b in enumerate(bottoms):
        lo = bottoms[k - 1] if k > 0 else 0
        hi = bottoms[k + 1] if k + 1 < len(bottoms) else len(smooth) - 1
        reps.append(_phases(velocity, lo, b, hi))
    return SetSegmentation(rack_height, reps)


def _rack_height(smooth: np.ndarray, tolerance: float) -> float:
    moved = np.flatnonzero(np.abs(smooth - smooth[0]) > tolerance)
    end = moved[0] if moved.size else len(smooth)
    return float(np.median(smooth[: max(end, 1)]))


# A phase starts and ends where the bar's speed falls below this share of the
# phase's peak speed. Relative, so it suits deep and shallow reps alike.
_PHASE_SPEED_FRACTION = 0.1


def _phases(v: np.ndarray, lo: int, bottom: int, hi: int) -> Rep:
    """Phase boundaries of the Rep whose lowest frame is `bottom`.

    `lo` and `hi` bound the search: the previous and next Reps' bottoms (or
    the ends of the track). `v` is upward velocity per frame.
    """
    fastest_down = lo + int(np.argmin(v[lo : bottom + 1]))
    fastest_up = bottom + int(np.argmax(v[bottom : hi + 1]))
    down_still = v > _PHASE_SPEED_FRACTION * v[fastest_down]
    up_still = v < _PHASE_SPEED_FRACTION * v[fastest_up]

    ecc_start = _last_true(down_still, lo, fastest_down) + 1
    ecc_end = _first_true(down_still, fastest_down, bottom)
    con_start = _last_true(up_still, bottom, fastest_up) + 1
    con_end = _first_true(up_still, fastest_up, hi)
    return Rep(int(ecc_start), int(ecc_end), int(con_start), int(con_end), int(bottom))


def _last_true(flags: np.ndarray, lo: int, hi: int) -> int:
    hits = np.flatnonzero(flags[lo : hi + 1])
    return lo + int(hits[-1]) if hits.size else lo - 1


def _first_true(flags: np.ndarray, lo: int, hi: int) -> int:
    hits = np.flatnonzero(flags[lo : hi + 1])
    return lo + int(hits[0]) if hits.size else hi
