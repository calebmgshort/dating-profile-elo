# Deployment TODO

Things that are fine on localhost but need doing before (or soon after) the
site goes live. Add to this whenever something new is built with a
local-only shortcut, and tick items off as they're done.

## Hosting and data

**Plan (decided 2026-12-08):** one small VPS (Hetzner CX22, Debian 13) with
Caddy serving the frontend and proxying `/api/*` to a single uvicorn
process; SQLite and photos on the server's disk; email via Resend. Setup
steps and config files are in [deploy/](deploy/README.md).

- [x] **Pick a host.** Single VPS, see above.
- [x] Buy the domain, create the server, point DNS at it, follow
      `deploy/README.md`.
- [x] **Database.** SQLite on the server's disk with a single server
      process. `DATABASE_URL` comes from the environment
      (`sqlite:////var/lib/profilelab/profilelab.db` on the server).
- [x] **Migrations.** Alembic, with a baseline migration (`0001`) of the
      schema as of 2026-12-14. The app migrates on startup, and `deploy.sh`
      backs up and runs `profilelab-migrate` before restarting. Every model change
      now needs a migration (see README, "Changing the database schema").
- [x] **Photo storage.** On the server's disk; `PHOTOS_DIR` comes from the
      environment (`/var/lib/profilelab/photos` on the server).
- [x] **Hetzner automatic backups.** When creating the server, tick
      "Backups" (about 20% of the server price, so about €1/month). Hetzner
      keeps 7 daily images of the whole server, restored with one click.
      This doesn't replace the off-site backups below: it's the same
      company, and restoring rolls back the whole server.
- [x] **Backups.** `deploy/backup.sh` runs nightly (`profilelab-backup.timer`).
      Off-site copies go to Backblaze B2 (`BACKUP_REMOTE=b2:profilelaboratory-backups/profilelab`).
      Restore from B2 tested 2026-12-17.
- [x] **HTTPS** everywhere: Caddy gets the certificate automatically.

## Configuration and secrets

- [x] **`SECRET_KEY`** must be set as an environment variable. Without it,
      `app/auth.py` generates `.secret_key` on disk, and on an ephemeral
      disk that logs everyone out on every deploy. Checked 2026-12-17: the
      server has no `.secret_key`, which the app would have made without it.
- [x] Move everything in `backend/.env` into the host's environment variables
      (no `.env` file on the server): `CONTACT_EMAIL_TO`, `REPORT_EMAIL_TO`,
      `ANALYTICS_EXCLUDE_EMAILS`, `ADMIN_EMAILS`, `MAIL_BACKEND` and the mail
      credentials. Checked 2026-12-18 with `sudo profilelab-status`: all set in
      `/etc/profilelab/profilelab.env`, and the server has no `.env`.
- [x] **`SITE_URL`** must be the live frontend's address. Links in the admin
      emails (reports, suspensions, dismissals) use it, and it defaults to
      `http://localhost:5173`. Set to `https://profilelaboratory.com` (checked 2026-12-18).
- [x] **Notification emails run inside the web server.** The server runs
      one uvicorn process, so this is fine. `app/main.py`
      starts a loop that sends the hourly digests every 5 minutes. With more
      than one worker or instance, each would run it and could send the same
      digest twice. Run one instance, or set `NOTIFICATION_SWEEP=off` on all
      but one, or move `app.notifications.send_due_emails` to a cron job.
- [x] **CORS.** Not needed: the frontend and API share one origin.
- [x] **Frontend API URL.** `deploy/deploy.sh` builds with `VITE_API_URL=/api`.
- [x] **SPA routing.** The Caddyfile falls back to `index.html`.

## Behind a proxy

- [x] Run uvicorn with `--proxy-headers --forwarded-allow-ips=<proxy>` so
      `request.client.host` is the visitor's IP, not the proxy's. Both
      per-IP rate limits depend on it: logged-out contact messages
      (`routers/contact.py`) and `POST /events` (`routers/events.py`).
- [x] (One process, so fine for now.) The `POST /events` rate limit is kept in memory per process. With
      several workers or instances, each one counts separately. Move it to
      the database or Redis if that matters.

## Email

