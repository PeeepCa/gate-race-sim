import numpy as np
import pytest

from gate_race.camera import TILT, project
from gate_race.course import (CLEARANCE, DEPTH, DRONE_RADIUS, OPENING, OUTER, Course, Gate,
                              Tracker, _distance2)

YAW = 0.7
AHEAD = np.array([np.cos(YAW), np.sin(YAW), 0.0])
RIGHT = np.array([-np.sin(YAW), np.cos(YAW), 0.0])
CENTER = np.array([5.0, -3.0, -2.0])


def at(along, right=0.0, down=0.0, center=CENTER):
    """NED point given relative to a gate with yaw YAW."""
    return center + along * AHEAD + right * RIGHT + (0.0, 0.0, down)


def tracker(*centers):
    gates = tuple(Gate(c, YAW) for c in centers or (CENTER,))
    return Tracker(Course(at(-6.0), YAW, gates))


def test_dimensions():
    assert (OUTER, OPENING, DEPTH, DRONE_RADIUS, CLEARANCE) == (2.7, 1.5, 0.26, 0.215, 4.0)


@pytest.mark.parametrize("right, down, event", [
    (0, 0, "pass"), (0.5, -0.5, "pass"), (0.6, 0, "gate hit"), (0, -0.6, "gate hit"),
    (1.0, 1.0, "gate hit"), (1.65, 0, None), (0, -1.65, None),
])
def test_opening_frame_and_outside(right, down, event):
    t = tracker()
    assert t.update(at(-20, right, down), at(20, right, down)) == event
    assert t.finished == (event == "pass")


def test_wrong_direction_is_no_pass():
    assert tracker().update(at(1), at(-1)) is None


def test_gates_must_be_passed_in_order():
    second = at(10)
    t = tracker(CENTER, second)
    assert t.update(at(-1, center=second), at(1, center=second)) is None
    assert t.update(at(-1), at(1)) == "pass"
    assert t.update(at(-1, center=second), at(1, center=second)) == "pass"
    assert t.finished


def test_ground_hit():
    assert tracker().update(at(-6), at(-6, down=2.1)) == "ground hit"


def test_distance_between_a_leg_and_a_point():
    assert _distance2(at(-2), at(2), CENTER, CENTER) == pytest.approx(0)
    assert _distance2(at(-2, 3.0), at(2, 3.0), CENTER, CENTER) == pytest.approx(9)
    assert _distance2(at(1), at(5), CENTER, CENTER) == pytest.approx(1)


def test_camera_looks_ahead_tilted_up():
    start, level = np.array([0.0, 0.0, -2.0]), np.array([1.0, 0.0, 0.0, 0.0])
    pixels, depth = project(np.array([[10.0, 0.0, -2.0], [-10.0, 0.0, -2.0]]), start, level)
    assert pixels[0] == pytest.approx((320.0, 296.5), abs=0.1)
    assert depth == pytest.approx((10 * np.cos(TILT), -10 * np.cos(TILT)))


# distances along, right and down from the centre of a wall of size (0.3, 3, 4)
@pytest.mark.parametrize("face", [(-0.15, 0, 0), (0.15, 0, 0), (0, 1.5, 0), (0, -1.5, 0),
                                  (0, 0, -2.0)], ids=["front", "back", "right", "left", "top"])
def test_the_drone_touches_a_wall(face):
    course = walled()
    for gap, event in ((0.3, None), (0.1, "wall hit")):
        point = at(*(x + np.sign(x) * gap for x in face))
        assert Tracker(course).update(point, point) == event, gap


def test_a_step_through_a_wall_is_a_hit():
    assert Tracker(walled()).update(at(-1), at(1)) == "wall hit"


def test_a_course_has_no_walls_unless_asked():
    assert Course(at(-6), YAW, (Gate(CENTER, YAW),)).walls == ()


def walled():
    """A wall of size (0.3, 3, 4) at CENTER, turned as YAW; the gate far behind it."""
    from gate_race.course import Wall

    return Course(at(-6), YAW, (Gate(at(40), YAW),), walls=(Wall(CENTER, YAW, (0.3, 3.0, 4.0)),))
