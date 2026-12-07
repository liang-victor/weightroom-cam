"""Step 4 seam: the browser's view of a live Session, over HTTP and a websocket."""

import cv2
import numpy as np
import pytest
from fastapi.testclient import TestClient

from weightroom_cam.depth import DepthCalibration
from weightroom_cam.live import RepFinished, SetStarted
from weightroom_cam.report import RepMetrics, SetReport
from weightroom_cam.reps import Rep
from weightroom_cam.session import CalibrationProposed, SetAnalysed
from weightroom_cam.web import LiveHub, create_app


@pytest.fixture
def hub():
    return LiveHub()


@pytest.fixture
def client(hub):
    with TestClient(create_app(hub)) as client:
        yield client


def a_set_report():
    rep = RepMetrics(Rep(10, 49, 49, 76, 49), 0.98, True, 0.3, 1.3, 0.9, 0.52, 0.81, 2.9, 1271.0)
    return SetReport(520.0, 0.95, "m", 3.3, 100.0, [rep], [[(0.0, 0.0), (5.0, -500.0), (0.0, 0.0)]])


def jpeg(colour=(0, 0, 255)):
    image = np.full((90, 160, 3), colour, np.uint8)
    return cv2.imencode(".jpg", image)[1].tobytes()


def test_the_page_shows_the_live_video_and_the_controls(client):
    page = client.get("/")

    assert page.status_code == 200
    assert 'src="/video.mjpg"' in page.text
    for control in ("Accept", "Redo", "Reuse saved", "Start Set", "End Set", "weight"):
        assert control in page.text


def test_session_events_reach_the_browser_as_they_happen(client, hub):
    with client.websocket_connect("/ws") as ws:
        assert ws.receive_json()["type"] == "snapshot"

        hub.publish(SetStarted(frame=100))
        hub.publish(RepFinished(frame=150, max_fraction=0.97, reached_depth=True))
        hub.publish(SetAnalysed(a_set_report(), clip=None, set_id=7))

        assert ws.receive_json()["type"] == "set_started"
        assert ws.receive_json() == {"type": "rep_finished", "max_fraction": 0.97, "reached_depth": True}
        analysed = ws.receive_json()
        assert analysed["type"] == "set_analysed"
        assert analysed["set_id"] == 7
        assert analysed["units"] == "m" and analysed["weight_kg"] == 100.0
        assert analysed["reps"][0]["mean_concentric_velocity"] == 0.52
        assert analysed["bar_path_svg"].startswith("<svg")


def test_a_reconnecting_browser_gets_the_recent_set_reports_and_any_pending_calibration(client, hub):
    hub.publish(SetAnalysed(a_set_report(), clip=None, set_id=7))
    hub.publish(CalibrationProposed(DepthCalibration(532.0, 372.0), np.zeros((90, 160, 3), np.uint8)))
    hub.set_state(mode="awaiting_confirmation", weight_kg=100.0)

    with client.websocket_connect("/ws") as ws:
        snapshot = ws.receive_json()

    assert snapshot["state"] == {"mode": "awaiting_confirmation", "weight_kg": 100.0}
    assert [s["set_id"] for s in snapshot["sets"]] == [7]
    assert snapshot["proposal"]["depth_line"] == 372.0


def test_buttons_send_keyboard_commands_to_the_session(client, hub):
    for key in ("y", "r", "u", "s", "e", "w 102.5", "w"):
        assert client.post("/command", json={"key": key}).status_code == 204
        assert hub.commands.get_nowait() == key


def test_unknown_commands_are_refused(client, hub):
    assert client.post("/command", json={"key": "rm -rf"}).status_code == 422
    assert client.post("/command", json={"key": "w heavy"}).status_code == 422
    assert hub.commands.empty()


def test_the_video_stream_serves_the_latest_annotated_frame(client, hub):
    hub.publish_frame(jpeg())
    hub.close()  # ends the otherwise endless stream

    response = client.get("/video.mjpg")

    assert response.headers["content-type"].startswith("multipart/x-mixed-replace")
    assert b"\xff\xd8" in response.content  # a JPEG


def test_the_calibration_bottom_frame_is_served_for_checking(client, hub):
    image = np.full((90, 160, 3), (0, 255, 0), np.uint8)
    hub.publish(CalibrationProposed(DepthCalibration(532.0, 372.0), image))

    response = client.get("/calibration/bottom.jpg")

    assert response.headers["content-type"] == "image/jpeg"
    decoded = cv2.imdecode(np.frombuffer(response.content, np.uint8), cv2.IMREAD_COLOR)
    assert decoded.shape == image.shape
