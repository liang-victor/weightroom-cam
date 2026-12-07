"""A live Session: Depth Calibration first, then lifting with audio cues and
an analysis of each Set once it's racked."""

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
from weightroom_cam.clips import ClipRecorder
from weightroom_cam.depth import DEFAULT_DEPTH_THRESHOLD, DepthCalibration, calibrate
from weightroom_cam.live import DepthReached, Event, LiveMonitor, SetEnded, SetStarted, ShortRep
from weightroom_cam.report import SetReport, analyse_track
from weightroom_cam.reps import segment_set
from weightroom_cam.scale import STANDARD_PLATE_MM, plate_scale
from weightroom_cam.tracking import Point, Tracker
from weightroom_cam.training_log import TrainingLog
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


@dataclass(frozen=True)
class ScaleMeasured:
    mm_per_px: float


@dataclass(frozen=True)
class WeightSet:
    weight_kg: float | None


@dataclass(frozen=True)
class SetAnalysed:
    report: SetReport
    clip: Path | None
    set_id: int | None  # in the Training Log, if there is one


SessionEvent = (
    Event | CalibrationProposed | CalibrationFailed | CueFired | ScaleMeasured | WeightSet | SetAnalysed
)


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
    While lifting, each finished Set is analysed, clipped and logged.
    """

    def __init__(
        self,
        fps: float,
        sink: AudioSink,
        threshold: float = DEFAULT_DEPTH_THRESHOLD,
        store: CalibrationStore | None = None,
        *,
        log: TrainingLog | None = None,
        clips_dir: Path | None = None,
        mm_per_px: float | None = None,
        plate_diameter_mm: float = STANDARD_PLATE_MM,
    ) -> None:
        self.fps = fps
        self.sink = sink
        self.threshold = threshold
        self.store = store
        self.log = log
        self.monitor = LiveMonitor(fps, calibration=None, threshold=threshold)
        self.proposal: CalibrationProposed | None = None
        self.mm_per_px = mm_per_px
        self.plate_diameter_mm = plate_diameter_mm
        self.weight_kg: float | None = None
        self._session_id: int | None = None
        self._clips = ClipRecorder(clips_dir, fps) if clips_dir else None
        self._set_started_at: datetime | None = None
        # Recent raw frames (for a clip's preroll) and the last racked frame
        # with the marker found (for measuring scale from the plate).
        self._recent_images: deque[np.ndarray] = deque(maxlen=int(fps * 1.2) + 1)
        self._racked: tuple[np.ndarray, Point] | None = None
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
        self._use_calibration(self.proposal.calibration)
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
        self._use_calibration(saved)
        self.proposal = None
        return True

    def set_weight(self, weight_kg: float | None) -> WeightSet:
        """Bar weight for the following Sets; None or 0 clears it."""
        self.weight_kg = weight_kg or None
        return WeightSet(self.weight_kg)

    def command(self, key: str) -> list[SessionEvent]:
        """Keyboard commands: y confirm, r redo, u reuse saved, s/e force Set
        start/end, w <kg> set bar weight (w alone clears it)."""
        words = key.strip().lower().split()
        match words:
            case ["y"]:
                self.confirm_calibration()
            case ["r"]:
                self.redo_calibration()
            case ["u"]:
                self.reuse_saved_calibration()
            case ["s"]:
                return self._handle(self.monitor.force_set_start(), None)
            case ["e"]:
                return self._handle(self.monitor.force_set_end(), None)
            case ["w"]:
                return [self.set_weight(None)]
            case ["w", kg]:
                try:
                    return [self.set_weight(float(kg))]
                except ValueError:
                    log.warning("Weight must be a number of kg, e.g. w 100")
        return []

    def _use_calibration(self, calibration: DepthCalibration) -> None:
        self.monitor.calibration = calibration
        if self.log and self._session_id is None:
            self._session_id = self.log.start_session(calibration)

    # --- per frame ---

    def process(self, frame: Frame, found: Point | None) -> list[SessionEvent]:
        height = frame.image.shape[0] - found.y if found else None
        events = self.monitor.update(height, found.x if found else None)
        if self.mode != "lifting":
            self._remember(frame)
        if not self.monitor.in_set and found is not None:
            self._racked = (frame.image, found)
        out = self._handle(events, frame)
        if self._clips and self._clips.recording:
            self._clips.write(frame.image)
        self._recent_images.append(frame.image)
        return out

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
            elif isinstance(event, SetStarted) and self.mode == "lifting":
                out += self._on_set_started()
            elif isinstance(event, SetEnded):
                if self.mode == "lifting":
                    out.append(self._analyse(event))
                else:
                    out.append(self._propose(event))
        return out

    def _on_set_started(self) -> list[SessionEvent]:
        self._set_started_at = datetime.now()
        if self._clips:
            self._clips.start(self._recent_images, self._set_started_at)
        if self.mm_per_px is None and self._racked is not None:
            image, marker = self._racked
            measured = plate_scale(image, marker, plate_diameter_mm=self.plate_diameter_mm)
            if measured is not None:
                self.mm_per_px = measured
                return [ScaleMeasured(measured)]
        return []

    def _analyse(self, ended: SetEnded) -> SetAnalysed:
        clip = self._clips.stop() if self._clips else None
        report = analyse_track(
            ended.xs,
            ended.heights,
            self.fps,
            self.calibration,
            threshold=self.threshold,
            mm_per_px=self.mm_per_px,
            weight_kg=self.weight_kg,
        )
        set_id = None
        if self.log and self._session_id is not None:
            set_id = self.log.save_set(self._session_id, report, started_at=self._set_started_at, clip=clip)
        return SetAnalysed(report, clip, set_id)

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
    on_frame: Callable[[Frame, Point | None], None] | None = None,
    commands: queue.Queue[str] | None = None,
) -> list[SessionEvent]:
    """Drive a Session from frames until they run out (or the caller stops).

    `on_event` sees every event; `on_frame` sees every frame after processing,
    with the Bar Marker if found (e.g. to draw an overlay).
    """
    all_events: list[SessionEvent] = []

    def emit(events: list[SessionEvent]) -> None:
        for event in events:
            all_events.append(event)
            if on_event:
                on_event(event)

    last = None
    for frame in frames:
        while commands is not None and not commands.empty():
            emit(session.command(commands.get_nowait()))
        found = tracker.locate(frame.image, near=last)
        if found is not None:
            last = (found.x, found.y)
        emit(session.process(frame, found))
        if on_frame:
            on_frame(frame, found)
    return all_events
