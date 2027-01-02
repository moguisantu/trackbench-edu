"""Replay a bounded TBLOG/1 NDJSON capture without opening a serial port.

See examples/telemetry_format.md for wire format, counters and assumptions.
"""

from __future__ import annotations

import argparse
import csv
from dataclasses import asdict, dataclass
import json
import math
import os
import stat
import sys
from contextlib import contextmanager, nullcontext
from pathlib import Path
from typing import BinaryIO, Iterable, Iterator, TextIO

from . import __version__


MAX_INPUT_BYTES = 64 * 1024 * 1024
MAX_RECORD_BYTES = 4096  # excludes LF; includes optional CR
SEQ_MOD = 1 << 16
CLOCK_MOD = 1 << 32
FIELDS = {"boot", "seq", "t_ms", "line", "left_mm_s", "right_mm_s"}
CSV_HEADER = (
    "record", "boot", "seq", "t_ms", "segment_elapsed_ms",
    "line", "left_mm_s", "right_mm_s", "missing_before", "wheel_over_limit",
)


class ReplayError(ValueError):
    """A replay configuration or resource limit prevents a complete report."""


def records(chunks: Iterable[bytes]) -> Iterator[bytes | None]:
    """Yield a record (empty for blank lines) or None for one overlong record.

    LF delimits one record. A nonempty unterminated final record is also parsed.
    A too-long record is discarded through its delimiter, not split into frames.
    """
    buf = bytearray()
    dropping = False
    total = 0
    for chunk in chunks:
        total += len(chunk)
        if total > MAX_INPUT_BYTES:
            raise ReplayError("capture exceeds 64 MiB; split at record boundaries")
        start = 0
        while start < len(chunk):
            end = chunk.find(b"\n", start)
            stop = len(chunk) if end < 0 else end
            if not dropping:
                if len(buf) + stop - start > MAX_RECORD_BYTES:
                    buf.clear()
                    dropping = True
                else:
                    buf.extend(chunk[start:stop])
            if end < 0:
                break
            yield None if dropping else bytes(buf)
            buf.clear()
            dropping = False
            start = end + 1
    if buf or dropping:
        yield None if dropping else bytes(buf)


def _unique_object(items: list[tuple[str, object]]) -> dict[str, object]:
    out: dict[str, object] = {}
    for key, val in items:
        if key in out:
            raise ValueError("duplicate key")
        out[key] = val
    return out


def _uint(value: object, mod: int) -> int:
    if type(value) is not int or not 0 <= value < mod:
        raise ValueError("invalid unsigned counter")
    return value


def _velocity(value: object) -> float:
    if type(value) not in (int, float):
        raise ValueError("invalid wheel reading")
    v = float(value)
    if not math.isfinite(v) or abs(v) > 1e9:
        raise ValueError("wheel reading outside representable range")
    return v


@dataclass(frozen=True)
class Sample:
    boot: int
    seq: int
    t_ms: int
    line: bool
    left_mm_s: float
    right_mm_s: float


def decode(raw: bytes) -> Sample:
    row = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique_object)
    if not isinstance(row, dict) or set(row) != FIELDS or type(row["line"]) is not bool:
        raise ValueError("wrong TBLOG/1 schema")
    return Sample(_uint(row["boot"], CLOCK_MOD), _uint(row["seq"], SEQ_MOD),
                  _uint(row["t_ms"], CLOCK_MOD), row["line"],
                  _velocity(row["left_mm_s"]), _velocity(row["right_mm_s"]))


@dataclass
class Counts:
    physical_records: int = 0
    blank: int = 0
    oversize: int = 0
    malformed: int = 0
    accepted: int = 0
    duplicate: int = 0
    seq_conflict: int = 0
    stale_boot: int = 0
    stale_seq: int = 0
    clock_regression: int = 0
    segments: int = 0
    tick_wraps: int = 0
    seq_wraps: int = 0
    missing_seq_estimate: int = 0
    discontinuous_intervals: int = 0
    observed_ms: int = 0
    no_line_samples: int = 0
    no_line_runs: int = 0
    no_line_bracket_ms: int = 0
    wheel_over_limit_samples: int = 0


