"""Bar Path plot as a self-contained SVG string."""

from __future__ import annotations

from xml.sax.saxutils import escape

from weightroom_cam.report import SetReport

# Distinct, colour-blind-safe-ish line colours for successive Reps.
_COLOURS = ["#2f6fdf", "#e0702a", "#2a9d6f", "#c2408f", "#7a5cd6", "#a08a1e", "#3b9bb8", "#d24b4b"]


def bar_path_svg(report: SetReport, *, height_px: int = 420) -> str:
    """Side-on Bar Path of each Rep, drawn from where the Rep started.

    Both axes use the same scale, so drift looks as big as it is.
    """
    unit = "mm" if report.units == "m" else "px"
    points = [p for path in report.bar_paths for p in path] or [(0.0, 0.0)]
    xs = [p[0] for p in points]
    ys = [p[1] for p in points]
    span_y = max(max(ys) - min(ys), 1.0)
    span_x = max(max(xs) - min(xs), span_y * 0.25)
    pad = 0.08 * span_y
    min_x, max_x = min(xs) - pad, min(xs) + span_x + pad
    min_y, max_y = min(ys) - pad, max(ys) + pad
    scale = height_px / (max_y - min_y)
    margin = 36
    width_px = max(round((max_x - min_x) * scale) + 1, 260 - margin)

    def to_svg(x: float, y: float) -> str:
        return f"{margin + (x - min_x) * scale:.1f},{(max_y - y) * scale:.1f}"

    parts = [
        (
            f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width_px + margin} {height_px + 24}"'
            f' role="img" aria-label="Bar Path per Rep">'
        ),
        (
            f'<line x1="{margin}" y1="{(max_y - 0) * scale:.1f}" x2="{width_px + margin}" y2="{max_y * scale:.1f}"'
            ' stroke="#999" stroke-dasharray="4 4" stroke-width="1"/>'
        ),
    ]
    for n, path in enumerate(report.bar_paths, 1):
        colour = _COLOURS[(n - 1) % len(_COLOURS)]
        coords = " ".join(to_svg(x, y) for x, y in path)
        parts.append(
            f'<polyline data-rep="{n}" points="{coords}" fill="none" stroke="{colour}"'
            ' stroke-width="2" stroke-linejoin="round"/>'
        )
    # +x is image-right: the lifter's forward only if they face right.
    label = escape(f"{unit} from each Rep start; x = image right")
    parts.append(f'<text x="4" y="{height_px + 18}" font-size="12" fill="currentColor">{label}</text>')
    parts.append("</svg>")
    return "".join(parts)
