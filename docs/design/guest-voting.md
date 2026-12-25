# Design: voting before signing up

Status: built, 2026-12-24 (see *As built* at the end for where it differs)

## Why

The most common complaint from people trying the site is how much it takes
to get started. Today nobody sees a single pair of profiles until they have
filled in the signup form and clicked the link in the verification email
(`/comparisons` uses `get_verified_user`). Voting is the quickest, most fun
part of the site, and the part it needs most of. Some people only want to
rate.

What's in this design:

1. **Anyone can vote on /compare**, with no account.
2. **Their votes are held** and not counted yet.
3. **Held votes are applied once the voter has a verified account**, in the
   order they were cast. The voter gets the karma they earned.
4. **Unverified accounts vote the same way.** This takes "confirm your email"
   out of the way of the first vote.
5. **Held votes are checked for trolling before they're applied.** A batch
   that looks like trolling stays held for an admin to apply or throw away.
6. **A measurement** of how much ratings move when one voter's votes are
   removed, which decided whether suspending a voter should also remove
   their votes. Done: see *Measure first* below. Not for now.

Not in it: anonymous feedback, reports or replies (see *Left out*), and the
other onboarding changes (a shorter signup form, a quicker first profile).

Principles:

- **Only verified accounts move ratings.** A held vote changes nothing that
  anyone can see until a verified account owns it. That is the same rule as
  today. Only the waiting is new.
- **A held vote is applied as if it were cast at the moment it's applied.**
  Ratings have no time decay (`elo.py` uses Glicko's Step 3 only, not the
  Step 1 RD inflation), and a submitted profile never changes. So a vote is
  equally good evidence whenever it's applied, and applying it later is just
  another order of one-at-a-time updates, no worse than any other. See
  *Why late votes are sound*.
- **Applying never charges anyone.** Held votes are a free bonus for the
  profiles they land on.
- **Nothing is kept for long.** Held votes that nobody claims are deleted
  after 30 days.

## Why late votes are sound

Plain Elo is "time-sensitive" in two ways. Neither applies here:

- **Ratings drifting over time.** In chess, an old result describes a
  slightly different player. Here, profiles are locked once submitted, so
  every vote, whenever it's applied, measures the same fixed thing.
- **Uncertainty growing with time.** Glicko's Step 1 widens RD during
  inactivity. This app doesn't use Step 1, so the update ignores the clock.

What remains is that sequential updates depend on order. That is already
true of live votes, which arrive in whatever order voters happen to vote.
A held vote is applied against the ratings as they stand at that moment,
which are, if anything, better estimates than the ones it was cast against.

What does need care is keeping the stored history consistent. `replay.py`
replays votes ordered by `Comparison.created_at`. So `created_at` stays
**the moment the vote was applied**, and the time it was cast goes in a new
column (`cast_at`). Then a replay reproduces the live ratings exactly, with
no change to `replay.py`.

Optional check before building: in `backend/sim`, delay a share of voters'
votes by a random number of days and confirm the ~95% ranges still cover the
true rating ~95% of the time.

## Who a guest is

A **guest token**: a random id the browser makes up the first time it opens
/compare without a verified account. It's stored in localStorage and sent as
an `X-Guest-Token` header on comparison calls.

- **Not the analytics visitor id.** That one only exists once analytics are
  allowed (`frontend/src/visit.ts`: never with Global Privacy Control, and in
  Europe only after a yes). The guest token exists only to hold the votes a
  person chose to cast, so it is strictly necessary storage. The Privacy page
  says so.
- **The server stores only a hash of it**, like any other bearer secret.

## Data

Two new tables (an Alembic migration, `0007_guest_votes`):

```
GuestVoter
  id             str, primary key
  token_hash     str, unique
  user_id        str | None, FK user.id, index   # set once the guest signs up or logs in
  created_at     datetime
  last_vote_at   datetime, index                 # for expiry
  review_since   datetime | None, index          # set when its votes failed the trolling checks
  review_reasons JSON list of str                # why, for the admin page

HeldVote
  id             str, primary key
  guest_id       str, FK guestvoter.id, index
  winner_id      str, FK profile.id
  loser_id       str, FK profile.id
  draw           bool
  subject_id     str | None, FK profile.id
  shown_first_id str | None, FK profile.id
  response_ms    int | None
  cast_at        datetime
```

