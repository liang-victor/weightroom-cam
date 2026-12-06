"""Browser UI: live annotated video, Session controls and Set Reports.

The Session runs on its own thread (camera loop); the web server runs on
asyncio. `LiveHub` is the bridge: the Session thread publishes events and
frames to it, browsers subscribe over a websocket, and their button presses
come back as keyboard commands on `hub.commands`.
"""

from __future__ import annotations

import asyncio
import json
import queue
import re
import threading
from collections import deque
from dataclasses import asdict, fields
from importlib import resources
from typing import Any

import cv2
from fastapi import FastAPI, HTTPException, Request, Response, WebSocket, WebSocketDisconnect
from fastapi.responses import HTMLResponse, StreamingResponse
from pydantic import BaseModel

from weightroom_cam.live import (
    DepthReached,
    RackHeightLearned,
    RepFinished,
    SetEnded,
    SetStarted,
    ShortRep,
)
from weightroom_cam.overlay import annotate
from weightroom_cam.plots import bar_path_svg
from weightroom_cam.report import RepMetrics
from weightroom_cam.session import (
    CalibrationFailed,
    CalibrationProposed,
    CueFired,
    ScaleMeasured,
    Session,
    SessionEvent,
    SetAnalysed,
    WeightSet,
)
from weightroom_cam.tracking import Point
from weightroom_cam.video import Frame

# Commands the browser may send: the same as the terminal keys (minus quit).
_COMMAND = re.compile(r"^(y|r|u|s|e|w|w \d+(\.\d+)?)$")
_RECENT_SETS = 20


class LiveHub:
    """Thread-safe meeting point between the Session thread and browsers."""

    def __init__(self) -> None:
        self.commands: queue.Queue[str] = queue.Queue()
        self._lock = threading.Lock()
        self._subscribers: list[tuple[asyncio.AbstractEventLoop, asyncio.Queue]] = []
        self._state: dict[str, Any] = {}
        self._sets: deque[dict] = deque(maxlen=_RECENT_SETS)
        self._proposal: dict | None = None
        self._bottom_jpeg: bytes | None = None
        self._proposals = 0
        self._frame: bytes | None = None
        self._frame_seq = 0
        self.closed = False

    # --- from the Session thread ---

    def publish(self, event: SessionEvent) -> None:
        message = self._to_json(event)
        if message is not None:
            self._broadcast(message)

    def set_state(self, **state: Any) -> None:
        with self._lock:
            changed = {k: v for k, v in state.items() if self._state.get(k, object()) != v}
            self._state.update(state)
            if self._state.get("mode") != "awaiting_confirmation":
                self._proposal = None
        if changed:
            self._broadcast({"type": "state", **changed})

    def publish_frame(self, jpeg: bytes) -> None:
        with self._lock:
            self._frame = jpeg
            self._frame_seq += 1

    def close(self) -> None:
        self.closed = True

    # --- for the web server ---

    def snapshot(self) -> dict:
        with self._lock:
            return {
                "type": "snapshot",
                "state": dict(self._state),
                "sets": list(self._sets),
                "proposal": self._proposal,
            }

    def latest_frame(self) -> tuple[int, bytes | None]:
        with self._lock:
            return self._frame_seq, self._frame

    @property
    def bottom_jpeg(self) -> bytes | None:
        return self._bottom_jpeg

    def subscribe(self) -> asyncio.Queue:
        q: asyncio.Queue = asyncio.Queue()
        with self._lock:
            self._subscribers.append((asyncio.get_running_loop(), q))
        return q

    def unsubscribe(self, q: asyncio.Queue) -> None:
        with self._lock:
            self._subscribers = [(loop, s) for loop, s in self._subscribers if s is not q]

    # --- internals ---

    def _broadcast(self, message: dict) -> None:
        with self._lock:
            subscribers = list(self._subscribers)
        for loop, q in subscribers:
            loop.call_soon_threadsafe(q.put_nowait, message)

    def _to_json(self, event: SessionEvent) -> dict | None:
        match event:
            case RackHeightLearned(height=h):
                return {"type": "rack_height", "height": h}
            case SetStarted():
                return {"type": "set_started"}
            case SetEnded():
                return {"type": "set_ended"}
            case DepthReached():
                return {"type": "depth_reached"}
            case ShortRep(max_fraction=f):
                return {"type": "short_rep", "max_fraction": f}
            case RepFinished(max_fraction=f, reached_depth=deep):
                return {"type": "rep_finished", "max_fraction": f, "reached_depth": deep}
            case CueFired(cue=cue, latency_s=latency):
                return {"type": "cue", "cue": cue.value, "latency_ms": round(latency * 1000, 1)}
            case ScaleMeasured(mm_per_px=scale):
                return {"type": "scale", "mm_per_px": scale}
            case WeightSet(weight_kg=kg):
                return {"type": "weight", "weight_kg": kg}
            case CalibrationFailed(reason=reason):
                return {"type": "calibration_failed", "reason": reason}
            case CalibrationProposed(calibration=c, bottom_frame=image):
                ok, encoded = cv2.imencode(".jpg", image, [cv2.IMWRITE_JPEG_QUALITY, 90])
                with self._lock:
                    self._bottom_jpeg = encoded.tobytes() if ok else None
                    self._proposals += 1
                    self._proposal = {
                        "type": "calibration_proposed",
                        "standing_height": c.standing_height,
                        "depth_line": c.depth_line,
                        "image": f"/calibration/bottom.jpg?v={self._proposals}",
                    }
                    return dict(self._proposal)
            case SetAnalysed(report=report, clip=clip, set_id=set_id):
                message = {
                    "type": "set_analysed",
                    "set_id": set_id,
                    "clip": clip.name if clip else None,
                    "units": report.units,
                    "weight_kg": report.weight_kg,
                    "threshold": report.threshold,
                    "mm_per_px": report.mm_per_px,
                    "reps": [_rep_json(r) for r in report.reps],
                    "bar_path_svg": bar_path_svg(report),
                }
                with self._lock:
                    self._sets.append(message)
                return message
        return None


