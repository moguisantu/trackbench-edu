"""Black-box tests and independent physical/accounting invariants.

Fixtures represent a mathematical model; these tests do not validate a car.
"""
from dataclasses import asdict, replace
import math
import unittest

from trackbench import Config, WheelCommand, make_track, simulate
from trackbench.geometry import Arc, Track


def stationary(_observation):
    return WheelCommand(0.0, 0.0)


def short(**options):
    base = {"dt_s": 0.01, "max_time_s": 0.75, "seed": 711}
    return Config(**(base | options))


def run_trace(config, controller=None):
    trace = []
    result = simulate(config, controller, trace=trace.append)
    return result, trace


class SimulationTests(unittest.TestCase):
    def test_seed_replays_observations_and_commands_exactly(self):
        # Same seed must control *observations*, not just the JSON seed field.
        cfg = short(noise_std=0.10)
        r1, t1 = run_trace(cfg)
        r2, t2 = run_trace(cfg)
        self.assertEqual((r1, t1), (r2, t2))
        _, t3 = run_trace(replace(cfg, seed=cfg.seed+1))
        self.assertNotEqual([p["levels"] for p in t1], [p["levels"] for p in t3])

    def test_direction_rotates_body_in_place(self):
        start = []
        for direction in ("forward", "reverse"):
            _, trace = run_trace(short(direction=direction), stationary)
            start.append(trace[0])
        fwd, rev = start
        self.assertAlmostEqual(fwd["x_m"], rev["x_m"])
        self.assertAlmostEqual(fwd["y_m"], rev["y_m"])
        self.assertAlmostEqual(math.cos(fwd["yaw_rad"] - rev["yaw_rad"]), -1.)

    def test_stopping_and_spinning_never_complete_a_lap(self):
        for direction in ("forward", "reverse"):
            for name, driver in (("stop", stationary), ("spin", lambda _: WheelCommand(-.12, .12))):
                with self.subTest(direction=direction, driver=name):
                    cfg = short(direction=direction)
                    r, rows = run_trace(cfg, driver)
                    self.assertEqual(r["laps_completed"], 0)
                    self.assertNotEqual(r["status"], "completed")
                    self.assertLessEqual(r["elapsed_s"], cfg.max_time_s + 1e-9)
                    self.assertGreater(len(rows), 2)
                    self.assertLess(max(abs(row["progress_m"]) for row in rows), .01)

    def test_backward_motion_is_not_forward_travel(self):
        for direction in ("forward", "reverse"):
            r, trace = run_trace(short(direction=direction, max_time_s=1.5),
                                 lambda _: WheelCommand(-0.12, -0.12))
            self.assertEqual(r["laps_completed"], 0)
            self.assertLessEqual(trace[-1]["progress_m"], 1e-7,
                                 "driving backward is not positive progress")

    def test_sensor_values_bounded_and_observations_not_oracle(self):
        samples = []
        cfg = short(noise_std=.12)
        def driver(obs):
            samples.append(obs)
            return stationary(obs)
        simulate(cfg, driver)
        self.assertGreater(len(samples), 2)
        for obs in samples:
            self.assertFalse({"x_m", "y_m", "yaw_rad", "cross_track_m", "progress_m", "track"} & asdict(obs).keys(),
                             "controllers must not see ground-truth pose or reference path")
            self.assertGreaterEqual(len(obs.levels), 2)
            self.assertEqual(len(obs.positions_m), len(obs.levels))
            self.assertEqual(tuple(obs.positions_m), tuple(sorted(obs.positions_m, reverse=True)))
            self.assertTrue(all(0. <= x <= 1. for x in obs.levels))
            self.assertTrue(all(math.isfinite(x) for x in (obs.t_s, obs.dt_s, obs.left_mps, obs.right_mps)))

    def test_no_observed_line_is_not_itself_a_geometric_exit(self):
        # A stationary robot stays on centreline even if all readings vanish.
        cfg = short(dropout_prob=1., noise_std=0.)
        result, trace = run_trace(cfg, stationary)
        self.assertEqual(result["status"], "timeout")
        self.assertEqual(result["laps_completed"], 0)
        self.assertLess(result["max_cross_track_m"], .001)
        self.assertTrue(all(max(p["levels"]) <= 1e-12 for p in trace))

    def test_wider_line_darkens_more_sensors(self):
        def central_mass(width):
            _, trace = run_trace(short(line_width_m=width, width_variation=0., noise_std=0.,
                                       dropout_prob=0., seam_contrast=0.), stationary)
            return sum(trace[0]["levels"])
        self.assertGreater(central_mass(.045), central_mass(.015))

    def test_tape_gap_removes_sensor_ink_but_not_centerline_geometry(self):
        for direction in ("forward", "reverse"):
            cfg = short(direction=direction, noise_std=0., dropout_prob=0.,
                        seam_contrast=0., sensor_forward_m=0.)
            track = make_track(cfg.track)
            r1, t1 = run_trace(cfg, stationary)
            _, start_s = track.project(t1[0]["x_m"], t1[0]["y_m"])
            r2, t2 = run_trace(replace(cfg, gap_center_fraction=start_s/track.length,
                                       gap_length_m=.05), stationary)
            self.assertGreater(max(t1[0]["levels"]), .9)
            self.assertEqual(max(t2[0]["levels"]), 0.)
            self.assertEqual(r1["max_cross_track_m"], r2["max_cross_track_m"])
            self.assertAlmostEqual(r2["sensor_lost_s"], r2["elapsed_s"])

    def test_tile_seam_can_create_false_sensor_ink_outside_real_line(self):
        # True tape is physically far away. Broad synthetic joints must be
        # capable of creating sensor contrast without moving the scoring line.
        cfg = short(start_offset_m=.1, line_width_m=.008, noise_std=0.,
                    dropout_prob=0., seam_spacing_m=.12, seam_width_m=.025)
        quiet, plain = run_trace(replace(cfg, seam_contrast=0.), stationary)
        noisy, seams = run_trace(replace(cfg, seam_contrast=.6), stationary)
        self.assertEqual(max(plain[0]["levels"]), 0.)
        self.assertGreater(max(seams[0]["levels"]), .4)
        self.assertEqual(quiet["max_cross_track_m"], noisy["max_cross_track_m"])
        self.assertEqual(quiet["status"], noisy["status"])

    def test_physical_off_track_exit_not_claimed_as_a_lap(self):
        # Both wheels straight on an oval should physically leave its first bend.
        cfg = short(max_time_s=15., track="stadium")
        result = simulate(cfg, lambda _: WheelCommand(.24, .24))
        self.assertEqual(result["status"], "off_track")
        self.assertEqual(result["laps_completed"], 0)
        self.assertGreater(result["max_cross_track_m"], .05)
        self.assertLess(result["elapsed_s"], cfg.max_time_s)

    def test_reported_cross_track_and_progress_have_external_oracles(self):
        # Centre error is measured from axle pose, not sensor line or fake progress.
        cfg = short(max_time_s=2.0, start_offset_m=.02)
        result, trace = run_trace(cfg)
        trk = make_track(cfg.track)
        dists = [trk.project(row["x_m"], row["y_m"])[0] for row in trace]
        self.assertGreater(len(dists), 1)
        for expected, row in zip(dists, trace):
            self.assertAlmostEqual(expected, row["cross_track_m"], places=6)
        self.assertGreaterEqual(result["p95_cross_track_m"], 0.)
        self.assertLessEqual(result["p95_cross_track_m"], result["max_cross_track_m"] + 1e-9)
        self.assertGreater(trace[-1]["t_s"], trace[0]["t_s"])

    def test_exact_circle_laps_under_ideal_differential_drive(self):
        # Constant wheel commands are the analytic solution, independent of PD
        # and simulated optical data. The second case crosses >1 gate per tick.
        for radius, dt, speed in ((.12, .01, .24), (.04, .05, .50)):
            track = Track([Arc((0, 0), radius, 0, 2*math.pi)])
            expected = math.ceil(2*2*math.pi*radius/speed/dt)*dt
            for direction, sign in (("forward", 1), ("reverse", -1)):
                cfg = short(direction=direction, dt_s=dt, laps=2, max_time_s=8.,
                            motor_tau_s=0., wheelbase_m=.02, max_wheel_mps=2.)
                half_delta = sign*speed/radius*cfg.wheelbase_m/2
                with self.subTest(r=radius, dt=dt, direction=direction):
                    r = simulate(cfg, lambda _: WheelCommand(speed-half_delta, speed+half_delta),
                                 track=track)
                    self.assertEqual(r["status"], "completed")
                    self.assertEqual(r["laps_completed"], 2)
                    self.assertAlmostEqual(r["elapsed_s"], expected)
                    self.assertAlmostEqual(sum(r["lap_times_s"]), expected)
                    self.assertLess(r["max_cross_track_m"], 1e-9)

    def test_partial_last_step_and_metric_percentile(self):
        # Drive perpendicular to the first straight. At constant 0.1m/s,
        # after 0.01, ... 0.09, 0.097 s the errors are exactly 0.001 .. 0.0097 m.
        # With 10 observations the nearest-rank P95 is the maximum.
        cfg = short(start_yaw_deg=90., dt_s=.01, max_time_s=.097, motor_tau_s=0.)
        r = simulate(cfg, lambda _: WheelCommand(.1, .1))
        self.assertEqual(r["steps"], 10)
        self.assertEqual(r["status"], "timeout")
        self.assertAlmostEqual(r["elapsed_s"], .097)
        self.assertAlmostEqual(r["max_cross_track_m"], .0097)
        self.assertAlmostEqual(r["p95_cross_track_m"], .0097)
        cfg = replace(cfg, max_time_s=.4)
        r = simulate(cfg, lambda _: WheelCommand(.1, .1))
        self.assertEqual(r["steps"], 40)
        self.assertAlmostEqual(r["max_cross_track_m"], .040)
        self.assertAlmostEqual(r["p95_cross_track_m"], .038)

    def test_velocity_clamp_bounds_physical_motion(self):
        cfg = short(noise_std=0., motor_tau_s=0., max_wheel_mps=.1)
        result, trace = run_trace(cfg, lambda _: WheelCommand(12., 12.))
        self.assertEqual(result["command_clipped_steps"], result["steps"])
        for row in trace:
            self.assertAlmostEqual(row["x_m"]-trace[0]["x_m"], .1*row["t_s"])
            self.assertAlmostEqual(row["y_m"], trace[0]["y_m"])
            self.assertLessEqual(abs(row["cmd_left_mps"]), .1)
            self.assertLessEqual(abs(row["cmd_right_mps"]), .1)

    def test_controller_nonfinite_output_fails_explicitly(self):
        for invalid in (float("nan"), float("inf"), -float("inf")):
            with self.subTest(invalid=invalid), self.assertRaises((TypeError, ValueError)):
                simulate(short(), lambda _: WheelCommand(invalid, 0.))

    def test_invalid_configuration_rejected(self):
        invalid = [
            {"dt_s": 0}, {"dt_s": -0.01}, {"dt_s": float("nan")},
            {"max_time_s": float("inf")}, {"laps": 0}, {"laps": 1.5}, {"laps": True},
            {"dropout_prob": -0.01}, {"dropout_prob": 1.1}, {"line_width_m": 0},
            {"noise_std": -0.1}, {"track": "typo"}, {"direction": "up"},
            {"controller": "bad"}, {"max_time_s": -1},
            {"start_yaw_deg": float("nan")}, {"dt_s": 1e-12, "max_time_s": 5.0},
        ]
        for bad in invalid:
            with self.subTest(parameters=bad), self.assertRaises((ValueError, TypeError)):
                simulate(short(**bad), stationary)

    def test_step_count_cap_applies_to_valid_dt_and_valid_horizon(self):
        # Individually valid inputs must still be bounded as a pair. Do not run 200k steps.
        self.assertEqual(Config(dt_s=.001, max_time_s=200).max_time_s, 200)
        with self.assertRaises(ValueError):
            Config(dt_s=.001, max_time_s=201)
