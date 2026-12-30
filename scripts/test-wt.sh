#!/usr/bin/env bash
set -eu
SRC=$(cd "$(dirname "$0")/.." && pwd)
mode=${1:?usage: test-wt.sh new|done|drop|log|product|foreign|sync|gate|scope|moved|neighbour|tick|syncpr|all}
if [ "$mode" = all ]; then
  logs=$(mktemp -d)
  trap 'rm -rf "$logs"' EXIT
  modes='new done drop log foreign sync gate scope moved neighbour tick syncpr'
  # product scaffolds from the template; a product has no .factory/TEMPLATE to copy
  if [ -f "$SRC/.factory/TEMPLATE" ]; then modes="$modes product"; else echo "SKIP product (not the template)"; fi
  pids=
  for m in $modes; do
    bash "$SRC/scripts/test-wt.sh" "$m" >"$logs/$m" 2>&1 &
    pids="$pids $m:$!"
  done
  rc=0
  for p in $pids; do
    if wait "${p#*:}"; then echo "PASS ${p%:*}"; else echo "FAIL ${p%:*}"; cat "$logs/${p%:*}"; rc=1; fi
  done
  exit "$rc"
fi
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
export GIT_AUTHOR_NAME=t GIT_AUTHOR_EMAIL=t@t GIT_COMMITTER_NAME=t GIT_COMMITTER_EMAIL=t@t
git init -q -b main "$tmp/repo"
cd "$tmp/repo"
mkdir docs
echo attempts.tsv > .gitignore
printf -- '- [ ] T1: x | files: done.txt | verify: `test -f done.txt` -> exit 0\n' > docs/TASKS.md
git add -A
git commit -q -m init
fail() { echo "FAIL: $*"; exit 1; }
# task <id> <files> <verify>: add the task line on main and open its worktree
task() {
  printf -- '- [ ] %s: x | files: %s | verify: `%s` -> exit 0\n' "$1" "$2" "$3" >> docs/TASKS.md
  git add -A
  git commit -q -m "add $1"
  bash "$SRC/scripts/wt-new.sh" "$1"
}
ci() { git -C "$tmp/wt/repo/$1" add -A; git -C "$tmp/wt/repo/$1" commit -q -m "$1"; }
fails() { touch attempts.tsv; grep -c "$(printf '\t%s\tfail' "$1")" attempts.tsv || true; }
# refuse <id> <case>: wt-done.sh must fail, leave main and the worktree, and log it
refuse() {
  local main n
  main=$(git rev-parse main)
  n=$(fails "$1")
  bash "$SRC/scripts/wt-done.sh" "$1" >"$tmp/out" 2>&1 && fail "$2: accepted"
  [ "$(git rev-parse main)" = "$main" ] || fail "$2: main changed"
  [ -d "$tmp/wt/repo/$1" ] || fail "$2: worktree removed"
  [ "$(fails "$1")" -gt "$n" ] || fail "$2: no fail line"
}
case $mode in
new)
  bash "$SRC/scripts/wt-new.sh" T1
  [ -d "$tmp/wt/repo/T1" ] || fail "no worktree"
  [ "$(git -C "$tmp/wt/repo/T1" branch --show-current)" = task/T1 ] || fail "wrong branch"
  echo dirty > junk
  bash "$SRC/scripts/wt-new.sh" T2 2>/dev/null && fail "dirty main accepted"
  ;;
done)
  bash "$SRC/scripts/wt-new.sh" T1
  bash "$SRC/scripts/wt-done.sh" T1 2>/dev/null && fail "merged on failing verify"
  [ -d "$tmp/wt/repo/T1" ] || fail "worktree removed on failure"
  touch "$tmp/wt/repo/T1/done.txt"
  git -C "$tmp/wt/repo/T1" add -A
  git -C "$tmp/wt/repo/T1" commit -q -m T1
  bash "$SRC/scripts/wt-done.sh" T1
  [ -f done.txt ] || fail "not merged"
  [ ! -d "$tmp/wt/repo/T1" ] || fail "worktree kept"
  git rev-parse --verify -q task/T1 >/dev/null && fail "branch kept"
  ;;
drop)
  bash "$SRC/scripts/wt-new.sh" T1
  git -C "$tmp/wt/repo/T1" commit -q --allow-empty -m wip
  touch "$tmp/wt/repo/T1/uncommitted"
  bash "$SRC/scripts/wt-drop.sh" T1
  [ ! -d "$tmp/wt/repo/T1" ] || fail "worktree kept"
  git rev-parse --verify -q task/T1 >/dev/null && fail "branch kept"
  ;;
log)
  bash "$SRC/scripts/wt-new.sh" T1
  bash "$SRC/scripts/wt-done.sh" T1 2>/dev/null && fail "merged on failing verify"
  grep -q "$(printf '\tT1\tfail')" attempts.tsv || fail "no fail line"
  touch "$tmp/wt/repo/T1/done.txt"
  git -C "$tmp/wt/repo/T1" add -A
  git -C "$tmp/wt/repo/T1" commit -q -m T1
  bash "$SRC/scripts/wt-done.sh" T1
  grep -q "$(printf '\tT1\tpass')" attempts.tsv || fail "no pass line"
  bash "$SRC/scripts/wt-new.sh" T2
  bash "$SRC/scripts/wt-drop.sh" T2
  grep -q "$(printf '\tT2\tdrop')" attempts.tsv || fail "no drop line"
  ;;
