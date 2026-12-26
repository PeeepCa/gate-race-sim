"""The example client and the simulator, both as programs."""

import ast
import json
import socket
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).parents[1]
CLIENT = ROOT / "examples" / "client.py"


def free_port():
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.bind(("", 0))
        return s.getsockname()[1]


def test_imports_nothing_of_ours():
    for node in ast.walk(ast.parse(CLIENT.read_text(encoding="utf-8"))):
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            names = [node.module] if isinstance(node, ast.ImportFrom) else [a.name for a in node.names]
            assert not any(name.startswith("gate_race") for name in names)


def test_finishes_practice_track(tmp_path):
    ports = ["--mavlink-port", str(free_port()), "--vision-port", str(free_port())]
    out = tmp_path / "result.json"
    client = subprocess.Popen([sys.executable, str(CLIENT), "--races", "10", *ports])
    try:
        subprocess.run(
            [sys.executable, "-c", "from gate_race.cli import main; main()",
             "--no-view", "--track", str(ROOT / "examples" / "practice.json"), "--seeds", "10",
             "--team", "test", "--out", str(out), *ports],
            check=True, timeout=400,
        )
        assert client.wait(timeout=30) == 0
    finally:
        client.kill()
        client.wait()
    reasons = [race["reason"] for race in json.loads(out.read_text(encoding="utf-8"))["races"]]
    print(f"finished {reasons.count('finished')}/10: {reasons}")
    assert reasons.count("finished") >= 9
