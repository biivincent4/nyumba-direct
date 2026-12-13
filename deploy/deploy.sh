#!/usr/bin/env bash
# Deploy the current main branch to nyumba.af.ke. Run from the project root in Git Bash:
#   bash deploy/deploy.sh
set -euo pipefail
HOST="${HOST:-nyumba_a1@65.98.108.61}"
KEY="${KEY:-$HOME/.ssh/nyumba_hosting}"
SSH=(ssh -i "$KEY" -o ConnectTimeout=20 "$HOST")

cd "$(dirname "$0")/.."
if [ -n "$(git status --porcelain)" ]; then
  echo "Commit your changes first (the server deploys what is on GitHub)." >&2; exit 1
fi
git push -q origin main

echo "Building the React app..."
(cd frontend && { [ -d node_modules ] || npm install --no-audit --no-fund; } && npm run build)

echo "Uploading the built frontend..."
tar -C frontend/dist -czf - . | "${SSH[@]}" 'mkdir -p ~/app/frontend && rm -rf ~/app/frontend/dist.new && mkdir ~/app/frontend/dist.new && tar -xzf - -C ~/app/frontend/dist.new'

echo "Updating the server..."
"${SSH[@]}" 'bash -s' < deploy/server_update.sh
"${SSH[@]}" 'rm -rf ~/app/frontend/dist && mv ~/app/frontend/dist.new ~/app/frontend/dist && (pkill -f "gunicorn config.wsgi" || true)'
echo "Done: https://nyumba.af.ke"
