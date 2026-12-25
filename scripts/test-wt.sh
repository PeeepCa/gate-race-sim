#!/usr/bin/env bash
set -eu
SRC=$(cd "$(dirname "$0")/.." && pwd)
mode=${1:?usage: test-wt.sh new|done}
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
export GIT_AUTHOR_NAME=t GIT_AUTHOR_EMAIL=t@t GIT_COMMITTER_NAME=t GIT_COMMITTER_EMAIL=t@t
git init -q -b main "$tmp/repo"
cd "$tmp/repo"
mkdir docs
cp "$SRC/.gitignore" .
printf -- '- [ ] T1: x | files: done.txt | verify: `test -f done.txt` -> exit 0\n' > docs/TASKS.md
git add -A
git commit -q -m init
fail() { echo "FAIL: $*"; exit 1; }
case $mode in
new)
  bash "$SRC/scripts/wt-new.sh" T1
  [ -d "$tmp/wt/T1" ] || fail "no worktree"
  [ "$(git -C "$tmp/wt/T1" branch --show-current)" = task/T1 ] || fail "wrong branch"
  echo dirty > junk
  bash "$SRC/scripts/wt-new.sh" T2 2>/dev/null && fail "dirty main accepted"
  ;;
done)
  bash "$SRC/scripts/wt-new.sh" T1
  bash "$SRC/scripts/wt-done.sh" T1 2>/dev/null && fail "merged on failing verify"
  [ -d "$tmp/wt/T1" ] || fail "worktree removed on failure"
  touch "$tmp/wt/T1/done.txt"
  git -C "$tmp/wt/T1" add -A
  git -C "$tmp/wt/T1" commit -q -m T1
  bash "$SRC/scripts/wt-done.sh" T1
  [ -f done.txt ] || fail "not merged"
  [ ! -d "$tmp/wt/T1" ] || fail "worktree kept"
  git rev-parse --verify -q task/T1 >/dev/null && fail "branch kept"
  ;;
drop)
  bash "$SRC/scripts/wt-new.sh" T1
  git -C "$tmp/wt/T1" commit -q --allow-empty -m wip
  touch "$tmp/wt/T1/uncommitted"
  bash "$SRC/scripts/wt-drop.sh" T1
  [ ! -d "$tmp/wt/T1" ] || fail "worktree kept"
  git rev-parse --verify -q task/T1 >/dev/null && fail "branch kept"
  ;;
log)
  bash "$SRC/scripts/wt-new.sh" T1
  bash "$SRC/scripts/wt-done.sh" T1 2>/dev/null && fail "merged on failing verify"
  grep -q "$(printf '\tT1\tfail')" attempts.tsv || fail "no fail line"
  touch "$tmp/wt/T1/done.txt"
  git -C "$tmp/wt/T1" add -A
  git -C "$tmp/wt/T1" commit -q -m T1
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
  for f in scripts/wt-new.sh .claude/agents/implementer.md docs/PROGRAM.md .factory/TEMPLATE .gitignore; do
    [ -f "$tmp/demo/$f" ] || fail "missing $f"
  done
  git -C "$tmp/remote/demo.git" rev-parse -q --verify main >/dev/null || fail "not pushed"
  rm -rf "$tmp/demo"
  bash "$SRC/scripts/new-product.sh" demo "$tmp/demo" || fail "rerun failed"
  [ "$(git -C "$tmp/remote/demo.git" rev-list --count main)" = 1 ] || fail "rerun committed again"
  ;;
sync)
  git init -q -b main "$tmp/tpl"
  cp -R "$SRC/scripts" "$SRC/.claude" "$tmp/tpl/"
  mkdir "$tmp/tpl/docs"
  cp "$SRC/docs/PROGRAM.md" "$tmp/tpl/docs/"
  git -C "$tmp/tpl" add -A
  git -C "$tmp/tpl" commit -q -m tpl
  git clone -q "$tmp/tpl" "$tmp/prod"
  cd "$tmp/prod"
  export FACTORY_TEMPLATE_URL="file://$tmp/tpl"
  bash "$SRC/scripts/sync-template.sh" | grep -q "up to date" || fail "diff on identical"
  [ -z "$(git branch --list 'template-sync/*')" ] || fail "branch left when up to date"
  echo extra >> "$tmp/tpl/docs/PROGRAM.md"
  git -C "$tmp/tpl" commit -q -am change
  echo mine > mine.txt
  git add mine.txt
  git commit -q -m mine
  bash "$SRC/scripts/sync-template.sh"
  git branch --show-current | grep -q '^template-sync/' || fail "no sync branch"
  tail -1 docs/PROGRAM.md | grep -q extra || fail "change not synced"
  [ -f mine.txt ] || fail "product file lost"
  ;;
*) fail "unknown mode $mode" ;;
esac
echo PASS
