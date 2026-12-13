#!/usr/bin/env bash
# Runs on the server during each deploy: update code, dependencies, database and static files.
set -euo pipefail
cd "$HOME/app"
git fetch -q origin main
git reset -q --hard origin/main
chmod +x bin/*
"$HOME/venv/bin/pip" install -q --disable-pip-version-check -r requirements.txt
bin/manage migrate --noinput
bin/manage seed_rbac --verbosity 0
bin/manage collectstatic --noinput --verbosity 0
bin/manage check --deploy --fail-level ERROR
# Stop gunicorn; the hosting worker process restarts it automatically with the new code.
pkill -f "gunicorn config.wsgi" || true
echo "Server updated at $(date -u +%FT%TZ) to $(git rev-parse --short HEAD)."
