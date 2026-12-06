"""Step 3 seam: SetReports saved to, and read back from, the Training Log."""

from datetime import datetime

import pytest

from weightroom_cam.depth import DepthCalibration
from weightroom_cam.report import RepMetrics, SetReport
from weightroom_cam.reps import Rep
from weightroom_cam.training_log import TrainingLog


def a_report(weight_kg=100.0):
    rep = RepMetrics(
        rep=Rep(10, 49, 49, 76, 49),
        max_fraction=0.98,
        reached_depth=True,
        time_at_depth_s=0.3,
        eccentric_s=1.3,
        concentric_s=0.9,
        mean_concentric_velocity=0.52,
        peak_concentric_velocity=0.81,
        peak_concentric_acceleration=2.9,
        peak_force_n=1271.0,
    )
    return SetReport(
        rack_height=520.0,
        threshold=0.95,
        units="m",
        mm_per_px=3.3,
        weight_kg=weight_kg,
        reps=[rep, rep],
        bar_paths=[[(0.0, 0.0), (5.0, -500.0)], [(0.0, 0.0), (8.0, -495.0)]],
    )


def test_a_saved_set_reads_back_with_its_reps_and_bar_paths(tmp_path):
    log = TrainingLog(tmp_path / "training.sqlite")
    session_id = log.start_session(DepthCalibration(532.0, 372.0), started_at=datetime(2026, 12, 6, 18, 0))

    set_id = log.save_set(
        session_id, a_report(), started_at=datetime(2026, 12, 6, 18, 5), clip=tmp_path / "clips/set1.avi"
    )

    (saved,) = log.sets(session_id)
    assert saved.id == set_id
    assert saved.started_at == datetime(2026, 12, 6, 18, 5)
    assert saved.weight_kg == 100.0
    assert saved.clip == tmp_path / "clips/set1.avi"
    assert saved.report.reps == a_report().reps
    assert saved.report.bar_paths == a_report().bar_paths
    assert saved.report.units == "m"


def test_sessions_are_listed_newest_first_and_survive_reopening(tmp_path):
    path = tmp_path / "training.sqlite"
    log = TrainingLog(path)
    log.start_session(DepthCalibration(532.0, 372.0), started_at=datetime(2026, 12, 1, 18, 0))
    log.start_session(DepthCalibration(530.0, 370.0), started_at=datetime(2026, 12, 4, 18, 0))

    reopened = TrainingLog(path)

    assert [s.started_at.day for s in reopened.sessions()] == [4, 1]
    assert reopened.sessions()[0].calibration == DepthCalibration(530.0, 370.0)


def test_a_set_without_weight_or_scale_is_stored_too(tmp_path):
    log = TrainingLog(tmp_path / "training.sqlite")
    session_id = log.start_session(DepthCalibration(532.0, 372.0))
    report = a_report(weight_kg=None)

    log.save_set(session_id, report, clip=None)

    (saved,) = log.sets(session_id)
    assert saved.weight_kg is None and saved.clip is None
    assert saved.report.reps[0].max_fraction == pytest.approx(0.98)
