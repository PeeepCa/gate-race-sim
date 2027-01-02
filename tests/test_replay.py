import json
from dataclasses import replace

import numpy as np
import pytest
from test_server import SEED, fall, through_the_gate
from udp_client import fly

from gate_race.course import Course, Gate
from gate_race.physics import DT
from gate_race.replay import replay

# the course of the race in udp_client
COURSE = Course(np.array([0.0, 0.0, -2.5]), 0.0, (Gate(np.array([6.0, 0.0, -2.5]), 0.0),))
ENDS = ("reason", "gates", "time")


# fly() returns the result after its round trip through JSON
@pytest.fixture(scope="module")
def finished():
    return fly(through_the_gate(), seed=SEED)["result"]


@pytest.fixture(scope="module")
def crashed():
    return fly(fall)["result"]


def test_replay_of_a_finished_race(finished):
    assert finished["reason"] == "finished"
    steps = [entry[0] for entry in finished["commands"]]
    assert steps[0] == 0 and len(steps) > 30 and (np.diff(steps) > 0).all()
    assert replay(COURSE, SEED, finished["commands"]) == {key: finished[key] for key in ENDS}


def test_replay_of_a_crash(crashed):
    assert crashed["reason"] == "ground hit"
    assert replay(COURSE, 0, crashed["commands"]) == {key: crashed[key] for key in ENDS}


def test_path_and_passes(finished):
    result = replay(COURSE, SEED, finished["commands"], path=True)
    path = np.array(result["path"])
    assert path.shape[1] == 8
    assert path[0].tolist() == [0.0, 0.0, 0.0, -2.5, 1.0, 0.0, 0.0, 0.0]
    assert path[-1, 0] == result["time"]
    gaps = np.diff(path[:, 0])
    assert gaps[:-1] == pytest.approx(4 * DT) and 0 < gaps[-1] < 4 * DT + 1e-9
    assert result["passes"] == [result["time"]]
    assert json.loads(json.dumps(result)) == result


def test_the_last_command_holds(crashed):
    result = replay(COURSE, 0, crashed["commands"][:1])
    assert result == {key: crashed[key] for key in ENDS}


def test_replay_of_a_race_into_a_wall():
    wall = [9.0, 0.0, -2.5], 0.0, (0.3, 6.0, 5.0)  # 3 m behind the gate
    race = fly(through_the_gate(), seed=SEED, walls=[wall])["result"]
    assert (race["reason"], race["gates"]) == ("wall hit", 1)
    from gate_race.course import Wall

    course = replace(COURSE, walls=(Wall(np.array(wall[0]), *wall[1:]),))
    assert replay(course, SEED, race["commands"]) == {key: race[key] for key in ENDS}
