"""Reads a track file: our own tracks by name, any other by path."""

import json
import sys
from pathlib import Path

import numpy as np

from gate_race.course import (CLEARANCE, DEPTH, DRONE_RADIUS, OUTER, Course, Gate, Tracker,
                              Wall)

TRACKS = Path(__file__).parent / "tracks"
NAMES = ("easy", "medium", "hard", "hall", "walls")
LOCATIONS = ("meadow", "hall", "night", "blocks")
IMAGES = ("plain", "blocks")


def _number(value):
    # Not a boolean or a string; the comparison also refuses NaN and infinity.
    return type(value) in (int, float) and abs(value) <= sys.float_info.max


def _field(data, key, where):
    if not isinstance(data, dict) or key not in data:
        raise ValueError(f"{where}missing field {key!r}")
    return data[key]


def _yaw(data, key, where):
    value = _field(data, key, where)
    if not _number(value):
        raise ValueError(f"{where}{key!r} must be a finite number")
    return float(value)


def _point(data, key, where):
    value = _field(data, key, where)
    if not (isinstance(value, list) and len(value) == 3 and all(map(_number, value))):
        raise ValueError(f"{where}{key!r} must be 3 finite numbers")
    return np.array(value, float)


def _overlap(a, b):
    """Do two upright boxes touch?"""
    if abs(a.center[2] - b.center[2]) > (a.size[2] + b.size[2]) / 2:
        return False
    axes, feet = [], []
    for box in a, b:
        ahead = np.array([np.cos(box.yaw), np.sin(box.yaw)])
        right = np.array([-ahead[1], ahead[0]])
        axes += [ahead, right]
        feet.append(np.array([box.center[:2] + i * box.size[0] / 2 * ahead
                              + j * box.size[1] / 2 * right for i in (-1, 1) for j in (-1, 1)]))
    # They are apart if along a side of one of them their shadows are.
    for axis in axes:
        p, q = (foot @ axis for foot in feet)
        if p.max() < q.min() or q.max() < p.min():
            return False
    return True


def _walls(data, start, gates):
    entries = data.get("walls", [])
    if not isinstance(entries, list) or len(entries) > 100:
        raise ValueError("'walls' must be a list of at most 100 walls")
    walls = []
    for number, entry in enumerate(entries, 1):
        where = f"wall {number}: "
        center = _point(entry, "center", where)
        if np.abs(center).max() > 1e6:
            raise ValueError(f"{where}'center' must be within 1000 km")
        yaw = _yaw(entry, "yaw", where)
        size = _point(entry, "size", where)
        if not all(0.05 <= side <= 50 for side in size):
            raise ValueError(f"{where}'size' must be from 0.05 to 50 m")
        wall = Wall(center, yaw, tuple(size.tolist()))
        # A drone that does not move touches only what it is in.
        if Tracker(Course(start, 0.0, (), walls=(wall,))).update(start, start) == "wall hit":
            raise ValueError(f"{where}touches the drone at the start")
        for other, gate in enumerate(gates, 1):
            if _overlap(wall, Wall(gate.center, gate.yaw, (DEPTH, OUTER, OUTER))):
                raise ValueError(f"{where}touches gate {other}")
        walls.append(wall)
    return tuple(walls)


def _parse(data):
    name = _field(data, "name", "")
    if not isinstance(name, str):
        raise ValueError("'name' must be text")
    start = _point(data, "start", "")
    if -start[2] <= DRONE_RADIUS:
        raise ValueError("start is not above the ground")
    start_yaw = _yaw(data, "start_yaw", "")
    entries = _field(data, "gates", "")
    if not isinstance(entries, list) or not entries:
        raise ValueError("'gates' must be a list of at least one gate")
    gates = []
    for number, entry in enumerate(entries, 1):
        where = f"gate {number}: "
        center = _point(entry, "center", where)
        if center[2] + OUTER / 2 > 0:
            raise ValueError(f"{where}below the ground")
        for other, gate in enumerate(gates, 1):
            north, east, down = np.abs(center - gate.center)
            above = north == east == 0 and down >= OUTER - 1e-9  # frame on frame
            if np.linalg.norm(center - gate.center) < CLEARANCE and not above:
                raise ValueError(f"{where}less than {CLEARANCE:g} m from gate {other}")
        gates.append(Gate(center, _yaw(entry, "yaw", where)))
    location = data.get("location", "meadow")
    if location not in LOCATIONS:
        raise ValueError(f"'location' must be one of {', '.join(LOCATIONS)}")
    images = data.get("images", "plain")
    if images not in IMAGES:
        raise ValueError(f"'images' must be one of {', '.join(IMAGES)}")
    walls = _walls(data, start, gates)
    return name, Course(start, start_yaw, tuple(gates), location, images, walls)


def load(name_or_path):
    """Return (name, Course); raise ValueError with one line if the file is bad."""
    path = TRACKS / f"{name_or_path}.json" if name_or_path in NAMES else Path(name_or_path)
    try:
        return _parse(json.loads(path.read_text(encoding="utf-8")))
    except OSError as error:
        raise ValueError(f"{path}: cannot read: {error.strerror}") from None
    except json.JSONDecodeError as error:
        raise ValueError(f"{path}: not JSON: {error}") from None
    except ValueError as error:
        raise ValueError(f"{path}: {error}") from None