And one new column: `Comparison.cast_at: datetime | None`, set only for
votes that were held. `None` means "cast when applied", which covers every
vote so far.

## The flow

### Voting as a guest

1. `/compare` is open to everyone. When there's no verified account, the
   page makes a guest token if there isn't one yet.
2. `GET /comparisons/next` accepts **either** a verified user (as now)
   **or** a guest token (a new dependency, `get_voter`). Without either, it
   returns 401, as now.
3. For a guest, `pick_pair` runs as for a user, with these differences:
   - **No repeats**: the pairs ruled out come from the guest's `HeldVote`
     rows. If the token is linked to an account, they also come from that
     account's `Comparison` rows.
   - **Never their own profiles**: if the token is linked to an account,
     that account's profiles are left out, as now.
   - **Every profile is treated as unfunded** (`funding=None`). Held votes
     are never charged, so they shouldn't take turns meant for funded
     profiles.
   - **Repeat discount**: `voter_information` is 0 for every profile.
     Nothing has been applied yet, so the discount for repeat opinions on a
     profile is skipped. This is a small loss of pairing quality, and only
     for guests.
4. `POST /comparisons` from a guest runs the same checks as now: different
   profiles, both submitted, subject and shown-first among the two, not
   already compared. Then it stores a `HeldVote` and records a `vote` event
   with `held: true`. It doesn't touch ratings, karma or allocation.
5. **Limits:**
   - At most **100 held votes per guest**. After that, `/next` asks them to
     sign up to keep voting. 100 votes is plenty to get hooked. Anyone voting
     more than that should be an account anyway.
   - At most **20 new guest tokens per IP per hour**, counted in memory only.
     No IP is stored, in keeping with the recent change that keeps IPs only
     as long as they're needed. A restart resets the count, which is fine for
     a speed bump.
6. The page shows **pending karma** (held votes × `KARMA_PER_VOTE_CAST`) where
   it shows karma for users. It also says the votes don't count yet (see
   *Saying that held votes don't count yet*).

### Saying that held votes don't count yet

From the first vote, the page says plainly that held votes don't count yet.
That's honest: people are giving their time, and finding out later that 40
votes never counted would feel like a trick. It's also the best reason to
sign up, because it shows exactly what signing up gets them.

- **A line next to the vote count, always visible** (not a pop-up on each
  vote):
  - guest: "12 votes · they'll count once you sign up"
  - signed up but unverified: "12 votes · confirm your email and they'll
    count"

  The line has a tooltip: "Votes are kept for 30 days."
- **After verification**, once: "Your 12 votes now count, and you've earned
  12 karma." This confirms the signup worked. Show it on the page they land
  on after clicking the link (or after login, for an already-verified
  account). Use the number of votes actually applied, since dropped ones
  aren't counted.
- **Held for review:** the line reads "Some of your votes are being checked
  before they count", as below. The after-verification message counts only
  the votes that were applied.

### Nudges to sign up

- **After 10 held votes, once:** a card above the pair: "Your 10 votes and
  10 karma are waiting. Sign up to make them count and get your own profile
  rated. Votes are kept for 30 days." The voter can dismiss it and keep
  voting.
- **"Give feedback" under each card** reads "Sign up to give feedback" for a
  guest. If they type a draft first, it's kept in localStorage and offered
  back on the feedback page after verification. It's posted under their
  account, never anonymously.
- **At the 100-vote limit:** the signup form takes the place of the pair.
- The Home page's first call to action becomes "Start voting" (to /compare)
  next to "Sign up".

### Linking a guest to an account

When the browser sends a guest token to `/auth/signup` or `/auth/login`, the
server sets `GuestVoter.user_id` to that account. This only happens if the
token is unlinked or already linked to the same account. A token linked to a
different account is left alone, and the browser drops it.