def replay(chunks: Iterable[bytes], *, csv_out: TextIO | None = None,
           max_gap_ms: int = 250, max_wheel_speed: float = 1800.0) -> dict:
    """Return a summary of ordered observations, optionally streaming them as CSV."""
    if type(max_gap_ms) is not int or not 0 < max_gap_ms < CLOCK_MOD // 2:
        raise ReplayError("max-gap-ms must be a positive integer below 2^31")
    # Bound integers before isfinite() converts them to a C double.
    if (type(max_wheel_speed) not in (int, float)
            or not 0 < max_wheel_speed <= 1_000_000_000
            or not math.isfinite(max_wheel_speed)):
        raise ReplayError("max-wheel-speed must be finite and in (0, 1e9] mm/s")
    c = Counts()
    writer = csv.writer(csv_out, lineterminator="\n") if csv_out is not None else None
    if writer is not None:
        writer.writerow(CSV_HEADER)
    prev: Sample | None = None
    elapsed_ms = 0
    for raw in records(chunks):
        c.physical_records += 1
        if raw is None:
            c.oversize += 1
            continue
        if not raw.strip(b" \t\r"):
            c.blank += 1
            continue
        try:
            cur = decode(raw)
        except (ValueError, OverflowError, RecursionError):
            c.malformed += 1
            continue
        continuous = False
        missing = 0
        dt = 0
        if prev is None or cur.boot != prev.boot:
            if prev is not None and (cur.boot - prev.boot) % CLOCK_MOD >= CLOCK_MOD // 2:
                c.stale_boot += 1
                continue
            c.segments += 1
            elapsed_ms = 0
        else:
            ds = (cur.seq - prev.seq) % SEQ_MOD
            if ds == 0:
                if cur == prev:
                    c.duplicate += 1
                else:
                    c.seq_conflict += 1
                continue
            if ds >= SEQ_MOD // 2:
                c.stale_seq += 1
                continue
            dt = (cur.t_ms - prev.t_ms) % CLOCK_MOD
            if dt >= CLOCK_MOD // 2:
                c.clock_regression += 1
                continue
            c.seq_wraps += int(cur.seq < prev.seq)
            c.tick_wraps += int(cur.t_ms < prev.t_ms)
            missing = ds - 1
            c.missing_seq_estimate += missing
            elapsed_ms += dt
            continuous = ds == 1 and dt <= max_gap_ms
            if continuous:
                c.observed_ms += dt
            else:
                c.discontinuous_intervals += 1
        if not cur.line:
            c.no_line_samples += 1
            if not continuous or prev is None or prev.line:
                c.no_line_runs += 1
            else:
                c.no_line_bracket_ms += dt
        over = max(abs(cur.left_mm_s), abs(cur.right_mm_s)) > max_wheel_speed
        c.wheel_over_limit_samples += int(over)
        c.accepted += 1
        if writer is not None:
            writer.writerow((c.physical_records, cur.boot, cur.seq, cur.t_ms, elapsed_ms,
                             int(cur.line), cur.left_mm_s, cur.right_mm_s, missing, int(over)))
        prev = cur
    n = c.physical_records - c.blank
    return {"format": "TBLOG/1", "counts": asdict(c),
            "accepted_fraction": c.accepted / n if n else None,
            "thresholds": {"max_gap_ms": max_gap_ms, "max_wheel_speed_mm_s": max_wheel_speed}}


@contextmanager
def _open_capture(path: Path) -> Iterator[BinaryIO]:
    """Open a stable regular capture; explicit non-file paths are not stream inputs.

    Follow ordinary links to regular files, but do not open a known device or
    FIFO. A nonblocking open (where available) avoids a POSIX FIFO wait if the
    path changes between stat and open. Check the opened handle before reading.
    """
    before = path.stat()
    if not stat.S_ISREG(before.st_mode):
        raise ReplayError("capture path must resolve to a regular file; use - for an intentional stdin stream")
    flags = os.O_RDONLY | getattr(os, "O_BINARY", 0) | getattr(os, "O_NONBLOCK", 0) | getattr(os, "O_NOCTTY", 0)
    fd = os.open(path, flags)
    try:
        opened = os.fstat(fd)
        if not stat.S_ISREG(opened.st_mode):
            raise ReplayError("capture path must resolve to a regular file; use - for an intentional stdin stream")
        if not os.path.samestat(before, opened):
            raise ReplayError("capture path changed while opening; retry with a stable file")
        stream = os.fdopen(fd, "rb")
        fd = None
        with stream:
            yield stream
    finally:
        if fd is not None:
            os.close(fd)


def _chunks(stream: BinaryIO) -> Iterator[bytes]:
    while True:
        data = stream.read(64 * 1024)
        if not data:
            return
        yield data


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--version", action="version", version=f"trackbench-edu {__version__}")
    parser.add_argument("input", help="regular TBLOG/1 capture file, or - for intentional standard input")
    parser.add_argument("--csv", type=Path, metavar="NEW_PATH",
                        help="write accepted normalized rows; never overwrites")
    parser.add_argument("--max-gap-ms", type=int, default=250)
    parser.add_argument("--max-wheel-speed", type=float, default=1800.0, metavar="MM_S")
    parser.add_argument("--strict", action="store_true",
                        help="exit 1 for rejected frames, missing sequence numbers or oversized time gaps")
    args = parser.parse_args(argv)
    created = False
    try:
        input_ctx = nullcontext(sys.stdin.buffer) if args.input == "-" else _open_capture(Path(args.input))
        with input_ctx as src:
            out_ctx = nullcontext(None) if args.csv is None else args.csv.open("x", encoding="utf-8", newline="")
            with out_ctx as dst:
                created = dst is not None
                summary = replay(_chunks(src), csv_out=dst, max_gap_ms=args.max_gap_ms,
                                 max_wheel_speed=args.max_wheel_speed)
    except (OSError, ReplayError) as exc:
        print(f"telemetry: {exc}", file=sys.stderr)
        if created:
            try:
                args.csv.unlink(missing_ok=True)
            except OSError as cleanup_exc:
                print(f"telemetry: could not remove partial CSV {args.csv}: {cleanup_exc}",
                      file=sys.stderr)
        return 2
    print(json.dumps(summary, allow_nan=False, sort_keys=True))
    c = summary["counts"]
    if c["accepted"] == 0:
        return 1
    bad = c["accepted"] != c["physical_records"] - c["blank"] or c["discontinuous_intervals"] > 0
    return int(args.strict and bad)


if __name__ == "__main__":
    raise SystemExit(main())