product)
  mkdir "$tmp/bin" "$tmp/remote"
  cat > "$tmp/bin/gh" <<'EOF'
#!/usr/bin/env bash
# fake gh: template generate is refused, a plain create makes a bare repo
case "$*" in
  "api repos/PeeepCa/demo") [ -d "$FACTORY_REMOTE_BASE/demo.git" ] ;;
  *generate*) exit 1 ;;
  "api -X POST user/repos"*) git init -q --bare -b main "$FACTORY_REMOTE_BASE/demo.git" ;;
  *) exit 1 ;;
esac
EOF
  chmod +x "$tmp/bin/gh"
  export FACTORY_REMOTE_BASE="$tmp/remote" PATH="$tmp/bin:$PATH"
  bash "$SRC/scripts/new-product.sh" demo "$tmp/demo"
  for f in scripts/wt-new.sh .claude/agents/implementer.md docs/PROGRAM.md .factory/TEMPLATE .gitignore .github/workflows/template-sync.yml; do
    [ -f "$tmp/demo/$f" ] || fail "missing $f"
  done
  git -C "$tmp/remote/demo.git" rev-parse -q --verify main >/dev/null || fail "not pushed"
  rm -rf "$tmp/demo"
  bash "$SRC/scripts/new-product.sh" demo "$tmp/demo" || fail "rerun failed"
  [ "$(git -C "$tmp/remote/demo.git" rev-list --count main)" = 1 ] || fail "rerun committed again"
  ;;
foreign)
  mkdir "$tmp/bin" "$tmp/remote"
  cat > "$tmp/bin/gh" <<'EOF'
#!/usr/bin/env bash
# fake gh: only the existing legacy repo is found
case "$*" in
  "api repos/PeeepCa/legacy") ;;
  *) exit 1 ;;
esac
EOF
  chmod +x "$tmp/bin/gh"
  export FACTORY_REMOTE_BASE="$tmp/remote" PATH="$tmp/bin:$PATH"
  git init -q -b main "$tmp/legacy"
  mkdir "$tmp/legacy/scripts"
  echo '*.log' > "$tmp/legacy/.gitignore"
  echo 'echo mine' > "$tmp/legacy/scripts/check.sh"
  git -C "$tmp/legacy" add -A
  git -C "$tmp/legacy" commit -q -m legacy
  bare="$tmp/remote/legacy.git"
  # branch main, then only develop with HEAD still pointing at main
  for branch in main develop; do
    rm -rf "$bare" "$tmp/out"
    git init -q --bare -b main "$bare"
    git -C "$tmp/legacy" push -q "$bare" "main:$branch"
    before=$(git -C "$bare" for-each-ref)
    bash "$SRC/scripts/new-product.sh" legacy "$tmp/out" && fail "$branch repo accepted"
    [ "$(git -C "$bare" for-each-ref)" = "$before" ] || fail "$branch repo changed"
    [ ! -e "$tmp/out" ] || fail "$branch clone left behind"
  done
  ;;
