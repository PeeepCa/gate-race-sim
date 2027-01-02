# Guide

With this guide you can write a program that flies in `gate-race`. You do not need to read the code of the simulator. This guide describes version 0.3.0.

Contents: [Install](#1-install) · [First race](#2-first-race) · [The command](#3-the-command) · [Start and end](#4-how-a-race-starts-and-ends) · [Axes](#5-axes-and-units) · [Network](#6-network) · [Messages](#7-messages) · [Images](#8-images) · [Camera](#9-camera) · [Drone](#10-the-drone) · [Sensor errors](#11-sensor-errors) · [Gates and hits](#12-gates-passing-and-hits) · [Tracks](#13-tracks) · [The view](#14-the-view) · [Results](#15-results) · [What the check does not prove](#16-what-the-check-does-not-prove)

## 1. Install

Tried by hand: Linux x86-64, and the view on a MacBook Pro M2.

macOS and Windows: checked automatically on GitHub: installation, a stored result and one race. Nobody has tried Windows by hand.

You need [uv](https://docs.astral.sh/uv/) and [Git](https://git-scm.com/) on Linux, macOS or Windows. The simulator needs Python 3.10 to 3.14; the command below takes 3.12. With Python 3.15 the installation fails on Macs with Apple chips, because a needed package has no ready file for it yet.

```
uv tool install --python 3.12 git+https://github.com/PeeepCa/gate-race-sim
gate-race --version
```

If your terminal does not find `gate-race`, run `uv tool update-shell` and open a new terminal.

The example program is not part of the installed package. Get it with a clone:

```
git clone https://github.com/PeeepCa/gate-race-sim
cd gate-race-sim
```

In a clone you can also run the simulator without installing it: write `uv run gate-race` instead of `gate-race`.

## 2. First race

In the clone, in terminal 1:

```
gate-race --track examples/practice.json
```

In terminal 2, also in the clone:

```
uv run examples/client.py
```

A page opens in your browser. Press **Start**. The drone flies through one gate, 8 m ahead.

`examples/client.py` shows how to read the messages and images and how to send commands. It does **not** steer by the images. It knows the gate from the track file and estimates its position from the motion data. It cannot fly the longer tracks. Your gate finder goes into its function `see()`. `--races N` makes it wait for N races (default 1).

Without the page:

```
gate-race --track examples/practice.json --no-view
```

## 3. The command

| command | what it does |
| --- | --- |
| `gate-race` | open the view; choose a track there; fly |
| `gate-race --track easy` | the same, with a track already chosen |
| `gate-race --track easy --no-view` | fly without the page |
| `gate-race --track easy --seeds 10 --team NAME --out FILE` | fly 10 races and write a result file |
| `gate-race view FILE` | watch a stored result |
| `gate-race verify FILE` | check a result file |
| `gate-race table FOLDER` | rank the result files of a folder into `FOLDER/README.md` |
| `gate-race --version`, `gate-race --help` | version, help |

| option | default | meaning |
| --- | --- | --- |
| `--track T` | none | `easy`, `medium`, `hard`, `hall`, `walls` or the path of a track file; needed with `--no-view` |
| `--tracks FOLDER` | none | put every track file (`*.json`) of this folder into the menu |
| `--seeds N` | 1 | fly seeds 0 to N-1, one race each |
| `--team NAME` | none | 1 to 40 letters, digits, spaces, dots, hyphens or underscores; only together with `--out` |
| `--out FILE` | none | write the result file; the folder must exist |
| `--host H` | `127.0.0.1` | the computer where your program listens |
| `--mavlink-port P` | 14550 | your program's MAVLink port |
| `--vision-port P` | 5600 | your program's image port |
| `--no-view` | off | no page |
| `--no-browser` | off | only print the address of the page (also for `view`) |

Exit codes: 0 all races were run (finished or not); 2 bad option or track; 130 stopped with Ctrl-C (no result is written). `verify` returns 0 for `valid` and 1 for `not valid`.

Each race prints one line: the end, gates passed, time, and how late the simulator ran. Then comes `finished X/N`.

## 4. How a race starts and ends

1. The simulator prepares the race. This takes some seconds. Then it sends telemetry and images. The drone stands still at the start, level, with its nose at the start yaw.
2. **Your first valid command starts the race** and its clock. You can stand and listen as long as you like before it.
3. The race ends with one of: `finished` (all gates passed), `gate hit`, `wall hit`, `ground hit`, `time limit` (120 s after the first command).
4. The simulator then sends nothing for at least 3 s. **Treat more than 1 s of silence as the end of the race.** Reset your program's state.
5. The next race (next seed) starts to send. It comes from a new UDP port, and its time and image numbers start again from zero. So answer to the address of the newest packet.

There is no start, stop or result message.

**With the view** (the default), the simulator sends nothing until you press **Start**. Then steps 1 to 5 follow. In a series you press Start only once.

**Without the view** (`--no-view`), the simulator starts to send by itself. After the last race the program ends.

The simulator runs in real time. It does not wait for your program.

## 5. Axes and units

Units are metres, seconds and radians.

- **World: NED.** x = north, y = east, z = **down**. A height of 2 m is z = -2. The ground is z = 0.
- **Body: forward, right, down.**
- **Yaw** 0 = north; positive turns to the east (clockwise seen from above).
- Positive **roll rate**: the right side goes down. Positive **pitch rate**: the nose goes up. Positive **yaw rate**: the nose turns right.
- Attitude angles are applied in this order: yaw, then pitch, then roll.
- Thrust acts upwards in the body (along body -z).

## 6. Network

UDP with MAVLink 2 (`common` messages). `pymavlink` can do this.

| what | from | to |
| --- | --- | --- |
| telemetry | simulator, a new port in each race | your computer, port 14550 |
| images | simulator, another port | your computer, port 5600 |
| commands | your program | the address and port that the telemetry came **from** |

Your program listens on 14550 and 5600. The simulator uses system id 1 and component id 1. Make your image receive buffer large (the example uses 4 MB).

If another program on your computer already uses port 14550 (for example a ground station), use `--mavlink-port`.

## 7. Messages

The simulator sends three messages. It sends **no position and no velocity**.

### HEARTBEAT (simulator to you, 4 times a second)

| field | value |
| --- | --- |
| `type` | 2 (quadrotor) |
| `autopilot` | 0 (generic) |
| `base_mode`, `custom_mode`, `system_status` | 0 |

You do not need to send a heartbeat. The simulator ignores it.

### ATTITUDE (simulator to you, 120 Hz)

| field | unit | meaning |
| --- | --- | --- |
| `time_boot_ms` | ms | telemetry time |
| `roll`, `pitch`, `yaw` | rad | attitude, with a constant error |
| `rollspeed`, `pitchspeed`, `yawspeed` | rad/s | body rates; the same values as the gyro in `HIGHRES_IMU` |

### HIGHRES_IMU (simulator to you, 120 Hz)

| field | unit | meaning |
| --- | --- | --- |
| `time_usec` | µs | telemetry time |
| `xacc`, `yacc`, `zacc` | m/s² | accelerometer: forward, right, down |
| `xgyro`, `ygyro`, `zgyro` | rad/s | gyro: roll, pitch, yaw rate |
| `fields_updated` | | 63: only accelerometer and gyro |
| all other fields | | 0; do not use them |

The accelerometer measures acceleration **without gravity**. At rest and level it reads about (0, 0, -9.81). Your acceleration in the world is: rotate the reading from body to world, then add (0, 0, +9.81).

**Telemetry time** starts at zero when the simulator starts to send in a race, not at your first command. Images use the same clock. The race time in a result starts at your first command.

### SET_ATTITUDE_TARGET (you to the simulator)

| field | unit | value |
| --- | --- | --- |
| `type_mask` | | **must be 128** (use body rates and thrust, ignore the quaternion) |
| `body_roll_rate` | rad/s | wanted roll rate |
| `body_pitch_rate` | rad/s | wanted pitch rate |
| `body_yaw_rate` | rad/s | wanted yaw rate |
| `thrust` | 0 to 1 | wanted thrust; values outside are limited to 0 and 1 |
| `q` | | ignored; send (1, 0, 0, 0) |
| `time_boot_ms`, `target_system`, `target_component` | | ignored; you can send telemetry time, 1, 1 |

A message with another `type_mask`, or with a value that is not finite, is dropped without a message.

**Rate:** send below 100 Hz (the example uses 60 Hz). The simulator does not enforce this limit, but it is a rule. A command holds until the next one. There is no timeout. If several commands arrive in one physics step (1/120 s), only the newest is used.

A minimal program that hovers roughly (it does not handle images):

```python
import socket
from pymavlink.dialects.v20 import common as mavlink

sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
sock.bind(("0.0.0.0", 14550))
address = None

class Out:
    def write(self, data):
        sock.sendto(data, address)

mav = mavlink.MAVLink(Out(), srcSystem=255, srcComponent=190)
mav.robust_parsing = True
sent = 0.0
while True:
    data, address = sock.recvfrom(2048)
    for message in mav.parse_buffer(data) or ():
        if message.get_type() == "HIGHRES_IMU" and abs(message.time_usec / 1e6 - sent) >= 0.016:
            sent = message.time_usec / 1e6
            mav.set_attitude_target_send(message.time_usec // 1000, 1, 1, 128,
                                         [1, 0, 0, 0], 0.0, 0.0, 0.0, 0.25)
```

## 8. Images

Each image is a colour JPEG, cut into UDP packets. Each packet is a header of 24 bytes and then up to 1400 bytes of the JPEG.

The header is little-endian, Python format `<IHHIIQ`:

| field | type | meaning |
| --- | --- | --- |
| `frame_id` | uint32 | image number, from 0 in each race |
| `chunk_id` | uint16 | packet number in this image, from 0 |
| `total_chunks` | uint16 | number of packets of this image |
| `jpeg_size` | uint32 | bytes of the whole JPEG |
| `payload_size` | uint32 | bytes of JPEG in this packet |
| `sim_time_ns` | uint64 | telemetry time when the image was taken, in ns |

Join the parts in the order of `chunk_id`. UDP can lose packets: drop an image that is not complete when a newer one is complete.

```python
import struct
import cv2
import numpy as np

HEADER = struct.Struct("<IHHIIQ")
frames = {}

def add(packet):
    number, chunk, total, _, _, time_ns = HEADER.unpack_from(packet)
    parts = frames.setdefault(number, {})
    parts[chunk] = packet[HEADER.size:]
    if len(parts) < total:
        return None
    for old in [n for n in frames if n < number]:
        del frames[old]
    jpeg = b"".join(frames.pop(number)[i] for i in range(total))
    return cv2.imdecode(np.frombuffer(jpeg, np.uint8), cv2.IMREAD_COLOR), time_ns / 1e9
```

Call `frames.clear()` at the start of a new race.

## 9. Camera

| value | |
| --- | --- |
| size | 640 x 360 pixels |
| focal length | 320 pixels, the same in x and y |
| centre of the image | (320, 180) |
| field of view | 90° horizontal, about 58.7° vertical |
| tilt | 20° **up** from the body's forward axis |
| position | at the centre of the drone |
| lens distortion | none |
| rate | 30 images a second |
| delay | at least 67 ms (8 physics steps) from `sim_time_ns` to sending |
| exposure | 10 ms (motion blur when the drone turns) |

**Projection.** For a point b = (forward, right, down) in body axes, measured from the drone:

```
s, c = sin(20°), cos(20°)
x = right
y = s * forward + c * down
z = c * forward - s * down      (depth; visible only if z > 0)
u = 320 * x / z + 320
v = 320 * y / z + 180
```

**Skipped images.** On a slow computer the simulator skips images, so that the physics stays on time. When 3 images are not yet finished, the next one is not drawn. `frame_id` has no hole for a skipped image; you see it as a longer step in `sim_time_ns`. There is no limit on how many can be skipped. If more than 10% are skipped, the race prints a warning and the result file stores the share. The check still accepts the result. Do not expect an image every 33 ms.

**What the images show.** Square gate frames in front of a patterned background (squares or a mosaic) that stays fixed in the world. The seed chooses the background and one of five gate colours (with a small random change). All gates of the track are drawn; the next gate is not marked. The walls of a track are grey boxes with outlined faces; they cover what is behind them. There is no ground, shadow or drone body. To each image the simulator adds brightness changes (factor 0.4 to 1.4), noise, JPEG artefacts and, in about half of the images, a short line blur (up to 7 pixels).

A track file with `"images": "blocks"` gets another look: dark outlined blocks as background, red gates, and a see-through blue line, 1.4 m wide, from gate to gate through the lower part of each opening. The line shows the way where the gates alone do not, for example when a gate must be flown from its far side. Our own tracks do not use it.

**One second without gates.** In each race there is one period of 1.0 s in which **no gate is in the images**. It starts between 3 and 20 s after your first command. The seed sets the time. Your program must survive it. The gates are still there and you can still hit them.

## 10. The drone

A 5-inch racing drone of 0.87 kg, simulated with [RotorPy](https://github.com/spencerfolk/rotorpy) at 120 steps a second. Its numbers come from public measurements of real racing drones; [PHYSICS.md](PHYSICS.md) shows how near it is to real flights. There is no wind.

**Thrust scale.** Thrust is linear: `thrust` x maximum thrust. Full thrust (1.0) is **4 times the weight** of the nominal drone, about 39 m/s². So about **0.25 holds the drone** in the air.

**Each seed changes mass, thrust and drag**, each by its own random factor between 0.9 and 1.1 (up to 10%). So full thrust gives about 32 to 48 m/s², and the hover value is between about 0.20 and 0.31. Your program should learn it in flight (see the example).

**Delay.** A command reaches the flight controller one physics step (8 ms) after it arrives. The rotors then need time: thrust follows with a lag of 0.04 s. A wanted roll or pitch rate is reached after about 0.05 s, a yaw rate after about 0.12 s.

**Battery.** The voltage falls while the rotors work hard, and full thrust falls with it. At full thrust it goes from 4.0 to 3.7 times the weight in 0.1 s, and to 3.5 after 10 s. Below the limit, the same `thrust` value gives the same thrust, whatever the voltage is. The simulator sends no battery value.

**Drag** grows with speed and with rotor speed. When the drone climbs fast, it loses thrust. When it flies fast and level, it gains some.

## 11. Sensor errors

All random values follow from the seed.

| error | size |
| --- | --- |
| accelerometer constant error | per axis, uniform in ±0.2 m/s², the same for the whole race |
| accelerometer noise | per axis, normal, standard deviation 0.3 m/s² |
| wrong accelerometer samples | 1% of the messages. Half of these: all three axes random in ±150 m/s². Half: all three are NaN |
| gyro constant error | per axis, uniform in ±0.01 rad/s |
| gyro noise | per axis, normal, standard deviation 0.02 rad/s |
| attitude error | constant in one race: a small rotation in world axes, each axis uniform in ±0.5°; no noise |
| image delay | at least 67 ms |
| motion blur | exposure 10 ms, and the random line blur of section 9 |
| images without gates | 1.0 s in each race |

The gyro errors are in `HIGHRES_IMU` and in the rates of `ATTITUDE`. Telemetry has no added delay.

**Check every accelerometer sample.** A NaN or wild value must not get into your estimate.

## 12. Gates, passing and hits

| value | size |
| --- | --- |
| opening | 1.5 x 1.5 m |
| outer frame | 2.7 x 2.7 m |
| depth of the frame | 0.26 m |
| drone radius | 0.215 m |

- **Gate hit:** the drone's centre comes within 0.215 m of the frame of **any** gate. So the centre has about 0.53 m of free room to each side of the middle of the opening.
- **Wall hit:** the drone's centre comes within 0.215 m of a solid wall of the track.
- **Ground hit:** the drone's centre comes within 0.215 m of the ground.
- **Passing:** the centre crosses the plane of the **next** gate, inside the opening, in the direction of the gate's yaw.
- Flying through a gate out of order, or backwards, does not count and is not punished. If you miss the next gate, you can turn back.
- The race is finished when the last gate is passed.

## 13. Tracks

| track | gates | turns between gates | highest gate centre |
| --- | --- | --- | --- |
| `easy` | 8 | up to 30° | 2.6 m |
| `medium` | 10 | up to 60° | 3.6 m |
| `hard` | 12 | up to 90° | 4.8 m |
| `hall` | 10 | up to 70° | 3.6 m |
| `walls` | 8 | up to 50° | 2.8 m |

`hall` is a small indoor course: about 27 x 22 m, the gates about 8 m apart, almost always one turn after the other.

`walls` has six solid walls beside the course. Touching one ends the race.

The files are public, in [gate_race/tracks](../gate_race/tracks).

A track is a JSON file:

```json
{
  "name": "mine",
  "start": [0.0, 0.0, -1.5],
  "start_yaw": 0.0,
  "gates": [
    {"center": [8.0, 0.0, -1.7], "yaw": 0.0},
    {"center": [16.0, 3.0, -2.5], "yaw": 0.6}
  ]
}
```

| field | meaning |
| --- | --- |
| `name` | text |
| `start` | start position [north, east, down] in m; higher than 0.215 m |
| `start_yaw` | rad |
| `gates` | at least one, in flying order |
| `center` | middle of the opening [north, east, down] in m |
| `yaw` | the direction in which the gate is flown through, rad |
| `walls` | may be left out: a list of at most 100 solid boxes, each with `center`, `yaw` and `size` |
| `location` | may be left out: where the view shows the track, `meadow`, `hall`, `night` or `blocks` |
| `images` | may be left out: how your program's images look, `plain` or `blocks` ([section 8](#8-images)) |

All numbers must be finite. The lower edge of a gate must not be below the ground (centre at least 1.35 m high). Two gate centres must be at least 4 m apart; only a gate straight above another one may be nearer, 2.7 m.

A wall in `walls` is a box:

```json
"walls": [{"center": [4.8, -2.5, -1.75], "yaw": 0.0, "size": [3.0, 0.3, 3.5]}]
```

`center` is its middle [north, east, down] in m, `yaw` its heading in rad, and `size` is [length along the heading, width across it, height], each from 0.05 to 50 m. A wall must not touch a gate or the drone at the start. Walls should not cross each other, because the images then show one of them wholly in front; and many walls slow the drawing, so images may be skipped.

A bad file is refused with one line that names the fault.

```
gate-race --track mine.json
gate-race --tracks FOLDER       # every track file of a folder, to choose in the menu
```

Results on your own track cannot be checked or ranked.

## 14. The view

The view is a page in your browser. It works only on the computer that runs the simulator. It only watches: nothing from it reaches your program.

The page draws its own picture (ground, trees, a hall, gate posts). Your program never gets this picture; it gets the simple images of section 8, also when you choose the on-board camera.

It shows the drone, the gates, the time, the gates passed and the speed. There are three cameras: behind the drone, on board and free (drag to turn, wheel to zoom).

**Quality.** The view starts with medium quality, or with low if the browser has no graphics chip to use. Your browser keeps your choice.

| quality | what you see | for |
| --- | --- | --- |
| low | simple trees, plain grass, one pixel per point | slow computers |
| medium | grass, leafy trees, clouds | most laptops |
| high | more grass, finer leaves and shadows, full resolution, reflections on the floor of the hall | a good graphics chip |
| ultra | as high at 1.5 times the page's resolution, with darker corners, glowing lights and motion blur, as from a film camera | a strong graphics chip |

**Location.** The surroundings: `meadow`, `hall` (indoors), `night` (floodlights and glowing gates) or `blocks` (a nearly black world of outlined grey blocks, red gates with white marks and a see-through blue line through them). Each track opens in its own location: `hall` in the hall, your own in the `location` of its file, the others on the meadow. Every track can be watched in every location. The surroundings are only drawn: the drone cannot hit the hall or a mast, and the images for your program stay the same (only the field `images` of a track file changes those). The solid walls of a track (field `walls`) are shown in every location and quality; those the drone can hit.

If you did not choose, and a race runs below 25 pictures a second for 4 s, the view changes to low by itself. The quality changes nothing in the race or in the images that your program gets. But a computer that is too busy can make the simulator late: then take a lower quality or `--no-view`.

**Races.** The menu has four lists: track, location, quality and races. With more than 1 race the same track is flown again and again, up to 100 times, each time with other sensor errors (seed 0, 1, 2 and so on). Between two races there are at least 3 s of silence. So your program can remember the gates from one race and use them in the next. With `--out` the number is fixed by `--seeds`.

**Running race** (`gate-race`):

| button | key | effect |
| --- | --- | --- |
| choose a track (menu) | 1 to 9 | the first nine of the list: our five, then your own from `--track` and `--tracks` |
| Start (menu) | Enter | start the race or the series |
| Restart | R | without `--out`: fly this race again. With `--out`: begin again at race 1. After a series: fly all again |
| Camera | C | change the camera |
| Quality (menu and race) | G | change between low, medium, high and ultra |
| Location (menu and race) | L | change between meadow, hall, night and blocks |
| Exit (in a race) | Esc | back to the menu; the series is given up |
| Exit (in the menu) | Q | end the program |

After a series the result is written at once, and the page stays open until you end it. A restart makes a silence of at least 3 s, so your program sees a race end. If you close the page, the race goes on.

**Stored result** (`gate-race view FILE`): choose a race (keys 1 to 9, and 0 for race 10), then Start or Pause (Space), Restart (R), Camera (C), Quality (G), Location (L), Exit (Esc). Q ends the program. It flies the recorded commands again, so the file should be from your version of the simulator.

## 15. Results

A ranked result is **10 races, seeds 0 to 9, on `easy`, `medium`, `hard`, `hall` or `walls`**.

```
gate-race --track easy --seeds 10 --team myteam --out myteam-easy.json
gate-race verify myteam-easy.json
```

Your program must handle 10 races one after the other (see section 4).

The result file is JSON: simulator version, track, team, seeds, and for each race the end, gates, time, lateness, share of skipped images, every command with its physics step, and a checksum of the commands. It does not contain your program.

`verify` flies the commands again, without images or network. It prints `valid`, or `not valid:` and the reason. A result is refused if:

- the end, gates or time of a race differ from the replay;
- the checksum does not match the commands;
- the simulator version is not the same as yours;
- it does not have seeds 0 to 9, or the track is not one of the five;
- the simulator ran more than **0.1 s late** in any race (close other programs and try again);
- the file has a wrong form or is larger than 20 MB.

**Ranking**, for each track: first by the number of finished races (more is better), then by the average time of the finished races (less is better). Equal values get the same rank.

**Send a result:**

1. Fork https://github.com/PeeepCa/gate-race-sim.
2. Add your file as `results/<team>-<track>.json`, for example `results/myteam-easy.json`. In the file name use only letters, digits, dots, hyphens and underscores (no spaces).
3. Open a pull request.

The maintainer checks the file and merges it. Your team name and your commands are then public.

## 16. What the check does not prove

`verify` proves only that the recorded commands give the stated end, gates and time on that track and seed. It does **not** prove:

- that your program used the camera. The tracks, the seeds and the simulator are public. A program can know the gate positions, or the exact position;
- that the commands were found in real time or through the network. A replay gives the same result each time, so commands can be improved offline;
- that the simulator was not changed on your computer;
- how late the simulator ran or how many images were skipped. These are only numbers written in the file;
- that the commands came below 100 Hz;
- how many tries you needed. You can fly many series and send the best one;
- who you are. The team name is free text.

The checksum finds accidental or simple changes. It does not stop somebody who calculates a new one.
