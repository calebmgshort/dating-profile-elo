# Profile Elo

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
- **Compare**: logged-in users are shown two submitted profiles at a time,
  exactly as cards look on a dating app (tap a photo's left/right half to page
  through the album), and pick one. You are never shown your own profiles, nor
  the same pair twice; other voters can still be shown a pair you've compared.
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
  accounts in the top half of all rated profiles (the bottom 50% never
  appear), ranked by rating, with a `~95%` confidence range shown as a bar
  (`rating ± 1.96 × RD`). Accounts are public unless their owner chooses
  private, at signup or on `/account`; a private account's profiles are still
  compared and rated, but only their owner sees where they rank. A private
  owner is asked once, on a profile's page, when it first has a ready result
  in the top half.
- **User pages** (`/u/:username`): a public account's submitted profiles, all
  of them, with ratings only for those in the top half.
- **Versions**: duplicating a profile records which one it came from, and
  its owner sees every version side by side on the profile's page.
- **Feedback**: anyone logged in can write feedback (1-2000 characters) on
  someone else's submitted profile, one entry each, from `/give-feedback`
  or from a "Give feedback" link under each card on the voting page (a
  dialog that never shows whose profile it is).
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
- **Accounts**: just an email and a password. Auth is a JWT bearer token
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
| `/account`  | logged in only | Username, public or private, email setting, delete account |
| `/admin` | admins only | The Admin tab. Overview: the site right now, the last 30 days day by day, and the weekly usage report's numbers for this or last week |
| `/admin/reports` | admins only | Open reports, oldest first, and resolved ones, with what to do about each |
| `/admin/users` | admins only | Every account, newest first, searchable by username or email, with its profiles, votes, wallet, reports and warnings |
| `/admin/messages` | admins only | The latest 100 Contact page messages, with who sent them and how to reply |
| `/compare`  | logged in only | The head-to-head voting flow                              |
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
backend/    FastAPI + SQLModel (SQLite) API: routers/ for auth, photos,
            profiles, comparisons; elo.py for the rating math
frontend/   React + Vite + MUI single-page app
```

## Running it locally

### Backend

```bash
cd backend
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/uvicorn app.main:app --reload
```

The API listens on `http://localhost:8000`. On first startup it creates
`backend/elo.db` (SQLite) and a `backend/photos/` directory for uploaded
image files — both are gitignored. It also writes a `backend/.secret_key`
file (a randomly generated JWT signing key) so login sessions survive
server restarts; delete it to invalidate all existing tokens.

### Changing the database schema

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

