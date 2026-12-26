import socket
import threading

import cv2
import numpy as np
import pytest
from pymavlink.dialects.v20 import common as mavlink
from udp_client import WAIT, fly

from gate_race import server
from gate_race.course import Course, Gate
from gate_race.physics import link

SEED = 0
PITCH = -0.2  # rad, nose down: forward at about 2 m/s^2


def through_the_gate():
    """Level and hover thrust, but nose down; the factors of the seed are the test's secret."""
    drone = link(SEED, Course(np.array([0.0, 0.0, -2.5]), 0.0,
                              (Gate(np.array([6.0, 0.0, -2.5]), 0.0),)))
    hover = drone.mass_factor / drone.thrust_factor / 4

    def policy(att):
        thrust = hover / (np.cos(att.roll) * np.cos(att.pitch))
        return thrust, (-3 * att.roll, 3 * (PITCH - att.pitch), -3 * att.yaw)

    return policy


def fall(att):
    return 0.0, (0.0, 0.0, 0.0)


@pytest.fixture(scope="module")
def finished():
    return fly(through_the_gate(), seed=SEED)


@pytest.fixture(scope="module")
def crashed():
    return fly(fall)


def still_values(race, name, *fields):
    return np.array(
        [[getattr(m, f) for f in fields] for m in race["still"] if m.get_type() == name]
    )


def test_no_motion_before_the_first_command(finished):
    assert {m.get_type() for m in finished["still"]} == {"HEARTBEAT", "HIGHRES_IMU", "ATTITUDE"}
    assert all(m.get_msgbuf()[0] == 0xFD for m in finished["still"])
    accel = still_values(finished, "HIGHRES_IMU", "xacc", "yacc", "zacc")
    gyro = still_values(finished, "HIGHRES_IMU", "xgyro", "ygyro", "zgyro")
    attitude = still_values(finished, "ATTITUDE", "roll", "pitch", "yaw")
    assert len(accel) > 0.8 * 120 * WAIT
    # Medians, because the sensors give a wild or missing sample now and then.
    assert np.nanmedian(accel, axis=0) == pytest.approx([0, 0, -9.81], abs=0.3)
    assert np.nanmedian(gyro, axis=0) == pytest.approx([0, 0, 0], abs=0.02)
    assert np.median(attitude, axis=0) == pytest.approx([0, 0, 0], abs=0.02)
    assert np.ptp(attitude, axis=0).max() < 0.01


def test_finished_race(finished):
    result = finished["result"]
    assert set(result) == {"reason", "gates", "time", "late", "skipped", "commands"}
    assert (result["reason"], result["gates"]) == ("finished", 1)
    assert 0 <= result["late"] < 0.1
    assert 0 <= result["skipped"] <= 0.1


def test_time_counts_from_the_first_command(finished):
    time = finished["result"]["time"]
    assert 1.0 < time < 6.0
    assert time == pytest.approx(finished["flown"], abs=0.5)
    # the telemetry clock runs from the start of the server, standing included
    assert finished["imu_time"] == pytest.approx(time + WAIT, abs=0.3)


def test_images_are_67_ms_old(finished):
    # sent while standing too, and none lost
    assert len(finished["frames"]) > 30 * WAIT
    assert finished["lost"] == 0
    assert min(finished["ages"]) > 0.065
    assert np.median(finished["ages"]) < 0.1
    image = cv2.imdecode(np.frombuffer(finished["frames"][0].jpeg, np.uint8), cv2.IMREAD_COLOR)
    assert image.shape == (360, 640, 3)


def test_silent_for_3_s_after_the_end(finished):
    assert finished["silence"] >= 3.0


def test_crashed_race(crashed):
    result = crashed["result"]
    assert (result["reason"], result["gates"]) == ("ground hit", 0)
    # a fall of 2.3 m from rest
    assert 0.5 < result["time"] < 1.2


def test_time_limit():
    result = fly(through_the_gate(), seed=SEED, limit=1.0)["result"]
    assert (result["reason"], result["gates"]) == ("time limit", 0)
    assert result["time"] == pytest.approx(1.0, abs=0.01)
    assert server.TIME_LIMIT == 120.0


def test_race_does_not_wait_for_a_slow_drawing():
    """Physics stays on time; images are late or skipped, in order, and none is lost."""
    race = fly(through_the_gate(), seed=SEED, slow=0.15)
    result, frames = race["result"], race["frames"]
    assert result["reason"] == "finished"
    assert result["late"] < 0.1
    assert result["skipped"] > 0.5
    assert race["lost"] == 0
    assert (np.diff([frame.sim_time_ns for frame in frames]) > 0).all()
    assert np.median(race["ages"]) > 0.15  # the time it shows, not the time it was sent


def test_of_two_commands_in_one_step_the_later_counts():
    client = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    client.bind(("127.0.0.1", 0))
    client.settimeout(30)

    def send():
        address = client.recvfrom(2048)[1]
        mav = mavlink.MAVLink(None, srcSystem=255, srcComponent=1)
        # One datagram, so that both arrive in one step; -0.5 is limited to 0.
        client.sendto(b"".join(
            mav.set_attitude_target_encode(
                0, 1, 1, 128, [1, 0, 0, 0], 0.0, 0.0, 0.0, thrust
            ).pack(mav)
            for thrust in (0.75, -0.5)
        ), address)

    sender = threading.Thread(target=send)
    sender.start()
    course = Course(np.array([0.0, 0.0, -2.5]), 0.0, (Gate(np.array([6.0, 0.0, -2.5]), 0.0),))
    result = server.race(course, SEED, mavlink_port=client.getsockname()[1])
    sender.join()
    client.close()
    assert result["commands"] == [[0, 0.0, 0.0, 0.0, 0.0]]
