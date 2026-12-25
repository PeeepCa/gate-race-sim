# /// script
# requires-python = ">=3.10"
# dependencies = ["numpy", "opencv-python-headless", "pymavlink"]
# ///
"""A first program for the simulator: it flies through the one gate of practice.json.

It does NOT steer by the images. It knows the gate from the track file, estimates its own
position from the motion data and only decodes and counts the images. Your gate finder
belongs in see(); without one, this cannot fly a longer track.

    uv run examples/client.py --races 1
    uv run gate-race --track examples/practice.json    (in a second terminal)

Axes: world north-east-down, body forward-right-down; m, rad, s.
"""

import argparse
import json
import select
import socket
import struct
import time
from pathlib import Path

import cv2
import numpy as np
from pymavlink.dialects.v20 import common as mavlink

GRAVITY = np.array([0.0, 0.0, 9.81])
STILL = 1.0  # s of standing before the first command, which starts the race
WILD = 25.0  # m/s^2; a larger accelerometer sample is an error at these gentle speeds
SPEED = 4.0  # m/s; a short flight gives the estimate less time to drift
# Each image packet: frame number, chunk number, chunks in the frame, bytes of the JPEG,
# bytes in this packet, time of the image in ns; then that part of the JPEG.
HEADER = struct.Struct("<IHHIIQ")


class Link:
    """MAVLink 2: the simulator sends to us, and we answer where it sends from."""

    def __init__(self, port):
        self.socket = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.socket.bind(("0.0.0.0", port))
        self.address = None  # every race sends from a new port
        self.mav = mavlink.MAVLink(self, srcSystem=255, srcComponent=190)
        self.mav.robust_parsing = True

    def write(self, data):
        self.socket.sendto(data, self.address)


def rotation(roll, pitch, yaw):
    """Body to world."""
    (cr, cp, cy), (sr, sp, sy) = np.cos([roll, pitch, yaw]), np.sin([roll, pitch, yaw])
    return np.array([[cy * cp, cy * sp * sr - sy * cr, cy * sp * cr + sy * sr],
                     [sy * cp, sy * sp * sr + cy * cr, sy * sp * cr - cy * sr],
                     [-sp, cp * sr, cp * cr]])


def limit(vector, length):
    return vector * min(1.0, length / max(np.linalg.norm(vector), 1e-9))


def see(image):
    """Your gate finder goes here: `image` is the camera's picture in BGR."""


class Race:
    """What we know in one race. Position is relative to the start."""

    def __init__(self, target):
        self.target = target
        self.position, self.velocity = np.zeros(3), np.zeros(3)
        self.attitude = None  # ATTITUDE message, up to 0.5 degrees wrong on each axis
        self.still = []  # (accel, gyro) while standing
        self.begun = self.now = self.bias = None
        self.accel = None  # newest good sample, constant error removed
        self.thrust = 0.0  # newest command
        self.strength = 4 * 9.81  # m/s^2 at full thrust, up to 10% or more off
        self.frames = {}  # frame number -> {chunk number: bytes}
        self.images = 0

    def image(self, packet):
        number, chunk, total, *_ = HEADER.unpack_from(packet)
        chunks = self.frames.setdefault(number, {})
        chunks[chunk] = packet[HEADER.size:]
        if len(chunks) == total:
            jpeg = b"".join(chunks[i] for i in range(total))
            image = cv2.imdecode(np.frombuffer(jpeg, np.uint8), cv2.IMREAD_COLOR)
            if image is not None:
                self.images += 1
                see(image)
            del self.frames[number]

    def imu(self, message):
        """HIGHRES_IMU: acceleration without gravity (at rest it reads -9.81 down)."""
        if self.attitude is None:
            return
        t = message.time_usec / 1e6
        accel = np.array([message.xacc, message.yacc, message.zacc])
        # About 1% of the samples are wild or NaN; NaN fails this comparison too.
        good = np.linalg.norm(accel) < WILD
        to_world = rotation(self.attitude.roll, self.attitude.pitch, self.attitude.yaw)
        if self.bias is None:  # still standing: average the constant errors
            self.begun = t if self.begun is None else self.begun
            if good:
                self.still.append((accel, (message.xgyro, message.ygyro, message.zgyro)))
            if t - self.begun >= STILL and self.still:
                mean_accel, mean_gyro = np.mean(self.still, axis=0)
                # This also cancels most of the effect of the attitude's error.
                self.bias = mean_accel - to_world.T @ -GRAVITY
                self.accel = mean_accel - self.bias
                # Not needed here, as the attitude is given.
                print(f"constant errors: accelerometer {self.bias.round(3)}, "
                      f"gyroscope {mean_gyro.round(4)}")
        else:
            if good:
                self.accel = accel - self.bias
                if self.thrust > 0.1:  # learn what our thrust really does
                    measured = -self.accel[2] / self.thrust
                    self.strength += 0.05 * (measured - self.strength)
            dt = t - self.now
            self.velocity += (to_world @ self.accel + GRAVITY) * dt
            self.position += self.velocity * dt
        self.now = t

    def command(self):
        """Thrust from 0 to 1 and body rates in rad/s."""
        wanted_velocity = limit(self.target - self.position, SPEED)
        wanted_accel = limit(3.0 * (wanted_velocity - self.velocity), 6.0)
        force = wanted_accel - GRAVITY  # what the rotors must give, per kg
        to_world = rotation(self.attitude.roll, self.attitude.pitch, self.attitude.yaw)
        self.thrust = float(np.clip(force @ -to_world[:, 2] / self.strength, 0.0, 1.0))
        # Where the body's down axis should point, seen from the body.
        down = to_world.T @ (-force / np.linalg.norm(force))
        rates = (-8.0 * down[1], 8.0 * down[0], -2.0 * self.attitude.yaw)
        return self.thrust, rates


