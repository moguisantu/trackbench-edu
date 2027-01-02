# Reproducible desktop validation — 0.1.1 candidate

**Scope:** This maintenance update does not tune controllers, add scenarios, or change scoring. The results below came from actual synthetic desktop runs, not physical robot trials, an adoption statistic, or an independent third-party performance certification.

## Repeat the 48-scenario experiment

From a checkout of the source revision, in a clean Python 3.10+ virtual environment:

```console
python -m pip install .
trackbench --version
python tests/stress_matrix.py > matrix.json
```

The matrix is the Cartesian product of three built-in tracks, two directions, seeds 7 and 19, nominal and nuisance profiles, and P/PD baseline controllers. Each episode targets two laps. The nuisance profile is the repository's `examples/noisy.json`; the report retains completion, off-track and timeout statuses, as well as the full per-episode configuration, progress, lap times and error metrics. No runs are discarded. A timeout is not a fast completed lap.

To compare a change against a prior revision, make two clean checkouts, activate a different venv for each, execute the same command with the same inputs, and save both JSON files. Compare matched rows by (profile, controller, track, direction, seed); start with the status and completed laps, then compare time and tracking error **only within appropriate completed cases**. Keep report paths outside Git (or use the ignored name `matrix.json`). Raw byte hashes can differ because of Python/platform floating-point details or line-ending conventions; do not assume cross-platform bit identity.

## Observed result

Run date: **2027-01-02 UTC**. Host was Linux x86_64 (kernel 6.18.64), CPython 3.12.16, no third-party runtime dependencies. Both commands used `PYTHONHASHSEED=0`, `OMP_NUM_THREADS=1`, `OPENBLAS_NUM_THREADS=1`, and `nice -n 12` (scheduler priority; not a CPU affinity setting).

Baseline: source version 0.1.0 at commit [30165f0](https://github.com/moguisantu/trackbench-edu/commit/30165f0f3366c9de4fc367372dbde84e0868bde1). Candidate: locally built and installed 0.1.1 wheel from the proposed version/readout/config-path changes.

| Profile | Controller | Completed 2 laps | Timeout | Off-track |
| --- | --- | ---: | ---: | ---: |
| nominal | P | 10/12 | 2 | 0 |
| nominal | PD | 8/12 | 4 | 0 |
| nuisance | P | 6/12 | 6 | 0 |
| nuisance | PD | 7/12 | 5 | 0 |
| Total | both | 31/48 | 17 | 0 |

There were 24 paired inputs (same profile, track, direction and seed): both controllers completed 13 pairs, only P completed 3, only PD completed 2, and neither completed 6. The matrix processed 149,079 simulation steps. A controller that looked faster or more accurate on completed cases may still fail elsewhere; these paired outcomes are the more useful first check.

Baseline JSON and candidate JSON were **byte-identical** on this host (81,481 bytes; SHA-256 `cd7771e00788b07f5d3adb53e475997859a2d5df57c9a6f6e11e12121097689d`). The matrix script SHA-256 was `3c47e66e7530edd5c015b9fa0f1a175071363b956e6713ff87633212a6ee84c0`; nuisance config SHA-256 was `22f313935f4c46ccf91e89ac66af8a003e5f857f6b4908d64d833b9a7af5e135`. Wall elapsed times (16.94 and 17.64 seconds) are just the observed durations on a shared host, not a speed benchmark or a regression threshold.

## Maintenance-specific checks

The configuration-path regression demonstrates an ordinary regular-file replacement between the initial stat and the opened handle. The prior reader silently accepted the replacement; the candidate returns a diagnostic instead. Ordinary regular-file links still work. This detects a change in file identity, not in-place edits to the same inode, and does not make arbitrary local paths safe. A failed configuration is not a simulator result.

The simulation CLI and telemetry module now offer a version string with no required inputs; recording it makes bug reports easier to reproduce. The candidate was installed in a clean local venv and the behavioral suite (57 tests) passed. The prior merged commit has green hosted CI on Windows and Linux, but those hosted results are **not** attributed to this local candidate; it still requires remote CI after an authorized pull request. No Windows/macOS candidate or real robot measurement is asserted.

For hardware validation, see [the bench guide](bench-validation.md).
