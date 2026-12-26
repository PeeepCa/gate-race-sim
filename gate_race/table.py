"""Ranks the result files of a folder into its README.md, without flying them again."""

import math
import re

from gate_race.track_file import NAMES
from gate_race.verify import load, safe

HEAD = """# Results

`gate-race verify` shows that a time belongs to the recorded commands, not that the flight was by camera only.
"""
COLUMNS = """| rank | team | finished | average time | simulator version | file |
| --- | --- | --- | --- | --- | --- |
"""


def table(folder):
    """Write FOLDER/README.md; return the exit code."""
    if not folder.is_dir():
        print(f"there is no folder {safe(str(folder))}")
        return 1
    entries = {track: [] for track in NAMES}
    for path in sorted(folder.glob("*.json")):
        try:
            if not re.fullmatch(r"[A-Za-z0-9._-]+", path.name):
                raise ValueError("a file name has only letters, digits, dots, hyphens, underscores")
            result = load(path)
        except ValueError as error:
            print(f"{safe(path.name)}: {error}")
            return 1
        times = [race["time"] for race in result["races"] if race["reason"] == "finished"]
        average = math.fsum(times) / len(times) if times else math.inf
        # In code spans, so that no name becomes a link or other Markdown.
        entries[result["track"]].append((
            (-len(times), average), result["team"],
            f"| `{result['team']}` | {len(times)} | {f'{average:.3f}' if times else '-'} "
            f"| {result['version']} | [`{path.name}`]({path.name}) |\n",
        ))

    page = HEAD
    for track, ranked in entries.items():
        page += f"\n## {track}\n\n{COLUMNS}"
        ranked.sort(key=lambda entry: entry[:2])
        rank = previous = None
        for place, (score, _, row) in enumerate(ranked, 1):
            if score != previous:
                rank, previous = place, score
            page += f"| {rank} {row}"
    (folder / "README.md").write_text(page, encoding="utf-8", newline="\n")
    return 0