def main():
    parser = argparse.ArgumentParser(description="Example client; it does not steer by the images.")
    parser.add_argument("--races", type=int, default=1, metavar="N", help="end after N races")
    parser.add_argument("--mavlink-port", type=int, default=14550, metavar="P")
    parser.add_argument("--vision-port", type=int, default=5600, metavar="P")
    args = parser.parse_args()

    track = json.loads(Path(__file__).with_name("practice.json").read_text(encoding="utf-8"))
    gate = track["gates"][0]
    # Aim 2 m behind the gate, so that we do not slow down in it.
    ahead = np.array([np.cos(gate["yaw"]), np.sin(gate["yaw"]), 0.0])
    target = np.subtract(gate["center"], track["start"]) + 2.0 * ahead

    link = Link(args.mavlink_port)
    vision = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    vision.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 4 << 20)
    vision.bind(("0.0.0.0", args.vision_port))
    link.socket.setblocking(False)
    vision.setblocking(False)

    print("waiting for the simulator; this program does not steer by the images", flush=True)
    race, done, heard = Race(target), 0, None
    next_command = next_heartbeat = 0.0
    while done < args.races:
        select.select([link.socket, vision], [], [], 0.005)
        for sock in (link.socket, vision):
            while True:
                try:
                    data, address = sock.recvfrom(2048)
                except BlockingIOError:
                    break
                except ConnectionError:  # Windows: an earlier packet of ours found nobody
                    continue
                heard = time.perf_counter()
                if sock is vision:
                    race.image(data)
                    continue
                link.address = address
                for message in link.mav.parse_buffer(data) or ():
                    if message.get_type() == "ATTITUDE":
                        race.attitude = message
                    elif message.get_type() == "HIGHRES_IMU":
                        race.imu(message)

        now = time.perf_counter()
        if heard is None:
            continue
        if now - heard > 1.0:  # silence: the race is over
            done += 1
            print(f"race {done}/{args.races} over: {race.images} images received, "
                  "none used for steering", flush=True)
            race, heard = Race(target), None
            continue
        if now >= next_heartbeat:
            next_heartbeat = now + 0.5
            link.mav.heartbeat_send(mavlink.MAV_TYPE_GCS, mavlink.MAV_AUTOPILOT_INVALID, 0, 0, 0)
        if race.bias is not None and now >= next_command:  # 60 Hz; keep below 100 Hz
            next_command = max(next_command + 1 / 60, now)
            thrust, rates = race.command()
            # type_mask 128: use the body rates and thrust, ignore the quaternion.
            link.mav.set_attitude_target_send(
                round(race.now * 1000), 1, 1, 128, [1, 0, 0, 0], *rates, thrust)


if __name__ == "__main__":
    main()