sync)
  tpl=$tmp/tpl
  git init -q -b main "$tpl"
  cp -R "$SRC/scripts" "$SRC/.claude" "$tpl/"
  mkdir -p "$tpl/docs" "$tpl/.github/workflows"
  cp "$SRC/docs/PROGRAM.md" "$tpl/docs/"
  echo '# rules' > "$tpl/CLAUDE.md"
  for w in factory-check template-sync; do echo "name: $w" > "$tpl/.github/workflows/$w.yml"; done
  for f in edit del gone old; do printf "# $f %s\n" 1 2 3 4 5 6 7 8 9 > "$tpl/scripts/t-$f.sh"; done
  # save <repo> <message>: commit everything
  save() { git -C "$1" add -A; git -C "$1" commit -q -m "$2"; }
  # change <file> <line> <text>
  change() { sed "$2s/.*/$3/" "$1" > "$tmp/edit"; cp "$tmp/edit" "$1"; }
  # product <dir>: its own repo whose first commit is a copy of the template, not a clone
  product() { git init -q -b main "$1"; cp -R "$tpl/scripts" "$tpl/.claude" "$tpl/docs" "$tpl/.github" "$tpl/CLAUDE.md" "$1/"; }
  # stayed <case>: still on a clean main, no sync branch
  stayed() {
    [ "$(git branch --show-current)" = main ] || fail "$1: left main"
    [ -z "$(git branch --list 'template-sync/*')" ] || fail "$1: branch left"
    [ -z "$(git status --porcelain)" ] || fail "$1: main not clean"
  }
  run() { rc=0; out=$(bash "$SRC/scripts/sync-template.sh" 2>"$tmp/err") || rc=$?; }
  up_to_date() {
    run
    [[ "$rc" = 0 && "$out" = "up to date" ]] || { cat "$tmp/err"; fail "$1: exit $rc, '$out', expected up to date"; }
    stayed "$1"
  }
  # synced <case>: the branch name alone on stdout, committed, with the new base
  synced() {
    local head
    head=$(git -C "$tpl" rev-parse HEAD)
    run
    [ "$rc" = 0 ] || { cat "$tmp/err"; fail "$1: exit $rc"; }
    [ "$out" = "$(git branch --show-current)" ] || fail "$1: stdout is not just the branch name: $out"
    case $head in "${out#template-sync/}"*) ;; *) fail "$1: wrong branch $out" ;; esac
    [ -z "$(git status --porcelain)" ] || fail "$1: not committed"
    [ "$(git show HEAD:.factory/base 2>/dev/null)" = "$head" ] || fail "$1: .factory/base not the synced commit"
    body=$(git log -1 --format=%b)
  }
  take() { git checkout -q main; git merge -q --ff-only "$out"; git branch -q -d "$out"; }
  export FACTORY_TEMPLATE_URL="file://$tpl"
  save "$tpl" tpl

  product "$tmp/prod"
  echo 'echo mine' > "$tmp/prod/scripts/mine.sh"
  save "$tmp/prod" 'first commit'
  cd "$tmp/prod"
  up_to_date "identical copy"

  # the product's own work, then the template moves on; no .factory/base yet
  change scripts/t-edit.sh 1 'product one'
  change scripts/t-old.sh 1 'product old'
  rm scripts/t-del.sh .github/workflows/factory-check.yml
  echo 'name: ours' > .github/workflows/template-sync.yml
  save . 'own work'
  change "$tpl/scripts/t-edit.sh" 9 'template nine'
  change "$tpl/scripts/t-del.sh" 9 'template nine'
  rm "$tpl/scripts/t-gone.sh"
  mv "$tpl/scripts/t-old.sh" "$tpl/scripts/t-new.sh"
  echo extra >> "$tpl/docs/PROGRAM.md"
  echo 'new rule' >> "$tpl/CLAUDE.md"
  save "$tpl" change
  synced "first sync"
  [ "$(sed -n '1p;9p' scripts/t-edit.sh)" = "$(printf 'product one\ntemplate nine')" ] || fail "product edit or template change lost"
  [ ! -e scripts/t-del.sh ] || fail "file deleted by the product is back"
  [ ! -e scripts/t-gone.sh ] || fail "file deleted in the template kept"
  [ ! -e scripts/t-old.sh ] || fail "file renamed in the template: old name kept"
  grep -qx 'product old' scripts/t-new.sh || fail "file renamed in the template: product edit lost"
  tail -1 docs/PROGRAM.md | grep -qx extra || fail "change not synced"
  [ -f scripts/mine.sh ] || fail "product file lost"
  [ "$(cat CLAUDE.md)" = '# rules' ] || fail "CLAUDE.md overwritten"
  for w in factory-check template-sync; do
    grep -qF ".github/workflows/$w.yml" <<<"$body" || fail "message does not name $w.yml"
  done
  grep -q '^+new rule' <<<"$body" || fail "message lacks the CLAUDE.md diff"
  take

  echo other > "$tpl/README.md"
  save "$tpl" readme
  up_to_date "owned files unchanged since .factory/base"

  # line 9 again: clashes unless the base is the one in .factory/base
  cp "$tpl/.github/workflows/"* .github/workflows/
  save . workflows
  change "$tpl/scripts/t-edit.sh" 9 'template again'
  change "$tpl/scripts/t-del.sh" 8 'template eight'
  save "$tpl" again
  synced "second sync"
  [ "$(sed -n '1p;9p' scripts/t-edit.sh)" = "$(printf 'product one\ntemplate again')" ] || fail "second sync: wrong t-edit.sh"
  [ ! -e scripts/t-del.sh ] || fail "second sync: deleted file is back"
  grep -qF .github/workflows <<<"$body" && fail "second sync: names workflows that match"
  grep -q 'new rule' <<<"$body" && fail "second sync: CLAUDE.md diff though unchanged"
  take

  change "$tpl/scripts/t-edit.sh" 1 'template one'
  rm "$tpl/scripts/t-new.sh"
  save "$tpl" clash
  main=$(git rev-parse main)
  run
  [ "$rc" = 2 ] || fail "clash: exit $rc, expected 2"
  for f in scripts/t-edit.sh scripts/t-new.sh; do grep -qF "$f" "$tmp/err" || fail "clash: stderr does not list $f"; done
  git branch --show-current | grep -q '^template-sync/' || fail "clash: not on the sync branch"
  [[ "$(git rev-parse HEAD)" = "$main" && "$(git rev-parse main)" = "$main" ]] || fail "clash: something committed"
  grep -q '^<<<<<<<' scripts/t-edit.sh || fail "clash: no conflict markers"
  # the way to go on that stderr names
  change scripts/t-edit.sh 1 'both'
  sed '/^[<=>]\{7\}/d' scripts/t-edit.sh > "$tmp/edit"
  cp "$tmp/edit" scripts/t-edit.sh
  git add -A
  git commit -q --no-edit || fail "clash: cannot commit the fix"
  git log -1 --format=%s | grep -q '^Sync from template ' || fail "clash: wrong message after the fix"
  [ "$(git show HEAD:.factory/base)" = "$(git -C "$tpl" rev-parse HEAD)" ] || fail "clash: wrong base after the fix"

  product "$tmp/unknown"
  change "$tmp/unknown/scripts/t-edit.sh" 5 'edited before the first commit'
  save "$tmp/unknown" 'first commit'
  cd "$tmp/unknown"
  run
  [ "$rc" = 1 ] || fail "no base found: exit $rc, expected 1"
  grep -qF .factory/base "$tmp/err" || fail "no base found: stderr does not name .factory/base"
  stayed "no base found"

  product "$tmp/noname"
  save "$tmp/noname" 'first commit'
  cd "$tmp/noname"
  echo more >> "$tpl/docs/PROGRAM.md"
  save "$tpl" more
  rc=0
  env -u GIT_AUTHOR_NAME -u GIT_AUTHOR_EMAIL -u GIT_COMMITTER_NAME -u GIT_COMMITTER_EMAIL HOME="$tmp" GIT_CONFIG_NOSYSTEM=1 \
    GIT_CONFIG_COUNT=1 GIT_CONFIG_KEY_0=user.useConfigOnly GIT_CONFIG_VALUE_0=true bash "$SRC/scripts/sync-template.sh" 2>/dev/null || rc=$?
  [ "$rc" != 0 ] || fail "no git identity: accepted"
  stayed "no git identity"

  # an id that is no template commit would undo the product's edits
  cd "$tmp/unknown"
  mkdir .factory
  git rev-parse HEAD > .factory/base
  save . 'wrong base'
  run
  [ "$rc" = 1 ] || fail "base is a product commit: exit $rc, expected 1"
  stayed "base is a product commit"

  # first syncs without .factory/base
  echo late > "$tpl/scripts/t-late.sh"
  save "$tpl" late
  for d in shrink dropped ignored; do
    product "$tmp/$d"
    save "$tmp/$d" 'first commit'
  done
  rm "$tmp/dropped/scripts/t-late.sh"
  save "$tmp/dropped" 'not needed here'
  echo scripts/local.sh > "$tmp/ignored/.gitignore"
  save "$tmp/ignored" 'ignore my script'
  echo mine > "$tmp/ignored/scripts/local.sh"
  rm "$tpl/scripts/t-edit.sh"
  save "$tpl" shrink
  cd "$tmp/shrink"
  synced "template only deletes a file"
  [ ! -e scripts/t-edit.sh ] || fail "template only deletes a file: still here"
  grep -q 'no .factory/base' <<<"$body" || fail "message does not say that the base was searched"
  cd "$tmp/dropped"
  synced "file dropped before the first sync"
  [ ! -e scripts/t-late.sh ] || fail "file dropped before the first sync is back"
  echo theirs > "$tpl/scripts/local.sh"
  save "$tpl" local
  cd "$tmp/ignored"
  run
  [ "$(cat scripts/local.sh)" = mine ] || fail "ignored file overwritten"
  [ "$rc" = 1 ] || fail "ignored file in the way: exit $rc, expected 1"
  grep -qF scripts/local.sh "$tmp/err" || fail "ignored file in the way: not named"
  stayed "ignored file in the way"

  # copied over by the old sync, which left deleted files behind; then one new file dropped
  product "$tmp/oldsync"
  save "$tmp/oldsync" 'first commit'
  rm "$tpl/scripts/t-late.sh" "$tpl/scripts/local.sh"
  echo q > "$tpl/scripts/t-q.sh"
  save "$tpl" smaller
  cp -R "$tpl/scripts" "$tmp/oldsync/"
  save "$tmp/oldsync" 'old sync'
  rm "$tmp/oldsync/scripts/t-q.sh"
  save "$tmp/oldsync" 'not needed here'
  echo more >> "$tpl/docs/PROGRAM.md"
  save "$tpl" more
  cd "$tmp/oldsync"
  synced "after an old sync"
  [ ! -e scripts/t-q.sh ] || fail "after an old sync: dropped file is back"

  git init -q -b main "$tmp/foreign"
  echo app > "$tmp/foreign/app.txt"
  save "$tmp/foreign" 'first commit'
  cd "$tmp/foreign"
  run
  [ "$rc" = 1 ] || fail "repo without template files: exit $rc, expected 1"
  stayed "repo without template files"

  cd "$tmp/unknown"
  touch .factory/TEMPLATE
  save . marker
  run
  [ "$rc" = 1 ] || fail ".factory/TEMPLATE: not refused"
  stayed ".factory/TEMPLATE"
  ;;
