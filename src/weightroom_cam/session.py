"""A live Session: Depth Calibration first, then lifting with audio cues."""

from __future__ import annotations

import json
import logging
import queue
import time
from collections import deque
from collections.abc import Callable, Iterable
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path

import cv2
import numpy as np

from weightroom_cam.audio import AudioSink, Cue
from weightroom_cam.depth import DEFAULT_DEPTH_THRESHOLD, DepthCalibration, calibrate
from weightroom_cam.live import DepthReached, Event, LiveMonitor, SetEnded, ShortRep
from weightroom_cam.reps import segment_set
from weightroom_cam.tracking import Tracker
from weightroom_cam.video import Frame

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class CalibrationProposed:
    """A Depth Calibration awaiting the lifter's confirmation.

    `bottom_frame` is the camera image at the calibration rep's lowest point,
    so the lifter can check it really was at depth.
    """

    calibration: DepthCalibration
    bottom_frame: np.ndarray


@dataclass(frozen=True)
class CalibrationFailed:
    reason: str


@dataclass(frozen=True)
class CueFired:
    cue: Cue
    frame: int
    latency_s: float  # from frame capture to the cue starting to play


SessionEvent = Event | CalibrationProposed | CalibrationFailed | CueFired


class CalibrationStore:
    """The last confirmed Depth Calibration, kept between Sessions."""

    def __init__(self, path: Path) -> None:
        self.path = path

    def save(self, calibration: DepthCalibration) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        record = asdict(calibration) | {"saved_at": datetime.now().isoformat(timespec="seconds")}
        self.path.write_text(json.dumps(record, indent=2))

    def load(self) -> DepthCalibration | None:
        if not self.path.exists():
            return None
        record = json.loads(self.path.read_text())
        return DepthCalibration(record["standing_height"], record["depth_line"])

    def saved_at(self) -> str | None:
        return json.loads(self.path.read_text()).get("saved_at") if self.path.exists() else None


class Session:
    """Calibrating → awaiting confirmation → lifting.

    While calibrating, each finished Set is treated as the empty-bar
    calibration Set and its first Rep proposed as the Depth Calibration.
    """

    def __init__(
        self,
        fps: float,
        sink: AudioSink,
        threshold: float = DEFAULT_DEPTH_THRESHOLD,
        store: CalibrationStore | None = None,
    ) -> None:
        self.fps = fps
        self.sink = sink
        self.store = store
        self.monitor = LiveMonitor(fps, calibration=None, threshold=threshold)
        self.proposal: CalibrationProposed | None = None
        # JPEG-encoded frames of the current Set (with preroll), while calibrating.
        self._frames: dict[int, bytes] = {}
        self._preroll: deque[tuple[int, bytes]] = deque(maxlen=int(fps * 1.5))

    @property
    def mode(self) -> str:
        if self.monitor.calibration is not None:
            return "lifting"
        return "awaiting_confirmation" if self.proposal else "calibrating"

    @property
    def calibration(self) -> DepthCalibration | None:
        return self.monitor.calibration

    # --- lifter's decisions ---

    def confirm_calibration(self) -> None:
        if self.proposal is None:
            return
        self.monitor.calibration = self.proposal.calibration
        if self.store:
            self.store.save(self.proposal.calibration)
        self.proposal = None

    def redo_calibration(self) -> None:
        self.proposal = None
        self.monitor.calibration = None

    def reuse_saved_calibration(self) -> bool:
        saved = self.store.load() if self.store else None
        if saved is None:
            return False
        self.monitor.calibration = saved
        self.proposal = None
        return True

    def command(self, key: str) -> list[SessionEvent]:
        """Keyboard commands: y confirm, r redo, u reuse saved, s/e force Set start/end."""
        match key.strip().lower():
            case "y":
                self.confirm_calibration()
            case "r":
                self.redo_calibration()
            case "u":
                self.reuse_saved_calibration()
            case "s":
                return self.monitor.force_set_start()
            case "e":
                return self._handle(self.monitor.force_set_end(), None)
        return []

    # --- per frame ---

    def process(self, frame: Frame, height: float | None) -> list[SessionEvent]:
        events = self.monitor.update(height)
        if self.mode != "lifting":
            self._remember(frame)
        return self._handle(events, frame)

    def _handle(self, events: list[Event], frame: Frame | None) -> list[SessionEvent]:
        out: list[SessionEvent] = []
        for event in events:
            out.append(event)
            if isinstance(event, (DepthReached, ShortRep)):
                cue = Cue.DEPTH_REACHED if isinstance(event, DepthReached) else Cue.SHORT_REP
                self.sink.play(cue)
                latency = time.perf_counter() - frame.captured_at if frame else 0.0
                out.append(CueFired(cue, event.frame, latency))
                log.info("cue %s at frame %d, %.0f ms after capture", cue.value, event.frame, latency * 1000)
            elif isinstance(event, SetEnded) and self.mode != "lifting":
                out.append(self._propose(event))
        return out

    def _remember(self, frame: Frame) -> None:
        ok, jpeg = cv2.imencode(".jpg", frame.image, [cv2.IMWRITE_JPEG_QUALITY, 85])
        if not ok:
            return
        entry = (self.monitor.frame, jpeg.tobytes())
        if self.monitor.in_set:
            if not self._frames:
                self._frames = dict(self._preroll)
            self._frames[entry[0]] = entry[1]
        else:
            self._preroll.append(entry)

    def _propose(self, ended: SetEnded) -> CalibrationProposed | CalibrationFailed:
        frames, self._frames = self._frames, {}
        reps = segment_set(ended.heights, self.fps).reps
        if not reps:
            return CalibrationFailed("No rep found in the calibration Set")
        rep = reps[0]
        calibration = calibrate(ended.heights, rep)
        jpeg = frames.get(ended.first_frame + rep.bottom)
        if jpeg is None:
            return CalibrationFailed("Bottom frame of the calibration rep wasn't kept")
        image = cv2.imdecode(np.frombuffer(jpeg, np.uint8), cv2.IMREAD_COLOR)
        self.proposal = CalibrationProposed(calibration, image)
        return self.proposal


def run_session(
    frames: Iterable[Frame],
    session: Session,
    tracker: Tracker,
    *,
    on_event: Callable[[SessionEvent], None] | None = None,
    commands: queue.Queue[str] | None = None,
) -> list[SessionEvent]:
    """Drive a Session from frames until they run out (or the caller stops)."""
    all_events: list[SessionEvent] = []
    last = None
    for frame in frames:
        while commands is not None and not commands.empty():
            for event in session.command(commands.get_nowait()):
                all_events.append(event)
                if on_event:
                    on_event(event)
        found = tracker.locate(frame.image, near=last)
        height = None
        if found is not None:
            last = (found.x, found.y)
            height = frame.image.shape[0] - found.y
        for event in session.process(frame, height):
            all_events.append(event)
            if on_event:
                on_event(event)
    return all_events
