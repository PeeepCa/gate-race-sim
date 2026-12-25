import argparse
import json
import multiprocessing
import re
import signal
import socket
import sys
from pathlib import Path

from gate_race import VERSION, server, track_file
from gate_race.table import table
from gate_race.verify import TEAM, checksum, verify
from gate_race.view import view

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
    parser.add_argument("--track", help="easy, medium, hard or a track file")
    parser.add_argument("--seeds", type=int, default=1, metavar="N",
                        help="fly seeds 0 to N-1, one race each (default: 1)")
    parser.add_argument("--team", help="team name for the result file")
    parser.add_argument("--out", type=Path, metavar="FILE", help="write the result file")
    parser.add_argument("--host", default="127.0.0.1", help="where your program listens")
    parser.add_argument("--mavlink-port", type=int, default=14550, metavar="P")
    parser.add_argument("--vision-port", type=int, default=5600, metavar="P")
    _race(parser, parser.parse_args())


def _race(parser, args):
    if args.track is None:
        parser.error("--track is required")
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
        name, course = track_file.load(args.track)
        host = socket.gethostbyname(args.host)  # once, not for every packet
    except ValueError as error:
        parser.error(str(error))
    except OSError as error:
        parser.error(f"--host {args.host}: {error.strerror}")

    print(f"sending to {host}: telemetry to port {args.mavlink_port}, images to port "
          f"{args.vision_port}; waiting for the first command", flush=True)
    races = []
    try:
        for seed in range(args.seeds):
            race = server.race(course, seed, host, args.mavlink_port, args.vision_port)
            races.append({"seed": seed, **race, "sha256": checksum(race["commands"])})
            print(f"race {seed + 1}/{args.seeds} (seed {seed}): {race['reason']}, "
                  f"gates {race['gates']}/{len(course.gates)}, time {race['time']:.2f} s, "
                  f"late {race['late']:.3f} s", flush=True)
            if race["late"] > 0.1:
                print("warning: more than 0.1 s late: the result would be refused", flush=True)
            if race["skipped"] > 0.1:
                print(f"warning: {race['skipped']:.0%} of the images were skipped", flush=True)
    except KeyboardInterrupt:
        print("interrupted: no result written", file=sys.stderr)
        sys.exit(130)
    finished = sum(race["reason"] == "finished" for race in races)
    print(f"finished {finished}/{args.seeds}", flush=True)
    if args.out is not None:
        result = {"version": VERSION, "track": name, "team": args.team,
                  "seeds": list(range(args.seeds)), "races": races}
        args.out.write_text(json.dumps(result), encoding="utf-8")
