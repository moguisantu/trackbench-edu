"""Small reference controllers. They are benchmarks, not physical motor firmware."""

from __future__ import annotations
from .model import Observation, WheelCommand


def make_controller(name: str, *, wheelbase_m: float = 0.1):
    """Construct a fresh P or filtered-PD callable, with independent state for one run."""
    if name not in ("pd", "p"):
        raise ValueError("controller must be 'p' or 'pd'")
    previous, slope, lost, turn_sign = None, 0.0, 0.0, 0.0

    def control(obs: Observation) -> WheelCommand:
        nonlocal previous, slope, lost, turn_sign
        weights = [max(0.0, v - 0.16) for v in obs.levels]
        total = sum(weights)
        if total < 0.24:
            # Brief predicted gap crossing; then a bounded search only if direction known.
            lost += obs.dt_s
            previous, slope = None, 0.0
            if lost <= 0.045:
                v, omega = 0.12, 0.8 * turn_sign
            elif lost <= 0.55 and turn_sign:
                v, omega = 0.015, 4.0 * turn_sign
            else:
                v, omega = 0.0, 0.0
        else:
            lost = 0.0
            e = sum(p * w for p, w in zip(obs.positions_m, weights)) / total
            if abs(e) > 0.003:
                turn_sign = 1.0 if e > 0 else -1.0
            d = 0.0 if previous is None else (e - previous) / obs.dt_s
            slope += obs.dt_s / (0.045 + obs.dt_s) * (d - slope)
            previous = e
            if name == "pd":
                omega = 150 * e + 15 * slope
                v = 0.31 / (1 + 42 * abs(e))
            else:
                omega = 92 * e
                v = 0.27
        omega = max(-5.0, min(5.0, omega))
        return WheelCommand(v - wheelbase_m * omega / 2, v + wheelbase_m * omega / 2)

    return control
