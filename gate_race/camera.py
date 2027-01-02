"""The drone's forward camera and where it sees the gates and walls."""

import numpy as np
from scipy.spatial.transform import Rotation

from gate_race.course import OPENING, OUTER

WIDTH, HEIGHT = 640, 360
F = 320.0
TILT = np.radians(20)
NEAR = 0.1

# Camera right, down and forward in body axes.
_CAMERA = np.array([
    [0.0, 1.0, 0.0],
    [np.sin(TILT), 0.0, np.cos(TILT)],
    [np.cos(TILT), 0.0, -np.sin(TILT)],
])
# The four bars of a frame as indices into outer corners (0-3) and inner corners (4-7).
_BARS = ((0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7))
# A wall's faces as indices into its corners: the top, the four sides and the bottom.
_FACES = ((0, 1, 2, 3), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7), (4, 5, 6, 7))


def _camera_frame(points, position, attitude):
    body = Rotation.from_quat(np.roll(attitude, -1)).inv().apply(points - position)
    return body @ _CAMERA.T


def _pixels(points):
    return F * points[:, :2] / points[:, 2:] + (WIDTH / 2, HEIGHT / 2)


def project(points, position, attitude):
    """Pixels (N, 2) and depths (N,) of NED points (N, 3); depth <= 0 is not visible."""
    points = _camera_frame(points, position, attitude)
    return _pixels(points), points[:, 2]


def ned_offsets(points, attitude):
    """NED offsets (N, 3) from the drone of camera-frame points (right, down, forward)."""
    return Rotation.from_quat(np.roll(attitude, -1)).apply(points @ _CAMERA)


def _clip(polygon):
    """The part of a camera-frame polygon in front of the near plane."""
    kept = []
    for a, b in zip(polygon, np.roll(polygon, -1, axis=0)):
        if a[2] >= NEAR:
            kept.append(a)
        if (a[2] >= NEAR) != (b[2] >= NEAR):
            kept.append(a + (NEAR - a[2]) / (b[2] - a[2]) * (b - a))
    return np.array(kept)


def bar_outlines(gate, position, attitude):
    """Pixel polygons (N, 2) of the parts of the gate's four bars in front of the camera."""
    corners = np.vstack((gate.corners(OUTER), gate.corners(OPENING)))
    corners = _camera_frame(corners, position, attitude)
    polygons = (_clip(corners[list(bar)]) for bar in _BARS)
    return [_pixels(polygon) for polygon in polygons if len(polygon)]


def wall_corners(wall):
    """Corners (8, 3) of the wall: around the top, then around the bottom."""
    c, s = np.cos(wall.yaw), np.sin(wall.yaw)
    half = np.array(wall.size) / 2
    along, across = half[0] * np.array((c, s, 0.0)), half[1] * np.array((-s, c, 0.0))
    return np.array([wall.center + a * along + b * across + (0.0, 0.0, d * half[2])
                     for d in (-1, 1) for a, b in ((-1, -1), (1, -1), (1, 1), (-1, 1))])


def wall_outlines(wall, position, attitude):
    """(face number, pixel polygon (N, 2)) of the wall's faces that the camera can see."""
    corners = wall_corners(wall)
    seen = _camera_frame(corners, position, attitude)
    for number, face in enumerate(_FACES):
        middle = corners[list(face)].mean(axis=0)
        if (position - middle) @ (middle - wall.center) > 0:
            polygon = _clip(seen[list(face)])
            if len(polygon):
                yield number, _pixels(polygon)
