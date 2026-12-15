# Deploying to a single VPS

One small Linux server runs everything:

```
https://profilelaboratory.com ──► Caddy (HTTPS, automatic certificates)
                         ├─ /api/*  → uvicorn on 127.0.0.1:8000 (one process, systemd: elo)
                         └─ /*      → frontend/dist (static, index.html fallback)
/var/lib/elo/elo.db, /var/lib/elo/photos/   (data, on the server's disk)
/etc/elo/elo.env                             (settings and secrets)
systemd timers: weekly report (Mon 08:00 PT), backup (nightly 03:30 PT)
```

Frontend and API share one origin, so the browser needs no CORS, and the
frontend is built with `VITE_API_URL=/api`.

## Before the server: accounts and DNS

1. **Domain.** Buy one (Cloudflare Registrar or Porkbun).
2. **Email.** Make a Resend account, add the domain, and add the DNS records
   it shows (SPF, DKIM). Verification can take a while, so do this early.
   Create an API key with sending access only.
3. **Backups (optional but recommended).** A Backblaze B2 or Cloudflare R2
   bucket and an access key for it.

## Create the server

Hetzner CX22 (or any VPS with 2 GB+ RAM), **Debian 13**, with your SSH
public key added at creation. Then point DNS at it: an `A` record for
`profilelaboratory.com` and `www` to the server's IPv4 (and `AAAA` for IPv6).

Log in as root once, make your own user, and lock SSH down:

```bash
adduser caleb && usermod -aG sudo caleb
rsync --archive --chown=caleb:caleb ~/.ssh /home/caleb
# In /etc/ssh/sshd_config: PermitRootLogin no, PasswordAuthentication no
systemctl restart ssh
```

From here on, log in as your own user. Firewall and automatic security updates:

```bash
sudo apt update && sudo apt upgrade -y
sudo apt install -y ufw unattended-upgrades git python3-venv nodejs npm rclone
sudo ufw allow OpenSSH && sudo ufw allow 80 && sudo ufw allow 443 && sudo ufw enable
sudo dpkg-reconfigure -plow unattended-upgrades
```

Install Caddy from its own repository (https://caddyserver.com/docs/install#debian-ubuntu-raspbian).

## Install the app

```bash
sudo adduser --system --group --home /home/elo --shell /bin/bash elo
sudo mkdir -p /srv/elo /var/lib/elo /etc/elo
sudo chown elo:elo /srv/elo /var/lib/elo
```

The repository is private, so give the server a read-only deploy key:

```bash
sudo -u elo mkdir -p -m 700 /home/elo/.ssh
sudo -u elo -H ssh-keygen -t ed25519 -N "" -f /home/elo/.ssh/id_ed25519
sudo cat /home/elo/.ssh/id_ed25519.pub
```

Add that key on GitHub under the repo's Settings → Deploy keys (read-only), then:

```bash
sudo -u elo -H git clone git@github.com:calebmgshort/dating-profile-elo.git /srv/elo
sudo -u elo -H python3 -m venv /srv/elo/backend/.venv
```

Settings:

```bash
sudo cp /srv/elo/deploy/elo.env.example /etc/elo/elo.env
sudo chown root:elo /etc/elo/elo.env && sudo chmod 640 /etc/elo/elo.env
sudo nano /etc/elo/elo.env
```

Services, timers and Caddy:

```bash
sudo cp /srv/elo/deploy/systemd/* /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable elo elo-report.timer elo-backup.timer
sudo cp /srv/elo/deploy/Caddyfile /etc/caddy/Caddyfile
sudo systemctl reload caddy
```

First deploy (also builds the frontend and starts the API):

```bash
/srv/elo/deploy/deploy.sh
```

For backups to B2/R2, run `sudo -u elo -H rclone config`, then set
`BACKUP_REMOTE=<remote>:<bucket>` in `/etc/elo/elo.env`.

## Day to day

| What | Command |
|---|---|
| Deploy the latest `main` | `ssh you@server /srv/elo/deploy/deploy.sh` |
| API logs | `journalctl -u elo -f` |
| Run a backup now | `sudo systemctl start elo-backup && journalctl -u elo-backup -n 20` |
| See the timers | `systemctl list-timers 'elo-*'` |
| Send the report now | `sudo systemctl start elo-report` |
| Which migration the database is at | `cd /srv/elo/backend && sudo -u elo env $(sudo grep ^DATABASE_URL /etc/elo/elo.env) .venv/bin/alembic current` |
| Migration logs | `journalctl -u elo-migrate -n 50` |

**Schema changes** ship as migration files in `backend/alembic/versions/`.
`deploy.sh` backs up the database and runs them (`elo-migrate`) before
restarting the API. If a migration fails, the deploy stops with the old
server still running; fix the migration, or restore the backup it just took.

**Restore** (test this once before launch): stop `elo`, unzip a backup
over `/var/lib/elo/elo.db` (`gunzip -c elo-….db.gz > /var/lib/elo/elo.db`,
as the elo user), copy the photos back with `rclone copy`, start `elo`.
