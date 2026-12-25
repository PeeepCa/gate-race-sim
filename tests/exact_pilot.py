"""A small test pilot: flies through the gates by exact position. Not part of the package."""

import numpy as np
from scipy.spatial.transform import Rotation

from gate_race.types import Command

G = 9.81
SPEED = 4.0  # m/s


class Pilot:
    def __init__(self, course):
        self.gates = course.gates

    def step(self, obs, next_gate):
        gate = self.gates[min(next_gate, len(self.gates) - 1)]
        axis = np.array([np.cos(gate.yaw), np.sin(gate.yaw), 0.0])
        to_gate = gate.center - obs.exact.position
        along = to_gate @ axis
        cross = to_gate - along * axis
        # Aim at a point on the line through the gate, behind it by part of the way left.
        aim = to_gate - axis * np.clip(0.7 * along - 0.5, -1.0, 5.0)
        wanted = SPEED * aim / np.linalg.norm(aim)
        if np.linalg.norm(to_gate) < 2.5:
            wanted = SPEED * axis + 2.0 * cross

        force = 3.0 * (wanted - obs.exact.velocity) - [0.0, 0.0, G]
        force[2] = min(force[2], -0.4 * G)
        side = np.linalg.norm(force[:2])
        limit = -force[2] * np.tan(np.radians(35))
        if side > limit:
            force[:2] *= limit / side

        w, x, y, z = obs.attitude
        attitude = Rotation.from_quat([x, y, z, w]).as_matrix()
        down = -force / np.linalg.norm(force)
        right = np.cross(down, [wanted[0], wanted[1], 0.0])
        right /= np.linalg.norm(right)
        target = np.column_stack([np.cross(right, down), right, down])
        error = Rotation.from_matrix(attitude.T @ target).as_rotvec()
        rates = np.clip([10.0, 10.0, 3.0] * error, -6.0, 6.0)
        thrust = -force @ attitude[:, 2] / G * 0.25  # hover is about 0.25
        return Command(float(np.clip(thrust, 0.08, 0.9)), tuple(rates.tolist()))
