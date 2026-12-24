# Design: a lighter sign-up, and a way out of every email

Status: planned, 2026-12-23. Built so far: the email footer and List-Unsubscribe; optional gender and birth date; the "Tell us about you" dialog and gate.

## Why

Friends trying the site keep saying it's a hassle to get started. The
sign-up form asks for seven things (email, password, username, gender,
birth date, public or private, feedback emails) before they've seen
anything.

What's in this design:

1. **Sign-up asks for email and password only**, plus one checkbox:
   "I'm 18 or older and agree to the Terms".
2. **A username is made up for them** at sign-up, which they can change.
3. **"Tell us about you"** (gender and birth date) becomes the second step
   of Getting started. It's asked in a small dialog the first time it's
   needed: before the first vote, the first profile or the first feedback.
4. **Public/private and feedback emails** take their defaults (public, on),
   and stay changeable on /account. They're not part of any step.
5. **Every email to a user ends with a footer**: a link to manage emails,
   and a one-click link to turn off feedback emails. Feedback emails also
   get a `List-Unsubscribe` header, so mail apps show their own button.

Not in it: voting without an account, signing in with Google, importing a
profile from screenshots. See *Left out* below.

Principles:

- **Ask for something when it's needed, not up front.** The form shrinks
  to what an account can't exist without.
- **The 18+ rule still holds at sign-up.** The Terms say users must be 18
  or older, so the checkbox is required. Then the birth date checks it
  again in step 2.
- **Gaps in voter data stay rare.** Gender and birth date are asked right
  before the first vote, not left to an optional checklist step, so nearly
  everyone who votes has given them.
- **Existing accounts notice nothing.** They already have every field.

## Sign-up

### The form

/login in sign-up mode shows:

- Email
- Password
- A checkbox: "I'm 18 or older and agree to the [Terms of use] and
  [Privacy policy]" (the links open in a new tab). The Sign up button stays
  disabled until it's ticked.

The Username, Gender, Birth date, Public/Private and feedback-email fields
are removed from `LoginPage.tsx`.

### The API

`SignupRequest` becomes `email`, `password` and `adult_and_agrees:
Literal[True]`. A request without it, or with it false, gets a 400 that
says "You must be 18 or older and agree to the Terms to sign up".
`username`, `gender`, `birth_date`, `is_public` and `email_notifications`
are gone from the request. The two choices take the model defaults
(public, emails on).

The `signup` event no longer records `is_public` or `email_notifications`,
since nobody chooses them there any more. Check that the weekly report
(`app/reports.py`) doesn't read them.

## The made-up username

At sign-up the server picks a name like `quiet_otter_42`: an adjective, a
noun and two digits, from short word lists in `app/usernames.py`.

- It goes through `check_username` like any other, so it obeys the length,
  pattern, reserved-name and held-name rules. Keep the words short enough
  that the name always fits in 20 characters. Leave anything near
  `RESERVED_PARTS` out of the lists.
- On a clash it tries again with new words and digits. After a few tries
  it moves to three digits. With a few hundred words in each list, clashes
  stay rare for a long time.
- The word lists stay friendly and neutral: no body parts, nothing a
  person could be teased about.

The emails that greet people by username ("Hi quiet_otter_42,") keep
working with no change, because the name exists from the first moment.
Changing it is offered in step 2 and on /account, as it is today.

## Step 2: Tell us about you

### What's asked

A dialog, `AboutYouDialog`, with:

- **Gender**: the three `GENDERS`, as buttons, not a dropdown.
- **Birth date**.
- **Username**, filled in with the made-up one, with "You can keep this or
  pick your own. It's shown with your profiles and feedback."
- A line saying why: "We use these to show how different people vote.
  Nobody sees your birth date; profiles show your age."

Saving goes through `PATCH /auth/me`. `AccountUpdate` gains `gender` and
`birth_date`. A birth date in the future is refused. An age under 18 is
refused with "You must be at least 18 to use Profile Lab", and nothing is
saved. That account stays stuck at the gate, and the message links to
Delete account on /account. Once both are set, they can't be changed back
to empty.

/account shows the two fields as now, with "Not given yet" and a button
that opens the dialog while either is missing.

### When it's asked

A user is *about-you-complete* when both `gender` and `birth_date` are set.
A new dependency, `get_ready_user` in `app/email_verification.py`, is
`get_verified_user` plus that check. It answers 409 with the detail
`about_you_needed` when either is missing. It replaces
`get_verified_user` on:

- getting a pair and voting (`routers/comparisons.py`)
- writing feedback and replies (`routers/feedback.py`)
- submitting a profile (`routers/profiles.py`)

`POST /profiles` (creating a draft) also checks it, without the email
check that drafts don't need today. A profile's gender and the editor's
starting age come from the owner's, so the answers are needed by then.

In the frontend, /compare, /give-feedback, the feedback dialog and the
"New profile" buttons check `user.gender && user.birth_date` first, and
open `AboutYouDialog` if either is missing. On save they carry on with
what the user was doing. A 409 `about_you_needed` from the API opens the
dialog too, in case some path gets missed.

### Getting started

The checklist in `GettingStarted.tsx` becomes:

1. Confirm your email
2. **Tell us about you** (new): done when gender and birth date are set.
   Its button opens the dialog.
3. Build a profile
4. Submit it for rating and feedback
5. Vote or give feedback

Someone who wants to vote first can. The dialog meets them at /compare
whether or not they've ticked step 2 off.

## Emails: managing them and unsubscribing

### Which emails

| Email | Sent by | Footer |
| --- | --- | --- |
| Confirm your email | `email_verification.py` | yes |
| Reset your password | `password_reset.py` | yes |
| Your password was changed | `password_reset.py` | yes |
| New feedback and replies | `notifications.py` | yes, and the header |
| Suspended, warned, what came of your report | `moderation.py` | yes |
| Report alerts, contact messages, weekly report, server errors | to `ADMIN_EMAILS` | no |

