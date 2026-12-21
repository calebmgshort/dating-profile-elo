# Design: password reset and account recovery

Status: built, 2026-12-21

## Why

Today someone who forgets their password has no way back in except the
Contact page, and an admin has no tool to help them either. There's also no
way to change a password while logged in, and no way to throw out a session
left open on someone else's computer: login tokens are stateless JWTs that
work for 30 days whatever happens.

What's in this design:

1. **Forgot password**: email a link that sets a new password.
2. **Change password** on /account, for people who know their current one.
3. **Signing out everywhere else** when the password changes, by either route.
4. **A "your password was changed" email**, so a takeover doesn't go unnoticed.

Not in it: recovering an account whose owner has lost the email address too,
changing the email address, two-factor login. See *Left out* below.

Principles:

- **Proving you own the address is enough.** That's what signup checked
  (app.email_verification), so it's what recovery checks.
- **A link works once.** Once it has set a password, it and every other
  link sent before it stop working.
- **A new password ends every other session.** That's what someone resetting
  after a scare expects.
- **No new tables.** Follow the pattern email verification already uses:
  signed, short-lived tokens plus a timestamp on User.

## Forgot password

### The flow

1. /login gets a "Forgot your password?" link under the password field,
   shown in login mode only. It goes to **/forgot-password**, carrying over
   whatever was typed in the email field.
2. They enter their email and press Send. Whatever happens, the page says:
   *"If there's an account for that address, we've emailed it a link. It
   works for 1 hour. Check your spam folder."*
3. The email:

   > Subject: [Profile Lab] Reset your password
   >
   > Hi {username},
   >
   > Someone (hopefully you) asked to reset the password for your Profile
   > Lab account. Open this link to choose a new one:
   > {SITE_URL}/reset-password?token=…
   >
   > It works for 1 hour, once. If you didn't ask for this, ignore this
   > email: your password hasn't changed.

4. **/reset-password?token=…** shows two fields, new password and repeat it,
   with the same rules as signup (8 to 72 bytes). The page doesn't check the
   token on load; a bad or used link shows its error when they submit, with a
   button back to /forgot-password.
5. On success they are logged in (the response is a `Token`, like signup and
   login) and land on the home page with a snackbar: *"Your password is
   changed. You've been logged out everywhere else."*

### The token

A JWT like the verification token, signed with its own key
(`SECRET_KEY + ":reset-password"`) so it can't be used to log in or to
verify an email:

```python
{"reset": user.id, "email": user.email, "pw": fingerprint(user.password_hash), "exp": now + 1h}
```

`fingerprint` is the first 16 hex characters of an HMAC-SHA256 of the
current password hash, keyed with the reset key. Because the token carries a
fingerprint of the password it is resetting:

- It **stops working once used**, since using it changes the hash.
- **Every older link dies too**, as does any link once the password is
  changed on /account. No table of issued tokens is needed.
- It stops working if the email changes (if that's ever allowed) or the
  account is deleted (both become None), same as the verification token.

The HMAC rather than a plain hash means the JWT body, which anyone holding
the link can read, gives away nothing about the bcrypt hash.

Errors, all 400:

| Case | Message |
|---|---|
| Expired | That link has expired. Send yourself a new one. |
| Bad signature, unknown or deleted account, email or fingerprint doesn't match | That link doesn't work. It may have been used already. Send yourself a new one. |

### Not saying which addresses have accounts

`POST /auth/forgot-password` returns 204 whether or not an account exists, is
suspended or was just sent a link, and sends the email in a background task
after responding, so the response time doesn't tell either.

This is cheap rather than airtight: signup already answers "An account with
that email already exists". Closing that would mean signup sending an email
instead of answering, a bigger change than this design wants. Keeping
forgot-password quiet means fixing signup later is enough to close the gap.

The cost: if the mail server fails, the person isn't told. It's logged
(`logger.exception`, like `send_verification_email_now`), and email
failures to *admins* are already retried by app.email_retry, but this one
isn't. They can press Send again after a minute.

### Rate limits

- **Per account:** at most one reset email a minute
  (`User.password_reset_email_sent_at`, like `verification_email_sent_at`).
  A request inside the minute is dropped silently and still gets 204.
- **Per IP:** at most 10 requests an hour, in memory like the events router.
  Over the limit gets 429 *"That's a lot of requests at once. Please try again
  later."* That says nothing about any address, and it stops someone mailing
  every address they can guess.

### Who can reset

| Account | Reset? |
|---|---|
| Normal | Yes |
| Email not yet verified | Yes, and resetting also verifies it, since opening the link proves the same thing |
| Suspended | No email is sent. Logging in is refused anyway, and a reset email would suggest otherwise |
| Deleted | Its email is None, so it's never found |

## Change password (logged in)

A new section on /account, above *Delete account*: current password, new
password, repeat it. `POST /auth/change-password` with
`{current_password, new_password}`:

- 403 *Incorrect password* if the current one is wrong (same as deleting).
- 400 with the signup rules if the new one is too short or long.
- On success, returns a fresh `Token`. The page swaps it in, so this tab
  stays logged in while every other session ends. Snackbar: *"Password
  changed. You've been logged out everywhere else."*

It also sends the confirmation email below and, by changing the hash, kills
any outstanding reset links.

## Ending other sessions

Login tokens carry no issue time today and nothing is stored per session.
Add:

- `User.password_changed_at: datetime | None`, set by both reset and change.
- `iat` (issued-at, float seconds) in `create_access_token`.
- In `_decode_user`: reject the token if `password_changed_at` is set and the
  token's `iat` is earlier than it. A token without `iat` (every token
  issued before this ships) counts as issued at 0, so it keeps working until
  that account's password first changes.

