"""The simulation boundary: SI units; educational, fixed-step, differential drive."""

from __future__ import annotations
from dataclasses import dataclass, fields
from math import ceil, isfinite
from typing import Mapping

from .geometry import TRACKS


@dataclass(frozen=True)
class Config:
    track: str = "stadium"
    direction: str = "forward"
    controller: str = "pd"
    seed: int = 7
    laps: int = 2
    dt_s: float = 0.01
    max_time_s: float = 45.0
    wheelbase_m: float = 0.10  # distance between drive wheels (track width)
    max_wheel_mps: float = 0.60
    motor_tau_s: float = 0.065
    sensor_count: int = 8
    sensor_pitch_m: float = 0.008
    sensor_forward_m: float = 0.040
    line_width_m: float = 0.018
    width_variation: float = 0.0
    noise_std: float = 0.012
    dropout_prob: float = 0.0
    gap_center_fraction: float = 0.45
    gap_length_m: float = 0.0
    seam_contrast: float = 0.0
    seam_spacing_m: float = 0.30
    seam_width_m: float = 0.003
    start_offset_m: float = 0.0  # measured left from the initial travel direction
    start_yaw_deg: float = 0.0
    off_track_m: float = 0.070
    off_track_grace_s: float = 0.18

    def __post_init__(self):
        for k, choices in (
            ("track", TRACKS),
            ("direction", ("forward", "reverse")),
            ("controller", ("p", "pd")),
        ):
            if getattr(self, k) not in choices:
                raise ValueError(f"{k} must be one of {choices}")
        for k, lo, hi in (
            ("seed", 0, 2**32 - 1),
            ("laps", 1, 100),
            ("sensor_count", 2, 32),
        ):
            v = getattr(self, k)
            if type(v) is not int or not lo <= v <= hi:
                raise ValueError(f"{k} must be an integer in [{lo}, {hi}]")
        ranges = {
            "dt_s": (0.001, 0.05),
            "max_time_s": (0.001, 1200),
            "wheelbase_m": (0.02, 1),
            "max_wheel_mps": (0.01, 2),
            "motor_tau_s": (0, 1),
            "sensor_pitch_m": (0.001, 0.05),
            "sensor_forward_m": (0, 0.30),
            "line_width_m": (0.002, 0.10),
            "width_variation": (0, 0.8),
            "noise_std": (0, 0.5),
            "dropout_prob": (0, 1),
            "gap_center_fraction": (0, 1),
            "gap_length_m": (0, 0.5),
            "seam_contrast": (0, 1),
            "seam_spacing_m": (0.03, 5),
            "seam_width_m": (0.0005, 0.05),
            "start_offset_m": (-0.3, 0.3),
            "start_yaw_deg": (-180, 180),
            "off_track_m": (0.002, 0.5),
            "off_track_grace_s": (0, 2),
        }
        for k, (lo, hi) in ranges.items():
            v = getattr(self, k)
            if type(v) not in (int, float) or not lo <= v <= hi or not isfinite(v):
                raise ValueError(f"{k} must be a finite number in [{lo}, {hi}]")
        if self.max_time_s < self.dt_s or ceil(self.max_time_s / self.dt_s) > 200_000:
            raise ValueError("simulation budget must be between 1 and 200,000 steps")
        if self.seam_width_m >= self.seam_spacing_m:
            raise ValueError("seam_width_m must be smaller than seam_spacing_m")

    @classmethod
    def from_dict(cls, raw: Mapping):
        if not isinstance(raw, dict):
            raise ValueError("config must be a JSON object")
        unknown = raw.keys() - {f.name for f in fields(cls)}
        if unknown:
            raise ValueError("unknown config keys: " + ", ".join(sorted(unknown)))
        return cls(**raw)


@dataclass(frozen=True)
class Observation:
    """No ground-truth pose, target direction, track name, or hidden condition."""

    t_s: float
    dt_s: float
    levels: tuple[float, ...]  # white=0, black=1, left to right
    positions_m: tuple[float, ...]  # lateral positions in body frame, positive left
    left_mps: float
    right_mps: float


@dataclass(frozen=True)
class WheelCommand:
    left_mps: float
    right_mps: float
