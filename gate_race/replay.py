"""Flies the recorded commands of a race again, without time, images or network."""

from gate_race import server
from gate_race.course import Tracker
from gate_race.physics import link
from gate_race.types import Command

PATH_STEPS = 4  # 30 a second


def replay(course, seed, commands, path=False):
    """End, gates and time of the race; with `path`, also the flight and the times of passes.

    `commands` are those of server.race. A path row is [time, n, e, d, qw, qx, qy, qz].
    """
    drone = link(seed, course)
    tracker = Tracker(course)
    command = reason = None
    used = 0
    obs = drone.observe()
    rows, passes = [], []

    def row():
        rows.append([obs.time, *obs.exact.position.tolist(), *obs.attitude.tolist()])

    row()
    while not reason:
        # The last command holds until the race ends.
        while used < len(commands) and commands[used][0] <= drone.steps:
            _, thrust, *rates = commands[used]
            command = Command(thrust, tuple(rates))
            used += 1
        before = obs.exact.position
        obs = drone.step(command)
        event = tracker.update(before, obs.exact.position)
        reason = server._end(event, tracker, obs.time, server.TIME_LIMIT)
        if event == "pass":
            passes.append(obs.time)
        if drone.steps % PATH_STEPS == 0 or reason:
            row()
    result = {"reason": reason, "gates": tracker.next_gate, "time": obs.time}
    if path:
        result.update(path=rows, passes=passes)
    return result
