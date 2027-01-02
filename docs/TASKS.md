# Tasks

Spec: specs/simulator.md. Reasons and assumptions: docs/DECISIONS.md.

**T2 and all later tasks start only when the eighth batch of the source is merged.** `$SOURCE` is a checkout of the source at that merge, `$NAMES` a file with the words that must not appear here; both are outside this repository.

Order: T1; T2; T3 with T4; T5; T6; T7 with T10; T8; T9; T11; T12; T13. Real-time races need the computer for themselves: never run the verify command of T3, T5, T6, T9, T10 or T11 beside another one.

- [ ] T28: (after T27) the view shows the walls of a track in every location and quality, live and stored, and the end `Wall hit after`; no tree, block or mast stands in them. GUIDE.md: the field `walls`, the end `wall hit`, the track `walls`; README.md and docs/GLOSSARY.md | files: gate_race/view/index.html, gate_race/view/__init__.py, gate_race/cli.py, tests/test_view.py, tests/test_view_page.py, tests/test_view_live.py, docs/GUIDE.md, docs/GLOSSARY.md, docs/ARCHITECTURE.md, README.md | verify: `for w in '"walls"' 'wall hit'; do grep -q -e "$w" docs/GUIDE.md || exit 1; done; uv run --extra dev pytest -q tests/test_view.py tests/test_view_page.py tests/test_view_live.py && bash scripts/check.sh` -> all pass; a picture of the track `walls` looked at by the main thread
