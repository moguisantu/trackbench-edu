# Changelog

## Unreleased

## 0.1.1

- Reject direct non-regular telemetry input paths instead of opening devices or waiting for named pipes. Regular capture files and links to them remain supported, and explicitly selected stdin streams still work.
- Refuse a detectably replaced JSON configuration file between the pre-open stat and the opened descriptor check. Continue to accept regular files and ordinary links; this is not a sandbox for hostile paths.
- Print the installed application version via `trackbench --version`, `python -m trackbench --version` and `python -m trackbench.telemetry --version` without requiring inputs.
- Document a fresh 48-scenario baseline-versus-candidate run with all incomplete episodes retained; desktop simulation results are unchanged. No score or controller tuning is part of this maintenance update.

## 0.1.0

- Local deterministic line-following simulation with line/arc geometry, two baseline controllers, configurable sensor and wheel parameters, and paired forward/reverse scenarios.
- Per-step CSV traces, offline SVG paths and versioned JSON run summaries; six-scenario suite for comparing completion, time and lateral error.
- Separate newline-delimited telemetry analyzer with a synthetic example; its diagnostic report is not a simulation result or a physical performance claim.

This is the initial source version. The bundled examples and validation results are synthetic, not physical robot measurements.
