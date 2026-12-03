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
| Profiles it can be allocated to at once | unlimited for now; 1 once credits are on sale (`KARMA_TEST_LIMIT`) | unlimited |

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

A profile with karma allocated is a **karma test**. Once credits are on
sale, a user can have at most **one karma test at a time**
(`KARMA_TEST_LIMIT = 1`). The limit is the main incentive to buy credits.
Testing several variants at once is what credits are for. A karma test ends
when its karma allocation is spent or taken back.

**Until then there's no limit** (`KARMA_TEST_LIMIT = None`, 2026-12-03).
Before critical mass, credits can't help anyone (see *When credits are
worth buying*), so the limit would only block comparing variants, the
site's core use, and point at a store with nothing to sell. Surviving the
early phase matters more. This goes against *change the economy once,
early*, knowingly: when the limit arrives, announce it on the site with the
reason and date it on `/how-it-works`, as for any rule change, and let
karma tests already running finish.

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

### The matchmaking score

Built 2026-12-01, replacing three earlier rules: strict tiers (credits,
then karma, then free), a cap of 3 paid votes per voter per profile, and a
planned guard giving karma a share of votes. Those were blunt rules patched
on top of each other: a credit-funded profile always beat everything,
however little this voter's vote would help it, and the cap and the guard
existed only to soften that. The cap also stranded allocations in small
communities, since it limited a profile to 3 × the number of voters.

Now every pair this voter hasn't compared gets a score, and the pair is
drawn with probability proportional to score²:

> **score(x, y) = priority(x) × benefit(x | y) + priority(y) × benefit(y | x)**

- **Benefit:** how much this vote would tell us about the profile, as a
  share of a fresh voter's close vote against a well-known opponent (1). It
  falls for a lopsided match, an uncertain opponent, and each repeat opinion
  from the same voter (about 0.73, 0.55, 0.43 for their 2nd, 3rd, 4th),
  using the same voter-aware rule the rating math uses. This replaces the
  per-voter cap: a stale repeat vote loses to a fresh one elsewhere.
- **Priority:** how much the profile is owed a vote now.
  - Funded: `P × (1 + turns behind)`, with `P` = 3 for karma and 30 for
    credits. Turns behind = votes cast on the site since its last paid
    vote ÷ the number of funded profiles, capped at 5, so funded profiles
    take turns. It's owed its votes whether or not its result is ready.
  - Free: `(RD / target)² − 1`, kept between 0.05 (ready profiles still get
    the occasional vote) and 1 (never above a funded profile; a brand-new
    profile's distance can be ~20 in a big pool).
- Both sides of a vote learn from it, so the pair is scored as a whole. The
  side contributing more is the subject, and its allocation pays; the
  opponent's vote is free, as before.
- **Owners only pay for votes that count.** A funded profile pays only for a
  vote worth at least 0.3 to it (`MIN_PAID_BENEFIT`), judged on the ratings
  from before the vote. That's about a voter's 5th–6th opinion on it, or a
  lopsided match against an unknown opponent. Weaker votes are free, and for
  them a funded profile gets only free priority, so funded priority is never
  spent on a vote it wouldn't pay for. Typical votes, including most against
  a random opponent (~0.5–0.65), are paid. This is a value-based successor
  to the per-voter cap: one voter's repeat votes on a profile eventually
  stop being charged, without stranding allocations.
- Half the time the opponent is then swapped for a uniformly random one. The
  simulator showed that profiles which only meet close neighbours get
  overconfident ranges.
- Work per request stays flat however big the pool: only the 12 most
  promising subjects are considered, each against at most 50 sampled
  opponents.
- A voter is never shown the same pair twice. Showing one again tells us
  nothing new in practice, and is a bad experience. So with very few
  profiles, a ready result may be out of reach; the site does the best the
  pairs allow.

What the prototype simulation showed (2–100 users, voters leaving once their
own result is ready), against the tiers and cap:
- 2–5 users: no difference. The number of distinct pairs is the limit.
- 10–20 users: funded profiles got their result 2–2.7× sooner, and no
  allocation was stranded. Karma profiles were about the same as before.
- 50–100 users: about the same as the tiers.
- Calibration unchanged: about 95% of ranges contain the truth.

Paying only for votes that count, against charging every vote (the app's
real code, karma voters and lurkers, no buyers): 5–8% of votes that would
have been charged were free. Karma per result fell by 0–22% (most at 5–10
users), and karma profiles reached a result up to 11% sooner, since funded
priority goes to useful votes. The cost: funded profiles keep their funding
longer, so lurkers' free profiles got fewer votes (at 20–50 users, roughly
half as many reached a result before the voters left).

`P_k` = 3 is chosen so karma beats every free profile at least 3 to 1.
`P_c` = 30 comes from the prototype and is untuned (D8). Credits stay off
sale until the site is big and busy enough for them to be worth buying; see
*When credits are worth buying*.

### Saying it publicly

On the store, `/how-it-works` and the wallet tooltip:

> Profiles with credits allocated are shown to voters more often than
> profiles running on karma, so they get their votes sooner. Credits never
> change how much a vote counts: paying gets you answers sooner, never a
> different answer.

Before credits go on sale, replace "more often" with a measured promise,
such as "credit-funded profiles get their votes about N times faster than
karma-funded ones", with N from the simulator and later from real data.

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

- Selling credits, and the simulator check that tunes `P_c` (D8). The
  matchmaking score itself is already built.
- Stripe Checkout (see *Checkout*) and a webhook that adds credits to the
  wallet once Stripe confirms payment.

### For any future change (after deploy)

