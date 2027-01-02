"""What the server tests need: a small client, and a drawing that takes long."""

import json
import os
import select
import socket
import subprocess
import sys
import time
from pathlib import Path

os.environ["MAVLINK20"] = "1"
from pymavlink import mavutil

from gate_race import server
from gate_race.packets import Reassembler

# One race through one gate straight ahead. argv: ports, seed, time limit, s per drawing.
CHILD = """
import json, sys
from dataclasses import replace
from functools import partial
import numpy as np
from gate_race import server
from gate_race.course import Course, Gate

mavlink_port, vision_port, seed = map(int, sys.argv[1:4])
server.TIME_LIMIT, slow = map(float, sys.argv[4:6])
if slow:
    sys.path.append("tests")  # the drawing processes get this path too
    from udp_client import slow_draw
    server._draw = partial(slow_draw, slow)
start = np.array([0.0, 0.0, -2.5])
course = Course(start, 0.0, (Gate(np.array([6.0, 0.0, -2.5]), 0.0),))
if walls := json.loads(sys.argv[6]):
    from gate_race.course import Wall
    course = replace(course, walls=tuple(Wall(np.array(c), y, tuple(s)) for c, y, s in walls))
print(json.dumps(server.race(course, seed, mavlink_port=mavlink_port, vision_port=vision_port)))
"""
WAIT = 1.5  # s without any command, from the first IMU message


def slow_draw(seconds, *view):
    begun = time.perf_counter()
    image = server._draw(*view)
    time.sleep(max(0.0, begun + seconds - time.perf_counter()))
    return image


def free_port():
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def fly(policy, seed=0, limit=120.0, slow=0.0, walls=()):
    """One race; after WAIT s, `policy(newest ATTITUDE)` gives thrust and rates at 60 Hz."""
    vision = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    vision.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 4 << 20)
    vision.bind(("127.0.0.1", 0))
    vision.setblocking(False)
    port = free_port()
    conn = mavutil.mavlink_connection(f"udpin:127.0.0.1:{port}", dialect="common")
    args = (port, vision.getsockname()[1], seed, limit, slow, json.dumps(walls))
    proc = subprocess.Popen(
        [sys.executable, "-c", CHILD, *map(str, args)], cwd=Path(__file__).parents[1],
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
    )
    reassembler, frames, ages, still = Reassembler(), [], [], []
    attitude = imu_time = start = commanded = heard = None
    next_command = next_heartbeat = 0.0
    deadline = time.perf_counter() + 40
    try:
        running = True
        while running:
            running = proc.poll() is None  # one more drain after it exits
            assert time.perf_counter() < deadline, "the race did not end"
            select.select([conn.fd, vision], [], [], 0.005)
            # Images first: the telemetry of their sending step is then already there.
            arrived = []
            while True:
                try:
                    packet = vision.recv(2048)
                except BlockingIOError:
                    break
                heard = time.perf_counter()
                if frame := reassembler.add(packet):
                    arrived.append(frame)
            while (msg := conn.recv_msg()) is not None:
                heard = time.perf_counter()
                if msg.get_type() == "HIGHRES_IMU":
                    imu_time = msg.time_usec / 1e6
                    start = start or heard
                elif msg.get_type() == "ATTITUDE":
                    attitude = msg
                if commanded is None:
                    still.append(msg)
            for frame in arrived:
                frames.append(frame)
                ages.append(imu_time - frame.sim_time_ns / 1e9)
            now = time.perf_counter()
            if not (running and start and now - start >= WAIT):
                continue
            # Stop when the server is silent: the race is over.
            if now - heard > 0.5:
                continue
            if now >= next_heartbeat:
                next_heartbeat = now + 0.2
                conn.mav.heartbeat_send(
                    mavutil.mavlink.MAV_TYPE_GCS,
                    mavutil.mavlink.MAV_AUTOPILOT_INVALID, 0, 0, 0,
                )
            if now >= next_command:
                next_command = now + 1 / 60
                commanded = commanded or now
                thrust, rates = policy(attitude)
                conn.mav.set_attitude_target_send(
                    0, 1, 1, 128, [1, 0, 0, 0], *rates, thrust
                )
        exited = time.perf_counter()
        out, err = proc.communicate()
        assert proc.returncode == 0, err
    finally:
        proc.kill()
        proc.wait()
        conn.close()
        vision.close()
    return {
        "result": json.loads(out.strip().splitlines()[-1]),
        "still": still,
        "frames": frames,
        "ages": ages,
        "lost": reassembler.lost,
        "imu_time": imu_time,
        "flown": heard - commanded,
        "silence": exited - heard,
    }