Contact-page messages are emailed using settings in `backend/.env`
(gitignored). Copy `backend/.env.example` to `backend/.env` and fill it in;
for Gmail, `SMTP_PASSWORD` is an [app password](https://myaccount.google.com/apppasswords).
Restart the server after editing it. Without it, emails are only logged
(`MAIL_BACKEND=console`). The tests never send email, whatever `.env` says.

Run the test suite with:

```bash
cd backend
.venv/bin/pytest
```

`backend/sim/` is an offline simulator that checks the rating system's
confidence ranges against a fake world with known true scores, where each
voter has their own fixed taste. It prints a calibration table per scenario
(see `python -m sim.run --help` for options):

```bash
cd backend
.venv/bin/python -m sim.run --scenario heavy_voter --seeds 50
```

The How it works page shows the simulator's results from
`frontend/src/simulationResults.json`. Regenerate it after changing the
rating math or the scenarios:

```bash
cd backend
.venv/bin/python -m sim.export
```

The site records usage events: page views, clicks on buttons with a
`data-track` attribute, and signups, votes and other key steps recorded by
the server. A weekly report built from them (Monday to Sunday, Pacific time)
prints to the terminal, and `--send` emails it to `REPORT_EMAIL_TO`:

```bash
cd backend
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
the same numbers.

The store quotes how many votes a result typically takes. Until enough real
profiles have reached a ready result, that comes from the simulator, in
`backend/app/result_cost_estimate.json`. Regenerate it after changing the
rating math, matchmaking or the ready target:

```bash
cd backend
.venv/bin/python -m sim.result_cost
```

How big and busy the site must be before credits are worth buying (see
`docs/design/karma-store.md`, "When credits are worth buying") comes from a
day-by-day community simulation. It takes a few minutes on all cores:

```bash
cd backend
.venv/bin/python -m sim.critical_mass
```

After changing `VOTER_TASTE_SPREAD` in `backend/app/elo.py` (or the rating
math generally), recompute every profile's rating from the stored votes:

```bash
cd backend
.venv/bin/python -m app.replay
```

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

## API summary

All endpoints are on the FastAPI backend; interactive docs are available at
`http://localhost:8000/docs` while it's running.

| Endpoint | Auth | Notes |
|---|---|---|
| `POST /auth/signup` | — | `{email, password, username, gender, birth_date, email_notifications?, is_public?}` (public unless `is_public` is false) → token + user; 409 if the username is taken (or held: a released name is kept for its previous owner for 30 days) |
| `POST /auth/login` | — | `{email, password}` → token + user |
| `GET /auth/me` | required | current user, including their username, email setting and wallet (`karma`, `credits`) |
| `PATCH /auth/me` | required | `{username?, email_notifications?, is_public?}` → the updated user |
| `GET /users/{username}` | optional | a public account's page: username, month joined, feedback written and marked helpful, submitted profiles (cards; `leaderboard` only for top-half ones); 404 for private or unknown |
| `POST /photos` | required | multipart upload into your library |
| `GET /photos` | required | your library (archived photos excluded) |
| `DELETE /photos/{id}` | required, owner only | removes it from your library and your drafts; if a submitted profile uses it, it's archived instead of deleted |
| `GET /photos/{id}/image` | optional | owner always; others only via a submitted profile (public account: anyone, private: logged-in voters), never once an admin suspended its owner; admins see any photo on a submitted profile |
| `GET /profiles` | optional | leaderboard: top-half submitted profiles of public accounts, plus your own |
| `GET /profiles/mine` | required | all your profiles, drafts included (not deleted ones) |
| `POST /profiles` | required | `{label, ...card fields}` → new draft |
| `GET /profiles/{id}` | optional | owner: any status but deleted; others: a public account's submitted profile in the top half only, unless its owner is suspended; admins: any submitted profile |
| `PATCH /profiles/{id}` | required, owner only | `label` any time; card fields drafts only (409 otherwise) |
| `PUT /profiles/{id}/photos` | required, owner only | drafts only: `{photos: [{photo_id, caption}]}` in display order |
| `DELETE /profiles/{id}` | required, owner only | a draft is removed; a submitted profile is stripped and hidden for good (its votes still count for others) |
| `POST /profiles/{id}/duplicate` | required, owner only | new draft with the same content and (shared) photos, recording the original as its previous version |
| `GET /profiles/{id}/versions` | required, owner only | every version of the profile, oldest first; deleted ones left out |
| `POST /profiles/{id}/submit` | required, owner only | draft → submitted: enters the pool, locked from here on |
| `POST /profiles/{id}/allocation` | required, owner only | `{currency: "karma" \| "credits", votes}`: moves that many votes' worth from the wallet to the profile; switching currency returns the other's unspent allocation first; 409 if the wallet is short or karma already funds another profile |
| `DELETE /profiles/{id}/allocation` | required, owner only | returns the unspent allocation to the wallet |
| `GET /profiles/{id}/comparisons` | optional | a profile's comparison history (same access as `GET /profiles/{id}`) |
| `POST /contact` | optional | `{message, contact_email?, page?}` — saved, then emailed to `CONTACT_EMAIL_TO`; 429 after 5 an hour per user (per IP when logged out) |
| `GET /feedback/next` | required | the next profile in the feedback queue (`card`, `owner_username` if public); 404 when none is left |
| `POST /feedback/skip` | required | `{profile_id}`: not shown again for 7 days |
| `POST /profiles/{id}/feedback` | required | `{text, source?}`: give feedback on someone else's submitted profile; 409 if you already have; 30 a day |
| `PATCH /feedback/{id}` · `DELETE /feedback/{id}` | required, writer only | edit (marked "edited") or delete your entry |
| `GET /profiles/{id}/feedback` | required, owner only | every entry on your submitted profile with its thread, newest activity first |
| `GET /feedback/mine?profile_ids=` | required | your own feedback, if any, on up to 10 profiles (the voting page's pair) |
| `GET /feedback/received` · `GET /feedback/given` | required | threads on your profiles, or ones you wrote, newest activity first |
| `POST /feedback/{id}/replies` | required, owner or writer | `{text}` (1-2000 characters, 100 a day); notifies the other person |
| `DELETE /replies/{id}` | required, author only | delete your reply |
| `GET /notifications` | required | the latest 30, with unread counts |
| `POST /notifications/read` | required | `{ids?, feedback_ids?, all?}` |
| `POST /notifications/unsubscribe` | none | `{token}` from an email's link: turns notification emails off |
| `POST` · `DELETE /feedback/{id}/helpful` | required, owner only | mark or unmark helpful |
| `POST /reports` | required | `{target_type: "profile" \| "user" \| "feedback", target_id, text}` (feedback: only on your own profile) (1-2000 characters); emailed to every admin; changes nothing by itself; reporting the same thing again while it's open does nothing; 400 for your own |
| `GET /admin/reports?status=open\|resolved` | admins only | open reports oldest first, or the latest resolved ones, with the reported card |
| `POST /admin/reports/{id}/resolve` | admins only | `{action: "dismiss" \| "warn" \| "suspend", message}`; resolves every open report on the same thing. Warn and suspend need a message, emailed to the account; warn and dismiss (open reports only) email each reporter what came of it, dismiss with the message if any |
| `POST /admin/reports/{id}/lift-suspension` | admins only | lift the suspension of the account behind the report |
| `GET /admin/overview?week=this\|last\|YYYY-MM-DD&include_internal=` | admins only | the dashboard's numbers (`app.admin_stats`); your own use left out as in the weekly report unless `include_internal=true` |
| `GET /admin/users?q=&offset=` | admins only | accounts, 50 at a time, newest first; `q` matches username or email |
| `GET /admin/messages` | admins only | the latest 100 Contact page messages |
| `GET /karma/rules` | — | the karma and credit numbers (earned per vote, cost per vote received, karma-test limit or null for none, starting karma, whether checkout is open) |
| `GET /karma/result-cost` | — | how many votes a profile has typically needed to reach a ready result (median and 80th percentile); from real profiles once 20 have got there, from the simulator until then (`source`) |
| `GET /store/packs` | — | the credit packs and their prices |
| `POST /store/intent` | required | `{pack, from?}`: records a click on "Continue to payment" (the price and the user's karma tests looked up server-side); charges nothing; 409 while checkout is closed |
| `POST /store/notify` | required | `{pack?}`: records a request to be emailed when credits go on sale |
| `GET /comparisons/next` | required | next pair this voter hasn't compared yet, chosen by matchmaking (card content only), plus `subject_id` and the voter's karma |
| `POST /comparisons` | required | `{winner_id, loser_id, draw?, subject_id?, response_ms?, shown_first_id?}` — records a vote, updates ratings and settles karma; 403 if either profile is your own, 409 unless both are submitted |
