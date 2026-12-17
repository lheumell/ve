#!/usr/bin/env bash
# Collecte du jour puis publication sur GitHub Pages. Lancé chaque matin par cron.
set -euo pipefail
cd "$(dirname "$0")"
exec 9>.publish.lock
flock -n 9 || { echo "déjà en cours"; exit 0; }

echo "=== $(date '+%Y-%m-%d %H:%M') ==="
python3 veille.py "$@"

if [ -n "$(git status --porcelain docs/voitures.json)" ]; then
  git add docs/voitures.json
  git commit -q -m "prix du $(date '+%Y-%m-%d')" -- docs/voitures.json
  git push -q
  echo "publié"
fi
