import hashlib
import json
import os
import signal
import socket
import subprocess
import sys
import time

import pytest
from pymavlink.dialects.v20 import common as mavlink
from udp_client import free_port

from gate_race import VERSION, cli, server

TRACK = {
    "name": "drop",
    "start": [0.0, 0.0, -2.5],
    "start_yaw": 0.0,
    "gates": [{"center": [6.0, 0.0, -2.5], "yaw": 0.0}],
}
FIELDS = {"seed", "reason", "gates", "time", "late", "skipped", "commands", "sha256"}


def run(option):
    return subprocess.run(["gate-race", option], capture_output=True, text=True)


def test_version():
    result = run("--version")
    assert (result.returncode, result.stdout) == (0, VERSION + "\n")


def test_help():
    result = run("--help")
    assert result.returncode == 0
    assert "--version" in result.stdout


@pytest.fixture
def track(tmp_path):
    path = tmp_path / "drop.json"
    path.write_text(json.dumps(TRACK))
    return str(path)


def checksum(commands):
    return hashlib.sha256(json.dumps(commands, separators=(",", ":")).encode()).hexdigest()


@pytest.mark.parametrize("options, message", [
    ([], "--track"),
    (["--track", "missing.json"], "cannot read"),
    (["--track", "easy", "--out", "r.json"], "--team"),
    (["--track", "easy", "--team", "us"], "--out"),
    (["--track", "easy", "--team", "[us](x)", "--out", "r.json"], "team name"),
    (["--track", "easy", "--team", "a" * 41, "--out", "r.json"], "team name"),
    (["--track", "easy", "--team", "", "--out", "r.json"], "team name"),
    (["--track", "easy", "--team", "us", "--out", "nowhere/r.json"], "nowhere"),
    (["--track", "easy", "--team", "us", "--out", "."], "folder"),
    (["--track", "easy", "--seeds", "0"], "--seeds"),
    (["--track", "easy", "--tracks", "nowhere"], "nowhere"),
    (["--track", "easy", "--mavlink-port", "70000"], "--mavlink-port"),
    (["--track", "easy", "--vision-port", "0"], "--vision-port"),
    (["--track", "easy", "--host", "no.such.host.invalid"], "--host"),
])
def test_bad_option(options, message, tmp_path):
    result = subprocess.run(
        ["gate-race", "--no-view", *options], cwd=tmp_path, capture_output=True, text=True, timeout=30
    )
    assert result.returncode == 2
    assert message in result.stderr and "Traceback" not in result.stderr
    assert result.stdout == "" and not list(tmp_path.iterdir())


def start(track, out, seeds):
    """The command as a process of its own, and the socket of its client."""
    client = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    client.bind(("127.0.0.1", 0))
    client.settimeout(0.01)
    proc = subprocess.Popen(
        ["gate-race", "--no-view", "--track", track, "--seeds", str(seeds), "--team", "Team 1.a_b-c",
         "--out", str(out), "--mavlink-port", str(client.getsockname()[1]),
         "--vision-port", str(free_port())],
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, start_new_session=True,
    )
    return proc, client


def test_two_races_for_one_client(track, tmp_path):
    """The client lets the drone fall, and sends one late command to the first race."""
    out = tmp_path / "r.json"
    proc, client = start(track, out, 2)
    mav = mavlink.MAVLink(None, srcSystem=255, srcComponent=1)
    command = mav.set_attitude_target_encode(
        0, 1, 1, 128, [1, 0, 0, 0], 0.0, 0.0, 0.0, 0.0
    ).pack(mav)
    first, heard, commanded = {}, {}, set()  # by the server's address, one for each race
    newest, next_command = None, 0.0
    deadline = time.perf_counter() + 40
    try:
        while proc.poll() is None:
            assert time.perf_counter() < deadline, "the races did not end"
            try:
                address = client.recvfrom(2048)[1]
            except (TimeoutError, socket.timeout, ConnectionError):
                pass
            else:
                heard[address] = time.perf_counter()
                if address not in first:
                    first[address] = heard[address]
                    if newest:
                        client.sendto(command, newest)  # late, to the race before
                    newest = address
            now = time.perf_counter()
            if not newest or now < next_command:
                continue
            # The second race is left to stand longer than a fall takes.
            if now - first[newest] < (0.3 if len(first) == 1 else 1.2):
                continue
            if newest not in commanded:
                assert now - heard[newest] < 0.2, "the race started without a command"
                commanded.add(newest)
            next_command = now + 1 / 60
            client.sendto(command, newest)
        stdout, stderr = proc.communicate()
    finally:
        proc.kill()
        proc.wait()
        client.close()
    assert proc.returncode == 0, stderr
    one, two = first
    assert commanded == {one, two}
    assert first[two] - heard[one] >= 2.0

    result = json.loads(out.read_text())
    assert set(result) == {"version", "track", "team", "seeds", "races"}
    assert (result["version"], result["track"]) == (VERSION, "drop")
    assert (result["team"], result["seeds"]) == ("Team 1.a_b-c", [0, 1])
    for seed, race in enumerate(result["races"]):
        assert set(race) == FIELDS
        assert (race["seed"], race["reason"], race["gates"]) == (seed, "ground hit", 0)
        assert 0.5 < race["time"] < 1.2
        assert race["commands"][0] == [0, 0.0, 0.0, 0.0, 0.0]
        assert race["sha256"] == checksum(race["commands"])

    lines = stdout.splitlines()
    assert "127.0.0.1" in lines[0] and "waiting for the first command" in lines[0]
    races = [line for line in lines if line.startswith("race ")]
    assert len(races) == 2
    assert all(word in races[0] for word in ("ground hit", "0/1", "time", "late"))
    assert lines[-1] == "finished 0/2"


@pytest.mark.parametrize("late, skipped, warned", [
    (0.1, 0.1, []),
    (0.11, 0.0, ["result would be refused"]),
    (0.0, 0.11, ["images were skipped"]),
])
def test_warnings(late, skipped, warned, track, tmp_path, monkeypatch, capsys):
    def race(course, seed, host, mavlink_port, vision_port):
        return {"reason": "finished", "gates": 1, "time": 2.0, "late": late,
                "skipped": skipped, "commands": [[0, 0.5, 0.0, 0.0, 0.0]]}

    monkeypatch.setattr(server, "race", race)
    out = tmp_path / "r.json"
    monkeypatch.setattr(sys, "argv", [
        "gate-race", "--no-view", "--track", track, "--team", "us", "--out", str(out)])
    cli.main()
    lines = capsys.readouterr().out.splitlines()
    warnings = [line for line in lines if line.startswith("warning")]
    assert len(warnings) == len(warned)
    assert all(word in line for word, line in zip(warned, warnings))
    assert lines[-1] == "finished 1/1"
    stored = json.loads(out.read_text())["races"][0]
    assert (stored["late"], stored["skipped"]) == (late, skipped)


@pytest.mark.skipif(os.name != "posix", reason="sends SIGINT to a process group")
def test_ctrl_c(track, tmp_path):
    out = tmp_path / "r.json"
    proc, client = start(track, out, 2)
    client.settimeout(30)
    try:
        client.recvfrom(2048)  # the race is waiting
        os.killpg(proc.pid, signal.SIGINT)  # as a terminal does: the drawing processes too
        _, stderr = proc.communicate(timeout=30)
    finally:
        proc.kill()
        proc.wait()
        client.close()
    assert proc.returncode == 130
    assert stderr == "interrupted: no result written\n"
    assert not out.exists()
