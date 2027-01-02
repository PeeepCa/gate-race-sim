import copy
import json
import subprocess

import numpy as np
import pytest
from exact_pilot import Pilot

from gate_race import VERSION, track_file
from gate_race.course import Course, Gate, Tracker
from gate_race.physics import link
from gate_race.verify import checksum

HUGE_RATE = 100.0


def fly(course, seed, pilot=None):
    """One race of the test pilot, recorded and ended as the server does it."""
    drone, tracker = link(seed, course), Tracker(course)
    pilot = pilot or Pilot(course)
    obs = drone.observe()
    commands, reason = [], None
    while not reason:
        command = pilot.step(obs, tracker.next_gate)
        commands.append([drone.steps, command.thrust, *command.body_rates])
        before = obs.exact.position
        obs = drone.step(command)
        event = tracker.update(before, obs.exact.position)
        if event in ("gate hit", "wall hit", "ground hit"):
            reason = event
        elif tracker.finished:
            reason = "finished"
        elif obs.time >= 120.0:
            reason = "time limit"
    return {"seed": seed, "reason": reason, "gates": tracker.next_gate, "time": obs.time,
            "late": 0.0, "skipped": 0.0, "commands": commands, "sha256": checksum(commands)}


@pytest.fixture(scope="session")
def valid():
    _, course = track_file.load("easy")
    return {"version": VERSION, "track": "easy", "team": "Test team",
            "seeds": list(range(10)), "races": [fly(course, seed) for seed in range(10)]}


@pytest.fixture
def result(valid):
    return copy.deepcopy(valid)


def run(path):
    done = subprocess.run(["gate-race", "verify", str(path)], capture_output=True,
                          text=True, timeout=300)
    assert "Traceback" not in done.stderr, done.stderr
    return done.returncode, done.stdout.strip()


def verify(data, tmp_path):
    path = tmp_path / "r.json"
    path.write_text(data if isinstance(data, str) else json.dumps(data))
    return run(path)


def refused(data, tmp_path, *words):
    code, out = verify(data, tmp_path)
    assert code == 1 and out.startswith("not valid: "), out
    assert len(out.splitlines()) == 1 and len(out) < 300
    assert all(word in out for word in words), out


def test_valid(result, tmp_path):
    assert all(race["reason"] == "finished" for race in result["races"])
    assert verify(result, tmp_path) == (0, "valid")


def test_changed_time(result, tmp_path):
    result["races"][4]["time"] += 1 / 120
    refused(result, tmp_path, "seed 4", "time", "replay")


def test_changed_command(result, tmp_path):
    result["races"][3]["commands"][10][2] = HUGE_RATE
    refused(result, tmp_path, "seed 3", "checksum")


def test_changed_command_with_a_new_checksum(result, tmp_path):
    race = result["races"][3]
    race["commands"][10][2] = HUGE_RATE
    race["sha256"] = checksum(race["commands"])
    refused(result, tmp_path, "seed 3", "reason", "replay")


def test_version(result, tmp_path):
    result["version"] = "0.0.9"
    refused(result, tmp_path, "version", "0.0.9")


def test_seeds(result, tmp_path):
    result["seeds"][9] = 10
    refused(result, tmp_path, "seeds")


def test_late(result, tmp_path):
    result["races"][7]["late"] = 0.11
    refused(result, tmp_path, "seed 7", "late")


def test_nan_command(result, tmp_path):
    result["races"][0]["commands"][5][1] = float("nan")
    refused(result, tmp_path, "NaN")


def test_steps_out_of_order(result, tmp_path):
    commands = result["races"][2]["commands"]
    commands[5], commands[6] = commands[6], commands[5]
    refused(result, tmp_path, "seed 2", "step")


def test_not_json(tmp_path):
    refused("not json {", tmp_path, "not JSON")


def change(key, value):
    def apply(result):
        result[key] = value
    return apply


def change_race(key, value):
    def apply(result):
        result["races"][1][key] = value
    return apply


def change_command(index, value, entry=4):
    def apply(result):
        result["races"][1]["commands"][entry][index] = value
    return apply