gate)
  task T2 a.txt 'grep -q good a.txt'
  echo bad > "$tmp/wt/repo/T2/a.txt"
  ci T2
  echo good > "$tmp/wt/repo/T2/a.txt"
  refuse T2 "uncommitted fix"

  task T3 b.txt 'test -f b.txt'
  touch "$tmp/wt/repo/T3/b.txt"
  ci T3
  git checkout -q -b other
  refuse T3 "not on main"
  git checkout -q main

  echo 'old() { :; }' > lib.sh
  task T4 lib.sh 'grep -q new lib.sh'
  task T5 app.sh 'bash app.sh'
  echo 'new() { :; }' > "$tmp/wt/repo/T4/lib.sh"
  ci T4
  printf '. ./lib.sh\nold\n' > "$tmp/wt/repo/T5/app.sh"
  ci T5
  bash "$SRC/scripts/wt-done.sh" T4
  refuse T5 "broken after merging main"

  task T6 c.txt 'true'
  echo theirs > "$tmp/wt/repo/T6/c.txt"
  ci T6
  echo ours > c.txt
  git add c.txt
  git commit -q -m ours
  refuse T6 "conflict"
  git -C "$tmp/wt/repo/T6" rev-parse -q --verify MERGE_HEAD >/dev/null && fail "conflict: merge left in worktree"
  git rev-parse -q --verify MERGE_HEAD >/dev/null && fail "conflict: merge left in main"

  echo '- Test: `test ! -f broken.txt` (some note)' > CLAUDE.md
  task T7 broken.txt 'test -f broken.txt'
  touch "$tmp/wt/repo/T7/broken.txt"
  ci T7
  refuse T7 "failing Test: command"

  if command -v timeout >/dev/null || command -v gtimeout >/dev/null; then
    task T8 d.txt 'sleep 5'
    touch "$tmp/wt/repo/T8/d.txt"
    ci T8
    export VERIFY_TIMEOUT=1
    refuse T8 "timeout"
    unset VERIFY_TIMEOUT
  fi

  task T11 f.txt 'true'
  touch "$tmp/wt/repo/T11/f.txt"
  ci T11
  git -C "$tmp/wt/repo/T11" checkout -q -b elsewhere
  git -C "$tmp/wt/repo/T11" commit -q --allow-empty -m elsewhere
  refuse T11 "worktree on another branch"

  task T12 g.txt 'git commit -q --allow-empty -m sneaky'
  touch "$tmp/wt/repo/T12/g.txt"
  ci T12
  refuse T12 "commit made by verify"

  unset NAMES_NOT_SET
  task T9 e.txt '! grep -q "$NAMES_NOT_SET" e.txt'
  : > "$tmp/wt/repo/T9/e.txt"
  ci T9
  refuse T9 "unset variable"

  task T10 ok.txt 'touch leftover && test -f ok.txt'
  touch "$tmp/wt/repo/T10/ok.txt"
  ci T10
  bash "$SRC/scripts/wt-done.sh" T10 || fail "untracked file left by verify: refused"
  [ -f ok.txt ] || fail "untracked file left by verify: not merged"
  [ ! -d "$tmp/wt/repo/T10" ] || fail "untracked file left by verify: worktree kept"
  git rev-parse --verify -q task/T10 >/dev/null && fail "untracked file left by verify: branch kept"
  ;;
