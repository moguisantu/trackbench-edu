"""Geometry oracles independent of the controller and score implementation."""
import math
import unittest

from trackbench.geometry import Arc, Line, Track, make_track


def angle_error(a, b):
    return math.atan2(math.sin(a - b), math.cos(a - b))


class GeometryTests(unittest.TestCase):
    def test_rectangular_loop_has_metric_perimeter_and_expected_tangents(self):
        track = Track.from_points([(0, 0), (3, 0), (3, 2), (0, 2)])
        self.assertAlmostEqual(track.length, 10.0)
        for s, expected in [(1, (1, 0, 0)), (4, (3, 1, math.pi/2)),
                            (6, (2, 2, math.pi)), (9, (0, 1, -math.pi/2))]:
            with self.subTest(s=s):
                x, y, angle = track.pose(s)
                self.assertAlmostEqual(x, expected[0])
                self.assertAlmostEqual(y, expected[1])
                self.assertAlmostEqual(angle_error(angle, expected[2]), 0)
                # A negative coordinate and two positive laps go to the same pose.
                for s2 in (s - track.length, s + 2*track.length):
                    self.assertEqual(track.pose(s2), track.pose(s))

    def test_circle_projection_and_tangent_both_sweep_directions(self):
        # The observed point lies 0.25m outside a radius-2 circle, at phi.
        for sign in (-1, 1):
            track = Track([Arc((3, 4), 2, 0, sign*2*math.pi)])
            phi = sign*0.73
            x, y = 3 + 2.25*math.cos(phi), 4 + 2.25*math.sin(phi)
            d, s = track.project(x, y)
            self.assertAlmostEqual(d, 0.25)
            self.assertAlmostEqual(s, 2*0.73)
            px, py, yaw = track.pose(s)
            self.assertAlmostEqual(math.hypot(px-3, py-4), 2)
            self.assertAlmostEqual(angle_error(yaw, phi + sign*math.pi/2), 0)

    def test_projection_clamps_to_corner_outside_polygon(self):
        square = Track.from_points([(0, 0), (1, 0), (1, 1), (0, 1)])
        dist, s = square.project(1.3, -0.4)
        self.assertAlmostEqual(dist, 0.5)
        self.assertEqual(square.pose(s)[:2], (1, 0))

    def test_arc_endpoint_selected_when_query_is_off_sweep(self):
        # Query at 120 deg on a 90 deg segment: infinite-circle distance is
        # zero, but nearest point on the actual segment is the endpoint.
        for sign in (-1, 1):
            arc = Arc((0, 0), 1, 0, sign * math.pi/2)
            d2, u = arc.project(-0.5, sign*math.sqrt(3)/2)
            self.assertAlmostEqual(u, 1)
            self.assertAlmostEqual(math.sqrt(d2), 2*math.sin(math.pi/12))

    def test_reverse_and_seam_round_trip_all_fixtures(self):
        for name in ("stadium", "rectangle", "hairpin"):
            track = make_track(name)
            # No points exactly on vertices except at the seam.
            for fraction in (0, .037, .183, .419, .587, .791, .999):
                for sign in (-1, 1):
                    with self.subTest(name=name, fraction=fraction, sign=sign):
                        s0 = sign * track.length * fraction
                        x, y, _ = track.pose(s0)
                        d, s1 = track.project(x, y)
                        self.assertLess(d, 1e-8)
                        delta = (s1-s0+track.length/2) % track.length - track.length/2
                        self.assertLess(abs(delta), 1e-7)

    def test_reject_degenerate_or_disconnected_geometry(self):
        invalid = [
            lambda: Line((0, 0), (0, 0)),
            lambda: Line((0, 0), (math.nan, 0)),
            lambda: Arc((0, 0), -1, 0, 1),
            lambda: Arc((0, 0), 1, 0, 0),
            lambda: Arc((0, 0), 1, 0, 3*math.pi),
            lambda: Track.from_points([(0, 0), (0, 1)]),
            lambda: Track([Line((0, 0), (1, 1))]),
            lambda: Track([Line((0, 0), (1, 0)), Line((2, 0), (0, 0))]),
            lambda: make_track("no-such-track"),
        ]
        for i, fn in enumerate(invalid):
            with self.subTest(case=i), self.assertRaises(ValueError):
                fn()
