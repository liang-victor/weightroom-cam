"""Generated squat footage with known ground truth.

Test equipment: stands in for real webcam footage until we have some. It draws
a bright Bar Marker following a squat-like Bar Path over a cluttered
background, with motion blur and sensor noise, and records exactly where the
marker was and where each Rep's phases begin and end.

Heights are in pixels measured up from the bottom of the frame.
"""

from __future__ import annotations

import functools
import math
from dataclasses import dataclass, field
from pathlib import Path

import cv2
import numpy as np

# Fluorescent green, BGR.
MARKER_BGR = (60, 255, 40)
# Black bumper plate, BGR.
PLATE_BGR = (28, 28, 30)


@dataclass(frozen=True)
class RepTruth:
    """Ground-truth phase boundaries of one Rep, in seconds."""

    eccentric_start: float
    eccentric_end: float
    concentric_start: float
    concentric_end: float
    bottom_height: float


@dataclass
class SquatScript:
    """Describes a Set to generate.

    `rep_depths` are Depth Fractions relative to `descent_px` (1.0 = the full
    descent that a Depth Calibration rep with this script would make).
    """

    rep_depths: list[float]
    rack_height_px: float = 520.0
    unrack_lift_px: float = 12.0
    descent_px: float = 160.0
    bar_x_px: float = 700.0
    walkout_px: float = -60.0
    eccentric_s: float = 1.3
    concentric_s: float = 0.9
    bottom_pause_s: float = 0.0
    top_pause_s: float = 0.7
    racked_still_s: float = 1.5
    fps: float = 30.0


@dataclass
class _Segment:
    t0: float
    t1: float
    x0: float
    x1: float
    h0: float
    h1: float


@dataclass
class SquatMotion:
    """Continuous Bar Marker motion with ground truth."""

    script: SquatScript
    segments: list[_Segment] = field(default_factory=list)
    reps: list[RepTruth] = field(default_factory=list)
    # (unrack start, rerack end) of each Set, in seconds.
    sets: list[tuple[float, float]] = field(default_factory=list)

    @property
    def duration(self) -> float:
        return self.segments[-1].t1

    @property
    def standing_height(self) -> float:
        return self.script.rack_height_px + self.script.unrack_lift_px

    def position(self, t: float) -> tuple[float, float]:
        """(x, height) at time t, eased with a cosine within each segment."""
        for seg in self.segments:
            if t <= seg.t1:
                span = seg.t1 - seg.t0
                u = 0.0 if span == 0 else min(max((t - seg.t0) / span, 0.0), 1.0)
                e = 0.5 - 0.5 * math.cos(math.pi * u)
                return seg.x0 + (seg.x1 - seg.x0) * e, seg.h0 + (seg.h1 - seg.h0) * e
        last = self.segments[-1]
        return last.x1, last.h1


def squat_motion(script: SquatScript) -> SquatMotion:
    """One Set: racked, unrack, walk out, the Reps, walk in, rerack, racked."""
    return session_motion([script])


def session_motion(scripts: list[SquatScript], rest_s: float = 4.0) -> SquatMotion:
    """Several Sets in a row, the bar racked for `rest_s` between them.

    Rack height, bar position and fps come from the first script.
    """
    first = scripts[0]
    motion = SquatMotion(first)
    t = 0.0
    x = first.bar_x_px
    h = first.rack_height_px

    def move(dt: float, dx: float = 0.0, dh: float = 0.0) -> None:
        nonlocal t, x, h
        motion.segments.append(_Segment(t, t + dt, x, x + dx, h, h + dh))
        t, x, h = t + dt, x + dx, h + dh

    move(first.racked_still_s)  # racked
    for n, script in enumerate(scripts):
        if n:
            move(rest_s)  # resting between Sets
        set_start = t
        move(0.5, dh=script.unrack_lift_px)  # unrack
        move(1.2, dx=script.walkout_px)  # walk out
        move(script.top_pause_s)  # brace
        for depth in script.rep_depths:
            drop = depth * script.descent_px
            ecc_start = t
            move(script.eccentric_s, dh=-drop)
            ecc_end = t
            if script.bottom_pause_s:
                move(script.bottom_pause_s)
            con_start = t
            move(script.concentric_s, dh=drop)
            motion.reps.append(RepTruth(ecc_start, ecc_end, con_start, t, h - drop))
            move(script.top_pause_s)
        move(1.2, dx=-script.walkout_px)  # walk in
        move(0.5, dh=-script.unrack_lift_px)  # rerack
        motion.sets.append((set_start, t))
    move(first.racked_still_s)  # racked
    return motion


@functools.cache
def _static_scene(size: tuple[int, int], noise_sigma: float) -> tuple[np.ndarray, list[np.ndarray]]:
    """Background and a bank of sensor-noise frames, cached: drawing fresh
    full-frame noise every frame would dominate render time."""
    rng = np.random.default_rng(1234)
    bg = _background(size, rng)
    w, h = size
    bank = [rng.normal(0, noise_sigma, (h, w, 3)).astype(np.float32) for _ in range(7)]
    return bg, bank