If the rules ever change again, keep everyone's buying power: convert
existing balances and allocations so they buy the same number of votes as
before, announce the change on the site with the reason, and date it on
`/how-it-works`. Purchased credits must never lose value.

## Part 3: fake-door credit store

### Before critical mass

Decided 2026-12-03: the full fake door waits until the site is big enough
for credits to be worth buying. Below that, credits would buy almost
nothing, the few clicks would measure curiosity rather than demand, and
steering a handful of early users toward a store makes the site look
pay-to-play when growing it is what matters. So while
`CHECKOUT_OPEN = False` (`backend/app/store.py`):

- **No nudges.** None of the entry points below link to the store except
  the header wallet, which shows karma and a quiet "Credits come later"
  link instead of a credits balance and a "Get credits" button. The
  profile page offers only karma.
- **The store explains, and offers an email.** It says what credits will
  do, that they go on sale once enough people are voting, shows the planned
  prices without a way to choose one, and offers "Email me when credits are
  available" (`POST /store/notify` with no pack).
- **No "Continue to payment".** `/checkout` redirects to the store and
  `POST /store/intent` is refused.
- The karma-test limit is off (see *Karma tests*).

**Open checkout at about 10 people voting a day** (roughly 50 users), where
the simulation says credits start to deliver a result within a day and
enough people would see the store for clicks to mean something. Turning it
on restores the flow below. Then put the karma-test limit back to 1 when
credits actually go on sale.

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

Count both from when checkout opens (see *Before critical mass*). Opt-ins
from the store page before then are worth reading, and worth talking to
those people, but they come from a page with nothing to buy, so they don't
count toward the trigger.

Writing the trigger down before launch keeps a small, noisy result from
being read as whatever we hoped for, in either direction.

### When credits are worth buying

Credits buy queue priority, so they're only worth money when (a) enough
different people vote for a result to arrive quickly at all, and (b)
profiles are competing for those votes. `backend/sim/critical_mass.py`
simulates days of a community of N registered users (20% active on a
given day) with the app's real matchmaking, ratings and karma rules, and
times one new profile's result funded with 60 credits, with karma (its
owner voting 15 times a day), or with nothing. Medians, 16 seeds
(2026-12-03):

| Users (voting a day) | Healthy: credits / karma / free | Busy: credits / karma / free | Busy, 15% buyers: credits / karma |
|---|---|---|---|
| 10 (2) | none within 2 weeks | 11d / none / none | none / none |
| 20 (4) | 3.8d / 4.5d / 5.1d | 5.3d / 6.8d / none | 6.1d / 12d |
| 35 (7) | 29h / 34h / 2.0d | 2.3d / 4.7d / none | 3.7d / 11d |
| 50 (10) | 17h / 24h / 25h | 25h / 3.3d / 12d | 47h / 6.2d |
| 100 (20) | 11h / 15h / 18h | 12h / 2.6d / none | 22h / 4.0d |
| 250 (50) | 5h / 10h / 15h | 6h / 2.3d / 9d | 12h / 5.3d |

"Healthy": 70% of users have a profile and vote ~15 times on an active
day. "Busy": 90% have one, vote ~8 times, and nearly always submit a new
variant after a result.

What it says:
- **Under ~20 users there's nothing to sell.** Results take days or never
  come, however they're paid for: too few different people vote.
- **~50 users (10 voting a day) is the floor.** A credit-funded result
  arrives within about a day. **~100 (20 a day)** keeps that true with
  several buyers competing.
- **Credits are only worth much on a busy site.** On a healthy one, karma
  is within ~1.5× of credits for 15–25 votes of effort; on a busy one,
  credits are 3–6× faster than karma, which takes ~45–60 votes.
- Buyers slow karma users down (to 4–6 days at 15% buyers). Watch for that
  once credits are on sale.

So, alongside the payments trigger above, **don't put credits on sale
until both**:
1. at least ~15–20 people vote on a typical day (~40+ voters in 30 days),
   so credits can deliver; and
2. the median time to a ready result for karma-funded profiles is over
   ~2 days, so there's a wait worth paying to skip.

Both can be read from the site's own data. A rough break-even check, not
simulated: $10–25 a month of hosting is 2–5 $5 packs, which at an assumed
1–3% of monthly actives buying is ~100–250 monthly actives.

The thresholds rise if voters are ever filtered (e.g. by gender or voter
targeting), since fewer people could vote on each profile. Re-run
`python -m sim.critical_mass` after changing matchmaking, the ready target
or the karma rules.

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
7. Built ahead of payments: the matchmaking score (Part 2), replacing the
   tiers and the per-voter cap.
8. Once the payments trigger is met: the patent check, the simulator check
   for `P_c`, credits, and Stripe Checkout.

## Decision still open

- **D8:** the credits multiplier `P_c` (30 for now, untuned), set by the
  simulator before credits go on sale. Credits stay off sale until the
  conditions in *When credits are worth buying* hold.
  `P_k` = 3 and the need terms are settled for now (Part 2).

Settled:
- **D1:** karma costs 2 per vote received and earns 1 per vote cast; 1
  credit = 1 vote.
- **D2:** no cart.
- **D3:** one karma test at a time once credits are on sale; no limit
  until then.
- **D4:** no paused, hidden or retired states; owners delete a profile
  instead.
- **D5:** no targeting teaser on the store.
- **D6:** packs of 25 / 60 / 150 credits for $5 / $10 / $20.
- **D7:** build real payments once 3 users click to pay or 2 opt in, counted
  from when checkout opens; no failure condition.
- **D9:** checkout (packs and "Continue to payment") stays closed until
  about 10 people vote a day; until then the store only explains credits
  and offers an email.
- One currency per profile. Price testing is dropped.
