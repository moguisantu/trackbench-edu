"""Pair directions on a small paperclip track; all measurements are synthetic metres."""

import json
from math import pi

from trackbench import Arc, Config, Line, Track, simulate

if __name__ == "__main__":
    length, radius = 0.60, 0.14
    course = Track(
        [
            Line((0.0, 0.0), (length, 0.0)),
            Arc((length, radius), radius, -pi / 2, pi),
            Line((length, 2 * radius), (0.0, 2 * radius)),
            Arc((0.0, radius), radius, pi / 2, pi),
        ]
    )
    report = [
        simulate(
            Config(direction=direction, laps=1, width_variation=0.25, seed=2027),
            track=course,
        )
        for direction in ("forward", "reverse")
    ]
    print(json.dumps(report, indent=2))
