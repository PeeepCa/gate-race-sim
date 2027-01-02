"""Checks a result file, which comes from a stranger (D4, D7, D8)."""

import hashlib
import json
import multiprocessing
import os
import re
import reprlib
import sys
from concurrent.futures import ProcessPoolExecutor

from gate_race import VERSION, track_file
from gate_race.physics import DT
from gate_race.replay import replay
from gate_race.server import TIME_LIMIT

MAX_BYTES = 20_000_000
RACES = 10
TEAM = r"[A-Za-z0-9 ._-]{1,40}"  # D15
REASONS = ("finished", "gate hit", "wall hit", "ground hit", "time limit")
MAX_LATE = 0.1  # s
MAX_RATE = 3.4028235e38  # the largest float32, which is what a command arrives as
FIELDS = {"version", "track", "team", "seeds", "races"}
RACE_FIELDS = {"seed", "reason", "gates", "time", "late", "skipped", "commands", "sha256"}


def checksum(commands):
    """SHA-256 of one race's commands in a result file (D7)."""
    return hashlib.sha256(json.dumps(commands, separators=(",", ":")).encode()).hexdigest()


def safe(value):
    """A value from a stranger, fit to print: escaped, shortened, ASCII."""
    return reprlib.repr(value).encode("ascii", "backslashreplace").decode()


def _require(true, fault):
    if not true:
        raise ValueError(fault)


def _number(value, low, high):
    # Not a boolean or a string; NaN fails both comparisons.
    return type(value) in (int, float) and low <= value <= high


def _refuse(word):
    raise ValueError(f"{word} is not allowed")


def _check_commands(commands, where):
    _require(isinstance(commands, list) and commands, f"{where}commands must be a list, not empty")
    before = -1
    for command in commands:
        _require(isinstance(command, list) and len(command) == 5,
                 f"{where}a command must be 5 values")
        step, thrust, *rates = command
        # The replay has no command before step 0, so the first one must be there.
        _require(type(step) is int and before < step < round(TIME_LIMIT / DT)
                 and (before >= 0 or step == 0),
                 f"{where}bad step {safe(step)}: steps rise from 0 and end before the time limit")
        _require(_number(thrust, 0, 1), f"{where}thrust must be from 0 to 1, not {safe(thrust)}")
        _require(all(_number(rate, -MAX_RATE, MAX_RATE) for rate in rates),
                 f"{where}a body rate is not a number in range")
        before = step


def _check_race(race, seed):
    where = f"seed {seed}: "
    _require(isinstance(race, dict) and set(race) == RACE_FIELDS, f"{where}wrong fields")
    _require(type(race["seed"]) is int and race["seed"] == seed,
             f"{where}the races must be seeds 0 to {RACES - 1} in order")
    _require(race["reason"] in REASONS, f"{where}unknown reason {safe(race['reason'])}")
    _require(type(race["gates"]) is int and 0 <= race["gates"] <= 1000, f"{where}bad gates")
    _require(_number(race["time"], 0, TIME_LIMIT + DT), f"{where}bad time")
    _require(_number(race["late"], 0, sys.float_info.max), f"{where}bad late")
    _require(_number(race["skipped"], 0, 1), f"{where}bad skipped")
    _require(isinstance(race["sha256"], str), f"{where}bad sha256")
    _check_commands(race["commands"], where)


def load(path):
    """The result in the file, its form checked; raise ValueError with one line if bad."""
    try:
        _require(path.is_file(), "there is no such file")
        with path.open("rb") as file:
            data = file.read(MAX_BYTES + 1)
    except OSError as error:
        raise ValueError(f"cannot read: {error.strerror}") from None
    _require(len(data) <= MAX_BYTES, "the file is larger than 20 MB")
    try:
        result = json.loads(data.decode("utf-8"), parse_constant=_refuse)
    except RecursionError:
        raise ValueError("not JSON: nested too deeply") from None
    except ValueError as error:
        raise ValueError(f"not JSON: {error}") from None

    _require(isinstance(result, dict) and set(result) == FIELDS, "wrong fields")
    version, track, team = result["version"], result["track"], result["team"]
    _require(isinstance(version, str) and re.fullmatch(r"\d{1,4}(\.\d{1,4}){0,3}", version),
             f"bad version {safe(version)}")
    _require(track in track_file.NAMES, f"unknown track {safe(track)}")
    _require(isinstance(team, str) and re.fullmatch(TEAM, team), f"bad team name {safe(team)}")
    seeds, races = result["seeds"], result["races"]
    # By type too: false and true are equal to 0 and 1.
    _require(seeds == list(range(RACES)) and all(type(seed) is int for seed in seeds),
             f"seeds must be 0 to {RACES - 1}")
    _require(isinstance(races, list) and len(races) == RACES, f"there must be {RACES} races")
    for seed, race in enumerate(races):
        _check_race(race, seed)
    return result


def _replay_all(track, races):
    """Raise ValueError if the commands of a race do not give its end, gates and time."""
    _, course = track_file.load(track)
    workers = min(RACES, os.cpu_count() or 1)
    with ProcessPoolExecutor(workers, multiprocessing.get_context("spawn")) as pool:
        replays = [pool.submit(replay, course, race["seed"], race["commands"]) for race in races]
        for race, done in zip(races, replays):
            where = f"seed {race['seed']}: "
            try:
                again = done.result()
            except Exception as error:  # whatever strange commands do to the physics
                raise ValueError(f"{where}the replay failed: {type(error).__name__}") from None
            for key, value in again.items():
                _require(race[key] == value,
                         f"{where}{key}: the file says {safe(race[key])}, "
                         f"the replay gives {safe(value)}")


def verify(path):
    """Print `valid` or `not valid: <reason>`; return the exit code."""
    try:
        result = load(path)
        _require(result["version"] == VERSION,
                 f"version {safe(result['version'])}, this is {VERSION}")
        for race in result["races"]:
            _require(race["late"] <= MAX_LATE,
                     f"seed {race['seed']}: the simulator ran {race['late']:.3g} s late")
        for race in result["races"]:
            _require(checksum(race["commands"]) == race["sha256"],
                     f"seed {race['seed']}: checksum does not match the commands")
        _replay_all(result["track"], result["races"])
    except ValueError as error:
        print(f"not valid: {error}")
        return 1
    print("valid")
    return 0
