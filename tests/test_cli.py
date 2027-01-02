"""Exercise the documented entry point in a fresh process and working directory."""
import csv
import json
import math
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


class CLITests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.tmp = Path(self._tmp.name)
        self.config = self.tmp / "quick.json"
        self.config.write_text(json.dumps({"dt_s": .01, "max_time_s": .75, "seed": 42,
                                           "noise_std": .025}), encoding="utf-8")

    def cli(self, *args):
        env = os.environ.copy()
        env.update(PYTHONPATH=str(ROOT / "src"), PYTHONIOENCODING="utf-8")
        return subprocess.run([sys.executable, "-m", "trackbench", *map(str, args)],
                              cwd=self.tmp, env=env, capture_output=True, text=True,
                              encoding="utf-8", timeout=30, check=False)

    def test_run_cli_json_and_csv_repeat_in_fresh_directory(self):
        args = ["run", "--config", self.config, "--seed", "31", "--track", "stadium",
                "--direction", "reverse", "--controller", "p", "--trace"]
        p1 = self.cli(*args, self.tmp / "one.csv")
        p2 = self.cli(*args, self.tmp / "two.csv")
        self.assertEqual(p1.returncode, 0, p1.stderr)
        self.assertEqual(p2.returncode, 0, p2.stderr)
        self.assertEqual(json.loads(p1.stdout), json.loads(p2.stdout))
        r = json.loads(p1.stdout)
        self.assertEqual(r["schema_version"], 1)
        self.assertEqual(r["config"]["seed"], 31)
        self.assertEqual(r["config"]["direction"], "reverse")
        self.assertEqual(r["config"]["controller"], "p")
        self.assertEqual(r["status"], "timeout")
        self.assertEqual(r["laps_completed"], 0)
        one, two = (self.tmp / "one.csv").read_bytes(), (self.tmp / "two.csv").read_bytes()
        self.assertEqual(one, two)
        with (self.tmp / "one.csv").open(encoding="utf-8", newline="") as f:
            rows = list(csv.DictReader(f))
        self.assertGreater(len(rows), 1)
        for row in rows:
            for field in ("t_s", "x_m", "y_m", "cross_track_m", "progress_m"):
                self.assertTrue(math.isfinite(float(row[field])))

    def test_suite_reports_every_scenario_including_failed_ones(self):
        proc = self.cli("suite", "--config", self.config, "--controller", "pd", "--seed", 321)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        result = json.loads(proc.stdout)
        self.assertEqual(result["schema_version"], 1)
        rows = result["runs"]
        self.assertEqual(len(rows), 6)
        self.assertSetEqual({(row["config"]["track"], row["config"]["direction"]) for row in rows},
                            {(track, d) for track in ("stadium", "rectangle", "hairpin")
                             for d in ("forward", "reverse")})
        self.assertTrue(all(row["status"] == "timeout" for row in rows),
                        "the intentionally short suite cannot legitimately finish a lap")
        self.assertTrue(all(row["config"]["seed"] == 321 for row in rows))

    def test_invalid_input_never_produces_a_successful_result(self):
        for i, body in enumerate(('{not-json}', '{"laps": 0}', '{"ld_s": 0.1}',
                                  '{"dt_s": null}', '{"noise_std": NaN}', '[]')):
            p = self.tmp / f"bad{i}.json"
            p.write_text(body, encoding="utf-8")
            with self.subTest(body=body):
                proc = self.cli("run", "--config", p)
                self.assertNotEqual(proc.returncode, 0)
                self.assertFalse(proc.stdout.strip())
                self.assertNotIn("Traceback (most recent call last)", proc.stderr)
                self.assertTrue(proc.stderr.strip())

    def test_trace_never_overwrites_existing_output(self):
        trace = self.tmp / "existing.csv"
        before = b"my existing data\n"
        trace.write_bytes(before)
        p = self.cli("run", "--config", self.config, "--trace", trace)
        self.assertNotEqual(p.returncode, 0)
        self.assertEqual(trace.read_bytes(), before)

    def test_stale_config_path_and_bad_direction_are_errors(self):
        for args in (["--config", self.tmp / "file-does-not-exist.json"],
                     ["--direction", "backards"]):
            with self.subTest(args=args):
                proc = self.cli("run", *args)
                self.assertNotEqual(proc.returncode, 0)
                self.assertTrue(proc.stderr.strip())
                self.assertNotIn("Traceback (most recent call last)", proc.stderr)

    def test_completion_guard_preserves_failed_json_and_returns_three(self):
        for command in ("run", "suite"):
            with self.subTest(command=command):
                result = self.cli(command, "--config", self.config, "--require-completed")
                self.assertEqual(result.returncode, 3, result.stderr)
                data = json.loads(result.stdout)
                rows = [data] if command == "run" else data["runs"]
                self.assertTrue(all(r["status"] == "timeout" for r in rows))
        ok = self.cli("run", "--track", "stadium", "--laps", 1, "--require-completed")
        self.assertEqual(ok.returncode, 0, ok.stderr)
        self.assertEqual(json.loads(ok.stdout)["status"], "completed")

    def test_svg_is_parseable_offline_and_can_coexist_with_csv(self):
        from xml.etree import ElementTree
        svg, csvpath = self.tmp / "map.svg", self.tmp / "sim.csv"
        result = self.cli("run", "--config", self.config, "--svg", svg, "--trace", csvpath)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(csvpath.stat().st_size)
        body = svg.read_bytes()
        root = ElementTree.fromstring(body)
        ns = "{http://www.w3.org/2000/svg}"
        self.assertEqual(root.tag, ns + "svg")
        self.assertGreaterEqual(len(root.findall(ns + "polyline")), 2)
        self.assertIn("timeout", "".join(root.itertext()))
        self.assertEqual(len(json.loads(result.stdout)["final_pose"]), 3)
        again = self.cli("run", "--config", self.config, "--svg", svg)
        self.assertEqual(again.returncode, 2)
        self.assertEqual(svg.read_bytes(), body)
        common = self.tmp / "both.out"
        bad = self.cli("run", "--config", self.config, "--svg", common, "--trace", common)
        self.assertEqual(bad.returncode, 2)
        self.assertFalse(common.exists())

    def test_rejects_oversize_deep_and_duplicate_config(self):
        for label, value in (("oversize", "{}" + " " * 100000),
                             ("nested", "[" * 2000 + "]" * 2000),
                             ("duplicate", '{"seed":7,"seed":19}')):
            with self.subTest(case=label):
                p = self.tmp / (label + ".json")
                p.write_text(value, encoding="utf-8")
                result = self.cli("run", "--config", p)
                self.assertEqual(result.returncode, 2)
                self.assertFalse(result.stdout.strip())
                self.assertNotIn("Traceback", result.stderr)

    @unittest.skipUnless(hasattr(os, "mkfifo"), "FIFOs require Unix")
    def test_rejects_fifo_without_waiting_for_a_writer(self):
        p = self.tmp / "unpopulated.fifo"
        os.mkfifo(p)
        result = self.cli("run", "--config", p)
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertIn("regular", result.stderr)

    def test_config_replaced_between_stat_and_open_is_rejected(self):
        from trackbench.cli import _read_config
        from unittest.mock import patch

        # Both files are ordinary valid JSON. The second must not silently
        # replace the first between the pre-open check and descriptor check.
        first = self.tmp / "first.json"
        replacement = self.tmp / "replacement.json"
        first.write_text('{"seed": 7}', encoding="utf-8")
        replacement.write_text('{"seed": 19}', encoding="utf-8")
        actual_open = os.open

        def replace_then_open(path, flags):
            os.replace(replacement, first)
            return actual_open(path, flags)

        with patch("trackbench.cli.os.open", side_effect=replace_then_open):
            with self.assertRaisesRegex(ValueError, "config path changed"):
                _read_config(first)

    def test_config_regular_file_link_matches_original(self):
        alias = self.tmp / "alias.json"
        try:
            alias.symlink_to(self.config)
        except (OSError, NotImplementedError):
            self.skipTest("symbolic links unavailable")
        direct = self.cli("run", "--config", self.config)
        linked = self.cli("run", "--config", alias)
        self.assertEqual((direct.returncode, linked.returncode), (0, 0))
        self.assertEqual(json.loads(direct.stdout), json.loads(linked.stdout))

    def test_main_and_telemetry_report_same_version(self):
        from trackbench import __version__
        main = self.cli("--version")
        env = os.environ.copy()
        env.update(PYTHONPATH=str(ROOT / "src"), PYTHONIOENCODING="utf-8")
        telemetry = subprocess.run([sys.executable, "-m", "trackbench.telemetry",
                                     "--version"], cwd=self.tmp, env=env,
                                    encoding="utf-8", capture_output=True, timeout=30)
        for result in (main, telemetry):
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(result.stdout.strip(), f"trackbench-edu {__version__}")
            self.assertFalse(result.stderr)
