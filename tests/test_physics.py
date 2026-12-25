import json
from pathlib import Path

import numpy as np
import pytest

from gate_race.course import Course, Gate
from gate_race.physics import DT, RotorpyLink, link
from gate_race.types import Command

SOURCE = json.loads((Path(__file__).parent / "source.json").read_text())
COURSE = Course(np.array(SOURCE["start"]), SOURCE["start_yaw"],
                tuple(Gate(np.array(c), yaw) for c, yaw in SOURCE["gates"]))


@pytest.mark.parametrize("seed", range(3))
def test_the_same_flight_as_the_source(seed):
    drone, expected = link(seed, COURSE), SOURCE["seeds"][seed]
    np.testing.assert_allclose(
        [drone.mass_factor, drone.thrust_factor, drone.drag_factor], expected["factors"],
        rtol=0, atol=1e-9)
    states = []
    for steps, thrust, rates in SOURCE["commands"]:
        for _ in range(steps):
            obs = drone.step(Command(thrust, tuple(rates)))
            if drone.steps % 30 == 0:
                states.append([*obs.exact.position, *obs.exact.velocity, *obs.attitude,
                               *obs.gyro, *obs.accel])
    np.testing.assert_allclose(states, expected["physics"], rtol=0, atol=1e-9)


def test_level_hover_stays_put():
    drone = RotorpyLink(np.array([3.0, -4.0, -20.0]), 1.0)
    for _ in range(120):
        obs = drone.step(Command(0.25, (0.0, 0.0, 0.0)))
    assert obs.time == pytest.approx(120 * DT)
    np.testing.assert_allclose(obs.exact.position, [3.0, -4.0, -20.0], atol=0.02)
    np.testing.assert_allclose(obs.accel, [0, 0, -9.81], atol=0.05)


@pytest.mark.parametrize("thrust, rates", [
    (-0.01, (0, 0, 0)), (1.01, (0, 0, 0)), (np.nan, (0, 0, 0)), (0.5, (0, np.inf, 0)),
])
def test_a_bad_command_is_refused(thrust, rates):
    with pytest.raises(ValueError):
        Command(thrust, rates)