While logged in but unverified, the page keeps using the same guest token,
so those votes are held too.

### Applying held votes

A new function, `apply_held_votes(session, user)` in `app/guest_votes.py`. It
runs whenever an account becomes verified, or is verified and has just been
linked to a guest:

- in `/auth/verify-email`, after `email_verified_at` is set
- in `auto_verify` (app.email_verification)
- in `/auth/login`, for an already-verified account, after linking

It takes every `HeldVote` of every guest linked to the user that isn't
under review. First it runs the trolling checks (next section) on each
guest's votes. A guest that fails is put under review and skipped. The rest
are applied oldest `cast_at` first. For each vote, it drops the vote if any
of these hold:

- either profile is no longer submitted (deleted, or its owner is suspended)
- the user owns either profile
- the user already has a `Comparison` for that pair (both orders), counting
  ones applied earlier in this same batch

Otherwise it applies the vote through the same code as a live vote, with
`charge=False`:

- **Ratings**: update both profiles' ratings and the user's
  `VoterProfileInformation`.
- **History**: write a `Comparison` with `created_at = now` (incrementing by
  a microsecond per vote, so the batch replays in order) and `cast_at` from
  the held vote.
- **Karma**: the user earns `KARMA_PER_VOTE_CAST`, as for a live vote.

Then it deletes the applied and dropped `HeldVote` rows and the now-empty
`GuestVoter` rows, and records one `held_votes_applied` event with the
counts applied and dropped. It does all of this in one transaction. A guest
has at most 100 held votes, so this is quick enough to run inside the
request.

It returns the counts: applied, dropped, and still held for review. The
`/auth/verify-email` and `/auth/login` responses include them as
`held_votes`, so the page can say "Your 12 votes now count" with the real
number.

**Refactor needed:** pull the rating, comparison-writing and karma part of
`create_comparison` (`routers/comparisons.py`) into
`app/voting.py: record_vote(session, voter, winner, loser, ..., charge: bool,
cast_at=None)`. Both the live route and `apply_held_votes` call it, so the
two can't drift apart.

### Checking held votes for trolling

Live votes are only checked after they're counted: the weekly report flags
voters (`_flagged_users` in `reports.py`), and an admin may suspend them.
Suspending doesn't remove votes already counted. Held votes give a
checkpoint that live votes don't have. They can be checked while they still
affect nothing.

`screen_held_votes(session, guest)` in `app/guest_votes.py` returns a list
of reasons. The list is empty for a batch that passes. The checks:

- **Fast**: at least `MIN_VOTES_FOR_FAST` votes with a `response_ms`, and a
  median under `FAST_VOTE_MEDIAN_MS`. These are the same constants the
  weekly report uses, imported from `reports.py`, so the two can't
  disagree.
- **One-sided**: at least 20 non-draw votes with a `shown_first_id`, and 90%
  or more of them picking the profile shown first, or 90% or more picking
  the other one.
