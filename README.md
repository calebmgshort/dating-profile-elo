# Photo Elo

Upload photos, compare them head-to-head, and watch a real, statistically
meaningful rating emerge from the votes — like a chess rating, but for
photos.

## How it works

- **Upload**: any logged-in user can upload a photo and choose whether it's
  **public** (shown on the shared gallery/leaderboard) or **private** (visible
  only to them).
- **Compare**: logged-in users are shown two photos at a time (drawn from all
  photos in the system, public or private) and pick the better one. You are
  never shown a pair that includes one of your own photos — you can't vote on
  yourself. You're never shown the same pair twice, but other voters can
  still be shown a pair you've compared.
- **Rating**: each photo has a rating (starting at 1500, same scale as Elo)
  and a rating deviation (RD) — a measure of how uncertain that rating still
  is. Both update after every comparison using the
  [Glicko-1](http://www.glicko.net/glicko/glicko.pdf) system: a photo with
  few comparisons (high RD) moves a lot on a single result; an established
  photo with many comparisons (low RD) barely moves. On top of Glicko, each
  voter's combined influence on a photo is capped, because people's tastes
  differ: repeat votes from the same person count less and less, so a photo
  only becomes certain once *many different people* have judged it. See
  [backend/app/elo.py](backend/app/elo.py) for the full implementation, with
  each function's docstring cross-referenced to the paper's equations.
- **Gallery**: a leaderboard of every *public* photo, ranked by rating, with
  a `~95%` confidence range shown as a bar (`rating ± 1.96 × RD`). Logged-in
  users additionally see their own private photos here (with a toggle to
  flip a photo public/private) and can filter the view to just their own
  uploads.
- **Accounts**: just an email and a password. Auth is a JWT bearer token
  handed out on signup/login and sent as `Authorization: Bearer <token>` on
  every subsequent request; the frontend stores it in `localStorage`.

### Pages

| Route       | Access         | What it is                                              |
|-------------|----------------|----------------------------------------------------------|
| `/`         | anyone         | Redirects to `/gallery` if logged in, `/welcome` if not   |
| `/welcome`  | anyone         | Marketing/landing page with "Log in" / "Try it out"       |
| `/gallery`  | anyone         | The leaderboard; upload form and privacy controls appear only when logged in |
| `/how-it-works` | anyone     | Explains the rating math (Glicko + the voter-aware extension) and shows the simulator's calibration results |
| `/compare`  | logged in only | The head-to-head voting flow                              |
| `/test`     | anyone         | Placeholder page for future use                           |
| `/login`    | anyone         | Combined log in / sign up form                            |

## Project layout

```
backend/    FastAPI + SQLModel (SQLite) API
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

After changing `VOTER_TASTE_SPREAD` in `backend/app/elo.py` (or the rating
math generally), recompute every photo's rating from the stored votes:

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
| `POST /auth/signup` | — | `{email, password}` → token + user |
| `POST /auth/login` | — | `{email, password}` → token + user |
| `GET /auth/me` | required | current user |
| `POST /photos` | required | multipart upload; `is_public` form field (default `true`) |
| `GET /photos` | optional | anonymous: public photos only; logged in: public + your own |
| `GET /photos/{id}` | optional | 404s for a private photo you don't own |
| `PATCH /photos/{id}` | required, owner only | `{is_public}` — toggle visibility |
| `GET /photos/{id}/image` | — | raw image bytes (unauthenticated, since `<img>` tags can't send tokens) |
| `GET /comparisons/next` | required | next pair this voter hasn't compared yet |
| `POST /comparisons` | required | `{winner_id, loser_id}` — records a vote (attributed to the logged-in voter) and updates ratings; 403 if either photo is your own |
| `GET /photos/{id}/comparisons` | required | a photo's comparison history |
