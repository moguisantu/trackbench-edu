"""Offline TBLOG/1 invariant, contract and end-to-end tests."""
from contextlib import redirect_stderr, redirect_stdout
import csv
import io
import json
import os
from pathlib import Path
import random
import shutil
import stat
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from trackbench import telemetry as t


ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "examples" / "telemetry_synthetic.ndjson"


def frame(*, boot=3, seq=0, t_ms=0, line=True, left_mm_s=1, right_mm_s=-1):
    return json.dumps(dict(boot=boot, seq=seq, t_ms=t_ms, line=line,
                           left_mm_s=left_mm_s, right_mm_s=right_mm_s)).encode("ascii")


def report(*rows, **kwargs):
    return t.replay([b"\n".join(rows)], **kwargs)


def cli(*args, data=None):
    return subprocess.run([sys.executable, "-m", "trackbench.telemetry", *map(str, args)],
                          env={**os.environ, "PYTHONPATH": str(ROOT / "src")},
                          cwd=ROOT, input=data, capture_output=True, timeout=10)


class TelemetryTests(unittest.TestCase):
    def test_known_fixture(self):
        c = t.replay([FIXTURE.read_bytes()])["counts"]
        expected = dict(accepted=7, duplicate=1, malformed=1, stale_boot=1,
                        seq_wraps=1, tick_wraps=1, segments=2, no_line_runs=2,
                        no_line_samples=3, no_line_bracket_ms=20, observed_ms=80,
                        wheel_over_limit_samples=1, missing_seq_estimate=1,
                        discontinuous_intervals=1)
        for key, value in expected.items():
            self.assertEqual(c[key], value, key)

    def test_fragmentation(self):
        raw = FIXTURE.read_bytes() + b" " * 4700 + b"\r\n" + frame(boot=8) + b"\n{}\n"
        golden = t.replay([raw])
        self.assertEqual(t.replay(bytes([b]) for b in raw), golden)
        rng = random.Random(73)
        for _ in range(10):
            chunks = []
            i = 0
            while i < len(raw):
                size = rng.randint(1, 64)
                chunks.append(raw[i:i+size])
                i += size
            self.assertEqual(t.replay(chunks), golden)
        self.assertEqual(golden["counts"]["oversize"], 1)

    def test_empty_blank_and_final_without_lf(self):
        self.assertEqual(t.replay([b""])["counts"]["physical_records"], 0)
        d = t.replay([b"\r\n \t\n", frame(), b"\r\n", frame(seq=1, t_ms=10)])
        self.assertEqual((d["counts"]["blank"], d["accepted_fraction"]), (2, 1.0))
        self.assertIsNone(t.replay([b"\r\n"])["accepted_fraction"])

    def test_oversize_boundaries_and_resync(self):
        n = t.MAX_RECORD_BYTES
        self.assertEqual(list(t.records([b"x"*n + b"\ny"])), [b"x"*n, b"y"])
        self.assertEqual(list(t.records([b"x"*n, b"x", b"x\n", b"x"*n, b"y"])),
                         [None, None])
        d = t.replay([b"x"*(n+1) + b"\n", frame()])
        self.assertEqual((d["counts"]["accepted"], d["counts"]["oversize"]), (1, 1))

    def test_malformed_continues_and_not_echoed(self):
        rows = [b'{"secret":"example-only"', b"\xff", b"[]" , b"["*1250+b"]"*1250,
                frame().replace(b'"seq": 0',b'"seq": 0, "seq": 5'),
                frame(line=1), frame(t_ms=True), frame(boot=-1), frame(seq=65536),
                frame(left_mm_s=10**600), frame(right_mm_s=float("nan")),
                frame(left_mm_s=float("inf")), frame(t_ms=2**32), b"{}",
                frame().replace(b'"boot": 3',b'"extra": 0, "boot": 3'), frame()]
        d = report(*rows)
        self.assertEqual(d["counts"]["malformed"], len(rows)-1)
        self.assertEqual(d["counts"]["accepted"], 1)
        self.assertNotIn("secret", json.dumps(d))

    def test_dup_conflict_rollbacks_keep_anchor(self):
        c = report(frame(seq=8,t_ms=10), frame(seq=8,t_ms=10),
                   frame(seq=8,t_ms=10,line=False), frame(seq=7,t_ms=9),
                   frame(seq=9,t_ms=9), frame(seq=9,t_ms=11))["counts"]
        self.assertEqual([c[k] for k in ("accepted","duplicate","seq_conflict","stale_seq",
                                        "clock_regression","missing_seq_estimate")],
                         [2,1,1,1,1,0])

    def test_half_range_rejection_all_counters(self):
        c = report(frame(boot=0), frame(boot=2**31),
                   frame(boot=0, seq=2**15), frame(boot=0, seq=1, t_ms=2**31),
                   frame(boot=0,seq=1,t_ms=10))["counts"]
        self.assertEqual([c[k] for k in ("accepted","stale_boot","stale_seq","clock_regression")],
                         [2,1,1,1])

    def test_boot_wrap_and_segment_elapsed(self):
        out = io.StringIO()
        c = report(frame(boot=2**32-1,seq=100,t_ms=2**32-1),frame(boot=0),
                   frame(boot=0,seq=1,t_ms=3),csv_out=out)["counts"]
        self.assertEqual(c["segments"], 2)
        self.assertEqual(c["tick_wraps"], 0)
        self.assertEqual([r["segment_elapsed_ms"] for r in csv.DictReader(io.StringIO(out.getvalue()))],
                         ["0","0","3"])

    def test_discontinuity_no_invented_duration(self):
        c = report(*(frame(seq=s,t_ms=ms,line=False) for s,ms in
                     ((0,0),(1,20),(3,40),(4,1040),(5,1050),(6,1050))))["counts"]
        self.assertEqual([c[k] for k in ("no_line_runs","no_line_bracket_ms",
                                        "observed_ms","discontinuous_intervals","missing_seq_estimate")],
                         [3,30,30,2,1])

    def test_config_and_inclusive_speed_limit(self):
        for bad in (0, -1, 2**31, 1.5, True):
            with self.assertRaises(t.ReplayError):
                report(frame(), max_gap_ms=bad)
        for bad in (None, True, False, "10", -1, 0, 1_000_000_001, 2**65536,
                    float("nan"), float("inf"), float("-inf")):
            with self.assertRaises(t.ReplayError):
                report(frame(), max_wheel_speed=bad)
        self.assertEqual(report(frame(), max_wheel_speed=1_000_000_000)["counts"]["accepted"], 1)
        c = report(frame(left_mm_s=-100),frame(seq=1,right_mm_s=100.1),
                   max_wheel_speed=100)["counts"]
        self.assertEqual(c["wheel_over_limit_samples"], 1)

    @unittest.skipUnless(shutil.which("cc"), "C99 compiler is optional")
    def test_example_c_emitter_roundtrip(self):
        with tempfile.TemporaryDirectory() as tmp:
            exe = Path(tmp) / ("demo.exe" if os.name == "nt" else "demo")
            subprocess.run(["cc", "-std=c99", "-Wall", "-Wextra", "-Werror",
                            str(ROOT/"examples"/"telemetry_emit.c"), "-o", str(exe)],
                           check=True, capture_output=True, timeout=15)
            wire = subprocess.run([str(exe)], check=True, capture_output=True, timeout=5)
            result = cli("-", "--strict", data=wire.stdout)
        self.assertEqual(result.returncode, 0, result.stderr)
        c = json.loads(result.stdout)["counts"]
        self.assertEqual([c[k] for k in ("accepted","tick_wraps","seq_wraps","no_line_bracket_ms")],
                         [4,1,1,20])

    def test_total_bytes_guard(self):
        with patch.object(t, "MAX_INPUT_BYTES", 2):
            with self.assertRaises(t.ReplayError):
                t.replay([b"a", b"bc"])

    def test_cli_report_strict_and_non_overwrite(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "capture.csv"
            ok = cli(FIXTURE,"--csv",out)
            strict = cli(FIXTURE,"--strict")
            self.assertEqual((ok.returncode,strict.returncode),(0,1))
            self.assertEqual(ok.stdout,strict.stdout)
            self.assertEqual(json.loads(ok.stdout)["accepted_fraction"],0.7)
            before = out.read_bytes()
            self.assertEqual(len(list(csv.DictReader(io.StringIO(before.decode())))),7)
            for extra in ((), ("--max-wheel-speed", "nan"), ("--max-gap-ms", "0")):
                collision = cli(FIXTURE, "--csv", out, *extra)
                self.assertEqual((collision.returncode, collision.stdout), (2, b""))
                self.assertEqual(out.read_bytes(), before)

    def test_cli_cleanup_failure_preserves_replay_diagnostic(self):
        with tempfile.TemporaryDirectory() as tmp:
            dst = Path(tmp) / "out.csv"
            stdout, stderr = io.StringIO(), io.StringIO()
            with (redirect_stdout(stdout), redirect_stderr(stderr),
                  patch.object(Path, "unlink", side_effect=PermissionError("simulated refusal"))):
                rc = t.main([str(FIXTURE), "--csv", str(dst), "--max-gap-ms", "0"])
            self.assertEqual((rc, stdout.getvalue()), (2, ""))
            errors = stderr.getvalue().splitlines()
            self.assertEqual(len(errors), 2)
            self.assertIn("max-gap-ms must be", errors[0])
            self.assertIn("could not remove partial CSV", errors[1])
            self.assertIn(str(dst), errors[1])
            self.assertIn("simulated refusal", errors[1])
            self.assertTrue(dst.exists())

    def test_cli_regular_unicode_capture_and_stdin_equivalent(self):
        raw = FIXTURE.read_bytes()
        with tempfile.TemporaryDirectory() as tmp:
            capture = Path(tmp) / "capture_测试.ndjson"
            capture.write_bytes(raw)
            regular, piped = cli(capture), cli("-", data=raw)
            self.assertEqual((regular.returncode, piped.returncode), (0, 0))
            self.assertEqual(regular.stdout, piped.stdout)
            self.assertEqual(capture.read_bytes(), raw)

    def test_cli_regular_capture_via_symbolic_file_and_directory_links(self):
        raw = FIXTURE.read_bytes()
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            folder = root / "recordings"
            folder.mkdir()
            capture = folder / "capture.ndjson"
            capture.write_bytes(raw)
            linked_file, linked_dir = root / "capture-link.ndjson", root / "recordings-link"
            try:
                linked_file.symlink_to(capture)
                linked_dir.symlink_to(folder, target_is_directory=True)
            except (OSError, NotImplementedError):
                self.skipTest("creating symbolic links is unavailable on this platform")
            expected = cli(capture)
            self.assertEqual(expected.returncode, 0, expected.stderr)
            for path in (linked_file, linked_dir / capture.name):
                got = cli(path)
                self.assertEqual(got.returncode, 0, got.stderr)
                self.assertEqual(got.stdout, expected.stdout)

    def test_cli_directory_refuses_before_csv_creation(self):
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "out.csv"
            result = cli(tmp, "--csv", output)
            self.assertEqual((result.returncode, result.stdout), (2, b""))
            self.assertIn(b"regular file", result.stderr)
            self.assertFalse(output.exists())

    @unittest.skipUnless(os.name == "posix" and hasattr(os, "mkfifo"), "POSIX FIFO")
    def test_cli_fifo_with_no_writer_refuses_before_csv_creation(self):
        with tempfile.TemporaryDirectory() as tmp:
            source, output = Path(tmp) / "capture.fifo", Path(tmp) / "out.csv"
            os.mkfifo(source)
            result = cli(source, "--csv", output)
            self.assertEqual((result.returncode, result.stdout), (2, b""))
            self.assertIn(b"regular file", result.stderr)
            self.assertFalse(output.exists())

    def test_known_nonregular_path_does_not_call_open(self):
        for mode in (stat.S_IFCHR, stat.S_IFBLK, stat.S_IFIFO, stat.S_IFSOCK):
            with (self.subTest(mode=mode),
                  patch.object(Path, "stat", return_value=SimpleNamespace(st_mode=mode)),
                  patch.object(t.os, "open") as opened):
                with self.assertRaisesRegex(t.ReplayError, "regular file"):
                    with t._open_capture(Path("synthetic-special-path")):
                        self.fail("unexpectedly opened a non-file")
                opened.assert_not_called()

    def test_open_race_replacement_regular_capture_is_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source, old = root / "capture.ndjson", root / "old.ndjson"
            source.write_bytes(frame())
            real_open = os.open

            def changed_open(path, flags):
                source.rename(old)
                source.write_bytes(frame(seq=99))
                return real_open(path, flags)

            with patch.object(t.os, "open", side_effect=changed_open):
                with self.assertRaisesRegex(t.ReplayError, "changed while opening"):
                    with t._open_capture(source):
                        self.fail("read a replaced capture")
            self.assertEqual(old.read_bytes(), frame())
            self.assertEqual(source.read_bytes(), frame(seq=99))

    @unittest.skipUnless(os.name == "posix" and hasattr(os, "mkfifo") and hasattr(os, "O_NONBLOCK"),
                         "POSIX nonblocking FIFO race")
    def test_open_race_fifo_is_checked_before_read_without_wait(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source, old = root / "capture.ndjson", root / "old.ndjson"
            source.write_bytes(frame())
            real_open = os.open

            def changed_open(path, flags):
                self.assertTrue(flags & os.O_NONBLOCK)
                source.rename(old)
                os.mkfifo(source)
                return real_open(path, flags)

            with patch.object(t.os, "open", side_effect=changed_open):
                with self.assertRaisesRegex(t.ReplayError, "regular file"):
                    with t._open_capture(source):
                        self.fail("read the replacement FIFO")
            self.assertEqual(old.read_bytes(), frame())

    def test_cli_stdin_zero_and_errors(self):
        self.assertEqual(cli("-","--strict",data=frame(line=False,left_mm_s=8000)).returncode,0)
        self.assertEqual(cli("-",data=b"bad").returncode,1)
        bad = cli("-","--max-gap-ms","0",data=frame())
        self.assertEqual((bad.returncode,bad.stdout),(2,b""))
        with tempfile.TemporaryDirectory() as tmp:
            dst = Path(tmp)/"out.csv"
            bad = cli("-","--csv",dst,"--max-wheel-speed","nan",data=frame())
            self.assertEqual(bad.returncode,2)
            self.assertFalse(dst.exists())


if __name__ == "__main__":
    unittest.main()
