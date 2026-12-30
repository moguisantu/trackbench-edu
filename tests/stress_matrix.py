"""Run an optional 48-scenario acceptance report; do not discard failures.

After installing TrackBench, run: python tests/stress_matrix.py > matrix.json
No generated episodes, seeds or measurements come from a physical vehicle.
"""
from collections import Counter
from dataclasses import replace
from itertools import product
import json
from pathlib import Path
from trackbench import Config, simulate


def main():
    params = json.loads((Path(__file__).resolve().parents[1] / "examples" / "noisy.json")
                        .read_text(encoding="utf-8"))
    profiles = {"nominal": Config(), "nuisance": Config.from_dict(params)}
    seeds = [7, 19]
    rows = []
    summaries = []
    for (profile, base), controller in product(profiles.items(), ("p", "pd")):
        statuses = Counter()
        for track, direction, seed in product(("stadium", "rectangle", "hairpin"),
                                               ("forward", "reverse"), seeds):
            cfg = replace(base, track=track, direction=direction, seed=seed,
                          controller=controller, laps=2)
            result = simulate(cfg)
            statuses[result["status"]] += 1
            rows.append({"profile": profile, "result": result})
        summaries.append({"profile": profile, "controller": controller, "counts": dict(statuses)})
    print(json.dumps({"evidence": "desktop_simulation_only", "schema_version": 1,
                      "seeds": seeds, "summaries": summaries, "episodes": rows},
                     allow_nan=False, indent=2))


if __name__ == "__main__":
    main()
