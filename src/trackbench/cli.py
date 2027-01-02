"""JSON to stdout; errors to stderr. Command-line flags override the JSON config."""

from __future__ import annotations
import argparse
import csv
from dataclasses import replace
import json
import os
import stat
from pathlib import Path
import sys

from . import __version__
from .geometry import TRACKS, make_track
from .plot import render_svg
from .model import Config
from .sim import simulate


def _unique(pairs):
    obj = {}
    for k, v in pairs:
        if k in obj:
            raise ValueError(f"duplicate JSON key: {k}")
        obj[k] = v
    return obj


def _read_config(path: Path) -> dict:
    """Only regular UTF-8 JSON files, with a bound on bytes actually read."""
    limit = 100_000
    before = path.stat()
    if not stat.S_ISREG(before.st_mode):
        raise ValueError("config must be a regular file")
    flags = (os.O_RDONLY | getattr(os, "O_NONBLOCK", 0) |
             getattr(os, "O_BINARY", 0) | getattr(os, "O_NOCTTY", 0))
    with os.fdopen(os.open(path, flags), "rb") as stream:
        info = os.fstat(stream.fileno())
        if not stat.S_ISREG(info.st_mode):
            raise ValueError("config must be a regular file")
        if not os.path.samestat(before, info):
            raise ValueError("config path changed while opening; retry with a stable file")
        if info.st_size > limit:
            raise ValueError("config exceeds 100 kB")
        payload = stream.read(limit + 1)
    if len(payload) > limit:
        raise ValueError("config exceeds 100 kB")
    try:
        return json.loads(payload.decode("utf-8"), object_pairs_hook=_unique)
    except RecursionError as exc:
        raise ValueError("config JSON nesting is too deep") from exc


def main(argv=None):
    parser = argparse.ArgumentParser(prog="trackbench", description=__doc__)
    parser.add_argument("--version", action="version", version=f"trackbench-edu {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("run", "suite"):
        p = sub.add_parser(
            name,
            help=(
                "one run" if name == "run" else "all built-in tracks in both directions"
            ),
        )
        p.add_argument("--config", type=Path, help="UTF-8 JSON config")
        p.add_argument(
            "--require-completed",
            action="store_true",
            help="exit 3 if any run fails to complete its target laps (still prints JSON)",
        )
        p.add_argument("--controller", choices=("p", "pd"))
        p.add_argument("--seed", type=int)
        p.add_argument("--laps", type=int)
        if name == "run":
            p.add_argument("--track", choices=TRACKS)
            p.add_argument("--direction", choices=("forward", "reverse"))
            p.add_argument(
                "--svg",
                type=Path,
                help="new offline SVG map and trajectory; never replaces a file",
            )
            p.add_argument(
                "--trace",
                type=Path,
                help="new per-step CSV file; never replaces an existing file",
            )
    args = parser.parse_args(argv)
    fh = svg_fh = None
    try:
        raw = _read_config(args.config) if args.config else {}
        base = Config.from_dict(raw)
        opts = {
            k: getattr(args, k)
            for k in ("track", "direction", "seed", "laps", "controller")
            if getattr(args, k, None) is not None
        }
        cfg = replace(base, **opts)
        if args.command == "suite":
            result = {
                "schema_version": 1,
                "runs": [
                    simulate(replace(cfg, track=track, direction=direction))
                    for track in TRACKS
                    for direction in ("forward", "reverse")
                ],
            }
        else:
            writer = None
            path = []
            stride = max(1, int(cfg.max_time_s / cfg.dt_s) // 2000)
            count = 0

            def record(row):
                nonlocal writer, count
                if svg_fh is not None and count % stride == 0:
                    path.append((row["x_m"], row["y_m"]))
                count += 1
                if fh is None:
                    return
                row = dict(row)
                levels = row.pop("levels")
                row.update({f"level_{i}": v for i, v in enumerate(levels)})
                if writer is None:
                    writer = csv.DictWriter(fh, fieldnames=list(row))
                    writer.writeheader()
                writer.writerow(row)

            targets = [item for item in (args.trace, args.svg) if item is not None]
            if len({item.resolve() for item in targets}) != len(targets):
                raise ValueError("CSV and SVG outputs must use different paths")
            for item in targets:
                if item.exists():
                    raise ValueError(f"output already exists: {item}")
                if not item.parent.is_dir():
                    raise ValueError(f"missing output directory: {item.parent}")
            if args.trace:
                fh = args.trace.open("x", newline="", encoding="utf-8")
            if args.svg:
                svg_fh = args.svg.open("x", encoding="utf-8")
            result = simulate(cfg, trace=record if targets else None)
            if svg_fh:
                svg_fh.write(render_svg(make_track(cfg.track), cfg, path, result))
        json.dump(result, sys.stdout, allow_nan=False, indent=2)
        print()
        runs = result["runs"] if args.command == "suite" else [result]
        if args.require_completed and any(run["status"] != "completed" for run in runs):
            return 3
        return 0
    except (ValueError, OSError) as exc:
        print(f"trackbench: {exc}", file=sys.stderr)
        return 2
    finally:
        if fh is not None:
            fh.close()
        if svg_fh is not None:
            svg_fh.close()