The token returned by reset or change is issued after `password_changed_at`
is set, so it survives. Comparing float seconds rather than whole seconds
keeps a token issued in the same second as the change on the correct side.

This also gives admins a lever later: setting `password_changed_at` to now
logs an account out everywhere without touching its password. Not built
here.

## The confirmation email

Sent after any password change, by reset or on /account, in a background
task:

> Subject: [Profile Lab] Your password was changed
>
> Hi {username},
>
> The password for your Profile Lab account was just changed, and every
> other device was logged out.
>
> If that was you, there's nothing to do. If it wasn't, reset it now at
> {SITE_URL}/forgot-password and then tell us through {SITE_URL}/contact.

It goes out whether or not they've turned off notification emails: it's
about the account's security, not activity on the site.

## API

| Endpoint | Auth | Body | Response |
|---|---|---|---|
| `POST /auth/forgot-password` | none | `{email}` | 204, or 429 per IP |
| `POST /auth/reset-password` | none | `{token, password}` | `Token`, or 400 |
| `POST /auth/change-password` | login | `{current_password, new_password}` | `Token`, or 400/403 |

docs/api.md gets these three.

## Code

- **app/password_reset.py** (new), mirroring app/email_verification.py:
  `reset_token`, `user_for_reset_token`, `InvalidResetToken`,
  `send_reset_email_now`, `send_password_changed_email_now`,
  `RESET_TOKEN_TTL = 1h`, `RESEND_INTERVAL = 1 minute`.
- **app/auth.py:** `iat` in tokens, the `password_changed_at` check, and a
  `set_password(user, password, now)` used by signup, reset and change, so
  the length rules and `password_changed_at` live in one place.
- **app/routers/auth.py:** the three endpoints. Signup's inline length checks
  move into `set_password`.
- **app/models.py + migration 0004:** `User.password_changed_at` and
  `User.password_reset_email_sent_at`, both nullable, no backfill.
- **app/analytics.py events:** `password_reset_requested` (only when an email
  is actually sent), `password_reset`, `password_changed`.
- **Frontend:** ForgotPasswordPage, ResetPasswordPage, the link on
  LoginPage, a section on AccountPage, three functions in api.ts, two routes
  in App.tsx. Both new pages are reachable logged out; a logged-in visitor
  to /reset-password still sees the form (they may be resetting from a
  shared computer).
- **Tests (tests/test_password_reset.py):**
  - reset works once and logs in;
  - the old password stops working;
  - an older link dies when a newer one is used, and when the password is
    changed on /account;
  - expired, tampered and wrong-key tokens are refused, including a
    verification token passed as a reset token;
  - an unknown email still gets 204 and no email is sent;
  - suspended accounts get no email;
  - the per-account minute and the per-IP limit;
  - other sessions' tokens get 401 after a change and the returned token
    works;
  - pre-existing tokens without `iat` keep working until the password
    changes;
  - resetting verifies an unverified email;
  - the confirmation email is sent despite `email_notifications=False`.

## Deploying

Nothing new on the server: no new settings, services or timers. The
migration runs with the normal deploy, and email already goes through
Resend there. Worth one manual check after deploying: request a reset for a
real account and confirm the link in the email points at
profilelaboratory.com, not localhost.

## Left out

- **Lost the email address too.** They use the Contact page and an admin
  decides by hand. Without a second factor there's nothing safer to automate,
  and the first admin tool worth building would be "send this account a reset
  link", not "set this account's email".
- **Changing the email address.** It needs its own design: confirm the new
  address before switching, and notify the old one. The reset token already
  dies when the email changes, so it won't be in the way.
- **Two-factor login and a session list.** Too much for the site's size now.
  `password_changed_at` is a step toward "log out everywhere" as a button of
  its own, if people ask.
- **Fixing account enumeration at signup.** See *Not saying which addresses
  have accounts*.
