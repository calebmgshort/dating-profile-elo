# Profile Lab

Site: [profilelaboratory.com](https://profilelaboratory.com).

Build dating profiles, submit them to be compared head-to-head, and watch a
real, statistically meaningful rating emerge from the votes — like a chess
rating, but for dating profiles. Keep several variants of your own profile
and find out which one works best.

## How it works

- **Photos**: each user has a private photo library. Upload a photo once and
  use it on any number of your profiles. Uploads are re-encoded as JPEG with
  all metadata (including EXIF location) stripped.
- **Profiles**: a profile is a Tinder/Bumble-style card — ordered photos (the
  first is the cover, up to 6), name, age, a few basics and a bio — plus a
  private label only its owner sees, for telling variants apart. Every user
  can have as many profiles as they like.
- **Draft → submitted for rating**: a new profile is a *draft*,
  freely editable. **Submitting it for rating** puts it in the comparison pool
  and locks it for good — its card content and photos can never change, so
  every vote it receives is about the same profile. To try a change, duplicate
  it into a new draft; the copy is a separate profile with its own fresh
  rating. Any profile can be deleted. A deleted submitted profile disappears
  for everyone, its owner included, but its votes are part of other profiles'
  ratings, so its content is stripped and a bare row (gender, age, height)
  stays behind for them to point at, as with account deletion. A draft needs
  a name, an age of 18+ and at least one photo before it can be submitted.
- **Compare**: anyone is shown two submitted profiles at a time,
  exactly as cards look on a dating app (tap a photo's left/right half to page
  through the album), and picks one. The two are labeled A and B, with
  Vote A, Vote B and "It's a tie" under both, and after a vote the pair
  stays up (with an Undo) until "Next pair". On a phone the two are small
  and side by side; tapping one opens it full screen, with a switch to the
  other. You are never shown your own profiles, nor
  the same pair twice; other voters can still be shown a pair you've compared.
  Votes only count from an account that has confirmed its email and given its
  gender and birth date. Until then (no account, or not confirmed yet) they're
  *held* under a random token the browser makes up, and the page says they
  don't count yet. Signing up or logging in in that browser makes them the
  account's; once it can vote they're checked for trolling and applied in the
  order they were cast, as if cast then, never charged to anyone. Batches
  that fail the checks wait on /admin/held-votes. Unclaimed held votes are
  deleted after 30 days. See docs/design/guest-voting.md and
  [backend/app/guest_votes.py](backend/app/guest_votes.py).
  Variants of the same man *can* be paired — that's the most direct answer to
  "which version of my profile works better". Voters see only the card: no
  rating, label or owner.
- **Matchmaking, karma and credits**: every vote is *for* one of the two
  profiles, the subject (the other, the opponent, gets the vote for free).
  Each user has a wallet of *karma*, earned 1 per vote cast (new accounts
  start with 10), and *credits*, which will be bought (not yet on sale). To
  get a profile votes, its owner *allocates* karma or credits from the wallet
  to it — one currency per profile — and each vote it receives as the subject
  is paid from that allocation: 2 karma or 1 credit. For now karma can fund
  any number of profiles at once (`KARMA_TEST_LIMIT` in
  [backend/app/models.py](backend/app/models.py); planned to become 1 once
  credits are on sale). Unspent allocation can be taken
  back at any time, and goes back to the wallet when a profile is deleted.
  See [backend/app/allocation.py](backend/app/allocation.py). To choose
  each voter's next pair, every pair they haven't compared gets a score:
  for each side, its *priority* times the *benefit* of this vote to it,
  summed. Benefit is how much the vote would tell us about the profile —
  most for a close match against a well-known opponent, less with each
  repeat opinion from the same voter. Priority is how much the profile is
  owed a vote: funded profiles are strongly favoured (credits most), and
  take turns, more so the longer one has waited, whether or not their
  result is ready (they're owed the votes they were allocated); free
  profiles get less, the closer they are to ready. The pair is drawn at
  random by score, and half the time its opponent is swapped for a random
  one, which the simulator showed is needed to keep confidence ranges
  honest. The side contributing more to the score is the subject and pays,
  but only for a vote worth paying for: one worth under 0.3 of a fresh
  close vote to it (say a voter's 5th–6th opinion on it, or a lopsided
  match against an unknown opponent) is free, and for such a vote a funded
  profile gets no more priority than a free one.
  A result counts as *ready* once its RD reaches a target that loosens when
  few people are voting. See [backend/app/matchmaking.py](backend/app/matchmaking.py).
- **Rating**: each profile has a rating (starting at 1500, same scale as Elo)
  and a rating deviation (RD) — a measure of how uncertain that rating still
  is. Both update after every comparison using the
  [Glicko-1](http://www.glicko.net/glicko/glicko.pdf) system: a profile with
  few comparisons (high RD) moves a lot on a single result; an established
  profile with many comparisons (low RD) barely moves. On top of Glicko, each
  voter's combined influence on a profile is capped, because people's tastes
  differ: repeat votes from the same person count less and less, so a profile
  only becomes certain once *many different people* have judged it. (The cap
  is per profile, not per man, so variants sharing a face are each counted
  fresh — a known, accepted simplification.) See
  [backend/app/elo.py](backend/app/elo.py) for the full implementation, with
  each function's docstring cross-referenced to the paper's equations.
- **Leaderboard**: the leaders only — submitted profiles of *public*
  accounts in the top half of all rated profiles (the bottom 50%, and
  profiles nobody has voted on yet, never appear), ranked by rating, with a `~95%` confidence range shown as a bar
  (`rating ± 1.96 × RD`). Accounts are public unless their owner chooses
  private on `/account`; a private account's profiles are still compared and
  rated, but only their owner sees where they rank. A private owner who has
  never chosen (accounts from before sign-up stopped asking) is asked once,
  on a profile's page, when it first has a ready result in the top half.
- **User pages** (`/u/:username`): a public account's submitted profiles, all
  of them, with ratings only for those in the top half.
- **Versions**: duplicating a profile records which one it came from, and
  its owner sees every version side by side on the profile's page.
- **Feedback**: anyone logged in can write feedback (1-2000 characters) on
  someone else's submitted profile, one entry each, from `/give-feedback`
  or from a "Give feedback" link under each card on the voting page (on a
  phone, under the card once it's open full screen; a dialog that never shows whose profile it is).
  The queue shows one profile at a time, ordered by a hidden give-to-get
  standing (`app/feedback.py`, docs/design/feedback-reputation.md): owners
  who give feedback, especially feedback marked helpful, get theirs sooner.
  Only the owner and the writer read it. Each entry has a thread where the
  two of them can reply. The owner sees it on the profile's page and under
  Received on `/feedback`, where they can mark it helpful or report it; the
  writer sees it under Given, where they can edit or delete it. A public
  user page shows how much feedback they've written and how much was marked
  helpful.
- **Notifications**: a bell in the app bar, and a badge on the Feedback
  link, for new feedback, edits, replies, warnings, suspensions and what
  came of your reports. New feedback and replies are also emailed, at most
  once an hour per person (`app/notifications.py`; the server checks every
  5 minutes), to those who left email notifications on; every email has an
  unsubscribe link. Moderation outcomes are emailed straight away.
- **Reporting**: a flag on the voting page's cards, in profile previews
  and on user pages, with one "What's wrong?" box. Every report is emailed
  to the admins (`ADMIN_EMAILS`). A report changes nothing by itself; only a
  suspension takes anyone out of sight. Admins work through reports on
  `/admin/reports`: dismiss (the reporter is emailed, with an optional
  message), warn (the account is emailed the warning, the reporter that it
  was warned) or suspend the account (no login, nothing it submitted shown;
  they're emailed, with a required message). A suspension can be lifted
  there.
- **Admin tab** (`/admin`, admins only): an overview of how the site is
  doing (totals right now, the last 30 days day by day, and the weekly usage
  report's numbers for this or last week), the reports, a searchable list of
  accounts, and the Contact page's messages.
- **Accounts**: just an email and a password, plus a checkbox for being 18
  or older and agreeing to the Terms. The username is made up
  (`quiet_otter_42`) and can be changed; gender and birth date are asked in
  a "Tell us about you" dialog the first time someone votes, gives feedback
  or makes a profile, and the server holds those back until they're in
  (`app/about_you.py`, docs/design/lighter-signup.md). Auth is a JWT bearer token
  handed out on signup/login and sent as `Authorization: Bearer <token>` on
  every subsequent request; the frontend stores it in `localStorage`. Images
  are fetched with the token too, since draft photos are private.

### Pages

| Route       | Access         | What it is                                              |
|-------------|----------------|----------------------------------------------------------|
| `/`         | anyone         | Home when logged in (the logo links here): your profiles, being rated then drafts, beside your latest feedback, with the photo library in a popup. Until its steps are done (or it's hidden), a getting-started checklist sits on top: confirm your email, build a profile, submit it for rating and feedback, vote or give feedback. Redirects to `/welcome` if not logged in |
| `/welcome`  | anyone         | Landing page (the "Profile Lab" logo links here when logged out) |
| `/leaderboard` | anyone      | The top half of ranked public profiles; click one to see its full card |
| `/how-it-works` | anyone     | Explains the rating math (Glicko + the voter-aware extension) and shows the simulator's calibration results |
| `/u/:username` | anyone      | A public account's page: its submitted profiles, rated ones in the top half with their rating |
| `/contact`  | anyone         | Send a bug report or suggestion; it's saved and emailed to the site owner |
| `/account`  | logged in only | Username, gender and birth date (asked once), public or private, email setting, delete account |
| `/admin` | admins only | The Admin tab. Overview: the site right now, the last 30 days day by day, and the weekly usage report's numbers for this or last week |
| `/admin/reports` | admins only | Open reports, oldest first, and resolved ones, with what to do about each |
| `/admin/users` | admins only | Every account, newest first, searchable by username or email, with its profiles, votes, wallet, reports and warnings |
| `/admin/messages` | admins only | The latest 100 Contact page messages, with who sent them and how to reply |
| `/compare`  | anyone         | The head-to-head voting flow (held until votes can count) |
| `/give-feedback` | logged in only | The feedback queue: one profile at a time, with Send and Skip |
| `/feedback` | logged in only | Feedback with its threads: Received (on your profiles) and Given (by you). Not in the nav bar: reached from Home and notifications |
| `/unsubscribe?token=` | anyone | The link in notification emails: turns them off |
| `/profiles`, `/photos` | logged in only | Old links: redirect to Home |
| `/profiles/:id` | logged in only | A draft's editor with live card preview and "Submit for rating"; for a submitted profile, its rating, settings, duplicate and delete |
| `/store`    | logged in only | Credits explained, with the planned prices and an "email me when credits are available" opt-in. Once `CHECKOUT_OPEN` in `backend/app/store.py` is on, packs can be chosen instead: a fake door to learn whether anyone would pay (`?from=` says where the link was) |
| `/checkout` | logged in only | A pack's order summary; "Continue to payment" says payments aren't live yet and offers an email when they are. Redirects to `/store` while checkout is closed |
| `/login`    | anyone         | Combined log in / sign up form                            |

## Project layout

```
backend/    FastAPI + SQLModel (SQLite) API
  app/        routers/ for each area of the API, elo.py for the rating math,
              matchmaking.py for choosing pairs, models.py for the tables
  alembic/    database migrations
  sim/        offline simulator for the rating system
  tests/      pytest suite
frontend/   React + Vite + MUI single-page app
config/     settings templates: local.env.example (your laptop) and
            server.env.example (the live server)
deploy/     everything for the live server: setup guide, Caddy, systemd,
            deploy and backup scripts
docs/       design notes, and the API reference (docs/api.md)
```

## Running it locally

### Backend

```bash
cd backend
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/uvicorn app.main:app --reload
```

The API listens on `http://localhost:8000`, with interactive docs at
`http://localhost:8000/docs`. On first startup it creates `backend/elo.db`
(SQLite) and a `backend/photos/` directory for uploaded image files, both
gitignored. It also writes a `backend/.secret_key` file (a randomly
generated JWT signing key) so login sessions survive server restarts;
delete it to invalidate all existing tokens.

### Settings and email

Local settings live in `backend/.env` (gitignored). Start from the template:

```bash
cp config/local.env.example backend/.env
```

and fill it in. For Gmail, `SMTP_PASSWORD` is an
[app password](https://myaccount.google.com/apppasswords). Restart the
server after editing it. Without it, emails are only logged
(`MAIL_BACKEND=console`). The tests never send email, whatever `.env` says.

### Frontend

```bash
cd frontend
npm install
npm run dev
```

The app runs on `http://localhost:5173` and talks to the backend at
`http://localhost:8000` by default. Override that with a `VITE_API_URL`
environment variable if the backend runs elsewhere:

```bash
VITE_API_URL=http://localhost:8010 npm run dev
```

## Tests

```bash
cd backend
.venv/bin/pytest
```

That skips the few slow simulator tests (marked `slow`, about two
minutes together). Run them before committing changes to the rating maths,
matchmaking or `sim/`, or before deploying:

```bash
.venv/bin/pytest -m slow     # only the slow tests
.venv/bin/pytest -m ""       # everything
```

The frontend has its own checks, from `frontend/`:

```bash
npm run lint
npm test
npm run build    # type-checks too
```

GitHub runs all of these, slow tests included, on every push
([.github/workflows/checks.yml](.github/workflows/checks.yml)), and emails
you if one fails.

## Changing the database schema

Tables are created and changed only by [Alembic](https://alembic.sqlalchemy.org/)
migrations in `backend/alembic/versions/`, which the server applies on
startup (`alembic upgrade head`). After changing a model in
`backend/app/models.py`, from `backend/`:

```bash
.venv/bin/alembic revision --autogenerate -m "add tagline to profile"
```

Read the new file in `alembic/versions/` before using it: autogenerate
sees a renamed column as drop-and-add (losing its data), and a new
non-nullable column on a table with rows needs a `server_default` or a
backfill. Restart the server (or run `.venv/bin/alembic upgrade head`) to
apply it, and commit the migration with the model change.
`tests/test_migrations.py` fails if the models and migrations disagree.

## Scripts

All of these run from `backend/`.

### The weekly usage report

The site records usage events: page views, clicks on buttons with a
`data-track` attribute, and signups, votes and other key steps recorded by
the server. A weekly report built from them (Monday to Sunday, Pacific time)
prints to the terminal, and `--send` emails it to `REPORT_EMAIL_TO`:

```bash
.venv/bin/python -m app.reports --week this --include-internal
```

The report leaves out your own use: the accounts in
`ANALYTICS_EXCLUDE_EMAILS`, every browser they've been used in, and any
browser you've marked as yours by visiting a page with `?internal=1`
(`?internal=0` unmarks it). `--include-internal` keeps it all in, for
trying the report out locally. See `backend/app/reports.py` for what each
number means.

It also has sections on feedback (headlined by time to first feedback for
the week's new profiles; your own feedback counted but shown separately),
threads, moderation and the choices people make about their account
(`backend/app/feedback_metrics.py`). The admin Overview at `/admin` shows
the same numbers. On the live server it's sent every Monday morning.

### The rating simulator

`backend/sim/` is an offline simulator that checks the rating system's
confidence ranges against a fake world with known true scores, where each
voter has their own fixed taste. It prints a calibration table per scenario
(see `python -m sim.run --help` for options):

```bash
.venv/bin/python -m sim.run --scenario heavy_voter --seeds 50
```

The How it works page shows the simulator's results from
`frontend/src/simulationResults.json`. Regenerate it after changing the
rating math or the scenarios:

```bash
.venv/bin/python -m sim.export
```

The store quotes how many votes a result typically takes. Until enough real
profiles have reached a ready result, that comes from the simulator, in
`backend/app/result_cost_estimate.json`. Regenerate it after changing the
rating math, matchmaking or the ready target:

```bash
.venv/bin/python -m sim.result_cost
```

How big and busy the site must be before credits are worth buying (see
`docs/design/karma-store.md`, "When credits are worth buying") comes from a
day-by-day community simulation. It takes a few minutes on all cores:

```bash
.venv/bin/python -m sim.critical_mass
```

### Recomputing ratings

After changing `VOTER_TASTE_SPREAD` in `backend/app/elo.py` (or the rating
math generally), recompute every profile's rating from the stored votes:

```bash
.venv/bin/python -m app.replay
```

## Deploying

The live site runs on one small server. [deploy/README.md](deploy/README.md)
is the setup guide and day-to-day reference.

## API

Every endpoint, with who can call it and what it does, is in
[docs/api.md](docs/api.md).
