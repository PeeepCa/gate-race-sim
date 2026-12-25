#!/usr/bin/env bash
# Bring template-owned files into this product repo on branch template-sync/<sha>.
set -eu
url=${FACTORY_TEMPLATE_URL:-https://github.com/PeeepCa/claude-factory-template.git}
cd "$(git rev-parse --show-toplevel)"
[ ! -f .factory/TEMPLATE ] || { echo "template itself, or product not scaffolded yet" >&2; exit 1; }
[ "$(git branch --show-current)" = main ] || { echo "not on main" >&2; exit 1; }
[ -z "$(git status --porcelain)" ] || { echo "main is dirty" >&2; exit 1; }
git fetch -q --depth 1 "$url" main
sha=$(git rev-parse --short FETCH_HEAD)
git checkout -q -b "template-sync/$sha"
git checkout FETCH_HEAD -- scripts .claude docs/PROGRAM.md
if git diff --cached --quiet; then
  git checkout -q main
  git branch -q -D "template-sync/$sha"
  echo "up to date"
  exit 0
fi
git commit -q -m "Sync from template $sha"
echo "template-sync/$sha"
