"""Live, frame-by-frame view of a Session: Sets, Reps and depth as they happen.

The monitor sees one Bar Marker height per frame and nothing else, so it can be
driven by a webcam, a video file or a plain list of numbers.
"""

from __future__ import annotations

import math
from collections import deque
from dataclasses import dataclass

import numpy as np

from weightroom_cam.depth import DEFAULT_DEPTH_THRESHOLD, DepthCalibration


@dataclass(frozen=True)
class RackHeightLearned:
    frame: int
    height: float


@dataclass(frozen=True)
class SetStarted:
    frame: int


@dataclass(frozen=True)
class SetEnded:
    """The Set's track, starting `preroll` frames before the Set began (bar
    still racked) so offline analysis sees the bar at Rack Height first.
    `heights[i]` and `xs[i]` belong to frame `first_frame + i`."""

    frame: int
    start_frame: int
    first_frame: int
    heights: np.ndarray
    xs: np.ndarray


@dataclass(frozen=True)
class DepthReached:
    frame: int


@dataclass(frozen=True)
class ShortRep:
    frame: int
    max_fraction: float


@dataclass(frozen=True)
class RepFinished:
    frame: int
    max_fraction: float
    reached_depth: bool


Event = RackHeightLearned | SetStarted | SetEnded | DepthReached | ShortRep | RepFinished


class LiveMonitor:
    """Turns a stream of Bar Marker heights into live events.

    Heights are pixels measured upward; pass NaN (or None) when the marker
    wasn't found. Rep and depth events need a Depth Calibration; without one
    (while calibrating) only Rack Height and Set events are produced.
    """

    # A Rep begins once the bar is this far down (Depth Fraction) and ends
    # when it comes back above `_REP_END`.
    _REP_START = 0.25
    _REP_END = 0.15
    # How far (Depth Fraction) the bar must rise from its lowest point before
    # a Rep counts as turned around. Rejects tracking jitter at the bottom.
    _TURNAROUND = 0.05

    def __init__(
        self,
        fps: float,
        calibration: DepthCalibration | None = None,
        threshold: float = DEFAULT_DEPTH_THRESHOLD,
        *,
        still_tolerance_px: float = 4.0,
        still_s: float = 1.0,
        leave_s: float = 0.2,
        lost_s: float = 3.0,
        preroll_s: float = 1.0,
    ) -> None:
        self.fps = fps
        self.calibration = calibration
        self.threshold = threshold
        self.rack_height: float | None = None
        self._tol = still_tolerance_px
        self._still_n = max(round(still_s * fps), 2)
        self._leave_n = max(round(leave_s * fps), 1)
        self._lost_n = round(lost_s * fps)
        self._preroll_n = round(preroll_s * fps)

        self.frame = -1
        self._recent: deque[float] = deque(maxlen=self._still_n)
        # (height, x) per frame: the preroll before a Set, then the Set itself.
        self._history: deque[tuple[float, float]] = deque(maxlen=self._preroll_n + self._leave_n)
        self._set_track: list[tuple[float, float]] | None = None
        self._set_start = 0
        self._set_first = 0
        self._away = 0
        self._lost = 0
        self._forced = False
        self._rep: _RepState | None = None

    @property
    def in_set(self) -> bool:
        return self._set_track is not None

    def force_set_start(self) -> list[Event]:
        """Keyboard override: start a Set now."""
        if self.in_set:
            return []
        self._forced = True
        return self._start_set(self.frame + 1)

    def force_set_end(self) -> list[Event]:
        """Keyboard override: end the current Set now."""
        return self._end_set() if self.in_set else []

    def update(self, height: float | None, x: float | None = None) -> list[Event]:
        """Feed the next frame's Bar Marker height (and, optionally, x)."""
        self.frame += 1
        h = math.nan if height is None else float(height)
        position = (h, math.nan if x is None else float(x))
        events: list[Event] = []

        self._recent.append(h)
        if not self.in_set:
            self._history.append(position)
        else:
            self._set_track.append(position)
        self._lost = self._lost + 1 if math.isnan(h) else 0

        if not self.in_set:
            events += self._watch_rack(h)
        else:
            events += self._watch_reps(h)
            events += self._watch_set_end()
        return events

    # --- Rack Height and Set boundaries ---

    def _still_height(self) -> float | None:
        """Median height if the bar has been still for `still_s`, else None."""
        if len(self._recent) < self._still_n:
            return None
        window = np.array(self._recent)
        if np.isnan(window).any() or np.ptp(window) > 2 * self._tol:
            return None
        return float(np.median(window))

    def _watch_rack(self, h: float) -> list[Event]:
        if self.rack_height is None:
            still = self._still_height()
            if still is not None:
                self.rack_height = still
                return [RackHeightLearned(self.frame, still)]
            return []
        if not math.isnan(h) and abs(h - self.rack_height) > self._tol:
            self._away += 1
        else:
            self._away = 0
        if self._away >= self._leave_n:
            self._away = 0
            return self._start_set(self.frame - self._leave_n + 1)
        return []

    def _start_set(self, start_frame: int) -> list[Event]:
        backlog = list(self._history)
        self._set_first = self.frame - len(backlog) + 1
        self._set_track = backlog
        self._set_start = start_frame
        self._history.clear()
        self._rep = None
        return [SetStarted(start_frame)]

    def _watch_set_end(self) -> list[Event]:
        if self._lost >= self._lost_n:
            return self._end_set()
        if self._forced:
            return []
        still = self._still_height()
        if still is not None and abs(still - self.rack_height) <= self._tol:
            self.rack_height = still
            return self._end_set()
        return []

    def _end_set(self) -> list[Event]:
        track = np.array(self._set_track, dtype=float).reshape(-1, 2)
        ended = SetEnded(self.frame, self._set_start, self._set_first, track[:, 0], track[:, 1])
        self._set_track = None
        self._forced = False
        self._rep = None
        self._recent.clear()
        return [ended]

    # --- Reps and depth ---

    def _watch_reps(self, h: float) -> list[Event]:
        if self.calibration is None or math.isnan(h):
            return []
        f = self.calibration.fraction(h)
        if self._rep is None:
            if f >= self._REP_START:
                self._rep = _RepState(max_fraction=f)
            else:
                return []
        rep = self._rep
        events: list[Event] = []
        rep.max_fraction = max(rep.max_fraction, f)
        if not rep.cued and f >= self.threshold:
            rep.cued = True
            events.append(DepthReached(self.frame))
        if not rep.cued and not rep.flagged_short and f <= rep.max_fraction - self._TURNAROUND:
            rep.flagged_short = True
            events.append(ShortRep(self.frame, rep.max_fraction))
        if f < self._REP_END:
            events.append(RepFinished(self.frame, rep.max_fraction, rep.cued))
            self._rep = None
        return events


@dataclass
class _RepState:
    max_fraction: float
    cued: bool = False
    flagged_short: bool = False
