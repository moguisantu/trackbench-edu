# TrackBench-edu

**Would the same line-following controller finish if the car entered the bend from the other end?** TrackBench lets you change a controller, keep the virtual car and random seed fixed, and inspect what happened to the sensor readings, wheel commands and lap progress. It runs on a workstation; no MCU, robot, or course recording is needed.

[简体中文](README.zh-CN.md) · [Model and scoring](docs/model.md) · [Bring a controller](docs/controller.md) · [Bench measurements](docs/bench-validation.md)

![A sensor array ahead of a differential-drive axle approaches a bend. The controller gets sensor observations, while the bench keeps ground truth for scoring.](docs/assets/experiment.svg)

## Run an experiment

From the repository root with Python 3.10 or newer, set the import path once in the current shell:

```sh
# Linux / macOS
export PYTHONPATH=src
```

```powershell
# Windows PowerShell
$env:PYTHONPATH = "src"
```

Alternatively, install the checkout inside an activated virtual environment with `python -m pip install .` and omit the import-path step. See `pyproject.toml` for the build dependency; the simulator has no third-party runtime dependencies.

Use `python -m trackbench --version` (or `trackbench --version` after installation) to record the package version in a regression report. The telemetry entry point also supports `--version`. If a JSON config is provided, use a stable regular file; detectably replaced paths are rejected.

Then use the same commands on either platform:

```console
python -m trackbench run --track stadium --direction forward --controller pd --seed 7 --laps 2 --trace forward.csv
python -m trackbench run --track stadium --direction reverse --controller pd --seed 7 --laps 2 --trace reverse.csv
```

Each command prints a JSON summary and writes a separate step-by-step CSV. Use new output filenames each time: TrackBench refuses to replace existing traces. By default a valid experiment exits 0 even if the car fails. Add `--require-completed` to `run` or `suite` in CI: an unfinished run then exits 3 and still prints its JSON report. Compare completion **before** comparing elapsed times: a failed, short run is not a fast lap. If one direction fails, look at the trace around the first loss of line rather than only at the mean tracking error.

To run the three built-in geometries in both directions:

```console
python -m trackbench suite --controller pd --seed 7 --laps 2 > suite.json
```

`stadium` supplies a repeatable curved course; `rectangle` and `hairpin` exercise different corner geometry. The proportional (`p`) and proportional–derivative (`pd`) controllers are **baselines**, not competition-ready firmware. Re-run with the same seed/config for a paired comparison; then vary the seeds and tracks before generalizing.

## A result worth investigating

In a local Python 3.12.16 run of the suite above, the PD baseline completed 2/2 laps on both the stadium (23.76 s each direction) and the rectangle (20.88 s each direction). On the forward hairpin it had a **smaller** P95 axle error, 0.17 mm, but completed **zero** laps. Its sensors lost the line for 41.98 s; the axle remained close to the bend after the car stopped.

```console
python -m trackbench run --track hairpin --direction forward --controller pd --seed 7 --laps 2 --svg hairpin.svg
```

Open `hairpin.svg` in a browser, or [view the reference plot from that run](docs/assets/hairpin-seed7.svg). Grey is nominal tape; blue is the axle path. The SVG samples the tape and path for display; it does not draw floor seams, sensor noise or a camera view. This example is a simulator regression case, not a claim about a physical robot.

## Two different sources of evidence

| Task | Input → output | Use it to answer |
| --- | --- | --- |
| Simulate a controller | Built-in track + sensor/drive setup + controller → JSON score, optional step trace | Does the behavior change when only a direction, parameter or controller changes? |
| Inspect a telemetry stream | [Documented newline-delimited JSON](examples/telemetry_format.md) → diagnostic counts and validated observations | Did the logger drop, duplicate or reorder messages? Was a wheel-speed measurement out of bounds? |

Try the deliberately imperfect synthetic stream:

```console
python -m trackbench.telemetry examples/telemetry_synthetic.ndjson
```

Give the telemetry CLI a saved regular file or explicitly use `-` for a stream on stdin. It does not read direct device or named-pipe paths. The reference fixture has 10 records; 7 are accepted. Its duplicate, stale and malformed records serve different diagnostic purposes. Add `--strict` to the telemetry command if rejected records or discontinuous intervals should make it exit 1. These are different data formats. A simulation trace is not a measurement from your robot, and the telemetry parser does not infer an actual track or lap time. Adapt your own logger to the stated schema rather than assuming vendor compatibility.

## Check a change across more than one seed

With the same import path as above, run `python tests/stress_matrix.py > matrix.json` for a [48-case comparison](tests/stress_matrix.py). It keeps every episode, including timeouts. With two seeds and two-lap targets, the nominal profile completed 10/12 cases with P and 8/12 with PD; the nuisance profile completed 6/12 with P and 7/12 with PD. Neither baseline wins in both conditions. [The 0.1.1 validation report](docs/reproducible-validation.md) gives the exact command, environment, status counts, matching baseline/candidate artifacts and comparison limits. This is a replayable local experiment, not a leaderboard.

## What a pass does not prove

This is a planar simulation with simplified geometry, sensing and wheel dynamics. It does not measure real friction, lighting, motor current, camera latency, floor seams or tire slip. A fixed-seed gain comparison on three tracks is not a guarantee about another track, a specific board or continuous physical laps. See [the bench guide](docs/bench-validation.md) before comparing against hardware.

[Contribute or report a regression](CONTRIBUTING.md) · [Security and safe inputs](SECURITY.md) · [Changelog](CHANGELOG.md)

## License and provenance

Released under the [MIT License](LICENSE). This project's initial release used AI-assisted development. The bundled fixtures and track diagrams are synthetic; they do not contain private robot logs or measured vehicle trajectories.
