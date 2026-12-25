import json
from pathlib import Path

import numpy as np
import pytest

from gate_race.course import Course, Gate
from gate_race.physics import DT, link
from gate_race.sensors import Sensors
from gate_race.types import Command

SOURCE = json.loads((Path(__file__).parent / "source.json").read_text())
COURSE = Course(np.array(SOURCE["start"]), SOURCE["start_yaw"],
                tuple(Gate(np.array(c), yaw) for c, yaw in SOURCE["gates"]))


@pytest.mark.parametrize("seed", range(3))
def test_the_same_sensor_data_as_the_source(seed):
    drone, sensors, expected = link(seed, COURSE), Sensors(seed), SOURCE["seeds"][seed]
    seen = []
    for steps, thrust, rates in SOURCE["commands"]:
        for _ in range(steps):
            obs = drone.step(Command(thrust, tuple(rates)))
            # The step number stands in for the image drawn at that step.
            out = sensors.observe(obs, drone.steps if drone.steps % 4 == 0 else None)
            assert out.exact is None
            if drone.steps % 30 == 0:
                seen.append([*out.gyro, *out.accel, *out.attitude, out.frame_time, out.frame])
    np.testing.assert_allclose(np.array(seen, float), np.array(expected["sensors"], float),
                               rtol=0, atol=1e-9)
    hidden = [i for i in range(30 * 120) if sensors.gates_hidden(i * DT)]
    assert [hidden[0], hidden[-1]] == expected["hidden"]