scope)
  list='a.txt, results/, docs/*.md'
  echo keep > other.txt
  task T2 "$list" 'true'
  echo a2 > "$tmp/wt/repo/T2/a.txt"
  echo changed > "$tmp/wt/repo/T2/other.txt"
  ci T2
  refuse T2 "changes unlisted file"
  grep -q other.txt "$tmp/out" || fail "error does not name other.txt"

  task T3 "$list" 'true'
  rm "$tmp/wt/repo/T3/other.txt"
  ci T3
  refuse T3 "deletes unlisted file"

  task T5 'renamed.txt' 'true'
  git -C "$tmp/wt/repo/T5" mv other.txt renamed.txt
  ci T5
  refuse T5 "renames unlisted file"

  task T6 'žluť.txt' 'true'
  echo x > "$tmp/wt/repo/T6/žluť.txt"
  ci T6
  bash "$SRC/scripts/wt-done.sh" T6 || fail "listed file with accents refused"

  task T4 "$list" 'true'
  mkdir -p "$tmp/wt/repo/T4/results/deep"
  echo a4 > "$tmp/wt/repo/T4/a.txt"
  echo '{}' > "$tmp/wt/repo/T4/results/deep/x.json"
  echo g > "$tmp/wt/repo/T4/docs/g.md"
  ci T4
  bash "$SRC/scripts/wt-done.sh" T4 || fail "listed files refused"
  [ -f results/deep/x.json ] || fail "listed files not merged"
  ;;
moved)
  echo bad > a.txt
  task T2 a.txt 'echo good > a.txt && grep -q good a.txt'
  echo worse > "$tmp/wt/repo/T2/a.txt"
  ci T2
  refuse T2 "check rewrites a tracked file"

  # the check itself moves main, as a second wt-done.sh running at the same time would
  task T3 b.txt "git -C $tmp/repo commit -q --allow-empty -m meanwhile"
  touch "$tmp/wt/repo/T3/b.txt"
  ci T3
  bash "$SRC/scripts/wt-done.sh" T3 && fail "main moved: accepted"
  [ ! -e b.txt ] || fail "main moved: merged"
  [ "$(fails T3)" -gt 0 ] || fail "main moved: no fail line"

  task T4 c.txt "git -C $tmp/repo checkout -q -b switched"
  touch "$tmp/wt/repo/T4/c.txt"
  ci T4
  refuse T4 "main switched"
  [ "$(git rev-parse switched)" = "$(git rev-parse main)" ] || fail "main switched: merged into the other branch"
  git checkout -q main

  task T5 d.txt 'true'
  touch "$tmp/wt/repo/T5/d.txt"
  ci T5
  echo half > half.txt
  git add half.txt
  refuse T5 "dirty main"
  git reset -q
  rm half.txt

  git -C "$tmp/wt/repo/T5" checkout -q -b elsewhere
  git commit -q --allow-empty -m later
  before=$(git -C "$tmp/wt/repo/T5" rev-parse HEAD)
  refuse T5 "worktree on another branch"
  [ "$(git -C "$tmp/wt/repo/T5" rev-parse HEAD)" = "$before" ] || fail "worktree on another branch: main merged into it"

  git -C "$tmp/wt/repo/T5" checkout -q task/T5
  git config status.showUntrackedFiles no
  touch "$tmp/wt/repo/T5/new.txt"
  refuse T5 "untracked file hidden by git config"
  ;;
neighbour)
  git init -q -b main "$tmp/other"
  mkdir "$tmp/other/docs"
  cp .gitignore "$tmp/other/"
  cp docs/TASKS.md "$tmp/other/docs/"
  git -C "$tmp/other" add -A
  git -C "$tmp/other" commit -q -m init
  bash "$SRC/scripts/wt-new.sh" T1
  (cd "$tmp/other" && bash "$SRC/scripts/wt-new.sh" T1) || fail "second product cannot open T1"
  touch "$tmp/wt/repo/T1/done.txt"
  ci T1
  before=$(git -C "$tmp/other" rev-parse main)
  (cd "$tmp/other" && bash "$SRC/scripts/wt-done.sh" T1) && fail "other merged using repo's work"
  bash "$SRC/scripts/wt-done.sh" T1 || fail "repo T1 not merged"
  [ -f done.txt ] || fail "not merged"
  [ -d "$tmp/wt/other/T1" ] || fail "other's worktree removed"
  [ "$(git -C "$tmp/other" rev-parse main)" = "$before" ] || fail "other's main changed"
  ;;
