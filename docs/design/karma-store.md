# Design: karma, credits and a fake-door credit store

Status: draft, updated 2026-11-23

## Why

The question that decides whether this site can be a business is whether
anyone would pay for it. This design:

1. Changes the karma economy so voting leaves a surplus of votes for
   purchased votes to spend.
2. Adds **credits**, a second currency bought with money. Owners allocate
   karma or credits from their wallet to a profile, and the profile receives
   that many votes.
3. Adds a credit store whose payment button records purchase intent and
   charges nothing. This is a fake door: it measures willingness to pay before
   any real payment code exists.

Principles, in priority order:

- **Transparent.** We sell credits at a stated price per credit, and
  1 credit = 1 vote. The page states exactly what credits do and don't do.
  No bundled "results", no hidden unit prices.
- **Users decide where their money goes.** Owners choose exactly how much
  karma and how many credits each profile gets. Nothing is spent on a profile
  unless its owner allocated it.
- **You get what you allocated.** A profile with N votes' worth allocated
  is owed N votes, whether or not its result is "ready". Readiness only
  decides who gets the free votes.
- **Owners can always take a profile down.** An owner who regrets what's on
  a submitted profile can delete it, at once and completely. See *Deleting a
  profile*.
- **Never pay-to-win.** Paying gets you an answer sooner, never a different
  answer. Credits buy queue priority. They never change how much a vote
  counts in the rating.
- **Honest fake door.** The moment someone clicks the payment button,
  they're told payments aren't live and they weren't charged. We never ask
  for, receive or store card data.
- **Change the economy once, early.** The site isn't deployed yet, so now is
  the cheapest time to set the rules. Changing them after people have formed
  expectations, or after anyone has paid, would feel like a bait-and-switch.

## The two currencies

| | Karma | Credits |
|---|---|---|
| How you get it | 1 per vote you cast, plus 10 at signup | bought in packs |
| Cost per vote your profile receives | 2 | 1 |
| Queue position | after credits | first |
| Profiles it can be allocated to at once | 1 (`KARMA_TEST_LIMIT`) | unlimited |

Opponent votes are free: each comparison informs both profiles' ratings, but
only the subject's allocation pays. This keeps the system generous and keeps
ratings converging for everyone. It's deliberate, and `/how-it-works` should
say so.

## Part 1: wallets and allocation

### The model

Each user has a **wallet** holding karma and credits. To get votes on a
profile, the owner **allocates** some of either from the wallet to that
profile. Each vote the profile receives as the subject is paid from its
allocation. You can't allocate more than the wallet holds, so an allocation
is always fully funded and can never fail mid-way.

