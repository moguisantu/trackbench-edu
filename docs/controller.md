# Test a controller without giving it the answer

The shortest working example is [examples/custom_controller.py](../examples/custom_controller.py). From the repository root with `PYTHONPATH=src` set as in the [quickstart](../README.md), run:

```console
python examples/custom_controller.py
```

The complete experiment should still print a result if the controller times out. Here is an even smaller sanity check: the car stays still, so it must not finish a lap.

```python
from trackbench import Config, WheelCommand, simulate

def parked(observation):
    return WheelCommand(left_mps=0.0, right_mps=0.0)

result = simulate(Config(max_time_s=0.2, seed=7), parked)
assert (result["status"], result["laps_completed"]) == ("timeout", 0)
```

## The boundary in one step

1. Your callable gets a fresh `Observation`: `t_s`, `dt_s`, normalized optical `levels`, lateral `positions_m`, and current `left_mps` / `right_mps`. Readings run from the car's left to right. A larger level means darker floor. Left distances are positive.
2. It returns a `WheelCommand` with two finite wheel speeds in **m/s**. The simulation clips the command and applies wheel lag. Neither PWM values nor an angular turn rate can be passed in place of those two speeds.
3. The evaluator, **not** the controller, gets pose, ground-truth cross-track error, sector gates, track identity and direction. Don't close over these from the test harness. A hard-coded turn list can pass one course while failing an unseen one.

A stateful controller can be a class with `__call__` or a closure. Create a **new instance for every run**; previous error, derivative filters, integrators and search state should never leak from one direction into the other. Use the observation's `dt_s` rather than hard-coding the control period. When the signal becomes all white, there is no unique turn direction derivable from that single frame. Test your recovery strategy separately and bound its search.

## Compare fairly

```python
from trackbench import Config, simulate, make_controller

for direction in ("forward", "reverse"):
    for name in ("p", "pd"):
        setup = Config(track="stadium", direction=direction, controller=name, seed=7, laps=2)
        controller = make_controller(name, wheelbase_m=setup.wheelbase_m)
        result = simulate(setup, controller)
        print(direction, name, result["status"], result["laps_completed"], result["elapsed_s"])
```

To inspect intermediate steps, pass `trace=callback` to `simulate`. The callback gets a dictionary of **pre-action** state and commanded wheel speeds on every step. Writing rows incrementally avoids keeping a full trace in memory. For firmware with an existing portable control function, write your own adapter (units, polarity, sampling and reset must match). No board flashing, binary compatibility or MCU cycle timing is implied by the Python interface.