class HubBridge:
    """Feeds a LiveHub from a running Session: events, state and video.

    Only every `video_every`th frame is annotated, downscaled and encoded:
    the browser doesn't need 30 fps, and the CPU is better spent on tracking.
    """

    def __init__(self, session: Session, hub: LiveHub, *, video_every: int = 2, video_width: int = 960):
        self.session = session
        self.hub = hub
        self.video_every = video_every
        self.video_width = video_width
        self._n = 0
        self._publish_state()

    def on_event(self, event: SessionEvent) -> None:
        self.hub.publish(event)
        self._publish_state()

    def on_frame(self, frame: Frame, found: Point | None) -> None:
        self._n += 1
        if self._n % self.video_every:
            return
        image = annotate(frame.image, found, self.session)
        h, w = image.shape[:2]
        if w > self.video_width:
            image = cv2.resize(image, (self.video_width, round(h * self.video_width / w)), cv2.INTER_AREA)
        ok, jpeg = cv2.imencode(".jpg", image, [cv2.IMWRITE_JPEG_QUALITY, 75])
        if ok:
            self.hub.publish_frame(jpeg.tobytes())

    def _publish_state(self) -> None:
        s = self.session
        self.hub.set_state(
            mode=s.mode,
            weight_kg=s.weight_kg,
            mm_per_px=s.mm_per_px,
            threshold=s.threshold,
            saved_calibration=bool(s.store and s.store.load()),
        )


def _rep_json(metrics: RepMetrics) -> dict:
    return {f.name: getattr(metrics, f.name) for f in fields(RepMetrics) if f.name != "rep"} | {
        "phases": asdict(metrics.rep)
    }


class Command(BaseModel):
    key: str


def create_app(hub: LiveHub) -> FastAPI:
    app = FastAPI(title="Weightroom Cam")
    page = resources.files("weightroom_cam").joinpath("static/index.html").read_text(encoding="utf-8")

    @app.get("/", response_class=HTMLResponse)
    def index() -> str:
        return page

    @app.post("/command", status_code=204)
    def command(body: Command) -> Response:
        key = body.key.strip().lower()
        if not _COMMAND.match(key):
            raise HTTPException(422, f"Unknown command {body.key!r}")
        hub.commands.put(key)
        return Response(status_code=204)

    @app.get("/calibration/bottom.jpg")
    def bottom_frame() -> Response:
        if hub.bottom_jpeg is None:
            raise HTTPException(404, "No calibration proposed")
        return Response(hub.bottom_jpeg, media_type="image/jpeg", headers={"Cache-Control": "no-store"})

    @app.get("/video.mjpg")
    async def video(request: Request) -> StreamingResponse:
        async def frames():
            last = -1
            while not await request.is_disconnected():
                seq, jpeg = hub.latest_frame()
                if jpeg is not None and seq != last:
                    last = seq
                    yield (
                        b"--frame\r\nContent-Type: image/jpeg\r\n"
                        + f"Content-Length: {len(jpeg)}\r\n\r\n".encode()
                        + jpeg
                        + b"\r\n"
                    )
                if hub.closed:  # video finished, or the server is shutting down
                    return
                await asyncio.sleep(1 / 30)

        return StreamingResponse(frames(), media_type="multipart/x-mixed-replace; boundary=frame")

    @app.websocket("/ws")
    async def events(ws: WebSocket) -> None:
        await ws.accept()
        q = hub.subscribe()  # subscribe before the snapshot, so nothing is missed
        try:
            await ws.send_text(json.dumps(hub.snapshot()))
            while True:
                await ws.send_text(json.dumps(await q.get()))
        except WebSocketDisconnect:
            pass
        finally:
            hub.unsubscribe(q)

    return app
