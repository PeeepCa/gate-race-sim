# Architecture

## Directory layout
```
gate_race/course.py    gates, walls, pass and hit checks
gate_race/types.py     shared types
gate_race/tracks/      our tracks (JSON); track_file.py reads them
gate_race/physics.py   RotorPy drone; sensors.py errors
gate_race/scenery.py   images; blocks.py dark; camera.py projects
gate_race/packets.py   image packets
gate_race/server.py    real-time race over UDP
gate_race/replay.py    flies recorded commands again
gate_race/verify.py    checks a result; table.py ranks
gate_race/view/        local web page, 3D
gate_race/cli.py       the command gate-race
examples/              client for other teams
results/               checked results and table
docs/GUIDE.md          interface guide
docs/PHYSICS.md        physics: sources, errors
```

## Core components
- Server: physics, images, telemetry, recording.
- View: watches; sends only start, restart, exit.
- Replay: gives the same race from its commands.

## Data flow
team's program -> commands -> server -> images, telemetry -> team's program

server -> state -> view; server -> result file -> replay -> verify -> table

## Constraints
- Python 3.10+, managed with `uv`; Linux, macOS, Windows.
- No competition names, assets or tracks; no pilot, detector or model.
- NED world, forward-right-down body, m, rad, s.
- Git 2.5+ (worktrees).
- Task IDs are `T<n>`; branches are `task/T<n>`; worktrees live in `../wt/<repo>/`.
- Task lines read `- [ ] T<n>: <task> | files: <paths> | verify: `<cmd>` -> <expected>`; `wt-done.sh` finds them by `T<n>:`.
- Git `user.name` and `user.email` must be set (`wt-done.sh` makes a merge commit).
- Tasks whose `files:` lists overlap never run in parallel.
- docs/TASKS.md is edited only on main.
- Implementers never edit verify commands or their tests unless the task says so.
