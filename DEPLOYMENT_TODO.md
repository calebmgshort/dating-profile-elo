# Deployment TODO

Things that are fine on localhost but need doing before (or soon after) the
site goes live. Add to this whenever something new is built with a
local-only shortcut, and tick items off as they're done.

## Hosting and data

- [ ] **Pick a host** for the backend (FastAPI/uvicorn) and the frontend
      (static build). Check whether it blocks outbound SMTP. Many do, which
      decides the email approach below.
- [ ] **Database.** `app/db.py` uses SQLite at `./elo.db`, relative to the
      working directory. Either keep SQLite on a persistent disk with a
      single server process, or move to Postgres and make `DATABASE_URL` an
      environment variable.
- [ ] **Migrations.** Tables are created with `SQLModel.metadata.create_all`,
      which never changes an existing table. Adopt Alembic with an initial
      migration of the current schema before the first real user. Until then,
      the dev database just gets cleared on schema changes.
- [ ] **Photo storage.** Uploads go to `./photos/` (`app/storage.py`). That
      needs a persistent volume, or a move to object storage (S3, R2, etc.).
      Ephemeral container disks lose every photo on redeploy.
- [ ] **Backups** of the database and photos, on a schedule, and a test
      restore.
- [ ] **HTTPS** everywhere, since the auth token is sent on every request.

## Configuration and secrets

- [ ] **`SECRET_KEY`** must be set as an environment variable. Without it,
      `app/auth.py` generates `.secret_key` on disk, and on an ephemeral
      disk that logs everyone out on every deploy.
- [ ] Move everything in `backend/.env` into the host's environment variables
      (no `.env` file on the server): `CONTACT_EMAIL_TO`, `REPORT_EMAIL_TO`,
      `ANALYTICS_EXCLUDE_EMAILS`, `ADMIN_EMAILS`, `MAIL_BACKEND` and the mail
      credentials.
- [ ] **`SITE_URL`** must be the live frontend's address. Links in the admin
      emails (reports, suspensions, dismissals) use it, and it defaults to
      `http://localhost:5173`.
- [ ] **Notification emails run inside the web server.** `app/main.py`
      starts a loop that sends the hourly digests every 5 minutes. With more
      than one worker or instance, each would run it and could send the same
      digest twice. Run one instance, or set `NOTIFICATION_SWEEP=off` on all
      but one, or move `app.notifications.send_due_emails` to a cron job.
- [ ] **CORS.** `app/main.py` allows only `http://localhost:*`. Allow the real
      frontend origin, ideally from an environment variable.
- [ ] **Frontend API URL.** Build with `VITE_API_URL` set to the live
      backend. It defaults to `http://localhost:8000`.
- [ ] **SPA routing.** The static host must serve `index.html` for unknown
      paths, so deep links like `/profiles/abc` and `/contact` work on
      refresh.

## Behind a proxy

- [ ] Run uvicorn with `--proxy-headers --forwarded-allow-ips=<proxy>` so
      `request.client.host` is the visitor's IP, not the proxy's. Both
      per-IP rate limits depend on it: logged-out contact messages
      (`routers/contact.py`) and `POST /events` (`routers/events.py`).
- [ ] The `POST /events` rate limit is kept in memory per process. With
      several workers or instances, each one counts separately. Move it to
      the database or Redis if that matters.

## Email

- [ ] **Add an HTTP email API backend** (Resend or Postmark) to
      `app/mailer.py` alongside `console` and `smtp`, in case the host blocks
      SMTP. Gmail SMTP with an app password is fine locally.
- [ ] **Sending domain.** Verify a domain with the provider (SPF and DKIM
      records) and set `MAIL_FROM`, so the mail doesn't land in spam.
      This matters most for the email-verification link: new users can't
      submit a profile or give feedback until they click it.
- [ ] **Email verification links** use `SITE_URL` (`app/email_verification.py`),
      so they point at localhost until that's set. Sign up with a real
      address on the live site and check the link arrives, isn't in spam,
      and opens `/verify-email` on the live domain.
- [ ] Signup sends the verification email in a background task after the
      response, so a failed send only shows in the logs (the user can press
      "Send again"). Make sure those log lines are visible somewhere.
- [ ] **Re-send unsent contact messages.** Rows with `contactmessage.emailed_at IS NULL`
      (the email failed, or the process restarted mid-send) should be
      re-sent on startup or from a cron job.
- [ ] Turn on spam protection only if spam shows up: Cloudflare Turnstile on
      the logged-out contact form. The honeypot and rate limit are the only
      defences for now.

## Usage metrics and the weekly report

- [ ] **Schedule the report.** Run `python -m app.reports --send` every
      Monday morning, Pacific time, from the host's scheduler.
- [ ] Set `ANALYTICS_EXCLUDE_EMAILS` to your real accounts, and visit the
      live site once with `?internal=1` on each of your devices.
- [ ] **Retention.** A job that deletes raw events older than about 13
      months.
- [ ] Decide: record a server-side `login_failed` event? Count page
      refreshes as new page views (they currently are)?
- [ ] Later, once there's real traffic: the optional LLM summary section in
      the weekly email (about $0.25/week).

## Privacy and legal

- [ ] **Privacy policy** covering accounts, photos, votes, feedback (stored
      with the sender's IP when logged out) and usage analytics. Include
      what account deletion keeps.
- [ ] **Terms of use**, including the 18+ rule and the photo rules (no
      nudity, no children).
- [ ] Link both from the footer (`Footer` in `frontend/src/App.tsx`).
- [ ] **Analytics consent.** Respect `navigator.globalPrivacyControl`, and
      for EU visitors either show a consent banner or skip `track()` until
      they consent.
- [ ] A way to report a profile or photo that breaks the rules, and a plan
      for acting on reports.

## Before announcing it

- [ ] Clear out local test accounts and data. Start from an empty
      production database rather than copying `elo.db`.
- [ ] Smoke test the live site: sign up, confirm the email, upload, submit a profile, vote,
      send a contact message (and check the email arrives), delete an account.
- [ ] Error monitoring or at least log retention, so a 500 on the live site
      gets noticed.
