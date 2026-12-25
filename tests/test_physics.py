import json
from pathlib import Path

import numpy as np
import pytest
from scipy.spatial.transform import Rotation

from gate_race.course import Course, Gate
from gate_race.physics import DT, FLIP, FULL_SPEED, RotorpyLink, link
from gate_race.types import Command

SOURCE = json.loads((Path(__file__).parent / "source.json").read_text())
COURSE = Course(np.array(SOURCE["start"]), SOURCE["start_yaw"],
                tuple(Gate(np.array(c), yaw) for c, yaw in SOURCE["gates"]))


@pytest.mark.parametrize("seed", range(3))
def test_the_same_flight_as_in_the_file(seed):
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


def fly_piece(piece):
    """Errors in m, m/s and degrees after 0.5 s with the commands of a recorded flight."""
    drone = RotorpyLink(np.zeros(3), 0.0)
    speed = np.sqrt(piece["lift"] * drone.drone.mass / 4 / drone.drone.k_eta)
    drone.state.update(v=np.array(piece["v"]), q=np.array(piece["q"]), w=np.array(piece["w"]),
                       rotor_speeds=np.full(4, speed))
    drone.last_rates = drone.state["w"]
    weight = drone.drone.mass * 9.81
    before, *commands = piece["commands"]
    drone.waiting = [(before[0] * weight, np.array(before[1:]))]
    # The recorded drone was stronger than ours.
    drone.full_speed, drone.max_thrust = FULL_SPEED, 10 * weight
    for thrust, *rates in commands:
        drone.step(Command(min(max(thrust, 0) / 10, 1), tuple(FLIP * rates)))
    turn = Rotation.from_quat(drone.state["q"]).inv() * Rotation.from_quat(piece["q_end"])
    return [np.linalg.norm(drone.state["x"] - piece["moved"]),
            np.linalg.norm(drone.state["v"] - piece["v_end"]), np.degrees(turn.magnitude())]


def test_flies_like_a_recorded_drone():
    """Flights that were not used to find the numbers; docs/PHYSICS.md."""
    pieces = json.loads((Path(__file__).parent / "flight.json").read_text())["pieces"]
    position, velocity, angle = np.median([fly_piece(piece) for piece in pieces], axis=0)
    print(f"{len(pieces)} pieces: {position:.3f} m, {velocity:.2f} m/s, {angle:.1f} degrees")
    assert position < 0.2 and velocity < 0.75 and angle < 5


def test_rotors_need_time():
    drone = RotorpyLink(np.array([0.0, 0.0, -20.0]), 0.0)
    lift = [-drone.step(Command(0.5, (0.0, 0.0, 0.0))).accel[2] for _ in range(30)]
    assert lift[0] == pytest.approx(9.81, abs=0.01)  # the command is still on its way
    assert lift[2] < 0.8 * 2 * 9.81 < lift[8]
    assert lift[25] == pytest.approx(2 * 9.81, rel=0.06)


def test_full_thrust_falls_with_the_battery():
    drone = RotorpyLink(np.array([0.0, 0.0, -20.0]), 0.0)
    limits = []
    for _ in range(1200):
        drone.step(Command(1.0, (0.0, 0.0, 0.0)))
        limits.append(4 * drone.drone.k_eta * drone.drone.rotor_speed_max**2 / drone.drone.mass / 9.81)
    assert 3.9 < limits[0] < 4 and 3.0 < limits[-1] < limits[100] < 3.8


@pytest.mark.parametrize("thrust, rates", [
    (-0.01, (0, 0, 0)), (1.01, (0, 0, 0)), (np.nan, (0, 0, 0)), (0.5, (0, np.inf, 0)),
])
def test_a_bad_command_is_refused(thrust, rates):
    with pytest.raises(ValueError):
        Command(thrust, rates)
