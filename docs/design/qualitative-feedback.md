# Design: written feedback, usernames, public accounts and reporting

Status: draft, 2026-12-03

Companion to [feedback-reputation.md](feedback-reputation.md), which decides
the order of the feedback queue. This doc covers everything around it.

## Why

A ranking needs about 10 other active voters before results are full
quality, so the first users of the site would get little from it. Written
feedback needs only one person giving it, and from day one that's the site
owner, who will give feedback on every profile. It also gives people a
reason to stay after their rating is ready: read the feedback, duplicate the
profile, change it, submit it again and see whether the rating moves.

What's in this design:

1. **Usernames** on every account.
2. **Public or private accounts**, replacing the per-profile leaderboard
   switch. Public accounts get a user page.
3. **Feedback** on submitted profiles: free text, one entry per person per
   profile, editable. Given from a feedback queue or from the voting page.
4. **Threads**: replies between a profile's owner and the person who gave
   the feedback.
5. **Notifications** so owners know feedback arrived.
6. **Reporting and moderation** for everything users write or upload.

Not in this design: private messages, avatars or account photos, karma for
feedback, credits for feedback.

Principles:

- **Useful to the first user.** Every feature must work with one feedback
  giver on the site.
- **Feedback is private between two people.** Only the profile's owner and
  the person who wrote it see a feedback entry and its thread. Nobody else
  reads it, so feedback is candid and each new feedback giver forms an
  independent opinion (the same reason voters never see a rating).
- **Votes stay about the card.** Voters can *give* feedback from the voting
  page (see *Feedback from the voting page*), but the page never *shows*
  them anything beyond the card: not who owns it, their username, its
  rating, or feedback others have written. Those could sway the vote.
- **Ratings below the top half are never public.** A public account shows
  all its submitted profiles, but only top-half profiles show a rating, the
  same rule as the leaderboard.
- **Nothing user-written ships without a report button.** Moderation is
  built before feedback.

## Naming

"Feedback" already means something on this site: the `/feedback` page and
the `Feedback` model, where people send bug reports and suggestions to the
site owner. Two kinds of feedback would confuse users and code alike.

