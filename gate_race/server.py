"""One race in real time behind a UDP interface: images and telemetry out, commands in."""

import math
import multiprocessing
import os
import socket
import threading
import time
from collections import deque
from concurrent.futures import ProcessPoolExecutor
from dataclasses import replace

import cv2
import numpy as np
from pymavlink.dialects.v20 import common as mavlink
from scipy.spatial.transform import Rotation

from gate_race.course import Tracker
from gate_race.packets import split_frame
from gate_race.physics import DT, link
from gate_race.scenery import Scenery
from gate_race.sensors import IMAGE_DELAY, Sensors
from gate_race.types import Command

EXPOSURE = 0.01  # s
TIME_LIMIT = 120.0  # s of flight
SILENCE = 3.0  # s after the end, so that the client sees that the race is over
FRAME_STEPS = 4
HEARTBEAT_STEPS = 30
DRAWERS = 2  # drawing processes: on a slow computer an image takes longer than a frame
MAX_DRAWING = 3  # images at once; while so many are unfinished, no new one is started


class _Udp:
    """Non-blocking MAVLink 2 to one address."""

    def __init__(self, address):
        self.address = address
        self.socket = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.socket.bind(("", 0))  # Windows cannot receive on an unbound socket
        self.socket.setblocking(False)
        self.mav = mavlink.MAVLink(self, srcSystem=1, srcComponent=1)
        self.mav.robust_parsing = True

    def write(self, data):
        self.socket.sendto(data, self.address)

    def messages(self):
        """Everything that has arrived."""
        while True:
            try:
                data = self.socket.recv(2048)
            except BlockingIOError:
                return
            except ConnectionError:  # nobody listened to an earlier packet
                continue
            yield from self.mav.parse_buffer(data) or ()


def _send_telemetry(mav, obs):
    usec = round(obs.time * 1e6)
    w, x, y, z = obs.attitude
    yaw, pitch, roll = Rotation.from_quat([x, y, z, w]).as_euler("ZYX")
    mav.attitude_send(usec // 1000, roll, pitch, yaw, *obs.gyro)
    # fields_updated: accelerometer and gyro only
    mav.highres_imu_send(usec, *obs.accel, *obs.gyro, 0, 0, 0, 0, 0, 0, 0, 0b111111)


def _receive(telemetry):
    """The newest valid command that has arrived, or None."""
    command = None
    for msg in telemetry.messages():
        if msg.get_type() == "SET_ATTITUDE_TARGET" and msg.type_mask == 128:
            rates = (msg.body_roll_rate, msg.body_pitch_rate, msg.body_yaw_rate)
            if all(map(math.isfinite, (msg.thrust, *rates))):
                command = Command(min(max(msg.thrust, 0.0), 1.0), rates)
    return command


def _start_drawing(ready, seed, course):
    """Make a drawing process ready, with the seed's Scenery."""
    global _scenery
    parent = multiprocessing.parent_process()
    # A killed server cannot end this process, which would then wait for ever.
    threading.Thread(target=lambda: (parent.join(), os._exit(1)), daemon=True).start()
    cv2.setNumThreads(1)
    _scenery = Scenery(seed, EXPOSURE, course if course.images == "blocks" else None,
                       course.walls)
    # The first image is slow.
    _scenery.draw(course.gates, course.start, (1.0, 0.0, 0.0, 0.0))
    ready.wait()  # for the other processes, so that none starts during the race


def _draw(last, *view):
    _scenery._last = last  # the attitude one image before, which another process may have drawn
    return cv2.imencode(".jpg", _scenery.draw(*view))[1].tobytes()


def _end(event, tracker, sim_time, limit):
    """Why the race is over, or None while it is not."""
    if event in ("gate hit", "wall hit", "ground hit"):
        return event
    if tracker.finished:
        return "finished"
    return "time limit" if sim_time >= limit else None


def race(course, seed, host="127.0.0.1", mavlink_port=14550, vision_port=5600, live=None):
    """Serve one race, which the drone starts with the first command.

    Returns reason, gates passed, time of flight in s, the largest lateness in s, the share
    of images skipped and the commands as [step, thrust, roll, pitch, yaw rate] (D6).

    A view gets the drone by `live.state(...)`; once `live.wanted()` is False the race ends
    early and None is returned.
    """
    cv2.setNumThreads(1)
    drone = link(seed, course)
    sensors = Sensors(seed)
    tracker = Tracker(course)
    telemetry = _Udp((host, mavlink_port))
    vision = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)

    command = reason = None
    pending = deque()  # (step, drawing) of the images not yet sent
    frames = skipped = steps = 0
    commands = []
    late = 0.0
    obs = drone.observe()
    last = obs.attitude  # at the image before
    # Processes, not threads: drawing must not hold up the physics.
    context = multiprocessing.get_context("spawn")
    with ProcessPoolExecutor(DRAWERS, context, _start_drawing,
                             (context.Barrier(DRAWERS), seed, course)) as pool:
        for ready in [pool.submit(os.getpid) for _ in range(DRAWERS)]:
            ready.result()  # before the clock starts
        start = time.perf_counter()
        while not reason:
            wait = start + (steps + 1) * DT - time.perf_counter()
            late = max(late, -wait)
            time.sleep(max(0.0, wait))
            if live and not live.wanted():
                break
            steps += 1
            if received := _receive(telemetry):
                command = received
                commands.append([drone.steps, command.thrust, *command.body_rates])
            if command:
                before = obs.exact.position
                obs = drone.step(command)
                event = tracker.update(before, obs.exact.position)
                reason = _end(event, tracker, obs.time, TIME_LIMIT)
                true = obs
            else:  # on the ground the specific force is gravity's
                true = replace(obs, accel=np.array([0.0, 0.0, -9.81]))
            if steps % FRAME_STEPS == 0:
                if sum(not drawing.done() for _, drawing in pending) < MAX_DRAWING:
                    gates = () if sensors.gates_hidden(obs.time) else course.gates
                    view = gates, obs.exact.position, obs.attitude
                    pending.append((steps, pool.submit(_draw, last, *view)))
                else:
                    skipped += 1
                last = obs.attitude
            sensed = sensors.observe(replace(true, time=steps * DT), None)
            if steps % HEARTBEAT_STEPS == 1:
                telemetry.mav.heartbeat_send(
                    mavlink.MAV_TYPE_QUADROTOR, mavlink.MAV_AUTOPILOT_GENERIC, 0, 0, 0
                )
            _send_telemetry(telemetry.mav, sensed)
            if live and not reason and steps % FRAME_STEPS == 0:
                live.state(obs, tracker.next_gate)
            while pending and steps - pending[0][0] >= IMAGE_DELAY and pending[0][1].done():
                shown, drawing = pending.popleft()
                for packet in split_frame(drawing.result(), frames, round(shown * DT * 1e9)):
                    vision.sendto(packet, (host, vision_port))
                frames += 1
    telemetry.socket.close()
    vision.close()
    if live and reason:
        live.state(obs, tracker.next_gate, reason, late)
    time.sleep(SILENCE)
    if not reason:
        return None
    return {
        "reason": reason,
        "gates": tracker.next_gate,
        "time": obs.time,
        "late": late,
        "skipped": skipped / max(1, steps // FRAME_STEPS),
        "commands": commands,
    }
