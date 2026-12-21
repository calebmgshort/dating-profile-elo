#!/usr/bin/env bash
# Updates the live site to the latest main. Run on the server as your own
# (sudo-capable) user:  /srv/profilelab/deploy/deploy.sh
# or from your computer:  ssh -t you@server /srv/profilelab/deploy/deploy.sh
# (-t gives sudo a terminal to ask for your password in.)
set -euo pipefail

as_app() { sudo -u profilelab -H "$@"; }

cd /srv/profilelab
as_app git pull --ff-only

as_app backend/.venv/bin/pip install --quiet -r backend/requirements.txt

cd frontend
as_app npm ci --no-audit --no-fund
as_app env VITE_API_URL=/api npm run build

# Back up, then bring the database up to the latest migration, before the
# new code starts. Either failing stops the deploy (set -e) and leaves the
# running server alone. The app would also migrate on startup; doing it here
# first means a failed migration shows up as a failed deploy, not a crash loop.
sudo systemctl start profilelab-backup
sudo systemctl start profilelab-migrate

sudo systemctl restart profilelab
sleep 2
systemctl is-active --quiet profilelab && echo "Deployed $(as_app git -C /srv/profilelab log -1 --format='%h %s')"