def _background(size: tuple[int, int], rng: np.random.Generator) -> np.ndarray:
    w, h = size
    grad = np.linspace(70, 120, w, dtype=np.float32)[None, :, None]
    bg = np.broadcast_to(grad, (h, w, 3)).copy()
    # Rack uprights, a wall shelf and a reddish object: clutter, not marker coloured.
    for ux in (420, 980):
        bg[:, ux : ux + 40] = (40, 40, 45)
    bg[150:170, 100:400] = (150, 140, 130)
    bg[600:680, 150:260] = (40, 40, 180)
    bg += rng.normal(0, 3, bg.shape).astype(np.float32)
    return bg


def _supersampled(x: float, y: float, ss: int) -> tuple[int, int]:
    """Pixel in the ss-times supersampled grid whose centre maps back to (x, y)."""
    return round((x + 0.5) * ss - 0.5), round((y + 0.5) * ss - 0.5)


def _paint(alpha: np.ndarray, points: list[tuple[float, float]], radius: float, *, average: bool) -> None:
    """Add anti-aliased discs at image (x, y) points to `alpha`.

    With `average`, the discs are averaged (one marker smeared over an
    exposure); otherwise the single disc is added at full strength. Drawn 4x
    supersampled, in a patch around the points only.
    """
    ss = 4
    pad = int(radius) + 3
    x0 = max(int(min(p[0] for p in points)) - pad, 0)
    y0 = max(int(min(p[1] for p in points)) - pad, 0)
    x1 = min(int(max(p[0] for p in points)) + pad + 1, alpha.shape[1])
    y1 = min(int(max(p[1] for p in points)) + pad + 1, alpha.shape[0])
    if x1 <= x0 or y1 <= y0:
        return
    coverage = np.zeros(((y1 - y0) * ss, (x1 - x0) * ss), np.float32)
    for x, y in points:
        layer = np.zeros_like(coverage)
        cv2.circle(layer, _supersampled(x - x0, y - y0, ss), round(radius * ss), 1.0, -1, cv2.LINE_AA)
        coverage += layer
    if average:
        coverage /= len(points)
    patch = cv2.resize(coverage, (x1 - x0, y1 - y0), interpolation=cv2.INTER_AREA)
    alpha[y0:y1, x0:x1] = np.minimum(alpha[y0:y1, x0:x1] + patch, 1.0)


def render_frame(
    size: tuple[int, int],
    positions: list[tuple[float, float]],
    *,
    marker_radius: float = 9.0,
    decoys: list[tuple[float, float]] = (),
    plate_radius: float | None = None,
    hide_marker: bool = False,
    noise_sigma: float = 4.0,
    seed: int = 0,
) -> np.ndarray:
    """Render one BGR frame.

    `positions` are (x, height) points within the exposure: one point gives a
    sharp marker, several give motion blur (the marker is averaged across them).
    `decoys` are extra marker-coloured blobs at (x, height). With
    `plate_radius`, a black plate is drawn behind the marker, centred on it.
    `hide_marker` hides the marker (occluded) but not the plate.
    """
    w, h = size
    bg, noise_bank = _static_scene(size, noise_sigma)
    points = [(x, h - hh) for x, hh in positions]
    if plate_radius and points:
        plate = np.zeros((h, w), np.float32)
        _paint(plate, points, plate_radius, average=True)
        bg = bg * (1 - plate[..., None]) + np.array(PLATE_BGR, np.float32) * plate[..., None]
    alpha = np.zeros((h, w), np.float32)
    if points and not hide_marker:
        _paint(alpha, points, marker_radius, average=True)
    for x, height in decoys:
        _paint(alpha, [(x, h - height)], marker_radius, average=False)
    alpha = alpha[..., None]
    frame = bg * (1 - alpha) + np.array(MARKER_BGR, np.float32) * alpha
    frame += noise_bank[seed % len(noise_bank)]
    return np.clip(frame, 0, 255).astype(np.uint8)


def write_video(
    path: Path,
    motion: SquatMotion,
    *,
    size: tuple[int, int] = (1280, 720),
    exposure_s: float = 1 / 60,
    blur_samples: int = 6,
    dropout_frames: frozenset[int] = frozenset(),
    plate_radius: float | None = None,
    seed: int = 0,
) -> list[tuple[float, float]]:
    """Write `motion` as a video file; returns true (x, height) per frame.

    Each frame is exposed from its timestamp for `exposure_s`; the returned
    true position is the mid-exposure one. Frames in `dropout_frames` have the
    marker hidden (as if occluded).
    """
    fps = motion.script.fps
    n = int(motion.duration * fps)
    writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"MJPG"), fps, size)
    truth = []
    for i in range(n):
        t = i / fps
        samples = [
            motion.position(t + exposure_s * k / max(blur_samples - 1, 1)) for k in range(blur_samples)
        ]
        truth.append(motion.position(t + exposure_s / 2))
        frame = render_frame(
            size, samples, hide_marker=i in dropout_frames, plate_radius=plate_radius, seed=seed + i
        )
        writer.write(frame)
    writer.release()
    return truth
