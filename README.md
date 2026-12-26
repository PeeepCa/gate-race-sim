# gate-race-sim

A simulator for drones that race through gates by themselves. Your program gets camera images and motion data over the network (MAVLink 2 and JPEG over UDP) and sends back thrust and body rates. The drone flies with numbers [measured on real racing drones](docs/PHYSICS.md). You watch the flight in 3D in your browser, in low, medium or high quality. You can train on three tracks of different difficulty, and send your result to a public table.

![The view: the drone behind the next gate, with more gates ahead](docs/view.jpg)

## Quick start

You need [uv](https://docs.astral.sh/uv/) and Git.

```
uv tool install git+https://github.com/PeeepCa/gate-race-sim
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
| `gate-race --track easy --no-view` | fly without the page |
| `gate-race --track easy --seeds 10 --team NAME --out FILE` | fly 10 races and write a result file |
| `gate-race view FILE` | watch a stored result |
| `gate-race verify FILE` | check a result file |
| `gate-race table FOLDER` | rank the result files of a folder |

## Results

The table of checked results is in [results/README.md](results/README.md). To add your team, see [send a result](docs/GUIDE.md#15-results).

Our own measurement with version 0.2.0: our camera autopilot (not included here), at 8 m/s, on a 4-core computer, 10 races per track.

| track | finished | mean time of finished races |
| --- | --- | --- |
| easy | 10 of 10 | 13.3 s |
| medium | 10 of 10 | 16.7 s |
| hard | 0 of 10 | - |

On `hard` it passed 2 of 12 gates in every race. The likely reason: after a sharp turn, the third gate is at the edge of the camera's view or outside it. The track can be flown: a simple test pilot that knows its exact position finishes it.

## Present limits

- Tried by hand only on Linux x86-64.
- macOS and Windows: checked automatically on GitHub: installation, a stored result and one race; not tried by hand.
- The medium and high quality of the view were tried only without a graphics chip. We do not know their speed on real ones.
- The example program flies only the one-gate practice track.
- The pilot's camera images are simple: gates before a patterned background.
- One drone in a race; you cannot fly by hand.
- The check of a result does not prove that the flight was by camera. See [what the check does not prove](docs/GUIDE.md#16-what-the-check-does-not-prove).

## Licence

[MIT](LICENSE). The view includes [three.js](gate_race/view/LICENSE.three) (MIT).