- **Against the crowd**: among the batch's non-draw votes where, by current
  ratings, one side is a clear favourite (expected score 0.8 or more, with
  both profiles' results ready), at least 15 votes, and the favourite
  picked **60%** of the time or less. A random clicker lands near 50%. Real
  voters agree with a clear favourite far more often. 60% was chosen from
  the measurement below: it catches most random clickers while flagging
  about 1 ordinary voter in 250.

Every check only **flags** a batch. A flagged batch is never thrown away
without a person deciding. That matters most for the last check: someone
with unusual taste isn't a troll, and the taste-spread weighting exists so
their votes still count.

**A flagged guest** gets `review_since = now` and its reasons. Its votes stay
held and count for nothing. The voter sees "Some of your votes are being
checked before they count" where the pending karma was. Votes they cast live
from their verified account are not affected.

**Admin page:** a new "Held votes" list on /admin, next to Reports. For each
flagged guest it shows:

- the account and how many votes are held
- the reasons
- the vote-time spread
- the share picking the profile shown first
- the agreement with clear favourites

It has two actions:

- **Apply**: clears the review and runs `apply_held_votes` for that guest,
  skipping the checks. The votes are applied as of that moment, which is
  fine for the same reasons as any late vote.
- **Discard**: deletes the held votes. No karma is given for them.

Both are recorded as events. Guests under review are not expired by the
30-day rule. They wait for a decision.

### Measure first: removing a suspended voter's votes

The trolling checks only cover held votes. A voter caught later, through the
weekly report or a report about their account, keeps every vote they cast.
The obvious fix is to recompute ratings without a suspended voter's votes
(`recompute_ratings` with suspended voters skipped). But a recompute:

- moves the profiles that voter voted on back by about what they pushed
- shifts nearly every other profile a little, because every later update
  used slightly different opponent ratings
- rewrites each vote's stored before/after ratings, so profiles' rating
  charts change after the fact

Rating changes owners can't explain are frustrating. So **measure how big
this is before building anything.**

**The experiment** (a new script, `sim/remove_voter.py`, using
`build_world`): simulate a full pool of voters and profiles. Then, for each
kind of removed voter below, replay the votes with and without that one
voter, over many seeds. The kinds of voter:

- a typical voter
- a heavy voter (the `heavy_voter` scenario's)
- a troll who always picks the profile shown first
- a troll who picks at random
- a troll who always picks the underdog

For each, report, over profiles the voter voted on and separately over all
other profiles:

- the median, 95th-percentile and largest change in current rating
- the share of profiles whose change is bigger than their ±95% range
- the share that cross the top-half line, which decides who appears on the
  leaderboard and user pages
- the largest change to any stored before/after value, which is how far a
  rating chart moves

Run the same data through the trolling checks above, to see how many
trolls each check catches and how many ordinary voters it flags by mistake.
That sets their thresholds.

**The result (2026-12-24).** `python -m sim.remove_voter --seeds 40`, with
50 profiles, 2,000 votes, the app's pairing and rating update, pools of 20
and 100 voters, and trolls casting 100 votes each:

- **One troll does little damage.** Removing the worst kind (always picks
  the lower-rated profile) improves the accuracy of the profiles it voted on
  by 8–10 points, against an average error of about 45. Removing the other
  trolls improves it by 3–4 points. Removing an ordinary voter makes it 0.2–2
  points worse. The taste-spread cap holds.
- **Current ratings move a little.** The median change is 5–21 points, the
  95th percentile 12–63, and the largest 29–149. Almost no profile (0.1% at
  most) moves by more than its ±95% range. Removing an ordinary voter moves
  ratings nearly as much as removing a troll. Most of the movement is the
  reshuffling any one-at-a-time recompute causes, not damage being undone.
- **About 1–3% of profiles cross the top-half line** on any removal, even an
  ordinary voter's, because profiles near the middle are close together.
- **Stored history moves a lot.** Rewriting each vote's before/after values
  changes rating charts by 150–230 points at the 95th percentile and up to
  340–490. Nearly all of that is early in a chart, while a profile's RD is
  still high. This is the change owners would notice.
- **A troll who targets one profile barely hurts it.** They can't choose
  which pairs they're shown.
- **The checks:**
  - **Shown-first** caught every shown-first troll (40 of 40). It flagged no
    ordinary voter (0 of about 5,000).
  - **Against the crowd at 50%** caught every troll who always picks the
    lower-rated profile, but only 55–65% of random and one-profile trolls.
  - **At 60%** it catches 75–92% of those, with about 3 false alarms in 750
    ordinary voters.
  - **At 65%** it catches about 95%, with false alarms near 1%.
  - Ordinary voters in the 100-voter pool cast about 19 votes, too few
    (about 5 on lopsided pairs) to be checked at all. Guests near the
    100-vote limit always have enough.
  - **The fast check isn't measured.** The simulator has no vote times.
  - **Expect more false alarms on the real site.** Simulated tastes vary by
    exactly the amount the rating system assumes, and real voters probably
    vary more.

**Decision:**

- **Checking held votes** is built as above, at 60%.
- **Removing a suspended voter's votes isn't built now.** It undoes little
  damage, and checking held votes stops most guest trolling before it
  counts.
- **If removal is built later, it must not rewrite history.** The stored
  before/after values stay as they are. The correction is recorded as one
  new adjustment point on each affected profile's chart, with its reason
  ("−12 points: votes removed from an account that broke our rules"). A full
  replay would then no longer reproduce the live ratings by itself. Its own
  design doc has to settle how replay accounts for adjustments.

What each outcome would have meant, as planned before the run:

- **Small** (other profiles move a few points, well inside their ranges):
  build "remove votes" as an option when suspending. It would have:
  - **a dry run first**: the recompute inside a transaction that's rolled
    back, showing how many profiles would move and by how much at most
  - **a note to owners** whose profile moved more than 10 points or crossed
    the top-half line: "Your rating changed because we removed votes from an
    account that broke our rules"
  - **a way back**: un-suspending replays with the votes back in

  That gets its own design doc.
- **Large for a troll's own profiles but small for everyone else:** the same
  as above, with notes going mainly to the profiles the troll voted on.
- **Large for everyone:** don't build removal yet. A big spread means one
  voter has more pull than the taste-spread cap is meant to allow. Look at
  `VOTER_TASTE_SPREAD` and the pairing first.

### Expiry and deletion

- **Expiry:** the nightly `profilelab-event-retention` job also deletes
  `GuestVoter` rows (and their `HeldVote`s) with no account and a
  `last_vote_at` over 30 days old. This reuses the existing timer, so the
  server needs no new setup.
- **Account deletion** (`app/account_deletion.py`) deletes the account's
  linked guests and their held votes.
- **Profile deletion** leaves held votes in place. `apply_held_votes` drops
  the ones that point at deleted profiles.

## Changes, file by file

Backend:

- `models.py`: `GuestVoter`, `HeldVote`, `Comparison.cast_at`.
- `alembic/versions/0007_guest_votes.py`: the migration.
- `voting.py` (new): `record_vote`, taken out of `create_comparison`.
- `guest_votes.py` (new): token hashing, `get_voter` dependency, the
  per-guest and per-IP limits, `link_guest`, `screen_held_votes`,
  `apply_held_votes`, `delete_expired_guests` (skips guests under review).
- `routers/admin.py`: list guests under review, apply, discard.
- `routers/comparisons.py`: `/next` and `POST` accept a guest; guests get
  held votes.
- `pairing.py`: `pick_pair` takes a voter that may be a guest (compared
  pairs from `HeldVote`, everything unfunded, no information).
- `routers/auth.py`: link on signup and login; apply on verify and on
  login.
- `email_verification.py`: apply after `auto_verify`.
- `event_retention.py`: expire guests.
- `account_deletion.py`: delete linked guests.
- `analytics.py`: `held_votes_applied` event name.

Frontend:

- `guest.ts` (new): make, store and send the guest token. Drop it once the
  account is verified and its votes are applied.
- `api.ts`: send `X-Guest-Token` on comparison, signup and login calls.
- `App.tsx`: /compare no longer requires login.
- `ComparePage.tsx`: guest mode:
  - pending karma, and the "they'll count once you sign up" line
  - the 10-vote card
  - signup at the limit
  - "Sign up to give feedback"
- `VerifyEmailPage.tsx` and `LoginPage.tsx`: "Your 12 votes now count", from
  the response's `held_votes`.
- `HomePage.tsx`: "Start voting" call to action.
- `GettingStarted.tsx`: "Vote" no longer waits for "Confirm your email".
- `PrivacyPage.tsx`: the guest token and held votes (what, why, 30 days).
- `AdminPage.tsx` and a new `AdminHeldVotesPage.tsx`: the held-votes review
  list, with apply and discard.

Simulator:

- `sim/remove_voter.py` (new, done): the measurement above. Rerun it with
  `--max-agreement` to retune the against-the-crowd check.

Docs: README (`/compare` row in the routes table, the Compare paragraph),
`docs/api.md`.

## Tests

- **Guest voting:** a guest can get a pair and vote. The vote is held:
  ratings, karma and allocation are unchanged.
- **No repeats:** a guest is never shown a pair they already voted on.
- **Limits:** the 100-vote limit returns the sign-up response. Over 20 new
  tokens from one IP in an hour are refused.
- **Signup:** a guest who signs up and verifies gets every vote applied in
  `cast_at` order, and earns the karma for each.
- **Drops:** held votes are dropped for deleted profiles, for the user's own
  profiles, and for pairs the account already compared.
- **Login:** logging in to an already-verified account applies at once.
- **Other accounts:** a token linked to another account is not taken over.
- **Never charged:** applied votes never charge karma or credits.
- **Replay matches:** after applying held votes, `recompute_ratings`
  reproduces the live ratings and every stored before/after value. This is
  the test that guards the order rule.
- **Cleanup:** expiry deletes old unclaimed guests and keeps linked ones.
  Account deletion removes the account's guests.
- **Migrations:** `test_migrations` covers 0007.
- **Counts after verification:** `/auth/verify-email` and `/auth/login`
  return the applied, dropped and held-for-review counts. Applied doesn't
  include dropped votes.
- **Trolling checks:** each check flags a batch built to fail it, and passes
  a batch of ordinary votes. A flagged guest's votes aren't applied at
  verification or login, and the account gets no karma for them. Apply then
  applies them. Discard deletes them. Expiry leaves guests under review
  alone. Votes from the account's other, unflagged guests still apply.

## Left out

- **Anonymous feedback, replies and reports.** Moderation, reply threads,
  the give-to-get standing and "one entry per profile" all need a known
  writer. Guests are sent to sign up instead.
- **Counting guest votes before sign-up, at a lower weight.** The cap on one
  voter's influence over a profile only works if each person is one voter,
  and anyone can make a new guest token.
- **Counting votes at once and undoing the unclaimed ones.** One-at-a-time
  updates can't undo a single vote without replaying the whole history.
- **Charging funded profiles for held votes.** Their allocation may have
  been spent or taken back by the time a vote is applied.
- **Merging two accounts' votes.** A token linked to one account is never
  moved to another.
- **Removing a suspended voter's votes.** The measurement above found it
  undoes little damage. If it's built later, it gets its own design doc, and
  it adds adjustment points rather than rewriting history.
- **Blocking throwaway email domains at signup.** Cheap and worth doing, but
  separate from guest voting.

## As built (2026-12-24)

Where the build differs from the plan above:

- **Gender and birth date count too.** Since this plan was written, voting
  also needs gender and birth date (docs/design/lighter-signup.md). So held
  votes are applied once the account has confirmed its email **and** given
  them. Saving them (`PATCH /auth/me`) is one more moment that applies held
  votes, alongside signup, login, verify-email and reset-password. A
  confirmed account without them is still asked for them before voting
  (409 `about_you_needed`), as before. Its votes aren't held.
- **Where expired guests are deleted.** The retention timer runs monthly,
  not nightly. So expired guests are deleted as guests vote (at most once an
  hour), with the monthly `profilelab-event-retention` job as a backstop.
  No new server setup is needed. If no guest votes for a while, a held vote
  can outlive 30 days until the monthly run.
- **What a held vote's answer looks like.** `POST /comparisons` answers a
  held vote with `{held: true, held_votes}` rather than a Comparison.
- **Feedback drafts aren't kept across signup.** "Sign up to give feedback"
  goes straight to signup. Keeping a typed draft is left for later.
- **Where the "now count" message shows.** The responses that can apply
  held votes carry `user.held_votes` (applied, dropped, in review). The
  frontend shows "Your 12 votes now count, and you've earned 12 karma" as a
  snackbar wherever that happens (components/HeldVotesMessage.tsx), not on
  specific pages.
- **Guests see private accounts' profiles too.** Private only keeps a
  profile off the leaderboard and the user's page; it never hid profiles
  from logged-out people. So a submitted profile's photos are now served to
  anyone (they were only served to logged-in people, which left guests with
  blank cards), and the Privacy page says so.
- **The token is dropped when it's done.** The browser drops its guest
  token once every held vote is applied or dropped, so a token is only kept
  while it holds something.

