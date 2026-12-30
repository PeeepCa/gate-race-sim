#!/usr/bin/env bash
set -euf
id=${1:?usage: wt-done.sh T<n>}
cd "$(git rev-parse --show-toplevel)"
wt="../wt/$(basename "$PWD")/$id"
line=$(grep -E "^- \[ \] $id:" docs/TASKS.md || true)
cmd=$(printf '%s\n' "$line" | sed -n 's/.*verify: `\([^`]*\)`.*/\1/p')
[ -n "$cmd" ] || { echo "no open task $id with a verify command in docs/TASKS.md" >&2; exit 1; }
! grep -qs "^- \[x\] $id:" docs/TASKS-DONE.md || { echo "$id is already in docs/TASKS-DONE.md, ids are never reused" >&2; exit 1; }
# failed and dropped runs before this one, for the merge commit message
n=$(grep -cE "$(printf '\t%s\t(fail|drop)$' "$id")" attempts.tsv 2>/dev/null || true)
refuse() { printf '%s\t%s\tfail\n' "$(date +%s)" "$id" >> attempts.tsv; echo "$*" >&2; exit 1; }
# main must stay on this commit and clean until the merge, or the result was not the one tested
base=$(git rev-parse main)
check_main() {
  [ "$(git symbolic-ref -q HEAD)" = refs/heads/main ] || refuse "not on main"
  [ -z "$(git status --porcelain --untracked-files=normal)" ] || refuse "main is dirty"
  [ "$(git rev-parse main)" = "$base" ] || refuse "main moved during the check, run wt-done.sh $id again"
}
check_main
[ "$(git -C "$wt" symbolic-ref -q HEAD)" = "refs/heads/task/$id" ] || refuse "$wt is not on task/$id"
dirty=$(git -C "$wt" status --porcelain --untracked-files=normal) || refuse "no worktree for $id"
[ -z "$dirty" ] || refuse "uncommitted files in $wt (commit them, or delete leftovers of a failed check): $dirty"
git -C "$wt" merge -q --no-edit main || { git -C "$wt" merge --abort || true; refuse "cannot merge main into task/$id"; }
tested=$(git -C "$wt" rev-parse HEAD)
# every changed file must match an entry of the task's files: list (set -f: no globbing here)
list=$(printf '%s\n' "$line" | sed -n 's/.*| files: \([^|]*\)|.*/\1/p')
changed=$(git -c core.quotePath=false diff --name-only --no-renames "main...task/$id")
unlisted=
while IFS= read -r f; do
  ok=
  IFS=,
  for p in $list; do
    IFS=' ' read -r p <<< "$p"
    # shellcheck disable=SC2053 # $p is a glob here
    if [[ $f == "$p" || ($p == */ && $f == "$p"*) || $f == $p ]]; then ok=1; fi
  done
  unset IFS
  [ -n "$ok" ] || [ -z "$f" ] || unlisted="$unlisted '$f'"
done <<< "$changed"
[ -z "$unlisted" ] || refuse "not in files: of $id:$unlisted"
limit=$(command -v timeout || command -v gtimeout || true)
run() { (cd "$wt" && ${limit:+"$limit" "${VERIFY_TIMEOUT:-1800}"} bash -u -c "$1"); }
run "$cmd" || refuse "verify failed for $id"
suite=$(git show main:CLAUDE.md 2>/dev/null | sed -n 's/^- Test: `\([^`]*\)`.*/\1/p')
[ -z "$suite" ] || run "$suite" || refuse "Test: command failed for $id"
[ -z "$(git -C "$wt" status --porcelain --untracked-files=no)" ] || refuse "the check changed tracked files in $wt"
[ "$(git rev-parse "task/$id")" = "$tested" ] || refuse "task/$id is not the commit that was tested"
# print a commit on top of the tested one that ticks the task and archives every ticked line;
# it is built outside any worktree, so no hook and nobody's edits get into it
tick() (
  tmp=$(mktemp -d) && trap 'rm -rf "$tmp"' EXIT || exit 1
  export LC_ALL=C GIT_INDEX_FILE="$tmp/index"
  put() { blob=$(printf '%s\n' "${@:2}" | git hash-object -w --stdin) && git update-index --add --cacheinfo "100644,$blob,$1"; }
  tasks=$(git show "$tested:docs/TASKS.md" | sed "s/^- \[ \] $id:/- [x] $id:/") &&
    finished=$(printf '%s\n' "$tasks" | grep '^- \[x\]') &&
    open=$(printf '%s\n' "$tasks" | grep -v '^- \[x\]' || [ $? = 1 ]) &&
    archive=$(if [ -n "$(git ls-tree "$tested" docs/TASKS-DONE.md)" ]; then git show "$tested:docs/TASKS-DONE.md"; fi) &&
    git read-tree "$tested" &&
    put docs/TASKS.md "$open" &&
    put docs/TASKS-DONE.md ${archive:+"$archive"} "$finished" &&
    tree=$(git write-tree) &&
    git commit-tree -p "$tested" -m "Tick $id" "$tree"
)
ticked=$(tick) || refuse "cannot tick $id"
check_main
git merge --no-ff -m "$id" -m "Earlier-Attempts: ${n:-0}" "$ticked" || { git merge --abort || true; refuse "cannot merge task/$id into main"; }
printf '%s\t%s\tpass\n' "$(date +%s)" "$id" >> attempts.tsv
git worktree remove --force "$wt"
git branch -d "task/$id"
