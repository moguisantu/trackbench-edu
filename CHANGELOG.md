# Changelog

## Unreleased

- Reject direct non-regular telemetry input paths instead of opening devices or waiting for named pipes. Regular capture files and links to them remain supported, and explicitly selected stdin streams still work.

## 0.1.0

- Local deterministic line-following simulation with line/arc geometry, two baseline controllers, configurable sensor and wheel parameters, and paired forward/reverse scenarios.
- Per-step CSV traces, offline SVG paths and versioned JSON run summaries; six-scenario suite for comparing completion, time and lateral error.
- Separate newline-delimited telemetry analyzer with a synthetic example; its diagnostic report is not a simulation result or a physical performance claim.

This is the initial source version. The bundled examples and validation results are synthetic, not physical robot measurements.
