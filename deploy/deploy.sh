#!/usr/bin/env bash
# Updates the live site to the latest main. Run on the server as your own
# (sudo-capable) user:  /srv/elo/deploy/deploy.sh
# or from your computer:  ssh you@server /srv/elo/deploy/deploy.sh
set -euo pipefail

as_elo() { sudo -u elo -H "$@"; }

cd /srv/elo
as_elo git pull --ff-only

as_elo backend/.venv/bin/pip install --quiet -r backend/requirements.txt

cd frontend
as_elo npm ci --no-audit --no-fund
as_elo env VITE_API_URL=/api npm run build

# Back up, then bring the database up to the latest migration, before the
# new code starts. Either failing stops the deploy (set -e) and leaves the
# running server alone. The app would also migrate on startup; doing it here
# first means a failed migration shows up as a failed deploy, not a crash loop.
sudo systemctl start elo-backup
sudo systemctl start elo-migrate

sudo systemctl restart elo
sleep 2
systemctl is-active --quiet elo && echo "Deployed $(git -C /srv/elo log -1 --format='%h %s')"
