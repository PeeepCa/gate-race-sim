# Decisions

One line per architecture decision, newest last, written by the architect on main:

`- D<n> (<date>): <decision> | why: <reason> | tasks: T<n>, ...`

"Assumption" marks a point nobody has confirmed yet.

- D1 (2026-12-25): an own repository, all of it under MIT | why: Josef chose it; the autopilot it was made for stays out of the shared code | tasks: T1
- D2 (2026-12-25): the copyright line names the GitHub account PeeepCa | why: confirmed by Josef | tasks: T1
- D3 (2026-12-25): the physics, sensor, image and course code starts as a copy from the source repository at the merge of its eighth batch, and the two go their own ways after that | why: other teams should not need that repository, and results must not change when it does | tasks: T2, T3
- D4 (2026-12-25): the simulator version is one constant and is raised with every change to physics, sensors, images, rules or our tracks | why: a result can be checked only by the version that made it; older entries stay in the table with their version | tasks: T1, T7
- D5 (2026-12-25): assumption: start and end as a client sees them. Telemetry and images flow while the drone stands still; the first command starts the race and its clock; at the end everything is silent for 3 s; the next race sends from a new port, with time and image number from zero | why: no new message is needed, and a late command cannot start the next race | tasks: T3, T6, T10
- D6 (2026-12-25): of several commands in one physics step only the last takes effect and is recorded, as applied after limiting thrust to 0 to 1 | why: the replay needs exactly what the physics got | tasks: T5
- D7 (2026-12-25): each race in a result file has a SHA-256 of its commands | why: one slightly changed command can give the same end and time, so replay alone cannot refuse it. The checksum finds changes, but is no proof against somebody who makes it new; the new commands must still give the stated time | tasks: T6, T7
- D8 (2026-12-25): the check compares end, gates and time exactly, not positions; the limit of 100 commands a second is in the guide but not enforced | why: computers may round differently. The lateness is only what the file says; the replay cannot prove it | tasks: T7, T13
- D9 (2026-12-25): assumption: a track file is `{"name", "start": [n, e, d], "start_yaw", "gates": [{"center": [n, e, d], "yaw"}]}` in m and rad; "below the ground" means the lower edge of the frame | why: these are the axes and units of the code | tasks: T4
- D10 (2026-12-25): the view is a local web page with three.js; it gets the state from a second process | why: a browser is on every computer and needs no installation; a separate process keeps the physics on time | tasks: T8, T9
- D11 (2026-12-25): the view listens on 127.0.0.1 only, refuses other Host headers, and its controls need a key made at each start | why: otherwise any web page open in the same browser could press the buttons | tasks: T8, T9
- D12 (2026-12-25): with the view, a race waits for Start and for the team's program; without it, the first command is enough | why: Josef asked for the control; automatic runs have nobody to press it | tasks: T9
- D13 (2026-12-25): assumption: the example finishes a practice track with one gate, not our three tracks, and does not steer by the images | why: finding gates needs a detector, which we do not give away | tasks: T10
- D14 (2026-12-25): our pilot flies the first entries with a script outside both repositories | why: the pilot must not come here, and its own repository stays unchanged | tasks: T11
- D15 (2026-12-25): team names are 1 to 40 letters, digits, spaces, dots, hyphens or underscores | why: names from strangers must not put links or images into our table | tasks: T6, T7
- D16 (2026-12-25): the replays on a public web page are not in this list | why: not needed for the first version; it can follow, now that the repository is public | tasks: none
- D17 (2026-12-25): images are drawn as in the source at the merge of its eighth batch: two processes draw beside the physics, an image goes out once it is 67 ms old and finished, and with 3 unfinished images the next one is skipped | why: the physics must never wait for a picture; a slow computer then sends fewer pictures | tasks: T3
- D18 (2026-12-25): a race line warns when more than 10% of the images were skipped, and the result file holds the share, but the check does not refuse it | why: fewer images only make the race harder, so nobody gains by it; the specification refuses lateness only | tasks: T6, T7
- D19 (2026-12-25): with the view the simulator sends nothing until Start is pressed; then telemetry flows and the first command starts the race as in D5, and the page says that it waits for the team's program. In a series Start is pressed once | why: a program that already flies while the drone is held still would lose its position estimate; and ten presses for ten races help nobody | tasks: T9
- D20 (2026-12-25): Exit in a race goes back to the menu and gives up the series, Exit in the menu ends the program; after a series the page stays open until then, the result file is written at once | why: the same as for stored results | tasks: T9
- D21 (2026-12-25): the GitHub check also flies one race with the example on each system, and passes when the race was run, finished or not | why: nobody here has tried Windows, and the guide says that it works; the test computers are too slow to promise a finish | tasks: T12
- D22 (2026-12-25): the drone's numbers come from public measurements of 5-inch racing drones: a fit to recorded flights of the "Race Against the Machine" dataset (CC BY 4.0), with moments and rotor lag from a published identification. RotorPy still computes the motion | why: Josef asked for physics closer to a real drone, from public data | tasks: T14
- D23 (2026-12-25): full thrust stays 4 times the weight, though the recorded drone reached more than 9 times; the messages stay the same | why: programs of other teams and the meaning of thrust 0.25 should not change; a published racing drone that beat human pilots has 4.1 | tasks: T14
- D24 (2026-12-25): the view gets three quality levels and stays on the local computer; the pilot's camera images do not change | why: Josef chose it; slower computers need a simple level | tasks: T15
