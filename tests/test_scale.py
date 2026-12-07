"""Step 3 seam: a still frame with the loaded bar racked in; mm per pixel out."""

import pytest

from weightroom_cam.scale import plate_scale
from weightroom_cam.synth import render_frame
from weightroom_cam.tracking import ColourTracker, Point

SIZE = (1280, 720)


@pytest.mark.parametrize("radius_px", [45.0, 68.0, 110.0])
def test_scale_comes_from_the_450_mm_plate_around_the_marker(radius_px):
    # The plate overlaps the rack upright and other clutter in some frames.
    frame = render_frame(SIZE, [(440.0, 360.0)], plate_radius=radius_px)
    marker = ColourTracker().locate(frame)

    mm_per_px = plate_scale(frame, marker)

    assert mm_per_px == pytest.approx(450.0 / (2 * radius_px), rel=0.02)


def test_a_plate_partly_out_of_frame_still_gives_scale():
    frame = render_frame(SIZE, [(1240.0, 360.0)], plate_radius=68.0)

    assert plate_scale(frame, Point(1240.0, 360.0)) == pytest.approx(450.0 / 136.0, rel=0.02)


def test_no_scale_without_a_plate_on_the_bar():
    frame = render_frame(SIZE, [(700.0, 360.0)])

    assert plate_scale(frame, ColourTracker().locate(frame)) is None


def test_other_plate_sizes_can_be_configured():
    frame = render_frame(SIZE, [(700.0, 360.0)], plate_radius=60.0)

    assert plate_scale(frame, Point(700.0, 360.0), plate_diameter_mm=400.0) == pytest.approx(
        400.0 / 120.0, rel=0.02
    )