@pytest.mark.parametrize("apply, word", [
    (lambda r: r.pop("team"), "fields"),
    (change("extra", 1), "fields"),
    (change("version", ["0.1.0"]), "version"),
    (change("version", "\x1b[2J" * 1000), "version"),
    (change("track", "../easy"), "track"),
    (change("track", ["easy"]), "track"),
    (change("team", "[us](x)"), "team"),
    (change("team", "us\n"), "team"),
    (change("team", 7), "team"),
    (change("seeds", [False, True, 2, 3, 4, 5, 6, 7, 8, 9]), "seeds"),
    (change("seeds", 10), "seeds"),
    (change("races", []), "10 races"),
    (change("races", {}), "10 races"),
    (lambda r: r["races"].reverse(), "seed 0"),
    (lambda r: r["races"].__setitem__(1, None), "seed 1"),
    (change_race("seed", True), "seed 1"),
    (change_race("reason", "won"), "reason"),
    (change_race("reason", []), "reason"),
    (change_race("gates", 1.0), "gates"),
    (change_race("gates", -1), "gates"),
    (change_race("time", "1"), "time"),
    (change_race("time", 10**400), "time"),
    (change_race("late", None), "late"),
    (change_race("skipped", -1), "skipped"),
    (change_race("sha256", None), "sha256"),
    (change_race("commands", []), "commands"),
    (change_race("commands", "x" * 100000), "commands"),
    (change_race("commands", [[0, 0.5, 0, 0]]), "command"),
    (change_race("commands", [[1, 0.5, 0, 0, 0]]), "step"),
    (change_command(0, 3), "step"),
    (change_command(0, 4.5), "step"),
    (change_command(0, 14400, -1), "step"),
    (change_command(1, 1.01), "thrust"),
    (change_command(1, -0.01), "thrust"),
    (change_command(1, True), "thrust"),
    (change_command(2, 1e39), "rate"),
    (change_command(3, "0"), "rate"),
])
def test_bad_form(apply, word, result, tmp_path):
    apply(result)
    refused(result, tmp_path, word)


@pytest.mark.parametrize("text", [
    "", "[]", "null", "[" * 100000, '{"a": Infinity}', '{"a": -Infinity}', "9" * 10000,
    "\udcff",
])
def test_bad_text(text, tmp_path):
    path = tmp_path / "r.json"
    path.write_bytes(text.encode("utf-8", "surrogateescape"))
    code, out = run(path)
    assert code == 1 and out.startswith("not valid: ") and len(out) < 300


def test_too_large(tmp_path):
    refused(" " * 20_000_001, tmp_path, "20 MB")


def test_no_file(tmp_path):
    for path in tmp_path / "missing.json", tmp_path:
        code, out = run(path)
        assert code == 1 and out.startswith("not valid: ")


class Into:
    """The test pilot through the first `gates` gates, then at a wall."""

    def __init__(self, course, gates, wall):
        self.gates, self.pilot = gates, Pilot(course)
        before = course.gates[gates - 1].center if gates else course.start
        north, east, _ = wall.center - before
        target = Gate(wall.center, float(np.arctan2(east, north)))
        self.at_wall = Pilot(Course(course.start, course.start_yaw, (target,)))

    def step(self, obs, next_gate):
        if next_gate < self.gates:
            return self.pilot.step(obs, next_gate)
        return self.at_wall.step(obs, 0)


def test_races_into_a_wall(tmp_path):
    _, course = track_file.load("walls")
    # Whichever way in the track leaves open: the first that ends at a wall.
    way = next((gates, wall) for gates in range(len(course.gates)) for wall in course.walls
               if fly(course, 0, Into(course, gates, wall))["reason"] == "wall hit")
    races = [fly(course, seed, Into(course, *way)) for seed in range(10)]
    assert [race["reason"] for race in races] == ["wall hit"] * 10
    result = {"version": VERSION, "track": "walls", "team": "Test team",
              "seeds": list(range(10)), "races": races}
    assert verify(result, tmp_path) == (0, "valid")
    races[2]["reason"] = "gate hit"
    refused(result, tmp_path, "seed 2", "reason", "replay")
