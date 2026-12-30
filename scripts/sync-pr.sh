#!/usr/bin/env bash
# The weekly job (.github/workflows/template-sync.yml): sync, push the branch and open its PR.
# A red scheduled run is easy to miss, so a failure also opens an issue.
set -eu
repo=${GITHUB_REPOSITORY:?runs in GitHub Actions only}
cd "$(git rev-parse --show-toplevel)"

if [ "${1:-}" != run ]; then
  [ ! -f .factory/TEMPLATE ] || { echo "not scaffolded yet"; exit 0; }
  rc=0
  log=$(bash scripts/sync-pr.sh run 2>&1) || rc=$?
  echo "$log"
  title='The template sync needs you'
  issue=$(gh api "repos/$repo/issues?state=open&per_page=100" --jq "[.[] | select(.title == \"$title\") | .number][0] // empty")
  if [ "$rc" = 0 ]; then
    [ -z "$issue" ] || gh api -X PATCH "repos/$repo/issues/$issue" -f state=closed > /dev/null
    exit 0
  fi
  body=$(printf 'The weekly template sync failed:\n\n```\n%s\n```\n\n' "$log"
    echo '- "not permitted to create or approve pull requests": tick **Settings > Actions > General > Allow GitHub Actions to create and approve pull requests**. The next run opens the PR.'
    echo '- Anything else: ask Claude to run `bash scripts/sync-template.sh` in this repo and to open the PR.'
    echo
    echo 'This issue closes by itself after the next good run.')
  if [ -n "$issue" ]; then
    gh api -X PATCH "repos/$repo/issues/$issue" -f body="$body" > /dev/null
  else
    gh api "repos/$repo/issues" -f title="$title" -f body="$body" > /dev/null
  fi
  exit 1
fi

export GIT_AUTHOR_NAME='github-actions[bot]' GIT_AUTHOR_EMAIL='41898282+github-actions[bot]@users.noreply.github.com'
export GIT_COMMITTER_NAME=$GIT_AUTHOR_NAME GIT_COMMITTER_EMAIL=$GIT_AUTHOR_EMAIL
branch=$(bash scripts/sync-template.sh)
echo "$branch"
case $branch in template-sync/*) ;; *) exit 0 ;; esac
pr=$(gh api "repos/$repo/pulls?state=all&head=${repo%%/*}:$branch" --jq '.[].number')
if [ -n "$pr" ]; then
  echo "$branch already has a PR"
  exit 0
fi
# an earlier run may have pushed the branch and then failed to open the PR
git ls-remote --exit-code origin "refs/heads/$branch" > /dev/null || git push -q origin "$branch"
older=$(gh api "repos/$repo/pulls?state=open&per_page=100" --jq ".[] | select(.head.label | startswith(\"${repo%%/*}:template-sync/\")) | .number")
body=$(git log -1 --format=%b)
for n in $older; do body="$body"$'\n\n'"Replaces #$n."; done
gh api "repos/$repo/pulls" -f title="Sync from factory template" -f head="$branch" -f base=main -f body="$body" --jq .html_url
for n in $older; do gh api -X PATCH "repos/$repo/pulls/$n" -f state=closed > /dev/null; done
