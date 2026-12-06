"""Step 4 seam: a generated Session video driven through the hub, as the browser sees it."""

import cv2
import numpy as np
import pytest

from weightroom_cam.audio import RecordingSink
from weightroom_cam.depth import DepthCalibration
from weightroom_cam.overlay import DEPTH_LINE_BGR, annotate
from weightroom_cam.session import Session, run_session
from weightroom_cam.synth import SquatScript, render_frame, session_motion, write_video
from weightroom_cam.tracking import ColourTracker, Point
from weightroom_cam.video import Frame, read_frames
from weightroom_cam.web import HubBridge, LiveHub

FPS = 30.0


def test_the_overlay_draws_the_depth_line_across_the_frame():
    session = Session(FPS, RecordingSink())
    session.monitor.calibration = DepthCalibration(standing_height=532.0, depth_line=372.0)
    image = render_frame((1280, 720), [(700.0, 450.0)])

    annotated = annotate(image, Point(700.0, 720 - 450.0), session)

    row = annotated[720 - 372, 100:1100].astype(int)
    assert (np.abs(row - DEPTH_LINE_BGR).sum(axis=1) < 60).mean() > 0.4  # dashed line
    assert np.array_equal(image, render_frame((1280, 720), [(700.0, 450.0)]))  # original untouched


@pytest.fixture(scope="module")
def session_video(tmp_path_factory):
    path = tmp_path_factory.mktemp("web") / "session.avi"
    motion = session_motion([SquatScript(rep_depths=[1.0]), SquatScript(rep_depths=[1.0, 0.97, 0.85])])
    write_video(path, motion, plate_radius=68.0)
    return path


def test_a_session_run_through_the_hub_ends_with_a_set_report_for_the_browser(session_video):
    hub = LiveHub()
    session = Session(FPS, RecordingSink())
    bridge = HubBridge(session, hub, video_every=3)

    def on_event(event):
        bridge.on_event(event)
        if event.__class__.__name__ == "CalibrationProposed":
            hub.commands.put("y")  # the Accept button

    run_session(
        read_frames(session_video),
        session,
        ColourTracker(),
        on_event=on_event,
        on_frame=bridge.on_frame,
        commands=hub.commands,
    )

    snapshot = hub.snapshot()
    assert snapshot["state"]["mode"] == "lifting"
    (analysed,) = snapshot["sets"]
    assert [r["reached_depth"] for r in analysed["reps"]] == [True, True, False]
    assert analysed["units"] == "m"
    seq, jpeg = hub.latest_frame()
    assert seq > 0
    frame = cv2.imdecode(np.frombuffer(jpeg, np.uint8), cv2.IMREAD_COLOR)
    assert frame.shape[1] <= 960  # downscaled for streaming


def test_frames_are_published_only_every_nth_frame():
    hub = LiveHub()
    bridge = HubBridge(Session(FPS, RecordingSink()), hub, video_every=3)
    image = render_frame((1280, 720), [(700.0, 450.0)])

    for _ in range(9):
        bridge.on_frame(Frame(image, 0.0, FPS), None)

    assert hub.latest_frame()[0] == 3
