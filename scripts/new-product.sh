#!/usr/bin/env bash
# Create <owner>/<name> from this template, clone it to [dir]. Safe to rerun.
set -eu
name=${1:?usage: new-product.sh <name> [dir]}
dest=${2:-$PWD/$name}
owner=${FACTORY_OWNER:-PeeepCa}
tpl=${FACTORY_TEMPLATE:-PeeepCa/claude-factory-template}
base=${FACTORY_REMOTE_BASE:-https://github.com/$owner}
SRC=$(cd "$(dirname "$0")/.." && pwd)
[ ! -e "$dest" ] || { echo "$dest already exists" >&2; exit 1; }
want=""
if ! gh api "repos/$owner/$name" >/dev/null 2>&1; then
  if gh api -X POST "repos/$tpl/generate" -f owner="$owner" -f name="$name" -F private=true >/dev/null 2>&1; then
    want=scripts/wt-new.sh # generate copies files asynchronously
  else
    gh api -X POST user/repos -f name="$name" -F private=true >/dev/null
  fi
fi
for _ in 1 2 3 4 5 6 7 8 9 10; do
  git clone -q "$base/$name.git" "$dest" 2>/dev/null && { [ -z "$want" ] || [ -f "$dest/$want" ]; } && break
  rm -rf "$dest"
  sleep 3
done
[ -d "$dest" ] || { echo "$owner/$name exists but cannot be cloned; in a Claude thread attach it with add_repo, then rerun" >&2; exit 2; }
cd "$dest"
if [ ! -f scripts/wt-new.sh ] && [ -n "$(git for-each-ref refs/remotes)" ]; then
  echo "$owner/$name already has commits but was not created by the factory; use the existing-project skill for it" >&2
  cd "$OLDPWD" && rm -rf "$dest"
  exit 1
fi
if [ ! -f scripts/wt-new.sh ]; then
  git checkout -q -B main
  mkdir -p docs
  cp -R "$SRC/scripts" "$SRC/.claude" "$SRC/.factory" "$SRC/.github" "$SRC/.gitignore" .
  cp "$SRC/docs/PROGRAM.md" "$SRC/docs/DECISIONS.md" "$SRC/docs/GLOSSARY.md" docs/
  git add -A
  git commit -qm "Start from $tpl"
  git push -q -u origin main
fi
echo "$dest"
