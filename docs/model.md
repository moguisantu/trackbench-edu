# Model and scoring

A run has three separate jobs: simulate a car, let a controller read only its observations, and score the resulting path against the track. A controller that receives only local measurements can fail even when a person looking at the whole track can see the correct turn. That is an intended test case.

## Geometry and observation

Distances are metres, angles radians unless a field explicitly says `_deg`, time seconds, wheel speeds metres per second. The car's pose is the midpoint of the drive axle and its heading. In the body frame, **forward is ahead of the axle and positive lateral is left**. The linear optical array has evenly spaced probes. In `Observation`, index 0 is the leftmost probe; `positions_m` maps each index to a lateral distance. Probe positions rotate with the car. Forward and reverse runs start facing in opposite directions and use the same controller; reversing a run does **not** swap sensor channels.

A track is a closed centreline made of finite line segments and circular arcs. The optical model projects each probe to the nearest point on that centreline. A probe reports normalized blackness from 0 (floor) to 1 (tape), with a short linear transition at the tape edge. `line_width_m` is the **whole** width, not a radius. With `width_variation=A`, width at arc length `s` is `line_width_m × (1 + A sin(4πs/L))`, where `L` is track length. This width modulation is fixed in the world, not tied to the direction of travel.

| Setting | Meaning | Not simulated |
| --- | --- | --- |
| `noise_std` | Gaussian noise on each probe before clipping to [0, 1] | A camera or characterized ADC noise spectrum |
| `dropout_prob` | Probability **per sampling step** that the entire array becomes all-white | Per-channel hardware failure or a fixed failure rate per second |
| `gap_center_fraction`, `gap_length_m` | Omit the tape over one interval along the loop | A missing packet in serial telemetry |
| `seam_contrast`, `seam_spacing_m`, `seam_width_m` | Extra dark marks on a fixed square grid; a gap may still show a seam | A measured floor image |

These settings are independent tests. To study the effect of noise alone, set dropout, gap and seam effects to zero; do not compare two configurations where every factor changed.

## Chassis update

The command is a pair of wheel speeds, not PWM. Commands are clipped to the configured speed limit. The wheel model moves each speed toward the command with a first-order response: for time step `h`, time constant `τ > 0`, and command `u`, the end-of-step wheel speed is `v₁ = u + (v₀ − u) exp(−h/τ)`. At `τ=0`, the response is immediate. The implementation uses each wheel’s average speed over the interval when integrating the pose.

With left/right average speeds `vL, vR` and wheel separation `b = wheelbase_m`, forward speed is `(vL + vR)/2` and leftward yaw rate is `(vR − vL)/b`. A right wheel moving forward while the left is stationary therefore turns the car **left**. Motion is integrated along the corresponding short circular arc. This is a kinematic model: no contact mechanics, friction circle, motor-current loop, battery sag, encoder quantization or IMU bias.

## Reading the JSON

| Field | Interpreting it |
| --- | --- |
| `status` | `completed`, `off_track`, or `timeout`. A stationary car that stays near the line can time out without being classified as off-track. |
| `laps_completed`, `target_laps`, `gates_crossed` | Sixteen equally spaced gates must be crossed in the requested order for each lap. Gates use directed, plausible increments in projected arc length and proximity to the centreline. Merely moving one loop's total distance or crossing the starting point is insufficient. |
| `elapsed_s`, `lap_times_s` | Total simulated time until termination, and a duration for each **finished** lap. No time is reported for a hypothetical unfinished lap. |
| `p95_cross_track_m`, `max_cross_track_m` | Nearest-rank 95th percentile and maximum of the unsigned distance from the axle midpoint to the nearest centreline, sampled **after** each step. Multiply by 1,000 for millimetres. These are not distances from the tape edge or probe centroid. |
| `sensor_lost_s`, `longest_sensor_loss_s` | Total and longest consecutive durations with every optical level below 0.25. A seam can be visible without being the track, so this is not a guarantee of correct identification. |
| `command_clipped_steps` | Number of steps where at least one requested wheel speed exceeded the simulated drive limit. Repeated clipping can hide differences between controllers. |
| `config` | The effective run configuration, including CLI overrides to JSON defaults. If a Python caller supplied a custom track/controller, inspect `track_source` / `controller_source` too; `config` alone cannot reproduce arbitrary user code. |

`off_track` means distance beyond `off_track_m` continuously for the grace period, not merely touching the edge of the tape. A car can therefore finish while its axle cuts a corner. Tightening the distance or grace time changes the experiment: report both in any comparison. Tracks with intersections or very close parallel lanes are ambiguous for a nearest-centreline scorer; use simple non-self-intersecting geometry and inspect the trace around joins. Do not treat gates as an independent measurement of real laps.

The optional CSV logs the **pre-action** pose, observations and clipped command for each step; the summary scores the resulting steps. The final post-step pose is not an extra CSV row. A stopped controller can spend most of the time close to one point, lowering P95 while failing the run. Rank completion first. The built-in controller's “line visible” test is based on aggregate signal; it is not the same as the reporting threshold for `sensor_lost_s`.

## Reproducing and extending a run

Record Python version, code revision, full config and seed. Match the sampling interval when changing noise/dropout settings. Compare one change at a time, then evaluate on a held-out set. Determinism is intended **for a fixed software environment**, not bit-identical traces across all Python versions and platforms.

To construct your own closed polygon, use `Track.from_points([(x0, y0), ...])`; do not repeat the first vertex. For circular sections, construct `Track` from `Line` and `Arc` segments, using matching end points, and call `simulate(config, track=your_track)`. Run `python examples/custom_track.py` with the import path set as in the README for an [executable four-segment course](../examples/custom_track.py) in both directions. This interface describes geometry, not a controller callback with access to the course.
