import argparse
import json
import multiprocessing
import re
import signal
import socket
import sys
import webbrowser
from pathlib import Path

from gate_race import VERSION, server, track_file
from gate_race.table import table
from gate_race.verify import TEAM, checksum, verify
from gate_race.view import Live, view

# Ctrl-C reaches the drawing processes too; they import this module, and only the server
# is to answer, or each of them prints a traceback.
if multiprocessing.current_process().name != "MainProcess":
    signal.signal(signal.SIGINT, signal.SIG_IGN)


def main():
    for name, run, what in ("verify", verify, "FILE"), ("table", table, "FOLDER"):
        if sys.argv[1:2] == [name]:
            parser = argparse.ArgumentParser(prog=f"gate-race {name}", description=run.__doc__)
            parser.add_argument("path", type=Path, metavar=what)
            sys.exit(run(parser.parse_args(sys.argv[2:]).path))
    if sys.argv[1:2] == ["view"]:
        parser = argparse.ArgumentParser(prog="gate-race view", description=view.__doc__)
        parser.add_argument("path", type=Path, metavar="FILE")
        parser.add_argument("--no-browser", action="store_true", help="only print the address")
        args = parser.parse_args(sys.argv[2:])
        sys.exit(view(args.path, not args.no_browser))
    parser = argparse.ArgumentParser(prog="gate-race", description="A small drone gate-race simulator.",
                                     epilog="also: gate-race verify FILE, gate-race table FOLDER, "
                                            "gate-race view FILE")
    parser.add_argument("--version", action="version", version=VERSION)
    parser.add_argument("--track", help="easy, medium, hard, hall, walls or a track file")
    parser.add_argument("--tracks", type=Path, metavar="FOLDER",
                        help="offer the track files of a folder in the menu too")
    parser.add_argument("--seeds", type=int, default=1, metavar="N",
                        help="fly seeds 0 to N-1, one race each (default: 1)")
    parser.add_argument("--team", help="team name for the result file")
    parser.add_argument("--out", type=Path, metavar="FILE", help="write the result file")
    parser.add_argument("--host", default="127.0.0.1", help="where your program listens")
    parser.add_argument("--mavlink-port", type=int, default=14550, metavar="P")
    parser.add_argument("--vision-port", type=int, default=5600, metavar="P")
    parser.add_argument("--no-view", action="store_true",
                        help="race without the page; a race starts with the first command")
    parser.add_argument("--no-browser", action="store_true",
                        help="only print the address of the view")
    _race(parser, parser.parse_args())


def _race(parser, args):
    if args.track is None and args.no_view:
        parser.error("--track is required with --no-view")
    if args.seeds < 1:
        parser.error("--seeds must be at least 1")
    for option, port in ("--mavlink-port", args.mavlink_port), ("--vision-port", args.vision_port):
        if not 0 < port < 65536:
            parser.error(f"{option} must be from 1 to 65535")
    if (args.out is None) != (args.team is None):
        parser.error("--out needs --team" if args.team is None else "--team needs --out")
    if args.team is not None and not re.fullmatch(TEAM, args.team):
        parser.error("a team name is 1 to 40 letters, digits, spaces, dots, hyphens or underscores")
    if args.out is not None:
        if not args.out.parent.is_dir():
            parser.error(f"--out: there is no folder {args.out.parent}")
        if args.out.is_dir():
            parser.error(f"--out: {args.out} is a folder")
    try:
        # By what Start sends: our tracks for the view, and the one of --track.
        tracks = {} if args.no_view else {t: track_file.load(t) for t in track_file.NAMES}
        if args.tracks is not None:
            if not args.tracks.is_dir():
                parser.error(f"--tracks: there is no folder {args.tracks}")
            tracks |= {str(path): track_file.load(path) for path in sorted(args.tracks.glob("*.json"))}
        if args.track is not None:
            tracks[args.track] = track_file.load(args.track)
        host = socket.gethostbyname(args.host)  # once, not for every packet
    except ValueError as error:
        parser.error(str(error))
    except OSError as error:
        parser.error(f"--host {args.host}: {error.strerror}")

    if not args.no_view:
        _view(args, tracks, host)
        return
    try:
        _series(args, *tracks[args.track], host)
    except KeyboardInterrupt:
        _interrupted()


