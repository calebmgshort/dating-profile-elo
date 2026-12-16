# Deploying to a single VPS

One small Linux server runs everything:

```
https://profilelaboratory.com ──► Caddy (HTTPS, automatic certificates)
                         ├─ /api/*  → uvicorn on 127.0.0.1:8000 (one process, systemd: profilelab)
                         └─ /*      → frontend/dist (static, index.html fallback)
/var/lib/profilelab/profilelab.db, /var/lib/profilelab/photos/   (data, on the server's disk)
/etc/profilelab/profilelab.env                             (settings and secrets)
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
sudo apt install -y ufw unattended-upgrades git python3-venv nodejs npm rclone caddy
sudo ufw allow OpenSSH && sudo ufw allow 80 && sudo ufw allow 443 && sudo ufw enable
sudo dpkg-reconfigure -plow unattended-upgrades
```

Caddy comes from Debian's own packages (installed above), so the automatic
security updates cover it too.

## Install the app

```bash
sudo adduser --system --group --home /home/profilelab --shell /bin/bash profilelab
sudo mkdir -p /srv/profilelab /var/lib/profilelab /etc/profilelab
sudo chown profilelab:profilelab /srv/profilelab /var/lib/profilelab
```

The repository is private, so give the server a read-only deploy key:

```bash
sudo -u profilelab mkdir -p -m 700 /home/profilelab/.ssh
sudo -u profilelab -H ssh-keygen -t ed25519 -N "" -f /home/profilelab/.ssh/id_ed25519
sudo cat /home/profilelab/.ssh/id_ed25519.pub
```

Add that key on GitHub under the repo's Settings → Deploy keys (read-only), then:

```bash
sudo -u profilelab -H git clone git@github.com:calebmgshort/dating-profile-elo.git /srv/profilelab
sudo -u profilelab -H python3 -m venv /srv/profilelab/backend/.venv
```

Settings:

```bash
sudo cp /srv/profilelab/deploy/profilelab.env.example /etc/profilelab/profilelab.env
sudo chown root:profilelab /etc/profilelab/profilelab.env && sudo chmod 640 /etc/profilelab/profilelab.env
sudo nano /etc/profilelab/profilelab.env
```

Services, timers and Caddy:

```bash
sudo cp /srv/profilelab/deploy/systemd/* /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable profilelab profilelab-report.timer profilelab-backup.timer
sudo cp /srv/profilelab/deploy/Caddyfile /etc/caddy/Caddyfile
sudo systemctl reload caddy
```

First deploy (also builds the frontend and starts the API):

```bash
/srv/profilelab/deploy/deploy.sh
```

For backups to B2/R2, run `sudo -u profilelab -H rclone config`, then set
`BACKUP_REMOTE=<remote>:<bucket>` in `/etc/profilelab/profilelab.env`.

## Day to day

| What | Command |
|---|---|
| Deploy the latest `main` | `ssh you@server /srv/profilelab/deploy/deploy.sh` |
| API logs | `journalctl -u profilelab -f` |
| Run a backup now | `sudo systemctl start profilelab-backup && journalctl -u profilelab-backup -n 20` |
| See the timers | `systemctl list-timers 'profilelab-*'` |
| Send the report now | `sudo systemctl start profilelab-report` |
| Which migration the database is at | `cd /srv/profilelab/backend && sudo -u profilelab env $(sudo grep ^DATABASE_URL /etc/profilelab/profilelab.env) .venv/bin/alembic current` |
| Migration logs | `journalctl -u profilelab-migrate -n 50` |

**Schema changes** ship as migration files in `backend/alembic/versions/`.
`deploy.sh` backs up the database and runs them (`profilelab-migrate`) before
restarting the API. If a migration fails, the deploy stops with the old
server still running; fix the migration, or restore the backup it just took.

**Restore** (test this once before launch): stop `profilelab`, unzip a backup
over `/var/lib/profilelab/profilelab.db` (`gunzip -c profilelab-….db.gz > /var/lib/profilelab/profilelab.db`,
as the profilelab user), copy the photos back with `rclone copy`, start `profilelab`.