- **One currency per profile.** A profile is funded by karma *or* by
  credits, never both. Switching currency first returns the unspent
  allocation to the wallet; the UI does both in one step ("Switch to credits:
  returns 8 karma to your wallet, then allocates…").
- **The UI talks in votes.** "Allocate 10 votes from karma (20 karma)" or
  "Allocate 10 votes from credits (10 credits)". Karma allocations are always
  a multiple of 2, so there's never an odd leftover that can't buy a vote.
- **Take back anytime.** The owner can return any unspent allocation to the
  wallet. Deleting a profile returns its unspent allocation
  automatically. Nobody loses karma or credits they didn't spend on a vote.
- **Topping up.** Allocating more of the same currency adds to what's left.
  The profile page shows the votes left and the currency ("5 votes left,
  paid with karma").

### Karma rate

Today: casting a vote earns 1 karma, and each vote your active profile
receives as the subject costs 1 from your balance.

New: **casting a vote earns 1 karma, and each vote received costs 2 karma
from the profile's allocation.** This is the "earn ½ per vote" economy in
whole numbers. Credits carry the clean "1 = 1 vote" price, so karma doesn't
need to.

### Karma tests

A profile with karma allocated is a **karma test**. A user can have at most
**one karma test at a time** (`KARMA_TEST_LIMIT = 1`). The limit is the main incentive to buy credits. Testing several
variants at once is what credits are for. A karma test ends when its karma
allocation is spent or taken back.

The trade-off, accepted deliberately: comparing variants is the site's
core use case, and with a limit of 1 a free user can't compare two variants
at the same time; they test one, then the other. Doing it side by side is
what credits buy. The fake door records how often the limit sends people to
the store (see *Metrics*).

### Deleting a profile

The case this has to handle: someone submits a profile, then realizes it
shows more than they want strangers to see. Today a submitted profile is
locked and can only be retired, which keeps it on the leaderboard. That's
not enough.

So: **owners can delete any profile, submitted or not.** This replaces
retiring, and there's no separate hidden or paused state. A profile is a
draft, submitted, or deleted; the existing private/public leaderboard switch
stays as it is.

Deleting a submitted profile works the way account deletion
(`backend/app/account_deletion.py`) already handles a deleted user's rated
profiles:

- **Its content goes:** name, bio, basics, label and photo links are
  cleared.
- **A bare row stays behind** (status `deleted`, keeping only gender, age and
  height as account deletion does), because past votes point at it. Other
  profiles' ratings already include those votes and don't change. The vote
  history stays consistent.
- **It disappears everywhere else:** never paired (as subject or opponent),
  never on the leaderboard, and `GET /profiles/{id}` returns 404, even for
  the owner. A vote on a pair already on someone's screen is rejected, and
  they get a new pair.
- **Its photos stay in the owner's library.** With the photo links gone, the
  existing image check already treats them as private, so photos need no
  extra handling.
- **Its unspent allocation returns to the wallet**, which also frees a
  karma-test slot.
- **It can't be undone**, and the confirmation says so. The fix-it path is
  "Duplicate, then delete": copy it into a draft first, remove what they
  regret, and resubmit as a new profile with a fresh rating.

The two places that strip a rated profile (account deletion and profile
deletion) should share one helper, so they can't drift apart.

## Part 2: matchmaking

### Tiers

Today's tiers (`app/matchmaking.py`) mix funding with readiness. The new
order keeps them separate: funded tiers ignore readiness completely, and
readiness only orders the free tier.

| Tier | Who | Order within the tier |
|---|---|---|
| 0. credits | credits allocated | fair share (below) |
| 1. karma | karma allocated | fair share |
| 2. free | nothing allocated | not-ready results first, then as today (high RD, novelty) |
| — deleted | never shown at all, as subject or opponent | — |

**Fair share within a funded tier.** Today's within-tier order favours
profiles we know least about. That would starve a well-established profile
whose owner paid for more votes. Instead, funded profiles take turns: each is
drawn with weight proportional to how long it has waited since its last vote
as the subject, times the existing novelty weighting (so a voter who has
already said a lot about a profile is less likely to spend its allocation).
Built in step 2; tier 0 exists but stays empty until credits can be bought.

**Spread over voters.** A profile's allocation pays for at most
`PAID_VOTES_PER_VOTER` (3) votes from any one voter. Without this, a lone
funded profile is the subject of every vote until its allocation runs out,
so whoever happens to be voting at the time could spend most of it, and each
repeat vote from one person counts less (by the rating math, a voter's
fourth vote on a profile counts about a third as much as their first). Past the cap, that voter's votes on the profile
are free, the profile drops out of the funded tiers for them, and the rest
of the allocation waits for other voters. The trade-off: in a very small
community an allocation can outlast the voters able to spend it; the owner
can take it back. Built after step 2. **Temporary:** the matchmaking score
(below) replaces it.

Readiness ("a result counts as ready once its RD reaches the target")
stays a display concept and the free-tier ordering. It no longer affects
anyone who allocated votes.

### Don't starve karma users

If credit-funded profiles always took the next subject slot, karma profiles
could stall whenever voters are scarce. That would be bad for its own sake.
It would also break the economy, because the people voting to earn karma are
also the voters who supply everyone's votes.

**Guard:** when choosing a subject, with probability `KARMA_TIER_SHARE`
(starting guess: 0.25), skip tier 0 and start at tier 1. If tier 1 is empty,
fall back to the normal order, so no slot is wasted. A random draw needs no
state and is easy to test with a seeded RNG.

**Simulator check before real payments:** extend the simulator with
allocations in both currencies and a limited voter supply. For a few values
of `KARMA_TIER_SHARE`, measure:
- how fast credit-funded profiles receive their allocated votes. This is
  what payers buy, so priority has to be noticeably faster.
- how fast karma-funded profiles receive theirs.
- that ratings stay calibrated now that funded profiles keep getting votes
  past "ready", and that free-tier profiles still converge.

Pick the share that keeps both speeds acceptable, and publish it.

The matchmaking score (next section) replaces this guard: karma's
multiplier sets its share instead, and the simulator check tunes that.

### Later: one matchmaking score instead of tiers

The tiers, the per-voter cap and the karma guard are three blunt rules
patched on top of each other. A credit-funded profile always beats
everything, however little this voter's vote would help it, and the cap
and the guard exist only to soften that. The goal is to replace all three
with one score, worked out for the voter in front of us, and to draw the
next subject with probability proportional to it:

> **score = usefulness × need × priority**

- **Usefulness:** how much this voter's vote would still count on this
  profile, which is the existing novelty (about 0.84 for someone who has
  never voted on it, falling with each repeat). It applies to everyone, so
  a stale repeat vote can lose to a fresh vote somewhere else, and no cap
  is needed.
- **Need:** how much the profile is owed a vote right now.
  - Funded profiles: rises with the time since its last paid vote, so
    funded profiles take turns. It stays high whether or not the result is
    ready, because the owner paid for the votes.
  - Free profiles: how far the result is from ready, for example
    `(RD / target)² − 1` with a small floor, so free profiles that aren't
    ready still get votes and ready ones get few.
- **Priority:** a multiplier for the currency: credits `P_c`, karma `P_k`,
  free 1, with `P_c > P_k > 1`.

Opponents don't change: still free, still chosen to tell us the most about
the subject.

What this gets right that the tiers don't:
- Payers still get their votes much sooner, through a large `P_c`, but not
  by spending them on voters who have little left to say.
- Karma users and free users get slots in proportion to how much a vote
  would help them, not only whatever credits leave over.
- One formula to explain, test and simulate, instead of rules that
  interact.

**What the simulator has to settle** (this replaces D8), with a limited
supply of voters and allocations in both currencies:
- `P_c` and `P_k`, and the exact shape of need for funded and free
  profiles.
- How long a credit-funded profile takes to receive its allocation,
  compared with a karma-funded one. This is the number payers buy.
- That free profiles still reach ready, and that ratings stay calibrated.

The public wording changes from "credits come first" to a measured
promise, such as "credit-funded profiles get their votes about N times
faster than karma-funded ones", with N taken from the simulator and later
from real data.

**When:** with real payments (step 7), alongside the simulator check.
Until several funded profiles compete for scarce voters, the score and the
tiers choose nearly the same pairs. The multipliers decide what payers
actually get, so they should be measured, not guessed, and set once before
anyone has paid. Until then the tiers and the per-voter cap stand.

### Saying it publicly

On the store, `/how-it-works` and the wallet tooltip:

> Profiles with credits allocated are shown to voters ahead of profiles
> running on karma, so they get their votes sooner. At least 1 in 4 votes
> still goes to karma-funded profiles. Credits never change how much a vote
> counts: paying gets you answers sooner, never a different answer.

Use the real share in place of "1 in 4". Once the matchmaking score
replaces the tiers, say how much faster credits are instead (see above).

## Changes

### With the fake door

- `backend/app/models.py`
  - `KARMA_PER_VOTE_CAST = 1`, `KARMA_PER_VOTE_RECEIVED = 2`,
    `KARMA_TEST_LIMIT = 1`, next to `STARTING_KARMA`, which goes from 5 to 10 so
    a new user can still allocate 5 votes before they've voted.
  - Remove `Profile.is_active` and the `retired` status; add a `deleted`
    status. Add `funding: "karma" | "credits" | None` and
    `allocation_remaining: int` (in that currency's units).
  - On `Comparison`, replace `karma_charged: bool` with two integers,
    `karma_charged` and `credits_charged` (0 when the vote was free).
    Recording amounts means history stays correct if a price ever changes.
  - Following the pre-deploy rule, clear the dev DB rather than writing a
    migration.
- Allocation endpoints: allocate from the wallet (rejects more than the
  wallet holds, odd karma amounts, and a karma test past the limit, with a
  message that names the existing karma test and offers credits) and take
  back, plus the one-step currency switch.
- `DELETE /profiles/{id}` accepts submitted profiles: it strips them with
  a helper shared with `backend/app/account_deletion.py` and returns the
  unspent allocation. Remove `POST /profiles/{id}/retire`.
- `_get_viewable_profile` and `list_leaderboard` in
  `backend/app/routers/profiles.py` and candidate selection in
  `backend/app/pairing.py` leave out deleted profiles. `create_comparison`
  rejects a vote on one.
- `backend/app/routers/comparisons.py` `_settle_karma` becomes
  `_settle_payment`: the voter earns 1 karma, and the subject's allocation
  pays 1 credit or 2 karma.
- `backend/app/pairing.py` and `backend/app/matchmaking.py`: the tiers
  above with the fair-share order. Tier 0 stays empty until credits exist.
- `backend/app/reports.py`: see *Metrics*.
- The frontend: wallet in the header, allocation controls and progress on
  the profile page, a Delete button with a "this can't be undone; duplicate
  it first to keep an editable copy" confirmation in place of Retire, and an
  "Allocate credits" button that links to the store when the
  wallet has 0 credits.
- Copy: the tooltip in `frontend/src/App.tsx:116`,
  `frontend/src/pages/ComparePage.tsx:89`, the
  `frontend/src/pages/ProfilesPage.tsx:97-100` messages, `HowItWorksPage`,
  and README "Matchmaking and karma" and "Draft → submitted for rating →
  retired". Read the numbers from a small
  `/karma/rules` endpoint rather than hard-coding them in the frontend.
- Tests: earn and spend amounts, allocation limits, one currency per
  profile and the switch, take back and delete returning allocations, the
  karma-test limit, tier assignment and fair share, and **deleted profiles
  gone everywhere** (profile, leaderboard, pairing, voting) while other
  profiles' ratings and the vote history are unchanged.

### With real payments (once the payments trigger is met)

- Selling credits, the simulator check, and the matchmaking score, which
  replaces the tiers, the per-voter cap and the karma guard.
- Stripe Checkout (see *Checkout*) and a webhook that adds credits to the
  wallet once Stripe confirms payment.

### For any future change (after deploy)

If the rules ever change again, keep everyone's buying power: convert
existing balances and allocations so they buy the same number of votes as
before, announce the change on the site with the reason, and date it on
`/how-it-works`. Purchased credits must never lose value.

## Part 3: fake-door credit store

### User flow

```
entry point ──► /store ──► choose a pack ──► /checkout ──► "Continue to payment" ──► "not live yet" message
```

No cart. There's one product (credits) in a few sizes, so a cart adds a step
and an event without adding information.

### Entry points

Each link carries `?from=<source>` so we learn which moment creates demand:

| Source | Where |
|---|---|
| `header` | the wallet in the header (`App.tsx`) |
| `allocate_credits` | "Allocate credits" on a profile when the wallet has 0 credits |
| `karma_test_limit` | the message shown when the karma-test limit blocks another karma test |
| `out_of_karma` | when the wallet hasn't enough karma to allocate, alongside "vote to earn more" |
| `compare` | the karma explanation on `/compare` |

Earning karma by voting stays the first-mentioned option everywhere. Credits
are an alternative, not the default.

### `/store` page (logged in only)

From top to bottom:

1. **Karma and credits** in a few lines: what voting earns, what a vote costs
   in karma and in credits, the karma-test limit, and that opponent votes
   are free.
2. **What a result typically costs:** "Profiles have needed a median of N
   votes to reach a reliable rating (80% needed at most M)." Until there's
   enough real data, take it from the simulator and say so: "estimated from
   simulation". Served by a small endpoint so the numbers stay true.
3. **What credits do and don't do:**
   - 1 credit = 1 vote on a profile you allocate it to. You choose how many
     credits go to each profile, and can take back any you haven't spent.
   - Credit-funded profiles are shown to voters ahead of karma-funded ones,
     so they get their votes sooner. At least 1 in 4 votes still goes to
     karma-funded profiles.
   - Allocate credits to as many profiles as you like. Karma is limited to
     one profile at a time.
   - Votes come from ordinary voters, who can't tell who paid. Each vote
     counts exactly as much in the rating as any other vote.
   - Paying gets you an answer sooner, never a different answer.
   - How fast votes arrive still depends on how many people are voting.
4. **Packs**, e.g. three sizes. Each shows its credits, its price, and **its
   price per credit**. Any volume discount is visible as a lower price per
   credit, not hidden in the bundle.
5. A link to `/how-it-works` for the full mechanics.

### Pricing: one price, no price testing

With single- or double-digit users, splitting them into price arms would
leave a handful of people per arm, too few to compare. So there's **one
set of prices**: what we would actually charge. The question the fake door
answers is "does anyone try to pay at all, at a real price?", not "which
price is best".

| Pack | Price | Per credit |
|---|---|---|
| 25 credits | $5 | $0.20 |
| 60 credits | $10 | $0.17 |
| 150 credits | $20 | $0.13 |

The reasoning: a reliable result for one profile should cost roughly $5–10.
The smallest pack is $5 because Stripe takes about 2.9% + $0.30 per payment,
so a $2 pack would lose around 18% to fees. Once the simulator reports the
typical votes to a ready result, check that the middle pack covers about
one result, and adjust the pack sizes (not the per-credit price) if it
doesn't.

### Checkout

When live, payment goes through **Stripe Checkout**: the payment button
redirects to a payment page hosted by Stripe, Stripe takes the card, and a
webhook tells us when payment succeeded. Our server never sees card data,
which keeps us out of most PCI compliance scope. Stripe's test mode works
fully on localhost for building and testing.

The fake-door `/checkout` page is built as it will be when live, except
for where the button goes:

- An order summary: pack, credits, price per credit, and total.
- A **"Continue to payment"** button.
- A line under it: "Payment will be handled by Stripe. Your card details go
  to Stripe, never to us." This is plain text describing the planned
  integration. Don't use Stripe's logo or imitate Stripe's own pages or
  buttons while we aren't actually using Stripe: it would suggest Stripe is
  processing a payment that doesn't exist.
- **No card, name, address or email fields.**

Clicking the button doesn't leave the site. Instead the page is replaced
with:

> **Payments aren't live yet.** You weren't charged, and no credits were
> added. You're one of the people helping us decide whether to build this.
> Thanks for your interest.
>
> ☐ Email me when credits are available *(optional)*

The opt-in is a stronger signal than the click and costs the user nothing.
The account email is already on file, so it's one checkbox, not a form.

Going live replaces only the button's action: from showing the message to
creating a Stripe Checkout session and redirecting to it.

## Metrics

### What matters most

The weekly report (`backend/app/reports.py`, already built in the metrics
work) gets these as its headline numbers, this week vs. last week and in
total since the store opened:

1. **New users.** Already in the report.
2. **Users who clicked "Continue to payment".** Count distinct users, not
   clicks: one person clicking five times is still one person.
3. **Users who asked to be emailed** when credits are available, also
   distinct.

With this few users, list them too (by the same identifiers the report's
flagged-users section uses), not just the counts. Each one is a person you
might want to talk to.

### Karma vs. credits spent

The report's current line ("Karma: N earned by voting, M spent on votes")
counts votes as karma. It becomes:

> Votes: N cast. Paid with karma: A (2A karma). Paid with credits: B.
> Free: C.

It's computed from the `karma_charged` and `credits_charged` columns on
`Comparison`. Credits stay at 0 until real payments exist, and the line
should still show that, so the switch to real payments is visible in the
report.

### Supporting events

Page views of `/store` and `/checkout` are already recorded by
`analytics.ts`. In addition:

| Event | Recorded by | Properties |
|---|---|---|
| `click` target `store_pack` | browser (`data-track`) | `pack`, `from` |
| `purchase_intent` | **server** | `pack`, `credits`, `price_cents`, `from`, `karma_tests_active` |
| `purchase_notify_opt_in` | server | `pack` |
| `karma_test_limit_hit` | server | `karma_tests_active` |

`POST /store/intent` takes `{pack, from}`, looks up the price and the
user's active karma tests server-side (so the client can't misreport them),
records the event and returns 204. It changes no balances. The opt-in is
its own endpoint.

The report also shows store visits by `from`, and whether people who
clicked to pay were at the karma-test limit. With few users these are
for reading individual stories, not for statistics.

### When to build real payments

This is a trigger, not a pass/fail test of the project. With a handful of
users, nobody clicking Pay means "not yet" or "not enough people have seen
it", not "nobody will ever pay". So there is no failure condition and no
deadline:

> **Build real payments once 3 different users have clicked "Continue to
> payment", or 2 have opted in to be emailed.** Until then, keep growing
> users and talking to the ones who visit the store.

Writing the trigger down before launch keeps a small, noisy result from
being read as whatever we hoped for, in either direction.

### Measuring progress

The project's success isn't measured by the fake door. These milestones
are, and the weekly report already tracks most of them (new users,
returning users):

- the first user who isn't someone I know personally
- the first user who comes back a week later
- the first piece of unprompted feedback
- one user who is genuinely excited about it
- 10 users

Breaking even is the longer-term goal. To make it concrete, write the actual
monthly hosting cost into `DEPLOYMENT_TODO.md` when deploying. At these
prices, a cost of $10–25 a month is two to five $5 packs a month.

## Out of scope

- Real payments, until the trigger in *When to build real payments* is met. Going live also needs a
  refund policy and terms for purchased credits (including what happens to
  them on account deletion).
- Voter targeting. Wait until there are enough voters in each group to fill
  orders in reasonable time.
- Price testing. Revisit only if the user base grows enough to split.
- Granting free credits to fake-door clickers. It would distort the demand
  we're measuring.

## Prior art and legal notes

Photofeeler uses a similar economy: karma earned by voting, purchased
credits, a per-test credit allocation, and one karma test at a time. Not legal
advice, but the general picture:

- **Mechanics and business models aren't protected by copyright.** Ideas
  and rules aren't; only expression is. Earning points by voting, buying
  credits, per-item allocation and a free-tier limit are also common across
  the industry.
- **Don't copy expression.** Write all wording, help text, pricing-page
  layout, screen design and graphics ourselves. Don't use Photofeeler's name,
  logo, colours or a look-alike UI, and don't suggest any connection.
- **Patents are the one thing to check.** A web search (2026-11-20) found
  no patent assigned to Photofeeler, but that isn't a patent search. Before
  real payments, search USPTO Patent Public Search and Google Patents for the
  company as assignee, its founders as inventors, and phrases like
  "vote to earn credits for photo feedback".
- **The product itself is different.** Head-to-head comparisons with
  Glicko ratings, confidence ranges and variant testing, not per-photo trait
  scores.
- Before taking real money, an hour with a startup/IP lawyer covers the
  patent check and the payment terms together.

## Implementation order

1. Deleting submitted profiles (replacing retire). It's a privacy fix that
   stands on its own, so it can ship first.
2. Wallets, karma allocation, the karma rate, the karma-test limit and the
   new matchmaking tiers (Parts 1 and 2), with tests and copy.
3. The report changes: headline metrics and the karma/credits/free line.
4. The `/karma/rules` and result-cost-stats endpoints.
5. `/store` and `/checkout` pages and entry points.
6. `POST /store/intent`, the opt-in, and server events.
7. Once the payments trigger is met: the patent check, the simulator check
   and the matchmaking score, credits, and Stripe Checkout.

## Decision still open

- **D8:** the matchmaking score's multipliers (`P_c`, `P_k`) and need
  terms, set by the simulator. They replace the `KARMA_TIER_SHARE` guess of
  0.25.

Settled:
- **D1:** karma costs 2 per vote received and earns 1 per vote cast; 1
  credit = 1 vote.
- **D2:** no cart.
- **D3:** one karma test at a time.
- **D4:** no paused, hidden or retired states; owners delete a profile
  instead.
- **D5:** no targeting teaser on the store.
- **D6:** packs of 25 / 60 / 150 credits for $5 / $10 / $20.
- **D7:** build real payments once 3 users click to pay or 2 opt in; no
  failure condition.
- One currency per profile. Price testing is dropped.
