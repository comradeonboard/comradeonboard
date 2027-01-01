#!/usr/bin/env bash
set -euo pipefail

export GH_TOKEN="${AUTO_TOKEN}"
STATE_FILE=".auto-loop-state"
WORK_DIR="$(pwd)"

# Fetch all owned repos (newest first), skipping forks, archived and empty repos
mapfile -t REPOS < <(gh api --paginate "user/repos?per_page=100&affiliation=owner" \
  --jq '.[] | select(.fork == false and .archived == false and (.default_branch != null and .default_branch != "")) | "\(.created_at)\t\(.name)\t\(.default_branch)"' | sort -r)

COUNT=${#REPOS[@]}
if [ "$COUNT" -eq 0 ]; then
  echo "No repos found."
  exit 0
fi

# Pointer = name of last repo we committed to
LAST=""
if [ -f "$STATE_FILE" ]; then
  LAST=$(head -n 1 "$STATE_FILE" | tr -d '\r' || true)
fi

IDX=0
if [ -n "$LAST" ]; then
  FOUND=-1
  for i in "${!REPOS[@]}"; do
    NAME=$(printf '%s' "${REPOS[$i]}" | cut -f2)
    if [ "$NAME" = "$LAST" ]; then
      FOUND=$i
      break
    fi
  done
  if [ "$FOUND" -ge 0 ]; then
    IDX=$(( (FOUND + 1) % COUNT ))
  else
    IDX=0
  fi
fi

REPO=$(printf '%s' "${REPOS[$IDX]}" | cut -f2)
BRANCH=$(printf '%s' "${REPOS[$IDX]}" | cut -f3)
echo "Next repo ($((IDX + 1))/$COUNT): $REPO ($BRANCH)"

TMP=$(mktemp -d)
trap 'rm -rf "$TMP"' EXIT

if git clone --quiet --depth 1 --branch "$BRANCH" \
  "https://x-access-token:${AUTO_TOKEN}@github.com/comradeonboard/${REPO}.git" "$TMP/repo"; then
  (
    cd "$TMP/repo"
    git remote set-url origin "https://github.com/comradeonboard/${REPO}.git"
    git config user.name "comradeonboard"
    git config user.email "180728229+comradeonboard@users.noreply.github.com"
    date -u >> .auto-activity.log
    git add .auto-activity.log
    git commit --quiet -m "chore: activity update [skip ci]"
    AUTH_B64=$(printf 'x-access-token:%s' "$AUTO_TOKEN" | base64 | tr -d '\n')
    if git -c http.extraheader="AUTHORIZATION: basic $AUTH_B64" push --quiet origin "HEAD:$BRANCH"; then
      echo "Committed to $REPO"
    else
      echo "Push failed for $REPO (protected branch?) — continuing loop."
    fi
  )
else
  echo "Clone failed for $REPO — continuing loop."
fi

# Advance pointer and save it in the profile repo
cd "$WORK_DIR"
printf '%s\n' "$REPO" > "$STATE_FILE"
git config user.name "comradeonboard"
git config user.email "180728229+comradeonboard@users.noreply.github.com"
git add "$STATE_FILE"
git diff --cached --quiet || git commit --quiet -m "chore: rotate repo pointer [skip ci]"
git pull --rebase --quiet origin main
git push --quiet origin main