So the existing page becomes **Contact** (`/contact`, "Report a problem or
suggest something"), and its model `ContactMessage`. "Feedback" then always
means feedback on a profile. The dev database is cleared for this change, as
for the others below. (Decision Q1.)

## 1. Usernames

- Required at signup (see *Signup* below). 3–20 characters: letters, digits and underscores.
  Unique, ignoring case; shown as typed.
- Reserved names are refused: `admin`, `moderator`, `support`, `staff`,
  the site's name and the like.
- **A username is only the public face of an account.** The account itself
  is what's identified: one per email address, with a fixed internal id.
  Reports, warnings, suspensions, reputation and feedback all attach to the
  account, never to the username, so changing a username dodges nothing.
  Email addresses are never shown to anyone.
- Changeable on `/account` any time. A freed name is held for 30 days before
  someone else can take it, so nobody can immediately pose as the previous
  owner.
- Reportable (impersonation, offensive). Moderation can suspend the account;
  there's no forced username change (dropped 2026-12-05).
- A username is separate from a profile's display name. The display name is
  part of the dating card, and voters still never see the username.
- After account deletion, everything the account wrote shows as
  "deleted user".

## 2. Public and private accounts

`Profile.is_public` is replaced by `User.is_public`. It applies to all of an
account's profiles at once.

| | Public account | Private account |
|---|---|---|
| Profiles on the leaderboard | Top-half ones | Never |
| User page at `/u/:username` | Yes, with all submitted profiles | No (404) |
| Username on feedback they write | Links to their page | Plain text |
| Profiles compared, rated and given feedback | Yes | Yes |

**Chosen at signup, public preselected** (see *Signup*). Later, when one of
a private account's profiles first reaches the top half with a ready result,
its owner is asked once more, on that profile's page: "This profile is in
the top half. Make your account public? It will appear on the leaderboard,
and anyone will be able to see all your submitted profiles on your page.
Ratings are shown only for profiles in the top half." People who said no at
signup get a second chance at the moment they have good news; the question
says plainly that *all* profiles become visible. The switch is on `/account`, changeable any time. (Decision Q4.)

### Signup

The signup form gains three things, after email, password, gender and birth
date (the username and email choice in implementation step 1, the
visibility choice in step 2, when it starts to mean something):

- **Username** (required).
- **Who can see your profiles:** *Public: on the leaderboard, with a page
  anyone can see* (preselected) or *Private: only people voting and giving
  feedback*. One line under each says what it means.
- **Email me when I get feedback or replies:** a checkbox, ticked by
  default (Decision Q3).

Both choices can be changed any time on `/account`.

### The user page `/u/:username`

Visible to anyone, logged in or not:

- username and month joined
- feedback written and marked helpful, both all time (see
  feedback-reputation.md)
- **all** their submitted profiles, newest first, as cards
- for profiles in the top half, their rating bar, the same as on the
  leaderboard, and a link to their place there
- for the rest, the card alone, with no rating

Accepted trade-off: a profile shown without a rating is either below the top
half or not ready yet, so visitors can partly infer it. Going public says so
(below), and the site never states a bottom-half rating outright.

Nothing else: no drafts, no feedback they received, no karma or credits.

Linked from: the leaderboard (each profile's owner), feedback threads (the
feedback giver's name, if they're public), and the feedback queue (the
owner's name, if public). Not from the voting page.

Buttons on it: **Report**.

## 3. Feedback

### What a feedback entry is

One per person per submitted profile, never on your own. Submitting a profile
is asking for feedback; drafts get none. Because a submitted profile is
locked, feedback always describes exactly what's on the card.

The form, the same everywhere it appears, is a single free-text box:
1–2000 characters, plain text. There's no real minimum: any minimum length
is trivially padded, so it would only annoy honest writers. Low-effort
feedback is handled by reports and the reputation weights instead (see
feedback-reputation.md, *Gaming*). The box's placeholder suggests what helps, without requiring it:
"Which photo works best, and which would you drop? What would you change in
the bio? What's your first impression?"

Start unstructured. If feedback turns out vague, structured parts (such as
picking the strongest and weakest photo) can be added later.

**Editing:** the writer can edit their entry any time. It shows "edited",
and a helpful mark stays. **Deleting:** the writer can delete it, which
deletes its thread too.

Rate limit: 30 feedback entries per person per day. That's far beyond
honest use and stops scripts.

### The feedback queue: `/give-feedback`

A logged-in page that shows one profile at a time: the full card, the
owner's username, and the form beside or below it (below on phones).
Buttons: **Send** and **Skip**. After either, the next profile loads.

Which profile comes next is decided by feedback-reputation.md: the owner with
the highest give-to-get standing first, then their profile with the least
feedback.

Empty queue: "You've given feedback on every profile there is. Thank you!
New profiles will show up here." With the public rule from
feedback-reputation.md underneath.

Nav: a **Give feedback** link next to **Compare**.

Built (step 4): the queue, Send and Skip, editing and deleting through the
API (the writer's own view comes with `/feedback` in step 5), the owner's
**Feedback** section on each submitted profile's page with **Helpful** and
**Report**, and the counts on user pages. Feedback can be reported only by
the profile's owner, since nobody else sees it; the admin sees the text and
the profile it was on. Feedback from a suspended account is hidden from the
owner while the suspension lasts. The queue and threads always show the
owner's username, as above; it links to their page only for a public
account (a private account has none).

Feedback written by the site owner looks the same as anyone's, under their
username, with no badge. (Decision Q2.)

### Feedback from the voting page

Under each card on `/compare`, a small **Give feedback** link (or **Edit your
feedback** if you've given some). It opens the same form in a dialog over the
pair. Closing or sending returns to the same pair; voting stays one click.

The dialog doesn't show the owner's username, so voting stays about the card.
The username appears later, in the thread.

Built (step 6): the link sits under each card's vote button. Time spent in
the dialog counts toward the vote's response time, like any other time
spent looking at the pair; only very fast votes are flagged. Entries written
here are stored with `source = "compare"`, for the metrics in step 7, and
count toward standing exactly like ones from the queue.

### Version history (owner only)

Duplicating a submitted profile records which profile the copy came from
(`Profile.duplicated_from_id`). On a submitted profile's page, its owner sees
a **Versions** list: every profile in the chain, each with its card, its
rating (if ready) and how much feedback it got, so they can see whether a
change helped and reread the feedback that led to it.

Only the owner sees it. Voters and feedback givers only ever see the
current card, so each version gets independent opinions and old photos
aren't shown to anyone new. Deleted versions drop out of the list; the
chain skips over them. (Decision Q5.)

## 4. Threads

Each feedback entry has a thread: replies between exactly two people, the
profile's owner and the writer. Either can reply, any number of times.

- Replies: 1–2000 characters, plain text, links not clickable.
- Replies can't be edited, but each person can delete their own.
- Either person can **Report** the other from the thread (see section 6).
  There's no blocking: an admin warns or suspends someone who behaves
  badly.
- Rate limit: 100 replies per person per day.

Where threads appear:

- **Owner:** a **Feedback** section on each submitted profile's page
  (`/profiles/:id`), listing every entry with a
  **Helpful** button and the thread.
- **Writer:** `/feedback`, listing the feedback they've given, newest
  activity first, each with its thread and the profile's card.
- **Both:** `/feedback` also has a **Received** tab, collecting entries
  across all of the user's profiles, so they don't have to visit each one.

Built (step 5): `/feedback` with Received and Given tabs; the owner's
profile page shows the same threads. A thread ends when the other person is
suspended or deletes their account. Replies by a suspended account are
hidden while it lasts. Either person can report the other's replies.

## 5. Notifications

Without them, feedback sits unread and threads die. So:

- **In the app:** an unread count on the **Feedback** nav link, for new
  feedback, edits to it and replies.
- **Email:** sent for new feedback and for replies, at most one email per
  hour per person (batched). On or off is chosen at signup, on by default
  (Decision Q3). A link in every email, and a switch on `/account`, turns
  them off. It uses the existing mailer.
- **Moderation outcomes** become notifications too, alongside the emails
  step 3 already sends: a warning or suspension to the account, and "your
  report was dismissed" or "they were warned" to the reporter. These emails
  go out whatever the email setting, since they're about the account.

Built (step 5): a bell in the app bar lists every notification (newest
30), and the Feedback link shows how many are about feedback. They're
checked every minute while the site is open. Seeing a thread marks its
notifications read, and read ones aren't emailed. An edit to feedback that
hasn't been read yet doesn't add a second notification. The hourly digest
is sent by a loop in the server (`app/notifications.py`): the first
notification in an hour goes out at once, the rest together when the hour
is up. New feedback waits 2 minutes before it can be emailed, so its writer
can take it back first: the Undo shown after sending it deletes it, which
also removes its notification. The unsubscribe link needs no login and is signed so it can't be
used to log in.

## 6. Reporting and moderation

### Reporting

A **Report** button on: profiles (from the voting page, queue, leaderboard
and user pages), individual photos, feedback entries, replies, and user
pages (for the username).

The Report button opens a single free-text box, required, 1–2000
characters: "What's wrong?" The reporter describes what they're reporting
and why. There are no reason categories; the admin reads every report as it
arrives (see the emails below), so nothing depends on sorting them.

The reporter sees "Thanks, we'll look at it". Reporting the same thing
twice does nothing.

`Report` model: reporter, target type and id, text, created, and
resolution (open, actioned or dismissed; by whom; when).

Built (step 3): reporting needs a login, the same as voting, and nobody can
report their own things. The flag sits over the photo on the voting page's
cards and in profile previews, and next to the username on user pages.
Photos can't be reported on their own (decided 2026-12-05, to keep
moderation simple): report the profile they're on.

A report changes nothing by itself: the reported profile stays in the
reporter's voting pool until an admin acts (on the voting page, a new pair
loads after reporting, so they aren't left looking at it).

### No blocking

There's no blocking, of any kind (decided 2026-12-05). Users report; an
admin dismisses, warns or suspends. Hiding people from each other on the
voting page was built and then dropped:

- voting isn't an interaction (no messages or contact), so there's little
  to protect anyone from there;
- every hide removes a pair of voters from each other's pool, which costs
  the most while the site is small;
- "I don't like how they look" is what the site measures, so it shouldn't
  also be a way to take someone out of it.

Feedback and threads (steps 4–5) don't get blocking either: someone who
behaves badly there is reported, then warned or suspended.

### Moderation

Admins are the accounts listed in `ADMIN_EMAILS` (like
`ANALYTICS_EXCLUDE_EMAILS`). They get `/admin/reports` (one tab of the
Admin page, `/admin`, alongside site stats, accounts and Contact messages): open reports, oldest
first, each showing the reported content, the reporter's text and who
reported it.

Actions:

- **Dismiss:** nothing changes. Each reporter is emailed that the report
  was looked at and no action taken, with the admin's message if they
  wrote one, and their own report quoted.
- **Warn & resolve:** nothing changes on the account, but it's emailed a
  warning with the admin's message (required), what was reported, and that
  doing it again may lead to suspension. Each reporter is emailed that the
  account was warned (not the admin's message to it). The reports page
  shows how many times an account has been warned, so a repeat offender
  stands out; so does the Users tab.
- **Suspend user:** they can't log in, and everything they wrote or
  submitted is hidden until an admin lifts it. If a report suggests someone
  is under 18, suspend first and look into it after. The admin must write a
  message; they're emailed that they were suspended, what was reported, the
  message, and a link to the Contact page.

There's no hiding a single profile or piece of content, and no forced
username change: both were built and then dropped (2026-12-05) to keep
moderation to three choices: dismiss, warn, suspend. Feedback (step 4) will be reported and moderated
the same way.

Built (step 3): a suspension can be lifted from the report ("Lift
suspension"). Resolving a report resolves every open report about the same
thing. The admin's message is kept on the report (`resolution_note`) and
shown on the Resolved tab.

The admins get an email, through the existing mailer, for **every report**:

- **Report:** the reporter's text, the reported content, both usernames, and a link to it on `/admin/reports`.
  The subject line starts with the beginning of the reporter's text, so
  urgent reports stand out in the inbox.


## Account deletion

Extends `app/account_deletion.py`:

- Feedback and replies they wrote: the text is deleted, and the entry shows
  "deleted user · removed". The row stays, so others' threads still make
  sense, and nobody's reputation counts change retroactively.
- Feedback on their profiles goes with the profiles.
- Reports they made stay, without the reporter. Reports about them stay.

Deleting a submitted profile deletes the feedback on it and the threads. The
writers' `given` counts are kept (a bare row with no text), so nobody loses
reputation because an owner deleted a profile.

## Metrics

Added to the weekly report (see also feedback-reputation.md's metrics):

- **Time to first feedback** for profiles submitted that week: median, and
  the share within 24 hours. The headline number for this design.
- Feedback entries: total, the site owner's share, from the queue versus
  the voting page.
- Threads with at least one reply; replies per thread.
- Re-submissions: profiles duplicated from a profile that had feedback
  (from `duplicated_from_id`), and how often the new version rated higher.
  That's the loop this design is for.
- Reports, time to resolve, and how they were resolved (dismissed, warned,
  suspended).
- Public accounts: how many chose public at signup, and how many said yes
  to the top-half question.
- Email notifications left on at signup, and turned off later.

Frontend events through the existing analytics: queue opened, sent, skipped;
the dialog opened from the voting page; helpful marked; report opened and
sent.

Built (step 7): `app/feedback_metrics.py`, in both the weekly report and the
admin Overview, as Feedback, Threads, Moderation and Account choices
sections. To count the account choices, the server now records them: the
signup event says whether the account chose public and left emails on, a
`visibility_chosen` event says where public or private was chosen (the
Account page or the top-half question), and `email_notifications_changed`
records turning emails on or off (on `/account` or by the unsubscribe
link). Re-submissions and helpful pairs are all-time and 30-day figures
under the Feedback table. Accounts that signed up before this have no
recorded choice and count as neither.

## Implementation order

Each step ships on its own, with tests. The dev database is cleared where the
schema changes (no migrations before deploy).

1. **Usernames and the email setting**, at signup and on `/account`, and
   renaming the existing feedback page to Contact.
2. **Public and private accounts:** `User.is_public` replacing
   `Profile.is_public`, the visibility choice at signup and on `/account`,
   the leaderboard change, `/u/:username`, the top-half question. Version history (`duplicated_from_id` and the
   owner's Versions list) fits here too.
3. **Reporting and moderation** for profiles and user pages, with `/admin/reports` and admin emails.
4. **Feedback entries and the queue:** the form, `/give-feedback`, the
   reputation from feedback-reputation.md, Helpful, the owner's view,
   reports for feedback.
5. **Threads and notifications**, with `/feedback`. Notifications include
   moderation outcomes (warnings, suspensions, and what came of a report).
6. **Feedback from the voting page.**
7. **Report and metrics changes.**

## Decisions

All settled 2026-12-03:

- **Q1:** the bug-report page becomes Contact (`/contact`); "feedback"
  always means feedback on profiles.
- **Q2:** no badge on the site owner's feedback.
- **Q3:** email notifications are chosen at signup, on by default.
- **Q4:** public or private is chosen at signup, public by default (changed
  from private on 2026-12-04); private
  accounts are asked once more when a profile first reaches the top half.
- **Q5:** duplicated profiles link to the version they came from, visible to
  the owner only.
