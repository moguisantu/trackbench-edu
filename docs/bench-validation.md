# Connecting a simulation result to a real robot

A robot can ace this benchmark and still lose a line on a real floor. Use the simulator to decide **which small experiment to run next**, not whether a machine is safe. Do not copy a simulated wheel speed or sensor threshold straight into firmware.

## Measure before tuning

| Measure on the bench | How to collect it | How to use it |
| --- | --- | --- |
| Sensor geometry | Measure axle-to-array distance, lateral position of each channel, and left/right order. Record millimetres and the view direction. | Check against the model geometry. Changing the forward offset changes when a bend becomes visible; it is not interchangeable with changing a controller gain. |
| White and black response | Hold the array at its normal height. Record repeated samples over the actual floor and tape, then over a seam. Repeat under a second lighting condition. | Establish polarity and normalized intensity. A channel at zero may mean white, black, unplugged, or clipped depending on the hardware. |
| Timing | Record MCU sample timestamps separately from host receive timestamps; identify the wrap period and restarts. | Compare intervals, gaps and quantization. A slow serial console does not prove that the controller loop itself is slow. |
| Wheel response | With an appropriate test stand and safe low commands, measure commanded and encoder-reported wheel speeds in both directions. Record battery condition. | Estimate latency, steady error and any persistent left/right difference. Treat unmodeled static friction or slip as a limitation, not as an exact fit. |
| Trajectory and finish | Use measured track length and independently visible markers or an external observer. Define a lap and “off line” before starting. | Validate progress and failure labels independently of what the onboard controller believes. Simulated ground truth is not measured track error. |

## A useful paired trial

Choose one straight-to-bend transition that is hard to reproduce. Write down the geometry and tape width in your own words; no course handout is needed. First run with the normal surface, then add one seam or change one lighting condition. Keep direction, initial pose, gains and battery as close as practical. If they changed, log them. Repeat in reverse. Compare the **sequence of sensor readings just before the failure**, not only the final lap time.

Fit parameters on one set of runs. Freeze them, then validate on a separate set of directions, widths and bends. A controller change which is fastest on the easy run but fails a previously completed lap is a regression if completion is the primary requirement. Do not respond to a failure by tuning the score or excluding that course after the fact.

## Data you can share

Write a tiny synthetic fixture when reporting a parser problem. For a physical measurement you intend to share, confirm permission from its owners and collaborators first. Keep only the channels needed; remove names, locations, device identifiers and private paths. Mark transformations, units and provenance. Do not label an interpolated curve, a simulated sensor dropout or an estimated lap time as a measured observation. Exact real-world error rates require a real and documented trial series.
