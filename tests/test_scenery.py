import hashlib
import json
import platform
from pathlib import Path

import numpy as np
import pytest

from gate_race.course import Course, Gate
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
