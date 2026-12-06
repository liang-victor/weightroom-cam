"""Seam 1: one frame in, Bar Marker position (or nothing) out."""

import pytest

from weightroom_cam.synth import render_frame
from weightroom_cam.tracking import ColourTracker

SIZE = (1280, 720)


def image_y(height: float) -> float:
    return SIZE[1] - height


def test_finds_sharp_marker_to_sub_pixel_accuracy():
    frame = render_frame(SIZE, [(700.3, 420.6)])

    found = ColourTracker().locate(frame)

    assert found is not None
    assert found.x == pytest.approx(700.3, abs=0.5)
    assert found.y == pytest.approx(image_y(420.6), abs=0.5)


def test_motion_blurred_marker_is_found_at_its_mid_exposure_position():
    # ~1 m/s at ~3 mm/px over a 1/60 s exposure: a ~5 px vertical smear.
    smear = [(700.0, 400.0 + k) for k in range(6)]

    found = ColourTracker().locate(render_frame(SIZE, smear))

    assert found is not None
    assert found.x == pytest.approx(700.0, abs=0.5)
    assert found.y == pytest.approx(image_y(402.5), abs=0.75)


def test_reports_nothing_when_marker_is_hidden():
    assert ColourTracker().locate(render_frame(SIZE, [])) is None


def test_prefers_the_blob_nearest_the_last_known_position_over_a_decoy():
    frame = render_frame(SIZE, [(700.0, 400.0)], decoys=[(200.0, 300.0)])

    found = ColourTracker().locate(frame, near=(690.0, image_y(410.0)))

    assert found is not None
    assert found.x == pytest.approx(700.0, abs=0.5)