tick)
  t1=$(cat docs/TASKS.md)
  t10='- [ ] T10: x | files: ten.txt | verify: `true` -> exit 0'
  t11='- [ ] T11: x | files: b | verify: `true` -> exit 0'
  hand='- [x] T20: by hand | files: c | verify: `true` -> exit 0'
  printf '%s\n' '# Tasks' '' 'some prose' "$t1" "$hand" '## Later' "$t10" "$t11" > docs/TASKS.md
  git add -A
  git commit -q -m tasks
  cp docs/TASKS.md "$tmp/before"
  printf '0\tT10\tfail\n0\tT11\tdrop\n' > attempts.tsv
  # one failed run and one drop before T1 succeeds
  bash "$SRC/scripts/wt-new.sh" T1
  refuse T1 "failing verify"
  cmp -s docs/TASKS.md "$tmp/before" || fail "refused run changed TASKS.md"
  bash "$SRC/scripts/wt-drop.sh" T1
  # merged <id> <attempts>: one merge commit that already holds the tick
  merged() {
    bash "$SRC/scripts/wt-done.sh" "$1" || fail "$1 not merged"
    [ "$(git log -1 --format=%s)" = "$1" ] || fail "$1: last commit is not the merge"
    [ "$(git rev-list --parents -n1 HEAD | wc -w)" -eq 3 ] || fail "$1: not two parents"
    [ -z "$(git status --porcelain)" ] || fail "$1: main not clean"
    git log -1 --format=%b | grep -qx "Earlier-Attempts: $2" || fail "$1: expected Earlier-Attempts: $2"
  }
  # archived <line>: in TASKS-DONE.md exactly once, as committed
  archived() { [ "$(git show HEAD:docs/TASKS-DONE.md | grep -cxF -- "$1")" = 1 ] || fail "not archived once: $1"; }
  bash "$SRC/scripts/wt-new.sh" T1
  touch "$tmp/wt/repo/T1/done.txt"
  ci T1
  merged T1 2
  [ "$(git show HEAD:docs/TASKS.md)" = "$(printf '%s\n' '# Tasks' '' 'some prose' '## Later' "$t10" "$t11")" ] || fail "wrong TASKS.md after T1"
  archived "${t1/\[ \]/[x]}"
  archived "$hand"
  # an archive with other content is appended to
  { echo '# Done'; cat docs/TASKS-DONE.md; } > "$tmp/done"
  cp "$tmp/done" docs/TASKS-DONE.md
  git commit -q -am heading
  bash "$SRC/scripts/wt-new.sh" T10
  touch "$tmp/wt/repo/T10/ten.txt"
  ci T10
  merged T10 1
  [ "$(git show HEAD:docs/TASKS-DONE.md)" = "$(cat "$tmp/done"; printf '%s\n' "${t10/\[ \]/[x]}")" ] || fail "archive not appended to"
  [ "$(git show HEAD:docs/TASKS.md)" = "$(printf '%s\n' '# Tasks' '' 'some prose' '## Later' "$t11")" ] || fail "wrong TASKS.md after T10"
  # not_open <id> <case>: refused, main and both files unchanged
  not_open() {
    local main
    main=$(git rev-parse main)
    bash "$SRC/scripts/wt-done.sh" "$1" && fail "$2: accepted"
    [ "$(git rev-parse main)" = "$main" ] || fail "$2: main changed"
    [ -z "$(git status --porcelain)" ] || fail "$2: main not clean"
  }
  bash "$SRC/scripts/wt-new.sh" T1
  not_open T1 "merged id"
  bash "$SRC/scripts/wt-drop.sh" T1
  # an archived id used again
  task T1 again.txt 'true'
  touch "$tmp/wt/repo/T1/again.txt"
  ci T1
  not_open T1 "archived id reused"
  task T2 two.txt 'true'
  touch "$tmp/wt/repo/T2/two.txt"
  ci T2
  sed 's/^- \[ \] T2:/- [x] T2:/' docs/TASKS.md > "$tmp/ticked"
  cp "$tmp/ticked" docs/TASKS.md
  git commit -q -am 'tick T2'
  not_open T2 "ticked task"

  # an archive without a final newline, and lines with a byte that is not UTF-8
  printf '# Done' > docs/TASKS-DONE.md
  printf -- '- [ ] T30: Pr\374fung | files: c | verify: `true` -> exit 0\n' >> docs/TASKS.md
  printf -- '- [x] T31: Pr\374fung | files: c | verify: `true` -> exit 0\n' >> docs/TASKS.md
  task T3 three.txt 'true'
  touch "$tmp/wt/repo/T3/three.txt"
  ci T3
  export LC_ALL=C.UTF-8
  merged T3 0
  unset LC_ALL
  [ "$(sed -n 1p docs/TASKS-DONE.md)" = '# Done' ] || fail "archive without final newline: line joined"
  for i in 3 31; do [ "$(grep -ac "^- \[x\] T$i:" docs/TASKS-DONE.md)" = 1 ] || fail "T$i not archived"; done
  [ "$(grep -ac '^- \[ \] T30:' docs/TASKS.md)" = 1 ] || fail "open task with an odd byte lost"

  # the merge is refused by a hook while someone edits main
  echo text > again.md
  git add again.md
  git commit -q -m again
  task T4 four.txt 'true'
  touch "$tmp/wt/repo/T4/four.txt"
  ci T4
  mkdir -p .git/hooks
  printf '#!/bin/sh\necho note >> "%s"\nexit 1\n' "$tmp/repo/again.md" > .git/hooks/pre-merge-commit
  chmod +x .git/hooks/pre-merge-commit
  refuse T4 "merge hook fails"
  grep -q note again.md || fail "merge hook fails: edit on main lost"
  git rev-parse -q --verify MERGE_HEAD >/dev/null && fail "merge hook fails: main half merged"
  git checkout -q again.md
  [ -z "$(git status --porcelain)" ] || fail "merge hook fails: main not clean"
  rm .git/hooks/pre-merge-commit

  # the tick runs no commit hook (it could change or slow down what was tested), and needs no visible archive
  git rm -q docs/TASKS-DONE.md
  echo docs/TASKS-DONE.md >> .gitignore
  git commit -q -am 'ignore the archive'
  printf '#!/bin/sh\necho hook >> four.txt\ngit add four.txt\n' > .git/hooks/pre-commit
  chmod +x .git/hooks/pre-commit
  merged T4 1
  [ ! -s four.txt ] || fail "content added after the check was merged"
  archived '- [x] T4: x | files: four.txt | verify: `true` -> exit 0'
  rm .git/hooks/pre-commit

  # a read that fails must not merge a shortened file
  task T5 five.txt 'true'
  touch "$tmp/wt/repo/T5/five.txt"
  ci T5
  mkdir "$tmp/bin"
  for broken in 'grep:-v*' 'git:show*TASKS-DONE.md'; do
    tool=${broken%%:*}
    printf '#!/bin/sh\ncase "$*" in %s) exit 2 ;; esac\nexec %s "$@"\n' "${broken#*:}" "$(command -v "$tool")" > "$tmp/bin/$tool"
    chmod +x "$tmp/bin/$tool"
    PATH="$tmp/bin:$PATH" refuse T5 "$tool fails while ticking"
    rm "$tmp/bin/$tool"
  done

  # the result is logged even if the worktree cannot be removed
  git worktree lock "$tmp/wt/repo/T5"
  bash "$SRC/scripts/wt-done.sh" T5 && fail "locked worktree: no error"
  [ -f five.txt ] || fail "locked worktree: not merged"
  grep -q "$(printf '\tT5\tpass')" attempts.tsv || fail "locked worktree: merge not logged"
  ;;
