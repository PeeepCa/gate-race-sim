import json
import subprocess

import pytest


def entry(team, times, track="easy", version="0.1.0"):
    """A result file of 10 races, of which those with a time finished."""
    races = []
    for seed in range(10):
        finished = seed < len(times)
        races.append({
            "seed": seed, "reason": "finished" if finished else "gate hit",
            "gates": 8 if finished else 1, "time": times[seed] if finished else 3.0,
            "late": 0.0, "skipped": 0.0, "commands": [[0, 0.5, 0.0, 0.0, 0.0]], "sha256": "",
        })
    return {"version": version, "track": track, "team": team, "seeds": list(range(10)),
            "races": races}


def run(folder):
    done = subprocess.run(["gate-race", "table", str(folder)], capture_output=True,
                          text=True, timeout=60)
    assert "Traceback" not in done.stderr, done.stderr
    return done


def table(folder, **files):
    for name, data in files.items():
        (folder / f"{name}.json").write_text(json.dumps(data))
    done = run(folder)
    assert done.returncode == 0, done.stdout + done.stderr
    return (folder / "README.md").read_text(encoding="utf-8")


def rows(page, track):
    part = page.split(f"## {track}\n")[1].split("\n## ")[0]
    lines = [line for line in part.splitlines() if line.startswith("|")]
    return [[cell.strip() for cell in line.strip("|").split("|")] for line in lines[2:]]


def test_order(tmp_path):
    files = {
        "a": entry("slow", [30.0] * 9),
        "b": entry("few", [10.0] * 8),
        "c": entry("www.x.com _y_", [20.0, 22.0] * 4 + [21.0]),
        "d": entry("other", [12.0] * 10, track="hard", version="0.0.9"),
    }
    page = table(tmp_path, **files)
    assert page.index("## easy") < page.index("## medium") < page.index("## hard") < page.index("## hall")
    assert "camera" in page.split("## easy")[0]
    assert rows(page, "easy") == [
        ["1", "`www.x.com _y_`", "9", "21.000", "0.1.0", "[`c.json`](c.json)"],
        ["2", "`slow`", "9", "30.000", "0.1.0", "[`a.json`](a.json)"],
        ["3", "`few`", "8", "10.000", "0.1.0", "[`b.json`](b.json)"],
    ]
    assert rows(page, "medium") == []
    assert rows(page, "hard") == [
        ["1", "`other`", "10", "12.000", "0.0.9", "[`d.json`](d.json)"]]
    assert table(tmp_path) == page


def test_equal_ranks_and_no_finished_race(tmp_path):
    page = table(tmp_path, a=entry("b team", [20.0] * 9), b=entry("a team", [20.0] * 9),
                 c=entry("c team", [25.0] * 9), d=entry("d team", []), e=entry("a none", []))
    assert [(row[0], row[1], row[3]) for row in rows(page, "easy")] == [
        ("1", "`a team`", "20.000"), ("1", "`b team`", "20.000"), ("3", "`c team`", "25.000"),
        ("4", "`a none`", "-"), ("4", "`d team`", "-"),
    ]


def test_empty_folder(tmp_path):
    page = table(tmp_path)
    assert all(rows(page, track) == [] for track in ("easy", "medium", "hard", "hall"))


@pytest.mark.parametrize("name, text", [
    ("bad.json", "not json"),
    ("bad.json", json.dumps(entry("[x](y)", [1.0]))),
    ("bad.json", json.dumps(entry("us", [1.0], version="<img>"))),
    ("bad.json", json.dumps(entry("us", [1.0], track="other"))),
    ("a b](x).json", json.dumps(entry("us", [1.0]))),
])
def test_refused_file(name, text, tmp_path):
    (tmp_path / name).write_text(text)
    done = run(tmp_path)
    assert done.returncode == 1
    assert name in done.stdout and len(done.stdout.splitlines()) == 1
    assert not (tmp_path / "README.md").exists()


def test_no_folder(tmp_path):
    assert run(tmp_path / "missing").returncode == 1
