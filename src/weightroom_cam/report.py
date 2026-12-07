"""Post-set analysis: per-Rep depth, timing, velocity, acceleration, force and Bar Path.

Runs once a Set has finished, on the whole track, so smoothing can look both
ways in time. Only the Depth Cue has to be live.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
from scipy.signal import savgol_filter

from weightroom_cam.depth import DEFAULT_DEPTH_THRESHOLD, DepthCalibration
from weightroom_cam.reps import Rep, fill_gaps, segment_set

GRAVITY = 9.81  # m/s²


@dataclass(frozen=True)
class RepMetrics:
    """One Rep's numbers.

    Speeds are m/s and accelerations m/s² when the Set's units are "m";
    px/s and px/s² when they are "px" (no scale yet).
    """

    rep: Rep
    max_fraction: float
    reached_depth: bool
    time_at_depth_s: float
    eccentric_s: float
    concentric_s: float
    mean_concentric_velocity: float
    peak_concentric_velocity: float
    peak_concentric_acceleration: float
    peak_force_n: float | None  # needs bar weight and scale


@dataclass(frozen=True)
class SetReport:
    rack_height: float
    threshold: float
    units: str  # "m" or "px"
    mm_per_px: float | None
    weight_kg: float | None
    reps: list[RepMetrics]
    # Per Rep: (forward, up) points from where the Rep started, in mm (or px).
    bar_paths: list[list[tuple[float, float]]] = field(default_factory=list)


def analyse_track(
    xs: np.ndarray,
    heights: np.ndarray,
    fps: float,
    calibration: DepthCalibration,
    *,
    threshold: float = DEFAULT_DEPTH_THRESHOLD,
    mm_per_px: float | None = None,
    weight_kg: float | None = None,
) -> SetReport:
    """Analyse a finished Set from its Bar Marker track.

    `xs` and `heights` are pixels per frame (NaN where the marker was lost),
    starting with the bar racked, as carried by a finished Set.
    """
    segmentation = segment_set(heights, fps)
    h = fill_gaps(heights)
    x = fill_gaps(xs)
    window = _window(fps, len(h))
    smooth_h = savgol_filter(h, window, 3) if window else h
    smooth_x = savgol_filter(x, window, 3) if window else x
    dt = 1.0 / fps
    velocity = savgol_filter(h, window, 3, deriv=1, delta=dt) if window else np.gradient(h, dt)
    accel = savgol_filter(h, window, 3, deriv=2, delta=dt) if window else np.gradient(velocity, dt)

    to_units = (mm_per_px / 1000.0) if mm_per_px else 1.0
    path_scale = mm_per_px or 1.0
    fractions = np.array([calibration.fraction(v) for v in smooth_h])

    reps, paths = [], []
    for rep in segmentation.reps:
        span = slice(rep.eccentric_start, rep.concentric_end + 1)
        concentric = slice(rep.concentric_start, rep.concentric_end + 1)
        max_fraction = float(fractions[span].max())
        reached = max_fraction >= threshold - 1e-9
        peak_accel = float(accel[concentric].max()) * to_units
        force = weight_kg * (peak_accel + GRAVITY) if (weight_kg and mm_per_px) else None
        reps.append(
            RepMetrics(
                rep=rep,
                max_fraction=max_fraction,
                reached_depth=reached,
                time_at_depth_s=float((fractions[span] >= threshold - 1e-9).sum()) / fps,
                eccentric_s=(rep.eccentric_end - rep.eccentric_start) / fps,
                concentric_s=(rep.concentric_end - rep.concentric_start) / fps,
                mean_concentric_velocity=float(velocity[concentric].mean()) * to_units,
                peak_concentric_velocity=float(velocity[concentric].max()) * to_units,
                peak_concentric_acceleration=peak_accel,
                peak_force_n=force,
            )
        )
        x0, h0 = smooth_x[rep.eccentric_start], smooth_h[rep.eccentric_start]
        paths.append(
            [
                (float((xi - x0) * path_scale), float((hi - h0) * path_scale))
                for xi, hi in zip(smooth_x[span], smooth_h[span])
            ]
        )

    return SetReport(
        rack_height=segmentation.rack_height,
        threshold=threshold,
        units="m" if mm_per_px else "px",
        mm_per_px=mm_per_px,
        weight_kg=weight_kg,
        reps=reps,
        bar_paths=paths,
    )


def _window(fps: float, n: int) -> int:
    """Savitzky-Golay window: ~0.3 s, odd, and shorter than the track."""
    window = max(5, round(fps * 0.3) | 1)
    return window if n > window else 0