syncpr)
  tpl=$tmp/tpl
  git init -q -b main "$tpl"
  cp -R "$SRC/scripts" "$SRC/.claude" "$tpl/"
  mkdir "$tpl/docs"
  echo 'step 1' > "$tpl/docs/PROGRAM.md"
  git -C "$tpl" add -A
  git -C "$tpl" commit -q -m tpl
  git init -q -b main "$tmp/prod"
  cp -R "$tpl/scripts" "$tpl/.claude" "$tpl/docs" "$tmp/prod/"
  git -C "$tmp/prod" add -A
  git -C "$tmp/prod" commit -q -m 'first commit'
  git clone -q --bare "$tmp/prod" "$tmp/prod.git"
  mkdir "$tmp/bin" "$tmp/gh"
  # a person's PR and issue, which the job must leave alone
  echo '1 open feature' > "$tmp/gh/pulls"
  echo '2 open A bug' > "$tmp/gh/issues"
  cat > "$tmp/bin/gh" <<'EOF'
#!/usr/bin/env bash
# fake gh: pulls and issues are "<number> <state> <branch or title>" lines; bodies in <kind>-<number>
# file refuse: no PR may be opened; file broken: the start of the call that fails
set -eu
cd "$GH_STATE"
shift
method=GET state='' name='' body='' filter=''
while [ $# -gt 0 ]; do
  case $1 in
    -X) method=$2; shift ;;
    -f)
      [ "$method" != GET ] || method=POST
      case $2 in state=*) state=${2#*=} ;; head=* | title=*) name=${2#*=} ;; body=*) body=${2#*=} ;; esac
      shift ;;
    --jq) filter=$2; shift ;;
    *) path=${1#repos/me/prod/} ;;
  esac
  shift
done
kind=${path%%[/?]*}
number=${path##*/}
# without the job's own filter, every open one is listed
only=''
case $filter in
  *'select(.head.label | startswith("me:template-sync/"))'*) only='^[0-9]+ open template-sync/' ;;
  *'select(.title == "The template sync needs you")'*) only='^[0-9]+ open The template sync needs you$' ;;
esac
if [ -e broken ] && [[ "$method $path" == "$(cat broken)"* ]]; then
  # like the real gh: an HTTP error prints its body on stdout, a lost connection prints nothing there
  [ "$kind" != pulls ] || echo '{"message":"Server Error"}'
  echo 'gh: Server Error (HTTP 502)' >&2
  exit 1
