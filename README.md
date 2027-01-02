# gate-race-sim

A simulator for drones that race through gates by themselves. Your program gets camera images and motion data over the network (MAVLink 2 and JPEG over UDP) and sends back thrust and body rates. The drone flies with numbers [measured on real racing drones](docs/PHYSICS.md). You watch the flight in 3D in your browser, in four qualities and four locations: a meadow, an indoor hall, the night and a dark world of blocks. You can train on five tracks of different difficulty, one of them with solid walls, or on your own, race after race, and send your result to a public table.

![The view: the drone before a gate on the meadow](docs/view.jpg)

| indoor hall | night | blocks |
| --- | --- | --- |
| ![The drone in the hall, with lamps and glowing gates](docs/hall.jpg) | ![Glowing gates and floodlights at night](docs/night.jpg) | ![Outlined dark blocks, red gates with white marks and a blue line](docs/blocks.jpg) |

## Quick start

You need [uv](https://docs.astral.sh/uv/) and Git.

```
uv tool install --python 3.12 git+https://github.com/PeeepCa/gate-race-sim
git clone https://github.com/PeeepCa/gate-race-sim
cd gate-race-sim
gate-race --track examples/practice.json
uv run examples/client.py        # in a second terminal
```

A page opens. Press **Start**: the example drone flies through one gate. The example does **not** steer by the images; your gate finder goes there.

Everything you need to write your program is in the **[guide](docs/GUIDE.md)**.

## Commands

| command | what it does |
| --- | --- |
| `gate-race` | open the view, choose a track, fly |
| `gate-race --tracks FOLDER` | the same, with your own track files in the menu |
| `gate-race --track easy --no-view` | fly without the page |
| `gate-race --track easy --seeds 10 --team NAME --out FILE` | fly 10 races and write a result file |
| `gate-race view FILE` | watch a stored result |
| `gate-race verify FILE` | check a result file |
| `gate-race table FOLDER` | rank the result files of a folder |

## Results

The table of checked results is in [results/README.md](results/README.md). To add your team, see [send a result](docs/GUIDE.md#15-results).

Our own measurement with version 0.3.0: our camera autopilot (not included here), at 8 m/s, on a 4-core computer, 10 races per track. The races on unknown tracks are from 2026-12-27, the others from 2026-12-26, with an older autopilot. On every track it flew without knowing the course; on two tracks it also flew with the gate positions from the track file, as the team `autopilot-known-track`.

| track | finished, track unknown | mean time | finished, track known | mean time |
| --- | --- | --- | --- | --- |
| easy | 10 of 10 | 14.1 s | not flown | - |
| medium | 10 of 10 | 17.2 s | not flown | - |
| hard | 9 of 10 | 24.7 s | 10 of 10 | 20.2 s |
| hall | 9 of 10 | 16.0 s | 10 of 10 | 14.0 s |

The two failed races: on `hard` it hit a gate after 2 of 12 gates, in the hall the ground after 4 of 10.

## Present limits

- Tried by hand on Linux x86-64; on a MacBook Pro M2 only the view.
- macOS and Windows: checked automatically on GitHub: installation, a stored result and one race.
- High quality of the view is smooth on a MacBook Pro M2. A first version of ultra ran there at about 30 pictures a second; it has been made faster since, but not measured there again.
- The hall's walls and the masts are only drawn. The drone cannot hit them. It can hit the solid walls of a track.
- The example program flies only the one-gate practice track.
- The pilot's camera images are simple: gates before a patterned background.
- One drone in a race; you cannot fly by hand.
- The check of a result does not prove that the flight was by camera. See [what the check does not prove](docs/GUIDE.md#16-what-the-check-does-not-prove).

## Licence

[MIT](LICENSE). The view includes [three.js](gate_race/view/LICENSE.three) (MIT).
