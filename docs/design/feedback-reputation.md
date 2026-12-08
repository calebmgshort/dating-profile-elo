# Design: feedback reputation and the feedback queue

Status: built (step 4 of docs/design/qualitative-feedback.md), 2026-12-05; drafted 2026-12-03

## Why

Written feedback is how the site helps its first users before there are
enough voters for a ranking (see the cold-start discussion: a ranking needs
about 10 other active voters; feedback needs one person who gives it). The
feedback queue shows a feedback giver one profile at a time. This design
decides **which profile comes next**, and the reputation behind that.

The aim is reciprocity: people who give helpful feedback get feedback on
their own profiles sooner. Nobody is left out, including a brand-new user
who hasn't given any yet.

Principles:

- **Simple first.** Two inputs (feedback given and feedback received) and
  one owner reaction. Every other factor waits until real data shows it's
  needed. See *Left out on purpose*.
- **Separate from karma.** Karma is a currency: earned by voting, spent on
  votes. Feedback reputation is never spent; it only orders the queue.
  Giving feedback earns no karma, and karma buys no feedback priority.
- **The number is hidden, the rule is public.** Nobody sees their score, so
  there's nothing to chase and the formula can change as we learn. The rule
  itself is stated on `/how-it-works` (see *Saying it publicly*).
- **Everyone gets feedback.** Reputation decides the order, never whether
  someone is served.
- **Owners can only reward, never punish.** An owner can mark feedback
  helpful, which counts extra. Feedback they didn't like still counts, so
  honest but unwelcome feedback is never penalized. Abuse is handled by
  reports and moderation, not by owners.

## The score

For each **owner** (a user, not a profile), over the last 30 days:

```
given    = sum over feedback they wrote:
             HELPFUL_WEIGHT (2)  if the owner of that profile marked it helpful
             1                   otherwise
received = number of feedback entries on any of their profiles

standing = (given + BASE) / (received + 1)          BASE = 1
```

`standing` is a give-to-get ratio: how much someone has contributed compared
with how much they've received. Higher goes first.

| Who | given | received | standing |
|---|---|---|---|
| Brand-new user | 0 | 0 | **1.0** |
| Gave 3, got 1 | 3 | 1 | **2.0** |
| Gave 20 (5 marked helpful), got 10 | 25 | 10 | **2.4** |
| Gave nothing, got 4 | 0 | 4 | **0.2** |

`BASE` is the cold-start floor. It gives a newcomer the same standing as
someone who has given and received in equal amounts, and puts them ahead of
anyone who has taken a lot without giving. No separate "first feedback is
free" rule is needed.

Notes:

- **Per owner, not per profile.** Received counts across all of an owner's
  profiles, so making more profiles doesn't earn more feedback.
- **30-day window**, the same as `ACTIVE_VOTER_WINDOW`. Old contributions
  fade, so an early burst doesn't buy priority forever, and returning users
  start again from `BASE`.
- **Where feedback was written doesn't matter.** Feedback from the queue
  and from the voting page count the same, both in the giver's `given` and
  in the owner's `received`.
- **Replies don't count.** Replies in a thread are conversation, not
  feedback.
- **Moderation:** there's no hiding single entries (decided 2026-12-05).
  A suspended account's profiles leave the queue, so its standing never
  matters while it's suspended; a warning changes nothing here.
- **Deleted profiles and accounts:** the entries' text goes but the rows
  stay, so nobody's `given` changes after the fact.

## The queue

When a feedback giver asks for the next profile:

1. **Candidates:** submitted profiles that aren't theirs, that they haven't
   given feedback on, that they haven't skipped in the last 7 days, and whose
   owner isn't suspended.
2. **Pick the owner** with the highest `standing`. Ties go to the owner
   who has waited longest since their last feedback (or since they submitted,
   if they've had none).
3. **Pick that owner's profile** with the fewest feedback entries. Ties go
   to the oldest.

The giver can **skip**. A skip costs nothing and doesn't count as feedback.
The skipped profile won't be shown to that giver again for 7 days.

The site owner uses the same queue. Early on you'll give feedback on every
profile anyway, and the order tells you who to help next.

Work per request: standing is computed from two grouped counts over a
30-day window, which is cheap at any size this site will reach soon. If it
ever isn't, standing can be cached per user and updated when feedback is
written or marked helpful.

## Owner reaction: "helpful"

Each feedback entry has a single **Helpful** button for the profile's owner.
It's one-way and can be undone. There's no "not helpful". Marking feedback
helpful:

- doubles that feedback's weight in the giver's `given`;
- adds to the giver's public helpful count (see below).

## What's public

On a public account's page:

- feedback written (all time)
- marked helpful (all time)

These are recognition, not a currency. `standing` is never shown.

## Saying it publicly

On `/how-it-works`, the feedback page and the empty state of the queue:

> Every profile gets feedback. People who give feedback, especially
> feedback owners find helpful, get feedback on their own profiles sooner.

## Gaming, and how far we go about it

- **Low-effort feedback for standing:** there's no minimum length beyond one
  character, since any minimum is trivially padded. Instead, a plain entry
  counts only 1 while a helpful one counts 2, and owners can report junk
  as spam. Repeat offenders are warned, then suspended. If farming shows up in practice, the next step is to
  lower what a plain entry counts (say to 0.5), so standing comes mostly
  from feedback owners mark helpful.
- **Friends marking each other helpful:** it only doubles a weight and
  fades after 30 days. Show it in the weekly report (pairs who mark each
  other helpful a lot); don't build anything against it yet.
- **Several accounts to get more feedback:** the same problem as voting
  with several accounts. Out of scope here.
- **Owners punishing honest feedback:** impossible by design. There's no
  negative reaction.

## Left out on purpose

Each of these was considered. Add one only if data shows the simple version
failing.

| Factor | Why not now |
|---|---|
| Length of feedback | Rewards padding, not usefulness |
| Automatic quality scoring | Complex, and hard to explain |
| Replies, or whether the owner replied | Replying is the owner's choice; the giver shouldn't lose out |
| Votes cast or karma | A separate currency, kept separate on purpose |
| How fast feedback was given | Rewards rushing |
| The giver's own rating | Never: standing reflects what someone gives, not how they look |
| Account age | The 30-day window already balances old and new |
| "Not helpful" | Lets owners punish honesty; reports cover abuse |
| A cap on feedback per profile | Profiles with lots of feedback already drop their owner's standing |

## Metrics

Added to the weekly report (built in step 7, `app/feedback_metrics.py`):

- **Time to first feedback** for newly submitted profiles: median and the
  share within 24 hours. This is the feature's promise, so it's the
  headline.
- Feedback written per week, split by the site owner and everyone else. The
  "everyone else" share should grow over time.
- Share of feedback marked helpful.
- Feedback reported, and what came of it.
- Pairs of users who mark each other helpful unusually often.

## Decisions still open

- **F1:** `BASE` = 1 and `HELPFUL_WEIGHT` = 2. Reasonable starting values,
  to revisit once there's real data.
- **F2:** the 30-day window and the 7-day skip period.
- **F3:** whether owners can turn feedback off for a profile. Leaning no
  for now: submitting a profile means asking for feedback.