- [x] **Add an HTTP email API backend**: `MAIL_BACKEND=resend` (Resend) to
      `app/mailer.py` alongside `console` and `smtp`, in case the host blocks
      SMTP. Gmail SMTP with an app password is fine locally.
- [x] **Sending domain.** Verify a domain with the provider (SPF and DKIM
      records) and set `MAIL_FROM`, so the mail doesn't land in spam.
      This matters most for the email-verification link: new users can't
      submit a profile or give feedback until they click it. Done: Resend
      sends from `send.profilelaboratory.com` (SPF and DKIM in Cloudflare).
- [x] **Email verification links** use `SITE_URL` (`app/email_verification.py`),
      so they point at localhost until that's set. Sign up with a real
      address on the live site and check the link arrives, isn't in spam,
      and opens `/verify-email` on the live domain. Tested 2026-12-18 with a
      Gmail `+` address: arrived, not in spam, link worked.
- [x] Signup sends the verification email in a background task after the
      response, so a failed send only shows in the logs (the user can press
      "Send again"). Make sure those log lines are visible somewhere. They
      are: `journalctl -u profilelab` (kept on disk in `/var/log/journal`).
- [x] **Re-send unsent contact messages.** Rows with `contactmessage.emailed_at IS NULL`
      (the email failed, or the process restarted mid-send) should be
      re-sent on startup or from a cron job. Done: `profilelab-retry-emails.timer`
      re-sends them, and report alerts, daily for a week (running since 2026-12-21).

## Usage metrics and the weekly report

- [x] **Schedule the report.** `profilelab-report.timer` runs it Mondays 08:00 Pacific.
- [x] Set `ANALYTICS_EXCLUDE_EMAILS` to your real accounts, and visit the
      live site once with `?internal=1` on each of your devices. Set to your
      address (checked 2026-12-21); every device you use is logged in, which
      leaves its browser out of the reports too.
- [x] **Retention.** A job that deletes raw events older than about 13
      months. Done: `profilelab-event-retention.timer` deletes events older than
      395 days on the 1st of each month (installed 2026-12-21).
- [x] Decide: record a server-side `login_failed` event? Count page
      refreshes as new page views (they currently are)? Decided 2026-12-21:
      record failed logins (no user id), and don't count refreshes.

## Privacy and legal

- [x] **Privacy policy** covering accounts, photos, votes, feedback (stored
      with the sender's IP when logged out) and usage analytics. Include
      what account deletion keeps. `/privacy`
      (`frontend/src/pages/PrivacyPage.tsx`); logs are kept 30 days.
- [x] **Terms of use**, including the 18+ rule and the photo rules (no
      nudity, no children). `/terms` (`frontend/src/pages/TermsPage.tsx`);
      signup says signing up agrees to it.
- [x] Link both from the footer (`Footer` in `frontend/src/App.tsx`).
- [x] **Analytics consent.** Respect `navigator.globalPrivacyControl`, and
      for EU visitors either show a consent banner or skip `track()` until
      they consent. Done in `frontend/src/visit.ts`: Global Privacy Control
      means no analytics; a European time zone gets a banner and nothing is
      kept until yes; anyone can turn it off on `/privacy`.
- [x] A way to report a profile or photo that breaks the rules, and a plan
      for acting on reports. Reports are emailed to `ADMIN_EMAILS` (retried
      daily), and the admin acts on them from Admin > Reports.

## Before announcing it

- [x] Clear out local test accounts and data. Start from an empty
      production database rather than copying `elo.db`. Checked 2026-12-18:
      the live database holds only your own account and its profiles.
- [x] Smoke test the live site: sign up, confirm the email, upload, submit a profile, vote,
      send a contact message (and check the email arrives), delete an account.
      Done by hand 2026-12-22.
- [x] Error monitoring or at least log retention (`journalctl -u profilelab` keeps logs; consider Sentry's free tier), so a 500 on the live site
      gets noticed. Built in (`backend/app/server_errors.py`): every 500 is
      recorded, emailed to the admins in a daily summary, and shown on the
      Admin overview and in the weekly report. Needs the one-time
      `profilelab-server-errors` step in `deploy/README.md` after deploying.
