"""Deterministic optical observation and fixed-step kinematic simulation."""

from __future__ import annotations
from dataclasses import asdict
from math import atan2, ceil, cos, expm1, isfinite, pi, radians, sin
from random import Random
from typing import Callable
from .control import make_controller
from .geometry import Track, make_track
from .model import Config, Observation, WheelCommand


def _paint(d: float, half_width: float, edge: float) -> float:
    return max(0.0, min(1.0, 0.5 + (half_width - d) / edge))


def _reflectance(x, y, cfg, track, rng):
    d, s = track.project(x, y)
    width = cfg.line_width_m * (
        1 + cfg.width_variation * sin(4 * pi * s / track.length)
    )
    circular_dist = abs(
        (s - cfg.gap_center_fraction * track.length + track.length / 2) % track.length
        - track.length / 2
    )
    mark = 0.0 if circular_dist < cfg.gap_length_m / 2 else _paint(d, width / 2, 0.003)
    if cfg.seam_contrast:
        spacing = cfg.seam_spacing_m
        dist = min(
            abs((a + spacing / 2) % spacing - spacing / 2)
            for a in (x + 0.037, y + 0.019)
        )
        mark = max(mark, cfg.seam_contrast * _paint(dist, cfg.seam_width_m / 2, 0.0015))
    return max(
        0.0, min(1.0, mark + (rng.gauss(0.0, cfg.noise_std) if cfg.noise_std else 0.0))
    )