fi
case "$method $path" in
  'GET pulls?state=all&head=me:'*) awk -v b="${path##*:}" '$3 == b { print $1 }' pulls ;;
  "GET $kind?state=open"*) awk -v only="$only" '$2 == "open" && $0 ~ only { print $1 }' "$kind" ;;
  "POST $kind")
    [ "$kind" != pulls ] || [ ! -e refuse ] || { echo 'gh: GitHub Actions is not permitted to create or approve pull requests. (HTTP 403)' >&2; exit 1; }
    number=$(($(cat pulls issues | wc -l) + 1))
    echo "$number open $name" >> "$kind"
    echo "$body" > "$kind-$number" ;;
  "PATCH $kind/"*)
    [ -z "$body" ] || echo "$body" > "$kind-$number"
    [ -z "$state" ] || { awk -v n="$number" -v s="$state" '$1 == n { $2 = s } 1' "$kind" > new; mv new "$kind"; } ;;
  *) echo "fake gh: $method $path" >&2; exit 1 ;;
esac
EOF
  chmod +x "$tmp/bin/gh"
  export GH_STATE="$tmp/gh" PATH="$tmp/bin:$PATH" GITHUB_REPOSITORY=me/prod FACTORY_TEMPLATE_URL="file://$tpl"
  # change <line>: a new template version
  change() { echo "$1" >> "$tpl/docs/PROGRAM.md"; git -C "$tpl" commit -q -am "$1"; }
  # week <case> <exit code>: the job on a fresh checkout, as GitHub runs it, without a git identity
  weeks=0
  week() {
    weeks=$((weeks + 1))
    git clone -q "$tmp/prod.git" "$tmp/week-$weeks"
    rc=0
    (cd "$tmp/week-$weeks" && env -u GIT_AUTHOR_NAME -u GIT_AUTHOR_EMAIL -u GIT_COMMITTER_NAME -u GIT_COMMITTER_EMAIL \
      bash scripts/sync-pr.sh) > "$tmp/out" 2>&1 || rc=$?
    [ "$rc" = "$2" ] || { cat "$tmp/out"; fail "$1: exit $rc, expected $2"; }
  }
  # has <case> <pulls or issues> <list>: number and state of each
  has() { [ "$(cut -d' ' -f1,2 "$tmp/gh/$2" | paste -sd, -)" = "$3" ] || { cat "$tmp/gh/$2"; fail "$1: expected $2 '$3'"; }; }

  week "no change" 0
  has "no change" pulls '1 open'
  has "no change" issues '2 open'

  # the setting is off: visible as an issue; the next good run opens the PR and closes the issue
  change 'step 2'
  touch "$tmp/gh/refuse"
  week "PR refused" 1
  has "PR refused" pulls '1 open'
  has "PR refused" issues '2 open,3 open'
  grep -q 'not permitted to create' "$tmp/gh/issues-3" || fail "issue does not say what failed"
  grep -q 'Allow GitHub Actions to create' "$tmp/gh/issues-3" || fail "issue does not say what to do"
  echo 'GET issues' > "$tmp/gh/broken"
  week "issues cannot be listed" 1
  has "issues cannot be listed" issues '2 open,3 open'
  rm "$tmp/gh/refuse"
  echo 'GET pulls?state=all' > "$tmp/gh/broken"
  week "PRs cannot be listed" 1
  has "PRs cannot be listed" pulls '1 open'
  has "PRs cannot be listed" issues '2 open,3 open'
  grep -q 'HTTP 502' "$tmp/gh/issues-3" || fail "issue does not show the newest error"
  rm "$tmp/gh/broken"
  branch=$(git -C "$tmp/prod.git" for-each-ref --format='%(refname:short)' refs/heads/template-sync)
  git clone -q -b "$branch" "$tmp/prod.git" "$tmp/fix"
  git -C "$tmp/fix" commit -q --allow-empty -m 'fix by a person'
  git -C "$tmp/fix" push -q
  week "branch without a PR" 0
  has "branch without a PR" pulls '1 open,4 open'
  has "branch without a PR" issues '2 open,3 closed'
  grep -q "^4 open $branch$" "$tmp/gh/pulls" || fail "PR is not for the pushed branch"
  git -C "$tmp/prod.git" show "$branch:docs/PROGRAM.md" | grep -q 'step 2' || fail "pushed branch lacks the change"
  [ "$(git -C "$tmp/prod.git" log -1 --format=%s "$branch")" = 'fix by a person' ] || fail "a person's commit on the sync branch is lost"
  grep -q 'since template' "$tmp/gh/pulls-4" || fail "PR body lacks the sync message"

  week "PR waits" 0
  has "PR waits" pulls '1 open,4 open'
  sed 's/^4 open/4 closed/' "$tmp/gh/pulls" > "$tmp/gh/new"
  mv "$tmp/gh/new" "$tmp/gh/pulls"
  week "PR closed by a person" 0
  has "PR closed by a person" pulls '1 open,4 closed'

  # a newer version replaces the open PR
  change 'step 3'
  week "newer version" 0
  change 'step 4'
  week "newest version" 0
  has "newest version" pulls '1 open,4 closed,5 closed,6 open'
  grep -q 'Replaces #5' "$tmp/gh/pulls-6" || fail "new PR does not name the one it replaces"

  # a clash needs a person
  git clone -q "$tmp/prod.git" "$tmp/edit"
  echo 'our step' >> "$tmp/edit/docs/PROGRAM.md"
  git -C "$tmp/edit" commit -q -am ours
  git -C "$tmp/edit" push -q
  change 'step 5'
  week "clash" 1
  has "clash" pulls '1 open,4 closed,5 closed,6 open'
  has "clash" issues '2 open,3 closed,7 open'
  grep -q docs/PROGRAM.md "$tmp/gh/issues-7" || fail "issue does not name the clashing file"
  ;;
*) fail "unknown mode $mode" ;;
esac
echo PASS
