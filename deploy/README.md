# Deploying Profile Lab

The live site runs on one small Linux server (Hetzner, Debian 13):

```
https://profilelaboratory.com ──► Caddy (HTTPS, automatic certificates)
                                   ├─ /api/*  → uvicorn on 127.0.0.1:8000 (one process)
                                   └─ /*      → frontend/dist (static files)
```

| What | Where on the server |
|---|---|
| Code (a clone of this repo) | `/srv/profilelab` |
| Database and photos | `/var/lib/profilelab/profilelab.db`, `/var/lib/profilelab/photos/` |
| Local database backups (14 days) | `/var/lib/profilelab/backups/` |
| Settings and secrets | `/etc/profilelab/profilelab.env`, made from [config/server.env.example](../config/server.env.example) |
| Web server config | `/etc/caddy/Caddyfile`, a copy of [Caddyfile](Caddyfile) |
| Services and timers | `/etc/systemd/system/profilelab*`, copies of [systemd/](systemd/) |
| Log retention (30 days) | `/etc/systemd/journald.conf.d/profilelab-retention.conf`, a copy of [journald/](journald/profilelab-retention.conf); the web server's log rotation is in the Caddyfile |

Frontend and API share one address, so the browser needs no CORS setup and
the frontend is built with `VITE_API_URL=/api`.

**Users.** You log in and administer as your own account (`caleb`, with
`sudo`). The app runs as `profilelab`, a user with no password and no SSH
login, so a break-in through the app can't reach your account or the rest
of the system. `deploy.sh` and the services all act as `profilelab`.

**Services** (systemd):

| Name | What it does |
|---|---|
| `profilelab` | The API (uvicorn). Runs all the time and restarts if it crashes |
| `profilelab-migrate` | Brings the database up to the latest migration. Run by `deploy.sh` |
| `profilelab-backup` (+ `.timer`) | Backs up the database and photos, nightly at 03:30 Pacific ([backup.sh](backup.sh)) |
| `profilelab-report` (+ `.timer`) | Emails the weekly usage report, Mondays at 08:00 Pacific |
| `profilelab-retry-emails` (+ `.timer`) | Re-sends contact messages and report alerts that weren't emailed to you, daily at 07:00 Pacific, for up to 7 days after each was sent. Never emails users |
| `profilelab-server-errors` (+ `.timer`) | Emails you a summary of requests that crashed, daily at 07:05 Pacific when there are new ones, and deletes records of them older than 30 days ([server_errors.py](../backend/app/server_errors.py)) |
| `profilelab-event-retention` (+ `.timer`) | Deletes usage events older than about 13 months, on the 1st of each month at 04:30 Pacific ([event_retention.py](../backend/app/event_retention.py)) |

## First-time setup

### 1. Accounts

- **Domain:** `profilelaboratory.com`, at Cloudflare. Cloudflare also runs its DNS.
- **Email:** a Resend account with the domain added, and its DNS records (SPF, DKIM) added in Cloudflare. Verification can take a while, so start early. Create an API key with sending access only.
- **Off-site backups (recommended):** a Backblaze B2 or Cloudflare R2 bucket and an access key for it.

### 2. Create the server

In the Hetzner Cloud Console, **Add Server**:

- **Image:** Debian 13.
- **Type:** the cheapest shared x86 plan with 2 vCPU and 2 GB+ RAM. Cost-Optimized is fine.
- **Networking:** public IPv4 and IPv6.
- **SSH key:** your laptop's public key, from `cat ~/.ssh/id_ed25519.pub`.
- **Backups:** ticked. Hetzner then keeps 7 daily snapshots of the whole server for about 20% extra.

Then, in Cloudflare's DNS, add `A` records for `@` and `www` with the
server's IPv4, and `AAAA` records with its IPv6 (the `::1` address in the
range Hetzner shows). Set all four to **DNS only** (grey cloud), or Caddy
can't get its certificate. To check:

```bash
dig +short profilelaboratory.com
```

### 3. Secure the server

As root (`ssh root@SERVER_IP`):

```bash
apt update && apt upgrade -y && apt install -y sudo ufw unattended-upgrades rsync
adduser caleb
usermod -aG sudo caleb
rsync --archive --chown=caleb:caleb ~/.ssh /home/caleb
```

The `rsync` line copies root's `authorized_keys` to your account, so your
key logs you in as `caleb` too. Save the `caleb` password in your password
manager: `sudo` asks for it, and it's how you get in through Hetzner's web
console if your laptop is ever lost.

**Before going on**, check in a second terminal that `ssh caleb@SERVER_IP`
works and `sudo whoami` prints `root`. Then turn off root and password
logins:

```bash
printf 'PermitRootLogin no\nPasswordAuthentication no\nKbdInteractiveAuthentication no\n' > /etc/ssh/sshd_config.d/00-hardening.conf
sshd -t && systemctl restart ssh
```

