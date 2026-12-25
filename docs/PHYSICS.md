# Physics

The simulated drone is a 5-inch racing drone of 0.87 kg. [RotorPy](https://github.com/spencerfolk/rotorpy) computes the motion. The numbers come from public measurements of real drones. They are at the top of `gate_race/physics.py`.

## Sources

| what | from |
| --- | --- |
| weight, size | [Race Against the Machine](https://github.com/tii-racing/drone-racing-dataset) by TII Racing (CC BY 4.0): flights of a 5-inch racing drone, with commands, motion data, motor values and battery voltage |
| thrust, drag, lift, loss of thrust when climbing, battery | our fit to 8 flights of that dataset, up to 21.8 m/s |
| delay and rate controller | our choice from 8 settings, compared on 4 of these flights |
| turning strength, idle and full rotor speed, yaw torque, rotor lag 0.04 s | [measurements of another 5-inch drone](https://arxiv.org/abs/2504.21586) (TU Delft); our fit gave 0.047 s for the lag |
| full thrust 4 times the weight with a full battery; it falls with the voltage | a rule of this simulator (D23). The recorded drone is stronger. A published drone that beat human champions has [4.1](https://doi.org/10.1038/s41586-023-06419-4) |

## How near is it?

All numbers here are from flights that were **not** used for the fit. "Before" is version 0.1.0, whose drone was RotorPy's Hummingbird, a slow research drone.

**Flying the recorded commands for 0.5 s** (76 pieces of 3 flights, up to 21.8 m/s; median error at the end):

| | before | now |
| --- | --- | --- |
| position | 0.26 m | 0.15 m |
| velocity | 0.96 m/s | 0.58 m/s |
| attitude | 3.6 degrees | 4.0 degrees |

**Forces**, computed from the recorded motor values and speeds (5 flights; typical error of the acceleration, RMS):

| | before | now |
| --- | --- | --- |
| up and down | 6.4 m/s² | 2.7 m/s² |
| forward | 1.4 m/s² | 0.6 m/s² |
| sideways | 1.3 m/s² | 1.0 m/s² |

`tests/flight.json` holds 26 of the 76 pieces, and a test flies them.

How we did it: the recorded acceleration and rates were smoothed (25 to 30 Hz). The recorded commands had to be scaled for both versions alike: thrust by 1.04 and rates by 1.33, because the flight controller of that drone had its own scale. For this comparison the simulated drone was as strong as the recorded one.

## What is missing

- Wind, and turbulence of the drone's own air in fast descents.
- Air effects near the ground and near gates.
- Real contact: every touch ends the race.
- Vibration, bent propellers, differences between the motors.
- The turning strength and the lag come from another drone of the same size.
- Large errors remain in the hardest manoeuvres: in the worst pieces the position is up to 2 m off after 0.5 s.