def _interrupted():
    print("interrupted: no result written", file=sys.stderr)
    sys.exit(130)


def _series(args, name, course, host, live=None):
    """The races of all seeds, and the result file.

    Returns None, or "menu" or "exit" if that button of the view gave the series up.
    """
    print(f"sending to {host}: telemetry to port {args.mavlink_port}, images to port "
          f"{args.vision_port}; waiting for the first command", flush=True)
    races, seed, last, then = [], 0, None, None
    while seed < args.seeds:
        view = {}
        if live:
            view["live"] = live
            live.tell("wait", {**_scene(course), "race": seed + 1, "races": args.seeds,
                               "seed": seed, "last": last})
        race = server.race(course, seed, host, args.mavlink_port, args.vision_port, **view)
        if live and (asked := live.take()):
            if race and seed == args.seeds - 1:  # the series is complete: it is kept
                then = asked[0]
            elif asked[0] != "restart":
                return asked[0]
            else:
                last = None
                if args.out is not None:  # or the good races of a result could be kept
                    races, seed = [], 0
                continue
        races.append({"seed": seed, **race, "sha256": checksum(race["commands"])})
        last = {"race": seed + 1, "reason": race["reason"], "time": race["time"]}
        print(f"race {seed + 1}/{args.seeds} (seed {seed}): {race['reason']}, "
              f"gates {race['gates']}/{len(course.gates)}, time {race['time']:.2f} s, "
              f"late {race['late']:.3f} s", flush=True)
        if race["late"] > 0.1:
            print("warning: more than 0.1 s late: the result would be refused", flush=True)
        if race["skipped"] > 0.1:
            print(f"warning: {race['skipped']:.0%} of the images were skipped", flush=True)
        seed += 1
    finished = [race["time"] for race in races if race["reason"] == "finished"]
    print(f"finished {len(finished)}/{args.seeds}", flush=True)
    if args.out is not None:
        result = {"version": VERSION, "track": name, "team": args.team,
                  "seeds": list(range(args.seeds)), "races": races}
        args.out.write_text(json.dumps(result), encoding="utf-8")
    if live:
        live.tell("series", {"finished": len(finished), "races": args.seeds,
                             "average": sum(finished) / len(finished) if finished else None,
                             "written": None if args.out is None else str(args.out)})
    if then == "restart":
        return _series(args, name, course, host, live)
    return then


def _scene(course):
    """What the page needs to build a course."""
    return {"start": [*course.start.tolist(), course.start_yaw],
            "gates": [[*gate.center.tolist(), gate.yaw] for gate in course.gates],
            "location": course.location,
            "walls": [[*wall.center.tolist(), wall.yaw, *wall.size] for wall in course.walls]}


def _view(args, tracks, host):
    """The menu and its races until Exit or Ctrl-C."""
    chosen = args.track or track_file.NAMES[0]
    live = Live(tracks)
    racing = False
    try:
        print(f"the view is at {live.address}", flush=True)
        if not args.no_browser:
            webbrowser.open(live.address)
        control = "menu"
        while control != "exit":
            if control == "menu":
                live.tell("menu", {
                    "chosen": chosen, "seeds": args.seeds, "ranked": args.out is not None,
                    "tracks": [{"key": key, "label": Path(key).stem, **_scene(course)}
                               for key, (_, course) in tracks.items()]})
                control = None
            asked, choice = live.control()
            if asked == "start" and control is None:
                chosen, races = choice
                if args.out is None and races is not None:  # a result has the races of --seeds
                    args.seeds = races
            elif not (asked == "restart" and control == "done"):
                if asked in ("menu", "exit"):
                    control = asked
                continue
            racing = True
            # A series that ran to its end leaves the page on its result.
            control = _series(args, *tracks[chosen], host, live) or "done"
            racing = False
    except KeyboardInterrupt:
        if racing:
            _interrupted()
    finally:
        live.close()
