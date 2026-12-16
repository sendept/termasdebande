#!/bin/bash
# Runs on the owner's Mac (via launchd, every 3 hours).
# embalses.net blocks data-centre servers (DreamHost, GitHub) but not home
# connections, so the Mac fetches the official weekly figure, saves it to
# data/water-level.json and pushes it to GitHub. The site reads it from there.

REPO="$(cd "$(dirname "$0")/.." && pwd)"
cd "$REPO" || exit 1
export PATH="/usr/bin:/bin:/usr/sbin:/sbin:/opt/homebrew/bin:/usr/local/bin"

echo "=== $(date '+%Y-%m-%d %H:%M:%S') ==="

git pull --rebase --autostash -q || { echo "git pull failed"; exit 1; }

python3 scripts/fetch-water-level.py || exit 1

if git diff --quiet -- data/water-level.json; then
  echo "No change"
  exit 0
fi

git add data/water-level.json
git commit -q -m "Update water level" -- data/water-level.json
git push -q && echo "Pushed new water level"