The admin emails go only to the site's own admins. They're left as they are.

### The footer

One function builds it, and every email to a user goes through it:
`app.user_emails.send_to_user(user, subject, lines)` appends the footer
and sends. The seven user emails above switch to it. The unsubscribe token
and `site_url` move into the same module. `send_email` stays for the admin
emails. The footer:

```
--
Profile Lab · profilelaboratory.com
Manage your emails: https://profilelaboratory.com/account#emails
Stop feedback emails: https://profilelaboratory.com/unsubscribe?token=…
```

- **Manage your emails** goes to the email section of /account. It needs
  a login, and `RequireAuth` already brings people back to the page after
  they log in. /account gets an `id="emails"` on that section.
- **Stop feedback emails** is the existing tokenless-login link
  (`unsubscribe_token`). It's in every footer, not just feedback emails.
  The confirmation, reset and password-changed emails are sent whatever
  the setting, since they're about the account itself. That's the one kind
  there is to stop, and the unsubscribe page already says so.
- The notification email's own "To stop them, open this link" lines are
  removed, since the footer covers them.
- The verification email goes to an address that might not be the
  signer's. Its footer still offers both links. Neither does any harm.

### The List-Unsubscribe header

Gmail and Yahoo expect a one-click unsubscribe on emails sent in bulk, and
show it as a button next to the sender. Feedback emails get:

```
List-Unsubscribe: <https://profilelaboratory.com/api/notifications/unsubscribe/one-click?token=…>
List-Unsubscribe-Post: List-Unsubscribe=One-Click
```

- `send_email` gains a `headers` argument, sent through both the SMTP and
  Resend paths. The console backend logs them.
- A new endpoint, `POST /notifications/unsubscribe/one-click?token=…`,
  takes the token from the query string and ignores the form body (mail
  providers post `List-Unsubscribe=One-Click` with no JavaScript and no
  JSON). It does what the existing unsubscribe endpoint does and answers
  204. It's recorded as `email_notifications_changed` with
  `via="list_unsubscribe"`.
- The API's address is `API_PUBLIC_URL`, defaulting to `SITE_URL` + `/api`,
  which is right on the server, so it needs no new server setting. Local
  development sets it to `http://localhost:8000`.
- The header's URL starts with `/api`, which Caddy (`deploy/Caddyfile`)
  strips before passing the request to the API. Without it, the request
  would reach the frontend instead.

## Data

One migration, `0007_signup_details_later`:

- `user.gender` and `user.birth_date` become nullable. Existing rows keep
  their values.
- No new columns. "About-you-complete" is worked out from the two fields.

Other code that assumes they're set:

- `account_deletion.py` cuts `birth_date` to its month. Skip that when it's
  empty.
- `UserRead.gender`, `UserRead.birth_date` and the frontend `User` type
  become optional. `AccountPage.tsx` and `HomePage.tsx` (the new profile's
  starting age) handle them being missing. HomePage won't reach that code
  without them once the gate is in, but the type should say so.
- The planned split of ratings by voter has to allow a voter with no
  gender or age (accounts that never voted won't matter, since the gate
  sits before the first vote).
- Privacy policy: say that gender and birth date are asked "when you first
  vote, give feedback or make a profile", not at sign-up.

## Metrics

- New event `about_you_saved`, recorded the first time both fields are set,
  with `where` saying what opened the dialog (`compare`, `new_profile`,
  `feedback`, `checklist`, `account`).
- Add `("about_you_saved", "Told us about themselves")` to `FUNNEL_STEPS`
  in `app/reports.py`, between Signed up and Uploaded a photo. Weeks before
  this ships will show 0 there. That's expected.
- Compare sign-ups per login page view before and after, from the weekly
  report. That's the number this change is meant to move.

## Server

Nothing beyond the migration, which `deploy.sh` already runs. No new
settings, timers or packages, so nothing is added to `deploy/README.md`.

## Tests

- Sign-up: works with email, password and the checkbox. Refused without
  the checkbox. The old fields are refused or ignored. A made-up username
  passes `check_username`. A forced clash gets a different name.
- About you: saving both. Under 18 is refused and saves nothing. A future
  date is refused. Fields can't be set back to empty.
- The gate: voting, getting a pair, feedback, submitting and creating a
  profile answer 409 `about_you_needed` without the fields, and work with
  them. Existing helpers (`tests/helpers.py`) fill them in by default, so
  other tests don't change.
- Emails: each of the seven user emails ends with the footer and a working
  unsubscribe token. Feedback emails carry both headers. The one-click
  endpoint turns emails off with a form body and no login. Admin emails
  have no footer.
- Migration: covered by `test_migrations.py`.
- Account deletion with no birth date.

## Build order

Each step works on its own, so it can be committed and reviewed separately:

1. **Email footer and List-Unsubscribe.** Doesn't depend on the rest.
2. **Migration and the optional fields.** Nothing changes for users yet.
3. **About-you dialog, the gate and the checklist step.** Works with the
   old sign-up form too, since those users already have the fields.
4. **The short sign-up form and the made-up username.** The visible
   change, last, once everything it relies on is in.

After that: clear the dev database, recreate the local accounts, and walk
through a sign-up in the browser from start to first vote.

## Left out

- **Voting without an account.** The bigger change discussed alongside
  this one. It needs an answer for fake votes first.
- **Sign in with Google.** Fewer steps still, but a new provider to set up.
- **Importing a profile from screenshots.** Worth it only if people still
  find the profile editor slow after this.
- **Making the confirmation email optional.** Voting still waits for it,
  to keep fake accounts out.
