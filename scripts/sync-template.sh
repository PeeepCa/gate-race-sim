#!/usr/bin/env bash
# Merge what changed in the template since the last sync into this product, on branch template-sync/<sha>.
set -eu
url=${FACTORY_TEMPLATE_URL:-https://github.com/PeeepCa/claude-factory-template.git}
owned=(scripts .claude docs/PROGRAM.md)
cd "$(git rev-parse --show-toplevel)"
[ ! -f .factory/TEMPLATE ] || { echo "template itself, or product not scaffolded yet" >&2; exit 1; }
[ "$(git branch --show-current)" = main ] || { echo "not on main" >&2; exit 1; }
[ -z "$(git status --porcelain)" ] || { echo "main is dirty" >&2; exit 1; }
git fetch -q "$url" main
new=$(git rev-parse FETCH_HEAD)
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT

# the template commit this product has: written by the last sync, else the newest version whose files are
# all in some commit of the product (it starts as a copy), or an older such version that has more files
found=
base=$(tr -d ' \r\n' 2>/dev/null < .factory/base || true)
if [ -z "$base" ]; then
  found=" (no .factory/base yet, found by comparing files)"
  for c in $(git rev-list HEAD -- "${owned[@]}"); do git ls-tree -r "$c" -- "${owned[@]}" | sort > "$tmp/product-$c"; done
  for t in $(git rev-list "$new" -- "${owned[@]}"); do
    git ls-tree -r "$t" -- "${owned[@]}" | sort > "$tmp/$t"
    [ -z "$base" ] || [ -z "$(comm -23 "$tmp/$base" "$tmp/$t")" ] || continue
    for c in "$tmp"/product-*; do
      [ -e "$c" ] || continue
      [ -n "$(comm -23 "$tmp/$t" "$c")" ] || { base=$t; break; }
    done
  done
fi
git merge-base --is-ancestor "$base" "$new" 2>/dev/null || {
  echo "cannot tell which template version this product has: write that template commit's full id to .factory/base, commit and run again" >&2
  exit 1
}

# only <commit> [parent]: a commit with nothing but the template-owned files of <commit>
only() {
  git ls-tree -r "$1" -- "${owned[@]}" | GIT_INDEX_FILE="$tmp/index-$1" git update-index --index-info &&
    git commit-tree ${2:+-p "$2"} -m "$1" "$(GIT_INDEX_FILE="$tmp/index-$1" git write-tree)"
}
before=$(only "$base")
after=$(only "$new" "$before")
if git diff --quiet "$before" "$after"; then
  echo "up to date"
  exit 0
fi

# git does not protect ignored files
ignored=$(comm -12 <(git ls-files -o -- "${owned[@]}" | sort) <(git ls-tree -r --name-only "$after" | sort))
[ -z "$ignored" ] || { printf 'ignored here, but the template has them too; move them away first:\n%s\n' "$ignored" >&2; exit 1; }

branch=template-sync/$(git rev-parse --short "$new")
{
  printf 'Sync from template %s\n\n' "$(git rev-parse --short "$new")"
  echo "Merged the changes of scripts/, .claude/ and docs/PROGRAM.md since template $(git rev-parse --short "$base")$found."
  for f in .github/workflows/factory-check.yml .github/workflows/template-sync.yml; do
    [ "$(git rev-parse -q --verify "HEAD:$f")" = "$(git rev-parse -q --verify "$new:$f")" ] ||
      echo "- $f is not the template's version. A sync never changes workflow files: copy it by hand if you want it."
  done
  rules=$(git diff --no-color "$base" "$new" -- CLAUDE.md)
  [ -z "$rules" ] || printf '\nCLAUDE.md is yours. The template changed its own like this, take over what fits:\n\n```diff\n%s\n```\n' "$rules"
} > "$tmp/message"
git checkout -q -b "$branch"
if ! git cherry-pick --no-commit "$after" > "$tmp/log" 2>&1; then
  clashes=$(git -c core.quotePath=false diff --name-only --diff-filter=U)
  if [ -z "$clashes" ]; then
    cat "$tmp/log" >&2
    git reset -q --merge
    git checkout -q main
    git branch -q -D "$branch"
    exit 1
  fi
  # deleted here and changed in the template (stages 1 and 3 only): stays deleted
  while IFS= read -r f; do
    [ "$(git ls-files -u -- "$f" | cut -f1 | cut -d' ' -f3 | tr -d '\n')" = 13 ] || continue
    git rm -qf -- "$f" > /dev/null
    echo "- $f stays deleted here; the template changed it." >> "$tmp/message"
  done <<< "$clashes"
fi
mkdir -p .factory
echo "$new" > .factory/base
git add -f .factory/base
clashes=$(git -c core.quotePath=false diff --name-only --diff-filter=U)
if [ -n "$clashes" ]; then
  cp "$tmp/message" "$(git rev-parse --git-dir)/MERGE_MSG"
  echo "changed both here and in the template, fix these files on $branch, then run: git add -A && git commit --no-edit" >&2
  echo "$clashes" >&2
  exit 2
fi
git commit -q -F "$tmp/message"
echo "$branch"
