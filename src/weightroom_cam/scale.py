"""Scale (mm per pixel) from the plate on the bar.

From the side, the outermost plate is a circle centred on the sleeve end,
which is exactly where the Bar Marker sits. Knowing the centre, we look along
rays outward from the marker for the plate's edge, and take the typical
radius. The plate's real diameter (450 mm for standard bumpers and 20 kg
plates) turns that into mm per pixel. Measured while the bar sits still in the
rack, so motion blur doesn't widen the edge.
"""

from __future__ import annotations

import cv2
import numpy as np

from weightroom_cam.tracking import Point

STANDARD_PLATE_MM = 450.0


def plate_scale(
    frame: np.ndarray,
    marker: Point,
    *,
    plate_diameter_mm: float = STANDARD_PLATE_MM,
    min_radius_px: float = 25.0,
    max_radius_px: float = 300.0,
    rays: int = 90,
    min_agreement: float = 0.5,
) -> float | None:
    """mm per pixel at the bar's plane, or None if no plate edge is clear.

    `min_agreement` is the share of rays whose edge must agree (within 3%)
    with the median radius: rays that hit clutter or the rack disagree.
    """
    gray = cv2.GaussianBlur(cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY).astype(np.float32), (5, 5), 1.2)
    radii = np.arange(min_radius_px, max_radius_px, 0.5)
    angles = np.linspace(0, 2 * np.pi, rays, endpoint=False)
    xs = marker.x + np.outer(np.cos(angles), radii)
    ys = marker.y + np.outer(np.sin(angles), radii)
    profiles = cv2.remap(gray, xs.astype(np.float32), ys.astype(np.float32), cv2.INTER_LINEAR, borderValue=-1)

    edges = []
    for profile, inside in zip(
        profiles, (xs >= 0) & (xs < frame.shape[1]) & (ys >= 0) & (ys < frame.shape[0])
    ):
        if not inside.all():
            profile = profile[: np.argmin(inside)]  # stop where the ray leaves the frame
        if len(profile) < 5:
            continue
        # A plate is darker than what's around it: the edge is the strongest
        # dark-to-light step going outward.
        step = np.gradient(profile)
        k = int(np.argmax(step))
        if step[k] > 8.0:
            edges.append(radii[k])
    if len(edges) < rays * min_agreement:
        return None
    edges = np.array(edges)
    radius = float(np.median(edges))
    agree = np.abs(edges - radius) <= 0.03 * radius
    if agree.sum() < rays * min_agreement:
        return None
    radius = float(edges[agree].mean())
    return plate_diameter_mm / (2 * radius)
