import json

import numpy as np
import pytest

from exact_pilot import Pilot
from gate_race.course import CLEARANCE, Tracker, _distance2
from gate_race.physics import link
from gate_race.track_file import load

GOOD = {"name": "t", "start": [0, 0, -1.5], "start_yaw": 0,
        "gates": [{"center": [10, 0, -2], "yaw": 0}, {"center": [20, 0, -2], "yaw": 0}]}


def refused(tmp_path, text, *words):
    path = tmp_path / "bad.json"
    path.write_text(text)
    with pytest.raises(ValueError) as error:
        load(str(path))
    message = str(error.value)
    assert "\n" not in message
    for word in ("bad.json", *words):
        assert word in message


def changed(**fields):
    """The good track with fields of its second gate replaced."""
    return json.dumps({**GOOD, "gates": [GOOD["gates"][0], {**GOOD["gates"][1], **fields}]})


def test_a_track_of_the_team(tmp_path):
    path = tmp_path / "own.json"
    path.write_text(json.dumps(GOOD))
    name, course = load(str(path))
    assert (name, course.start_yaw, len(course.gates)) == ("t", 0, 2)
    np.testing.assert_array_equal(course.gates[1].center, [20, 0, -2])


def test_missing_field(tmp_path):
    refused(tmp_path, json.dumps({**GOOD, "gates": [GOOD["gates"][0], {"yaw": 0}]}),
            "gate 2", "missing", "center")


@pytest.mark.parametrize("value", [float("nan"), float("inf")])
def test_value_not_finite(tmp_path, value):
    refused(tmp_path, changed(yaw=value), "gate 2", "finite")


@pytest.mark.parametrize("fields", [{"yaw": True}, {"yaw": "0"}, {"center": [20, 0]},
                                    {"center": [20, 0, "-2"]}, {"center": 20}])
def test_not_a_number_where_numbers_belong(tmp_path, fields):
    refused(tmp_path, changed(**fields), "gate 2", "finite")


def test_gate_below_the_ground(tmp_path):
    refused(tmp_path, changed(center=[20, 0, -1.3]), "gate 2", "below the ground")


def test_start_on_the_ground(tmp_path):
    refused(tmp_path, json.dumps({**GOOD, "start": [0, 0, -0.2]}), "start")


def test_gates_too_near(tmp_path):
    refused(tmp_path, changed(center=[13.9, 0, -2]), "gate 2", "less than 4 m from gate 1")


def test_a_gate_straight_above_another(tmp_path):
    path = tmp_path / "track.json"
    gates = [{"center": [10, 0, -4.05], "yaw": 0}, {"center": [10, 0, -1.35], "yaw": 3.14}]
    path.write_text(json.dumps({**GOOD, "gates": gates}))
    assert len(load(str(path))[1].gates) == 2
    gates[0]["center"][2] = -4.0  # the frames overlap
    refused(tmp_path, json.dumps({**GOOD, "gates": gates}), "gate 2", "less than 4 m from gate 1")


def test_images(tmp_path):
    path = tmp_path / "t.json"
    path.write_text(json.dumps({**GOOD, "images": "blocks"}))
    assert load(str(path))[1].images == "blocks"
    assert load("hall")[1].images == "plain"
    for wrong in ("dark", 1, None):
        refused(tmp_path, json.dumps({**GOOD, "images": wrong}), "'images' must be one of")


def test_location(tmp_path):
    path = tmp_path / "track.json"
    path.write_text(json.dumps({**GOOD, "location": "night"}))
    assert load(str(path))[1].location == "night"
    assert (load("easy")[1].location, load("hall")[1].location) == ("meadow", "hall")
    for wrong in "moon", 3, ["hall"]:
        refused(tmp_path, json.dumps({**GOOD, "location": wrong}), "'location' must be one of")


def test_no_gate(tmp_path):
    refused(tmp_path, json.dumps({**GOOD, "gates": []}), "at least one gate")


def test_not_json(tmp_path):
    refused(tmp_path, "gates: none", "not JSON")


def test_missing_file(tmp_path):
    with pytest.raises(ValueError, match="none.json: cannot read"):
        load(str(tmp_path / "none.json"))


@pytest.mark.parametrize("name, count, turn, low, high", [
    ("easy", 8, 30, 1.5, 3.0), ("medium", 10, 60, 1.35, 4.0), ("hard", 12, 90, 1.35, 5.0),
    ("hall", 10, 70, 1.35, 4.0),
])
def test_limits_of_our_tracks(name, count, turn, low, high):
    loaded, course = load(name)
    assert (loaded, len(course.gates)) == (name, count)
    points = np.array([course.start] + [g.center for g in course.gates])
    heights = -points[1:, 2]
    assert low <= heights.min() and heights.max() <= high
    assert np.ptp(heights) > 0.5  # not flat
    legs = np.diff(points, axis=0)
    lengths = np.linalg.norm(legs, axis=1)
    assert 8 <= lengths.min() and lengths.max() <= 15
    yaws = [course.start_yaw] + [g.yaw for g in course.gates]
    headings = [course.start_yaw, *np.arctan2(legs[:, 1], legs[:, 0])]
    for angles in (yaws, headings):
        turns = (np.diff(angles) + np.pi) % (2 * np.pi) - np.pi
        assert np.degrees(np.abs(turns)).max() <= turn
        assert turns.min() < 0 < turns.max()  # left and right
    for i in range(count):
        for j, other in enumerate(points[1:].tolist()):
            if j + 1 not in (i, i + 1):
                leg = points[i].tolist(), points[i + 1].tolist()
                assert _distance2(*leg, other, other) >= CLEARANCE**2


