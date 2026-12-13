#!/usr/bin/env bash
# One-time setup on the hosting account (safe to re-run). Run over SSH:
#   ssh nyumba_a1@65.98.108.61 'bash -s' < deploy/server_setup.sh
set -euo pipefail
REPO="${REPO:-https://github.com/biivincent4/nyumba-direct.git}"
DOMAIN="${DOMAIN:-nyumba.af.ke}"

[ -d "$HOME/app/.git" ] || git clone "$REPO" "$HOME/app"
mkdir -p "$HOME/data/media"

if [ ! -x "$HOME/venv/bin/pip" ]; then
  python3 -m venv --without-pip "$HOME/venv"
  curl -sSL https://bootstrap.pypa.io/get-pip.py -o /tmp/get-pip.py
  "$HOME/venv/bin/python" /tmp/get-pip.py -q
  rm -f /tmp/get-pip.py
fi

if [ ! -f "$HOME/nyumba.env" ]; then
  umask 077
  SECRET=$("$HOME/venv/bin/python" -c 'import secrets; print(secrets.token_urlsafe(50))')
  cat > "$HOME/nyumba.env" <<ENV
DJANGO_DEBUG=0
DJANGO_SECRET_KEY=$SECRET
DJANGO_ALLOWED_HOSTS=$DOMAIN
DJANGO_CSRF_TRUSTED_ORIGINS=https://$DOMAIN
DJANGO_DATA_DIR=$HOME/data
PORT=3000
WEB_CONCURRENCY=3
# Uncomment and set to turn on Claude for the AI features:
# ANTHROPIC_API_KEY=
ENV
  echo "Created ~/nyumba.env with a new secret key."
fi
chmod +x "$HOME/app/bin/"*
echo "Server setup done."
