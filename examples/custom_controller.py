"""Run from the repository: PYTHONPATH=src python examples/custom_controller.py"""

import json
from trackbench import Config, Observation, WheelCommand, simulate


def proportional(obs: Observation) -> WheelCommand:
    """A tiny, deliberately limited controller. Uses observations, never track geometry."""
    w = [max(0.0, level - 0.2) for level in obs.levels]
    if sum(w) < 0.25:
        return WheelCommand(0.0, 0.0)
    error_m = sum(p * v for p, v in zip(obs.positions_m, w)) / sum(w)
    turn_mps = 4.0 * error_m
    return WheelCommand(0.18 - turn_mps, 0.18 + turn_mps)


if __name__ == "__main__":
    print(json.dumps(simulate(Config(laps=1), proportional), indent=2))