The `00-` prefix makes this file load first, and for each setting SSH uses
the first value it reads. `sshd -t` checks the config before the restart.

Firewall and automatic security updates:

```bash
ufw allow OpenSSH && ufw allow 80 && ufw allow 443 && ufw enable
dpkg-reconfigure -plow unattended-upgrades
```

From here on, log in as `caleb` and use `sudo`.

### 4. Install the software and the code

```bash
sudo apt install -y git python3-venv nodejs npm rclone caddy
```

Caddy comes from Debian's own packages, so the automatic security updates
cover it. Opening `http://profilelaboratory.com` should now show Caddy's
placeholder page.

The app's user and folders:

```bash
sudo adduser --system --group --home /home/profilelab --shell /bin/bash profilelab
sudo mkdir -p /srv/profilelab /var/lib/profilelab /etc/profilelab
sudo chown profilelab:profilelab /srv/profilelab /var/lib/profilelab
```

The repository is public, so the server clones it over HTTPS with no key.
Then create the backend's Python environment; `deploy.sh` installs its
packages.

```bash
sudo -u profilelab -H git clone https://github.com/calebmgshort/dating-profile-elo.git /srv/profilelab
sudo -u profilelab -H python3 -m venv /srv/profilelab/backend/.venv
```

### 5. Settings

```bash
sudo cp /srv/profilelab/config/server.env.example /etc/profilelab/profilelab.env
sudo chown root:profilelab /etc/profilelab/profilelab.env && sudo chmod 640 /etc/profilelab/profilelab.env
python3 -c "import secrets; print(secrets.token_urlsafe(48))"
sudo nano /etc/profilelab/profilelab.env
```

- **`SECRET_KEY`:** paste the generated string, and save a copy in your password manager. Keeping the same key on a rebuilt server keeps everyone logged in.
- **Emails and admins:** fill in `RESEND_API_KEY` and your own emails for `CONTACT_EMAIL_TO`, `REPORT_EMAIL_TO`, `ADMIN_EMAILS` and `ANALYTICS_EXCLUDE_EMAILS`. The file's comments explain each one.
- **Before Resend is verified:** set `MAIL_BACKEND=console`. Emails are then written to the log instead of sent, and you can confirm your own account with the link from `sudo journalctl -u profilelab | grep verify-email`.

The file is readable only by root and the app, and never goes in git.

### 6. Services, Caddy and the first deploy

```bash
sudo cp /srv/profilelab/deploy/systemd/* /etc/systemd/system/ && sudo systemctl daemon-reload
sudo systemctl enable profilelab && sudo systemctl enable --now profilelab-report.timer profilelab-backup.timer profilelab-retry-emails.timer profilelab-event-retention.timer profilelab-server-errors.timer
sudo cp /srv/profilelab/deploy/Caddyfile /etc/caddy/Caddyfile && sudo systemctl reload caddy
sudo mkdir -p /etc/systemd/journald.conf.d && sudo cp /srv/profilelab/deploy/journald/profilelab-retention.conf /etc/systemd/journald.conf.d/ && sudo systemctl restart systemd-journald
/srv/profilelab/deploy/deploy.sh
```

`deploy.sh` runs as `caleb`. It ends with `Deployed <commit>`. Then open
https://profilelaboratory.com, sign up with your `ADMIN_EMAILS` address,
confirm it, and check that the Admin tab shows.

### 7. Off-site backups

