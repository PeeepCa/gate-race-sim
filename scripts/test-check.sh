#!/usr/bin/env bash
# task lines hold literal backticks
# shellcheck disable=SC2016
set -eu
SRC=$(cd "$(dirname "$0")/.." && pwd)
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
git init -q -b main "$tmp/repo"
cd "$tmp/repo"
mkdir docs
echo 'a few words' > docs/ARCHITECTURE.md
fail() { echo "FAIL: $*"; exit 1; }
check() { printf '%s\n' "$1" > docs/TASKS.md; bash "$SRC/scripts/check.sh" 2>"$tmp/err"; }
refuses() {
  check "$1" && fail "accepted: $1"
  grep -qF -- "$1" "$tmp/err" || fail "bad line not on stderr: $1"
}
accepts() { check "$1" || fail "refused: $1"; }

# verify command wt-done.sh cannot read
refuses '- [ ] T1: x | files: a | verify: \`true\` -> exit 0'
refuses '- [ ] T1: x | files: a | verify: TBD once the format is known'
# no expected result
refuses '- [ ] T1: x | files: a | verify: `true`'
# id, files
refuses '- [ ] Task 3: x | files: a | verify: `true` -> exit 0'
refuses '- [ ] T1: x | verify: `true` -> exit 0'
refuses '- [ ] T1: x | files: | verify: `true` -> exit 0'
# expected result is only a number
for n in '0' '`0`' '1'; do
  refuses "- [ ] T1: x | files: a | verify: \`true\` -> $n"
done

accepts '- [ ] T1: x | files: a | verify: `true` -> exit 0'
accepts '- [ ] T1: x | files: a, b | verify: `true` -> all pass'
accepts '- [ ] T1: x | files: a | verify: `echo x | grep -q x` -> exit 0'
# finished tasks are history
for n in '0' '`0`' '1'; do
  accepts "- [x] T1: x | files: a | verify: \`true\` -> $n"
done
accepts "$(cat "$SRC/docs/TASKS.md")"

# the format plan-tasks prints, without the markdown quoting around it
line=$(grep -m1 -F -- '- [ ] T<n>:' "$SRC/.claude/skills/plan-tasks/SKILL.md") || fail "no format line in plan-tasks"
line=$(printf '%s\n' "$line" | sed 's/.*\(- \[ \] T<n>:\)/\1/; s/T<n>/T1/; s/[ `]*$//')
accepts "$line"

# an id names one task, across TASKS.md and TASKS-DONE.md
open='- [ ] T1: x, after T10 | files: a | verify: `true` -> exit 0'
ticked() { printf -- '- [x] %s: x | files: a | verify: `true` -> exit 0\n' "$@"; }
# twice <id> <TASKS.md> [TASKS-DONE.md]
twice() {
  rm -f docs/TASKS-DONE.md
  [ $# -lt 3 ] || printf '%s\n' "$3" > docs/TASKS-DONE.md
  rc=0
  check "$2" || rc=$?
  [ "$rc" = 1 ] || fail "duplicate $1: exit $rc"
  grep -qw "$1" "$tmp/err" || fail "duplicate id $1 not on stderr"
}
ticked T10 T11 > docs/TASKS-DONE.md
accepts "$open"
twice T1 "$open"$'\n'"$open"
twice T1 "$open"$'\n'"$(ticked T1)"
twice T1 "$open" "$(ticked T1)"
twice T7 "$open" "$(ticked T7 T7)"
# also when one line holds a byte that is not UTF-8
export LC_ALL=C.UTF-8
twice T1 "$open" "$(printf -- '- [x] T1: Pr\374fung | files: a | verify: `true` -> exit 0')"
echo PASS