def simulate(
    config: Config,
    controller: Callable[[Observation], WheelCommand] | None = None,
    *,
    trace: Callable[[dict], None] | None = None,
    track: Track | None = None,
) -> dict:
    """Run a fresh simulation. A trace row pairs pre-action observations/pose with the command.

    A lap requires 16 equally spaced directed gates crossed in order close to the line.
    Jumps in nearest-point projection cannot directly award a gate. P95 uses nearest rank.
    Custom track geometries should not self-intersect: no lane identity is tracked at crossings.
    """
    if not isinstance(config, Config):
        raise TypeError("simulate requires a Config instance")
    c = config
    custom_track = track is not None
    track = make_track(c.track) if track is None else track
    length = track.length
    if not isfinite(length) or length < 0.15:
        raise ValueError("track must be at least 0.15 m long")
    original_controller = controller is None
    if original_controller:
        controller = make_controller(c.controller, wheelbase_m=c.wheelbase_m)
    rng = Random(c.seed)
    # All built-ins start on first straight, away from joins. Small custom tracks use 10%.
    s0 = min(0.35, 0.10 * length)
    x, y, yaw = track.pose(s0)
    direction = 1 if c.direction == "forward" else -1
    yaw += pi if direction < 0 else 0
    x -= sin(yaw) * c.start_offset_m
    y += cos(yaw) * c.start_offset_m
    yaw += radians(c.start_yaw_deg)
    positions = tuple(
        ((c.sensor_count - 1) / 2 - i) * c.sensor_pitch_m for i in range(c.sensor_count)
    )
    d, prev_s = track.project(x, y)
    left = right = t = exposed = lost_sensor_s = progress = peak_lost = lost_streak = (
        0.0
    )
    gates = clipped = 0
    lap_times, errors = [], []
    status = "timeout"
    for step in range(ceil(c.max_time_s / c.dt_s)):
        h = min(c.dt_s, c.max_time_s - t)
        if h <= 1e-12:
            break
        f, g = cos(yaw), sin(yaw)
        sx, sy = x + c.sensor_forward_m * f, y + c.sensor_forward_m * g
        raw = tuple(
            _reflectance(sx - p * g, sy + p * f, c, track, rng) for p in positions
        )
        levels = (0.0,) * len(raw) if rng.random() < c.dropout_prob else raw
        if max(levels) < 0.25:
            lost_sensor_s += h
            lost_streak += h
            peak_lost = max(peak_lost, lost_streak)
        else:
            lost_streak = 0.0
        cmd = controller(Observation(t, h, levels, positions, left, right))
        if not isinstance(cmd, WheelCommand) or any(
            type(v) not in (int, float) or not isfinite(v)
            for v in (cmd.left_mps, cmd.right_mps)
        ):
            raise ValueError(
                "controller must return a WheelCommand with finite numeric wheel speeds"
            )
        cmd_l, cmd_r = (
            max(-c.max_wheel_mps, min(c.max_wheel_mps, v))
            for v in (cmd.left_mps, cmd.right_mps)
        )
        clipped += int(cmd_l != cmd.left_mps or cmd_r != cmd.right_mps)
        if trace is not None:
            trace(
                {
                    "t_s": t,
                    "x_m": x,
                    "y_m": y,
                    "yaw_rad": yaw,
                    "cross_track_m": d,
                    "progress_m": progress,
                    "laps_completed": len(lap_times),
                    "left_mps": left,
                    "right_mps": right,
                    "levels": levels,
                    "cmd_left_mps": cmd_l,
                    "cmd_right_mps": cmd_r,
                }
            )
        # First-order wheel response exact at end of interval; use interval average
        # velocities for midpoint arc integration (ignores within-step slip/acceleration coupling).
        a = 1.0 if c.motor_tau_s == 0 else -expm1(-h / c.motor_tau_s)
        avg = 1.0 if c.motor_tau_s == 0 else 1.0 - c.motor_tau_s * a / h
        vl, vr = left + (cmd_l - left) * avg, right + (cmd_r - right) * avg
        left += (cmd_l - left) * a
        right += (cmd_r - right) * a
        travel = (vl + vr) * h / 2
        angle = (vr - vl) / c.wheelbase_m * h
        correction = sin(angle / 2) / (angle / 2) if abs(angle) > 1e-8 else 1.0
        x += travel * correction * cos(yaw + angle / 2)
        y += travel * correction * sin(yaw + angle / 2)
        yaw = atan2(sin(yaw + angle), cos(yaw + angle))
        t = min(c.max_time_s, (step + 1) * c.dt_s)
        d, curr_s = track.project(x, y)
        errors.append(d)
        delta = direction * ((curr_s - prev_s + length / 2) % length - length / 2)
        if abs(delta) <= min(length / 4, max(0.012, 4 * abs(travel) + 0.002)):
            progress += delta
            if delta > 0 and d <= c.off_track_m:
                # A coarse valid sample can cross several gates (e.g. small circles).
                # Keep them in order. A single sample is already limited to <= L/4.
                for _ in range(16):
                    gate_s = (
                        s0 + direction * ((gates + 1) % 16) * length / 16
                    ) % length
                    ahead = ((gate_s - prev_s) * direction) % length
                    if not 0 < ahead <= delta + 1e-12:
                        break
                    gates += 1
                    if gates % 16 == 0:
                        lap_times.append(t - sum(lap_times))
                        if len(lap_times) == c.laps:
                            break
        prev_s = curr_s
        exposed = exposed + h if d > c.off_track_m else 0.0
        if exposed > 0 and exposed + 1e-12 >= c.off_track_grace_s:
            status = "off_track"
            break
        if len(lap_times) >= c.laps:
            status = "completed"
            break
    errors.sort()
    return {
        "schema_version": 1,
        "status": status,
        "laps_completed": len(lap_times),
        "target_laps": c.laps,
        "elapsed_s": t,
        "p95_cross_track_m": errors[ceil(0.95 * len(errors)) - 1],
        "max_cross_track_m": errors[-1],
        "lap_times_s": lap_times,
        "steps": len(errors),
        "gates_crossed": gates,
        "progress_m": progress,
        "sensor_lost_s": lost_sensor_s,
        "longest_sensor_loss_s": peak_lost,
        "command_clipped_steps": clipped,
        "final_pose": [x, y, yaw],
        "track_length_m": length,
        "track_source": "custom" if custom_track else "builtin",
        "controller_source": "builtin" if original_controller else "callable",
        "config": asdict(c),
    }