Run `sudo -u profilelab -H rclone config` to add the B2 or R2 bucket. Then
set `BACKUP_REMOTE=<remote>:<bucket>` in `/etc/profilelab/profilelab.env`,
and check with `sudo systemctl start profilelab-backup`. `backup.sh` keeps
30 days of database backups in the bucket and deletes older ones for good
(on B2, `--b2-hard-delete`, so they aren't just hidden); the photos there
always match the site's.

## Day to day

| What | Command |
|---|---|
| Deploy the latest `main` | `ssh -t caleb@SERVER_IP /srv/profilelab/deploy/deploy.sh` (`-t` so `sudo` can ask for your password) |
| API logs | `sudo journalctl -u profilelab -f` |
| Web server logs | `sudo journalctl -u caddy -n 50` |
| Is the API running? | `systemctl status profilelab` |
| Run a backup now | `sudo systemctl start profilelab-backup && sudo journalctl -u profilelab-backup -n 20` |
| See the timers | `systemctl list-timers 'profilelab-*'` |
| Send the report now | `sudo systemctl start profilelab-report` |
| Retry unsent emails now | `sudo systemctl start profilelab-retry-emails && sudo journalctl -u profilelab-retry-emails -n 5` |
| Email the server error summary now | `sudo systemctl start profilelab-server-errors && sudo journalctl -u profilelab-server-errors -n 5` |
| Delete old usage events now | `sudo systemctl start profilelab-event-retention && sudo journalctl -u profilelab-event-retention -n 5` |
| Which migration the database is at | `cd /srv/profilelab/backend && sudo -u profilelab env $(sudo grep ^DATABASE_URL /etc/profilelab/profilelab.env) .venv/bin/alembic current` |
| Migration logs | `sudo journalctl -u profilelab-migrate -n 50` |
| Change a setting | `sudo nano /etc/profilelab/profilelab.env`, then `sudo systemctl restart profilelab` |

**A deploy** pulls `main`, installs packages, builds the frontend, backs up
the database, runs migrations and restarts the API. Changes to the
Caddyfile or the systemd files aren't copied by `deploy.sh`. Copy them by
hand as in step 6, then `sudo systemctl daemon-reload` or
`sudo systemctl reload caddy`.

**One-time setup after a deploy.** Some changes need a command on the
server once, after the deploy that brings them. Run each one when it first
ships; a server set up from scratch with step 6 already has them all.

| Shipped in | Run once |
|---|---|
| The daily email retry (`profilelab-retry-emails`) | `sudo cp /srv/profilelab/deploy/systemd/profilelab-retry-emails.* /etc/systemd/system/ && sudo systemctl daemon-reload && sudo systemctl enable --now profilelab-retry-emails.timer`, then check it's listed in `systemctl list-timers 'profilelab-*'` |
| Deleting old usage events (`profilelab-event-retention`) | `sudo cp /srv/profilelab/deploy/systemd/profilelab-event-retention.* /etc/systemd/system/ && sudo systemctl daemon-reload && sudo systemctl enable --now profilelab-event-retention.timer`, then check it's listed in `systemctl list-timers 'profilelab-*'` |
| 30-day log retention | `sudo mkdir -p /etc/systemd/journald.conf.d && sudo cp /srv/profilelab/deploy/journald/profilelab-retention.conf /etc/systemd/journald.conf.d/ && sudo systemctl restart systemd-journald`, then `sudo caddy validate --config /srv/profilelab/deploy/Caddyfile --adapter caddyfile && sudo cp /srv/profilelab/deploy/Caddyfile /etc/caddy/Caddyfile && sudo systemctl reload caddy` |
| The daily server error summary (`profilelab-server-errors`) | `sudo cp /srv/profilelab/deploy/systemd/profilelab-server-errors.* /etc/systemd/system/ && sudo systemctl daemon-reload && sudo systemctl enable --now profilelab-server-errors.timer`, then check it's listed in `systemctl list-timers 'profilelab-*'` |

Add a row here whenever a change needs one.

**Before deploying**, check that the latest commit on `main` has a green tick on
GitHub: every push runs the tests, lint and build
([checks.yml](../.github/workflows/checks.yml)). `deploy.sh` doesn't check.

**Schema changes** ship as migration files in `backend/alembic/versions/`.
If a migration fails, the deploy stops with the old server still running.
Fix the migration, or restore the backup it just took.

**Restore** (test this once before launch):

1. `sudo systemctl stop profilelab`.
2. As the `profilelab` user, unzip a backup over the database: `gunzip -c /var/lib/profilelab/backups/profilelab-….db.gz > /var/lib/profilelab/profilelab.db`.
3. Copy the photos back with `rclone copy`.
4. `sudo systemctl start profilelab`.

**Locked out?** Your laptop's key is the only SSH login. Without it, open
the server's **Console** in Hetzner and log in as `caleb` with your
password, then add a new key to `/home/caleb/.ssh/authorized_keys`. If
you've lost that password too, **Rescue → Reset root password** in
Hetzner gives you a root login for the same console.

## Status check

`sudo profilelab-status` prints a read-only report: the settings (secrets
show only as "set, N characters"), any leftover `.env` or `.secret_key`,
database row counts, the accounts (emails masked), photos, and the backup
remote's name. It changes nothing. A `sudoers` rule lets `caleb` run it
without a password, so Claude can check the server without your password
and without any other root access.

To install it, or after changing [profilelab-status](profilelab-status)
(the server runs its own root-owned copy, not the one in the checkout):

```bash
sudo install -o root -g root -m 755 /srv/profilelab/deploy/profilelab-status /usr/local/bin/profilelab-status
sudo visudo -cf /srv/profilelab/deploy/sudoers/profilelab-status
sudo install -o root -g root -m 440 /srv/profilelab/deploy/sudoers/profilelab-status /etc/sudoers.d/profilelab-status
```

`visudo -cf` checks the rule before it's installed: a broken file in
`/etc/sudoers.d/` can lock you out of `sudo`. To remove it:
`sudo rm /etc/sudoers.d/profilelab-status /usr/local/bin/profilelab-status`.
