import hashlib
import json
import platform
from pathlib import Path

import numpy as np
import pytest

from gate_race.course import Course, Gate, Wall
from gate_race.scenery import Scenery

SOURCE = json.loads((Path(__file__).parent / "source.json").read_text())
COURSE = Course(np.array(SOURCE["start"]), SOURCE["start_yaw"],
                tuple(Gate(np.array(c), yaw) for c, yaw in SOURCE["gates"]))


def film(scenery, gates=COURSE.gates):
    return [scenery.draw(gates, np.array(p), np.array(q)) for p, q in SOURCE["views"]]


@pytest.mark.skipif(platform.machine() != "x86_64", reason="hashes made on x86_64")
@pytest.mark.parametrize("seed", range(3))
def test_the_same_images_as_the_source(seed):
    images = film(Scenery(seed, 0.01))
    assert [hashlib.sha256(i.tobytes()).hexdigest()
            for i in images] == SOURCE["seeds"][seed]["images"]


def test_images_follow_the_seed_and_show_the_gates():
    first, again, other = film(Scenery(3)), film(Scenery(3)), film(Scenery(4))
    for a, b in zip(first, again):
        assert a.shape == (360, 640, 3) and a.dtype == np.uint8
        assert np.array_equal(a, b)
    assert not np.array_equal(first[0], other[0])
    assert not np.array_equal(first[0], film(Scenery(3), ())[0])


def test_blocks_show_a_blue_line_and_red_gates():
    def seen(images):  # shares of blue and of red pixels
        b, g, r = np.stack(images).astype(int).transpose(3, 0, 1, 2)
        return ((b - r > 25) & (g - r > 15)).mean(), ((r - b > 60) & (r - g > 60)).mean()

    for seed in range(4):
        blue, red = seen(film(Scenery(seed, blocks=COURSE)))
        assert blue > 0.05 and red > 0.01
        # Behind the drone, away from the course, there is neither.
        away = [Scenery(seed, blocks=COURSE).draw(COURSE.gates, np.array([-9.0, 0.0, -2.0]), (0.0, 0.0, 0.0, 1.0))]
        assert max(seen(away)) < 0.001


EYE = np.array((0.0, 0.0, -2.0))
LEVEL = (1.0, 0.0, 0.0, 0.0)  # heading north
LOOKS = pytest.mark.parametrize("look", ["plain", "blocks"])


def a_wall(center, yaw, size):
    return Wall(np.array(center, float), yaw, size)


def gate_at(north, east):
    return Gate(np.array((north, east, -2.0)), 0.0)


@pytest.fixture
def clean(monkeypatch):
    """Without noise, and without blur and compression, which spread colours over a wall's edge."""
    monkeypatch.setattr("gate_race.scenery.camera_effects", lambda rng, image: image)


def picture(look, gates, walls=(), seed=5):
    """The first image of a Scenery; with "blocks" the line goes north to 12 m."""
    course = Course(EYE, 0.0, (gate_at(12, 0),), images=look)
    options = {"walls": walls} if walls else {}
    scenery = Scenery(seed, blocks=course if look == "blocks" else None, **options)
    return scenery.draw(gates, EYE, LEVEL)


def red(image):
    """Pixels of the red gates of "blocks"; the line, the walls and the dark world have none."""
    b, g, r = image.astype(int).transpose(2, 0, 1)
    return int((r - np.maximum(b, g) > 80).sum())


def blue(image):
    b, g, r = image.astype(int).transpose(2, 0, 1)
    return int(((b - r > 25) & (g - r > 15)).sum())


def shows(look, gate, walls=()):
    """How many pixels the gate changes, or with "blocks" how many are red."""
    image = picture(look, (gate,), walls)
    if look == "blocks":
        return red(image)
    return int((image != picture(look, (), walls)).any(axis=2).sum())


@LOOKS
@pytest.mark.parametrize("gate, wall", [
    (gate_at(12, 0), ((6.0, 0.0, -2.0), 0.0, (0.3, 6.0, 4.0))),
    (gate_at(12, 0), ((6.0, 0.0, -2.5), 1.1, (0.3, 6.0, 5.0))),
    # from (6, 3.5) to (18, -6): its centre is farther than the gate, the part before it nearer
    (gate_at(10, 3), ((12.0, -1.25, -3.0), float(np.arctan2(-9.5, 12)), (15.3, 0.3, 6.0))),
], ids=["ahead", "at_an_angle", "long_slant"])
def test_a_wall_covers_the_gate_behind_it(clean, look, gate, wall):
    assert shows(look, gate) > 300
    assert shows(look, gate, (a_wall(*wall),)) == 0


@LOOKS
@pytest.mark.parametrize("gate, wall", [
    (gate_at(4, 0), ((6.0, 0.0, -2.0), 0.0, (0.3, 6.0, 4.0))),
    # from (4.5, -6) to (10.5, 6): its centre is nearer than the gate, but it runs behind it
    (gate_at(8, 3), ((7.5, 0.0, -3.0), float(np.arctan2(12, 6)), (13.4, 0.3, 6.0))),
], ids=["ahead", "long_slant"])
def test_a_gate_before_a_wall_is_in_the_picture(clean, look, gate, wall):
    alone = shows(look, gate)
    assert alone > 300
    assert shows(look, gate, (a_wall(*wall),)) > 0.9 * alone


@LOOKS
def test_a_wall_has_grey_faces_with_outlines(clean, look):
    walls = (a_wall((6.0, 0.0, -2.0), 0.6, (0.3, 4.0, 3.0)),)
    first, other = (picture(look, (), walls, seed).astype(int) for seed in (5, 6))
    # What does not follow the seed is the wall (with "blocks": above the line before it).
    wall = (first == other).all(axis=2)[:300]
    face = first[:300][wall]
    assert wall.sum() > 5000
    assert (np.ptp(face, axis=1) == 0).mean() > 0.9
    shades, counts = np.unique(face[:, 0], return_counts=True)
    assert (counts > 100).sum() >= 2, "faces and outlines"


@LOOKS
def test_a_wall_partly_behind_the_camera(clean, look):
    # along the way, 2 m to the right, from 4 m behind the drone to 8 m ahead of it
    walls = (a_wall((2.0, 2.0, -2.0), 0.0, (12.0, 0.3, 4.0)),)
    empty, walled = picture(look, ()), picture(look, (), walls)
    # all of it is to the right
    np.testing.assert_array_equal(walled[:, :320], empty[:, :320])
    assert (walled[:, 480:] != empty[:, 480:]).any(axis=2).mean() > 0.3
    assert shows(look, gate_at(6, 4)) > 300
    assert shows(look, gate_at(6, 4), walls) == 0
    assert shows(look, gate_at(6, 0), walls) > 0.9 * shows(look, gate_at(6, 0))


def test_a_wall_covers_the_blue_line_behind_it_but_not_before_it(clean):
    walls = (a_wall((6.0, 0.0, -2.0), 0.0, (0.3, 6.0, 4.0)),)
    gates = (gate_at(12, 0),)
    assert blue(picture("blocks", gates)[:330]) > 100
    image = picture("blocks", gates, walls)
    # the line behind the wall would show above row 333, the one before it is under row 337
    assert blue(image[:330]) == 0
    assert blue(image[340:]) > 100
