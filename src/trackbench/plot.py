"""Bounded-size, standalone SVG of a completed simulation; no plotting packages."""

from __future__ import annotations
from math import ceil, pi, sin
from .model import Config
from .geometry import Track


def render_svg(
    track: Track, c: Config, path: list[tuple[float, float]], result: dict
) -> str:
    """Plot sampled line paint and axle-centre trajectory in the same world frame.

    Individual sensor readings, seam noise, and other non-tape disturbances are not drawn.
    The reported score uses the analytic track, not this sampled representation.
    """
    length = track.length
    n = min(3500, max(120, ceil(length / 0.004)))
    samples = [track.pose(length * i / n)[:2] for i in range(n + 1)]
    x_end, y_end, _ = result["final_pose"]
    path = path + [(x_end, y_end)]
    xs, ys = zip(*(samples + path))
    xmin, xmax, ymin, ymax = min(xs), max(xs), min(ys), max(ys)
    scale = min(780 / max(xmax - xmin, 0.1), 350 / max(ymax - ymin, 0.1))

    def pixel(point):
        x, y = point
        return (
            420 + (x - (xmin + xmax) / 2) * scale,
            215 - (y - (ymin + ymax) / 2) * scale,
        )

    def pairs(points):
        return " ".join(f"{x:.2f},{y:.2f}" for x, y in map(pixel, points))

    lines = [
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 840 470" role="img" '
        'aria-labelledby="title desc"><title id="title">TrackBench simulation</title>'
        '<desc id="desc">Grey line is the nominal tape; blue path is the simulated axle centre. '
        "The discs indicate start and end. Sensor noise and tile seams are not drawn.</desc>",
        '<rect width="840" height="470" fill="#f7fafc"/>',
    ]
    # Tiny segments: midpoint width approximates true continuous variation.
    if c.width_variation == 0 and c.gap_length_m == 0:
        lines.append(
            f'<polyline points="{pairs(samples)}" fill="none" stroke="#596976" '
            f'stroke-linejoin="round" stroke-width="{scale * c.line_width_m:.2f}"/>'
        )
    else:
        for i in range(n):
            s = (i + 0.5) * length / n
            gap_dist = abs(
                (s - c.gap_center_fraction * length + length / 2) % length - length / 2
            )
            if gap_dist < c.gap_length_m / 2:
                continue
            w = c.line_width_m * (1 + c.width_variation * sin(4 * pi * s / length))
            lines.append(
                f'<polyline points="{pairs(samples[i : i + 2])}" fill="none" '
                f'stroke="#596976" stroke-linecap="round" stroke-width="{scale * w:.2f}"/>'
            )
    lines.append(
        f'<polyline points="{pairs(path)}" fill="none" stroke="#27a5de" stroke-width="2.8" '
        'stroke-linecap="round" stroke-linejoin="round"/>'
    )
    for i, color, r in ((0, "#16915b", 7), (-1, "#cf6612", 4.8)):
        x, y = pixel(path[i])
        lines.append(
            f'<circle cx="{x:.2f}" cy="{y:.2f}" r="{r}" fill="{color}" stroke="white"/>'
        )
    lines.append(
        '<g font-family="sans-serif" fill="#152e3f"><text x="24" y="24" font-size="18">'
        f"TrackBench | {c.track} | {c.direction} | {c.controller} | seed {c.seed}</text>"
        f'<text x="24" y="418" font-size="17">{result["status"]} | laps: '
        f"{result['laps_completed']}/{c.laps} | simulated {result['elapsed_s']:.2f} s | "
        f"p95 deviation {result['p95_cross_track_m'] * 1000:.1f} mm</text>"
        '<text x="24" y="449" font-size="13">2D simulation only. Grey: tape; blue: axle; '
        "green: start; orange: end. Tile seams and sensor noise not shown.</text></g></svg>"
    )
    return "\n".join(lines)
