# TBLOG/1: replaying a captured sensor stream

**Use this when** you want to compare two saved runs, see whether a line-sensor dropout coincided with missing samples, or locate an implausible wheel reading. This is a small adapter format for firmware and serial loggers, **not** a reader for arbitrary terminal transcripts. The tool does not establish a serial connection or make network requests.

## Start with a recording

From the repository root on a POSIX shell:

```sh
PYTHONPATH=src python -m trackbench.telemetry examples/telemetry_synthetic.ndjson
PYTHONPATH=src python -m trackbench.telemetry examples/telemetry_synthetic.ndjson --csv normalized.csv
```

Use a saved regular capture file; a path resolving through an ordinary file or directory link is fine. Explicit directory, device and named-pipe paths are rejected (exit 2) rather than being treated as captures. For an intentional pipe or redirected input, use `-` and let the upstream program provide the data and close the stream; the report is produced at EOF. Use stable paths on a filesystem you trust. The pre-open check and opened-file check prevent accidental non-file input; a nonblocking open is used where supported, not a guarantee against a hostile filesystem or concurrent path manipulation.

If installed, omit the `PYTHONPATH=src` prefix. The fixture is entirely synthetic: **7 of 10** nonblank records are accepted; one is malformed, one duplicates the preceding sample, and one belongs to a previous boot. Among the accepted records, the 16-bit sequence counter and the 32-bit millisecond tick each wrap once, one sequence number is missing, and one speed exceeds the demonstration threshold. The missing number means there is an **unknown interval**, not proof the robot left the line.

## Record format

Each line consists of a UTF-8 JSON object with **exactly** these six keys. Do not prepend terminal timestamps or color escapes. Encode observations when captured, not when a host log viewer redraws its screen. For example:

```json
{"boot":7,"seq":3,"t_ms":60,"line":true,"left_mm_s":205,"right_mm_s":214}
```

| Field | Meaning |
|---|---|
| `boot` | Unsigned 32-bit boot/session counter. Stable within one capture segment and increases at a restart; do not substitute a random boot ID. If no counter is available, store **each boot in a separate file** and use `0` in that file. |
| `seq` | Unsigned 16-bit per-sample counter, increasing by one for each observation emitted. |
| `t_ms` | Unsigned 32-bit monotonic milliseconds since boot. Not the time of arrival at the PC. Equal ticks are allowed for distinct observations. |
| `line` | JSON boolean: did the **sensor report** a usable line? False is not proof that the chassis was physically off-track. |
| `left_mm_s`, `right_mm_s` | Measured signed wheel linear velocities (mm/s, positive forwards), not PWM or commands; a negative speed may be normal. Convert encoder readings with the correct wheel radius/timebase. Values must be finite and within ±1e9. |

LF or CRLF are valid; a valid last object need not end in LF. Arbitrary byte fragmentation, including a split inside a multibyte character, does not alter record boundaries. A truncated last object is counted as malformed. Blank lines are counted separately. A record larger than 4,096 bytes (including optional CR, excluding LF) is discarded as **one** error; the parser resynchronizes at LF. The whole capture is capped at 64 MiB; split larger files at record boundaries, noting a fresh file starts a fresh timeline. No lost bytes can be reconstructed. For privacy the report does not echo malformed text.

## Reading results

Default mode summarizes mixed-quality logs; strict mode also signals structural failures. `--max-gap-ms` defaults to 250, and `--max-wheel-speed` defaults to 1800 mm/s. These are example thresholds, **not universal vehicle limits**.

- `accepted_fraction` = accepted ÷ nonblank physical records (null with no observations to evaluate). Malformed/oversize records and chronological rejects are not in the numerator. With `--csv NEW_PATH`, the program creates a new CSV of accepted rows only; `record` is the original 1-based physical line. Existing files are never overwritten.
- `segments` counts distinct forward boot segments. Sequence and tick comparisons use unsigned modular deltas: deltas of half the counter range or more are ambiguous and rejected. Consequently a large forward jump cannot be safely distinguished from an old frame. Reboots reset the timeline, not cumulative report counts; late records from old boots are rejected. No frames are sorted retroactively.
- The preceding **accepted** frame anchors duplicate and conflict detection. An identical immediate repeat is `duplicate`; same sequence but changed payload is `seq_conflict`. A delayed duplicate older than that anchor is classified as `stale_seq` or `stale_boot`, not deduplicated against all history. Negative or ambiguous tick deltas without a new boot are `clock_regression`.
- `segment_elapsed_ms` in the CSV is relative to the first accepted sample of **that segment**. It includes known tick advances across gaps. `missing_seq_estimate` sums forward sequence gaps; `discontinuous_intervals` counts intervals with such a gap **or** tick delta greater than `--max-gap-ms`. No missing samples are invented.
- `observed_ms` sums only intervals with sequential and sufficiently close accepted observations. `no_line_samples` counts false observations. `no_line_runs` counts false runs, splitting at discontinuities and reboots. `no_line_bracket_ms` sums only continuous intervals with **both endpoint observations false**. It does not extrapolate before the first or after the last false observation and cannot see mid-interval behavior.
- `wheel_over_limit_samples` flags observations where **either** absolute wheel speed exceeds the threshold. It is a measurement sanity flag, not a hardware fault diagnosis and not a reason to discard the row.
- Exit codes: 0 = usable report; 1 = zero accepted rows, or `--strict` and any rejected nonblank rows or discontinuous intervals; 2 = invalid invocation, I/O or capture-size error. Normal and strict modes emit identical JSON for the same input. A wheel-speed flag or `line=false` alone is not a structural failure. Input `-` reads stdin in binary chunks; no automatic device connection or background process.

**Validation scope:** synthetic byte streams and command-line fixtures, not live hardware runs. Before sharing a real trace, obtain permission, remove unrelated terminal logs, and document sensor polarity, speed units, timing and recording conditions.

## An adapter for C firmware

[`telemetry_emit.c`](telemetry_emit.c) is a **host-only** C99 demonstration of the record encoder. It emits four synthetic samples including a sequence wrap, timer wrap, and two no-line observations. With a C compiler installed, try:

```sh
cc -std=c99 -Wall -Wextra examples/telemetry_emit.c -o /tmp/trackbench-telemetry-demo
/tmp/trackbench-telemetry-demo | PYTHONPATH=src python -m trackbench.telemetry - --strict
```

The strict replay should exit 0 with four accepted rows and one wrap of each counter. On a microcontroller, capture counters, velocities and sensor status from **one coherent snapshot**, encode outside time-critical handlers, and enqueue the complete line for a nonblocking transport. Increment the sample sequence even when transmission drops a sample; otherwise the estimated missing count cannot expose those drops. The demo does not configure a UART and has not been tested on a board.
