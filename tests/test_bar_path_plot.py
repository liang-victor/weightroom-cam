"""Step 3 seam: a SetReport in; a Bar Path plot (SVG) out."""

import xml.etree.ElementTree as ET

import pytest

from weightroom_cam.plots import bar_path_svg
from weightroom_cam.report import SetReport

SVG = "{http://www.w3.org/2000/svg}"


def report_with_paths(paths, units="m"):
    return SetReport(
        rack_height=500.0,
        threshold=0.95,
        units=units,
        mm_per_px=3.0 if units == "m" else None,
        weight_kg=None,
        reps=[],
        bar_paths=paths,
    )


def test_one_line_per_rep_in_rep_order():
    paths = [
        [(0, 0), (10, -300), (5, -520), (0, 0)],
        [(0, 0), (25, -300), (30, -500), (2, 0)],
    ]

    root = ET.fromstring(bar_path_svg(report_with_paths(paths)))

    lines = root.findall(f".//{SVG}polyline")
    assert [line.get("data-rep") for line in lines] == ["1", "2"]
    assert all(len(line.get("points").split()) == 4 for line in lines)


def test_axes_are_labelled_in_mm_or_px():
    paths = [[(0, 0), (5, -100), (0, 0)]]

    mm = bar_path_svg(report_with_paths(paths, units="m"))
    px = bar_path_svg(report_with_paths(paths, units="px"))

    assert "mm" in mm and "px" not in mm
    assert "px" in px


def test_equal_scale_on_both_axes_so_drift_is_not_exaggerated():
    paths = [[(0, 0), (40, -500), (0, 0)]]

    root = ET.fromstring(bar_path_svg(report_with_paths(paths)))

    ((x0, y0), (x1, y1), _) = [
        tuple(map(float, p.split(","))) for p in root.find(f".//{SVG}polyline").get("points").split()
    ]
    assert abs(x1 - x0) / abs(y1 - y0) == pytest.approx(40 / 500, rel=0.01)
