"""Analytical line/arc geometry. Coordinates: world metres, radians, left positive."""

from __future__ import annotations
from bisect import bisect_right
from dataclasses import dataclass
from math import atan2, cos, hypot, isfinite, pi, sin
from typing import Sequence

Point = tuple[float, float]


@dataclass(frozen=True)
class Line:
    a: Point
    b: Point

    def __post_init__(self):
        if not all(isfinite(v) for v in (*self.a, *self.b)) or self.length <= 1e-9:
            raise ValueError("line needs distinct finite endpoints")

    @property
    def length(self):
        return hypot(self.b[0] - self.a[0], self.b[1] - self.a[1])

    def pose(self, u: float):
        x, y = self.a
        dx, dy = self.b[0] - x, self.b[1] - y
        return x + u * dx, y + u * dy, atan2(dy, dx)

    def project(self, x: float, y: float):
        ax, ay = self.a
        dx, dy = self.b[0] - ax, self.b[1] - ay
        u = max(0.0, min(1.0, ((x - ax) * dx + (y - ay) * dy) / (dx * dx + dy * dy)))
        return (x - ax - u * dx) ** 2 + (y - ay - u * dy) ** 2, u


@dataclass(frozen=True)
class Arc:
    center: Point
    radius: float
    start_rad: float
    sweep_rad: float

    def __post_init__(self):
        if (
            not all(
                isfinite(v)
                for v in (*self.center, self.radius, self.start_rad, self.sweep_rad)
            )
            or self.radius <= 1e-9
            or not 1e-9 < abs(self.sweep_rad) <= 2 * pi
        ):
            raise ValueError(
                "arc requires finite positive radius and nonzero sweep up to 2*pi"
            )

    @property
    def length(self):
        return self.radius * abs(self.sweep_rad)

    def pose(self, u: float):
        a = self.start_rad + u * self.sweep_rad
        return (
            self.center[0] + self.radius * cos(a),
            self.center[1] + self.radius * sin(a),
            a + (pi / 2 if self.sweep_rad > 0 else -pi / 2),
        )

    def project(self, x: float, y: float):
        cx, cy = self.center
        a = atan2(y - cy, x - cx)
        d = ((a - self.start_rad) * (1 if self.sweep_rad > 0 else -1)) % (2 * pi)
        if d <= abs(self.sweep_rad):
            return (hypot(x - cx, y - cy) - self.radius) ** 2, d / abs(self.sweep_rad)
        ax, ay, _ = self.pose(0.0)
        bx, by, _ = self.pose(1.0)
        ad, bd = (x - ax) ** 2 + (y - ay) ** 2, (x - bx) ** 2 + (y - by) ** 2
        return (ad, 0.0) if ad <= bd else (bd, 1.0)


class Track:
    """Closed piecewise centreline; segment joins must coincide within one micrometre."""

    def __init__(self, segments: Sequence[Line | Arc]):
        self.segments = tuple(segments)
        if not self.segments:
            raise ValueError("track must contain segments")
        lengths, ends, total = [], [], 0.0
        for i, seg in enumerate(self.segments):
            if not isinstance(seg, (Line, Arc)):
                raise ValueError("track segments must be Line or Arc")
            ax, ay, _ = self.segments[i - 1].pose(1.0)
            bx, by, _ = seg.pose(0.0)
            if hypot(ax - bx, ay - by) > 1e-6:
                raise ValueError("track must be contiguous and closed")
            lengths.append(seg.length)
            total += seg.length
            ends.append(total)
        self._lengths, self._ends, self.length = tuple(lengths), tuple(ends), total

    @classmethod
    def from_points(cls, points: Sequence[Point]):
        """Closed polygon through ordered vertices; do not repeat the first vertex."""
        if len(points) < 3:
            raise ValueError("polygon needs at least three vertices")
        return cls(
            [
                Line(tuple(points[i]), tuple(points[(i + 1) % len(points)]))
                for i in range(len(points))
            ]
        )

    def pose(self, s_m: float):
        """(x,y,yaw) on centreline at wrapped arc length s_m."""
        s = s_m % self.length
        i = min(bisect_right(self._ends, s), len(self.segments) - 1)
        base = self._ends[i - 1] if i else 0.0
        return self.segments[i].pose((s - base) / self._lengths[i])

    def project(self, x: float, y: float):
        """(unsigned distance, wrapped arc length) of nearest point; ties use first segment."""
        best, along, base = float("inf"), 0.0, 0.0
        for seg, length in zip(self.segments, self._lengths):
            d2, u = seg.project(x, y)
            if d2 < best:
                best, along = d2, base + u * length
            base += length
        return best**0.5, along % self.length


TRACKS = ("stadium", "rectangle", "hairpin")


def make_track(name: str) -> Track:
    if name == "stadium":
        return Track(
            [
                Line((0.0, 0.0), (0.86, 0.0)),
                Arc((0.86, 0.24), 0.24, -pi / 2, pi),
                Line((0.86, 0.48), (0.0, 0.48)),
                Arc((0.0, 0.24), 0.24, pi / 2, pi),
            ]
        )
    if name == "rectangle":
        return Track.from_points([(0.0, 0.0), (0.86, 0.0), (0.86, 0.54), (0.0, 0.54)])
    if name == "hairpin":
        # Acute apex, obtuse transitions, and a short return leg: deliberately challenging.
        return Track.from_points(
            [
                (0.0, 0.0),
                (0.85, 0.0),
                (0.96, 0.30),
                (0.70, 0.18),
                (0.65, 0.51),
                (0.14, 0.55),
                (-0.10, 0.30),
            ]
        )
    raise ValueError(f"unknown track {name!r}; choose one of {TRACKS}")
