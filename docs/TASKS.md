# Tasks

Spec: specs/simulator.md. Reasons and assumptions: docs/DECISIONS.md.

**T2 and all later tasks start only when the eighth batch of the source is merged.** `$SOURCE` is a checkout of the source at that merge, `$NAMES` a file with the words that must not appear here; both are outside this repository.

Order: T1; T2; T3 with T4; T5; T6; T7 with T10; T8; T9; T11; T12; T13. Real-time races need the computer for themselves: never run the verify command of T3, T5, T6, T9, T10 or T11 beside another one.

- [ ] T27: (after T26) the pilot's images show the walls, plain and "blocks": grey faces with outlines; a wall covers gates and the blue line behind it and is covered by what is before it. Images of tracks without walls stay the same to the last bit. Tests: a gate behind a wall is not in the picture, also when the wall is seen at an angle; a gate before it is; a wall partly behind the camera; the checksums of tests/source.json | files: gate_race/scenery.py, gate_race/camera.py, gate_race/blocks.py, gate_race/server.py, tests/test_scenery.py, tests/test_server.py | verify: `uv run --extra dev pytest -q tests/test_scenery.py tests/test_server.py tests/test_replay.py` -> all pass
- [ ] T28: (after T27) the view shows the walls of a track in every location and quality, live and stored, and the end `Wall hit after`; no tree, block or mast stands in them. GUIDE.md: the field `walls`, the end `wall hit`, the track `walls`; README.md and docs/GLOSSARY.md | files: gate_race/view/index.html, gate_race/view/__init__.py, gate_race/cli.py, tests/test_view.py, tests/test_view_page.py, tests/test_view_live.py, docs/GUIDE.md, docs/GLOSSARY.md, docs/ARCHITECTURE.md, README.md | verify: `for w in '"walls"' 'wall hit'; do grep -q -e "$w" docs/GUIDE.md || exit 1; done; uv run --extra dev pytest -q tests/test_view.py tests/test_view_page.py tests/test_view_live.py && bash scripts/check.sh` -> all pass; a picture of the track `walls` looked at by the main thread