@pytest.mark.parametrize("seed", range(3))
@pytest.mark.parametrize("name", ["easy", "medium", "hard", "hall"])
def test_the_test_pilot_finishes(name, seed):
    course = load(name)[1]
    drone, tracker, pilot = link(seed, course), Tracker(course), Pilot(course)
    obs, event = drone.observe(), None
    while not tracker.finished and obs.time < 120:
        if drone.steps % 2 == 0:
            command = pilot.step(obs, tracker.next_gate)
        before = obs.exact.position
        obs = drone.step(command)
        event = tracker.update(before, obs.exact.position)
        assert event in (None, "pass"), (event, tracker.next_gate, obs.time)
    assert tracker.finished


def wall(north, east, down=-2.0, yaw=0.0, size=(0.3, 0.3, 4.0)):
    return {"center": [north, east, down], "yaw": yaw, "size": list(size)}


def walls(*entries):
    return json.dumps({**GOOD, "walls": list(entries)})


def test_walls(tmp_path):
    path = tmp_path / "t.json"
    # beside, 0.1 m beside and 0.15 m under a gate, 0.23 m before the start, the size limits
    path.write_text(walls(wall(15, 3, yaw=0.5, size=(0.3, 2, 4)), wall(10, 1.6),
                          wall(20, 0, -0.25, size=(1, 1, 0.5)), wall(0.73, 0, size=(1, 1, 4)),
                          wall(5, 5, -0.025, size=(0.05, 0.05, 0.05)),
                          wall(15, 40, -25, size=(1, 1, 50))))
    course = load(str(path))[1]
    assert len(course.walls) == 6
    first = course.walls[0]
    np.testing.assert_array_equal(first.center, [15, 3, -2])
    assert (first.yaw, tuple(first.size)) == (0.5, (0.3, 2, 4))
    path.write_text(walls(*[wall(15, 3)] * 100))
    assert len(load(str(path))[1].walls) == 100
    assert load("hall")[1].walls == ()


@pytest.mark.parametrize("value", [None, 3, {}, "none", [wall(15, 3)] * 101])
def test_walls_not_a_list_of_at_most_100(value, tmp_path):
    refused(tmp_path, json.dumps({**GOOD, "walls": value}), "'walls'")


@pytest.mark.parametrize("key, value", [
    ("center", [1e200, 0, -2]),
    ("center", None), ("center", [15, 3]), ("center", [15, 3, "-2"]),
    ("center", [15, 3, float("nan")]), ("yaw", None), ("yaw", True), ("yaw", float("inf")),
    ("size", None), ("size", 1), ("size", [1, 1]), ("size", [1, 1, "1"]), ("size", [1, 1, True]),
    ("size", [0.04, 1, 1]), ("size", [1, 50.1, 1]), ("size", [1, 1, -1]),
    ("size", [1, 1, float("nan")]),
])
def test_a_refused_field_of_a_wall(key, value, tmp_path):
    bad = {**wall(15, 3), key: value}
    if value is None:
        del bad[key]
    refused(tmp_path, walls(wall(15, -3), bad), "wall 2", repr(key))


def test_a_wall_at_the_start(tmp_path):
    refused(tmp_path, walls(wall(0.7, 0, size=(1, 1, 4))), "wall 1", "start")  # 0.2 m before it


@pytest.mark.parametrize("entry", [
    wall(10, 0, size=(0.1, 0.1, 0.1)),  # in the opening
    wall(10, 1.45),  # into a side of the frame
    wall(10, 0, -3.5, size=(0.3, 1, 0.4)),  # into the top
    wall(10, 1, size=(4, 0.05, 4)),  # a thin one through the frame
    wall(10, 0, yaw=1.0, size=(8, 8, 4)),  # around the whole gate
], ids=["opening", "side", "top", "through", "around"])
def test_a_wall_at_a_gate(entry, tmp_path):
    refused(tmp_path, walls(entry), "wall 1", "gate 1")


def from_box(box, points):
    """Smallest distance from the wall's box to the points (N, 3)."""
    offset = points - box.center
    c, s = np.cos(box.yaw), np.sin(box.yaw)
    local = np.stack([offset[:, 0] * c + offset[:, 1] * s,
                      offset[:, 1] * c - offset[:, 0] * s, offset[:, 2]], axis=1)
    outside = np.maximum(np.abs(local) - np.array(box.size) / 2, 0)
    return np.linalg.norm(outside, axis=1).min()


def test_the_track_walls():
    name, course = load("walls")
    assert (name, len(course.gates), len(course.walls)) == ("walls", 8, 6)
    centers = np.array([g.center for g in course.gates])
    t = np.linspace(0, 1, 2000)[:, None, None]
    way = (centers[:-1] + t * np.diff(centers, axis=0)).reshape(-1, 3)
    for number, box in enumerate(course.walls, 1):
        assert from_box(box, way) >= 1.5, number
