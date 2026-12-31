# API reference

All endpoints are on the FastAPI backend. Interactive docs are at
`http://localhost:8000/docs` while it runs locally; on the live site the
API sits under `/api` (`/api/auth/me` and so on).

| Endpoint | Auth | Notes |
|---|---|---|
| `POST /auth/signup` | — | `{email, password, adult_and_agrees}` → token + user; 400 unless `adult_and_agrees` is true ("I'm 18 or older and agree to the Terms"). The username is made up (`quiet_otter_42`); the account starts public with feedback emails on, and without gender or birth date. With an `X-Guest-Token` header, that browser's held votes become the account's (see `/comparisons`) |
| `POST /auth/login` | — | `{email, password}` → token + user. Takes an `X-Guest-Token` like signup, and applies held votes if the account can vote. 429 after 20 wrong passwords in 15 minutes from one IP, or 100 for one account |
| `POST /auth/forgot-password` | — | `{email}` → 204 whether or not the address has an account; emails a reset link if it does (at most one a minute). 429 past 10 requests an hour from one IP |
| `POST /auth/reset-password` | — | `{token, password}` → token + user. The link works once, for an hour; 400 if it's expired, used or bad. Logs out every other session |
| `POST /auth/change-password` | required | `{current_password, new_password}` → a new token + user; 403 if the current password is wrong. Logs out every other session, including the token used to call it |
| `GET /auth/me` | required | current user, including their username, email setting and wallet (`karma`, `credits`) |
| `PATCH /auth/me` | required | `{username?, email_notifications?, is_public?, gender?, birth_date?, about_you_where?}` → the updated user. Username: 409 if taken (or held: a released name is kept for its previous owner for 30 days). Gender and birth date can't change once given; 400 for a future date, 403 under 18 (nothing saved). Giving them may apply held votes |
| `GET /users/{username}` | optional | a public account's page: username, month joined, feedback written and marked helpful, submitted profiles (cards; `leaderboard` only for top-half ones); 404 for private or unknown |
| `POST /photos` | required | multipart upload into your library: JPEG, PNG or WebP, up to 10 MB and 64 megapixels |
| `GET /photos` | required | your library (archived photos excluded) |
| `DELETE /photos/{id}` | required, owner only | removes it from your library and your drafts; if a submitted profile uses it, it's archived instead of deleted |
| `GET /photos/{id}/image` | optional | owner always; others only via a submitted profile (anyone, logged in or not), never once an admin suspended its owner; admins see any photo on a submitted profile |
| `GET /profiles` | optional | leaderboard: top-half submitted profiles with at least one vote, of public accounts, plus your own |
| `GET /profiles/mine` | required | all your profiles, drafts included (not deleted ones) |
| `POST /profiles` | required | `{label?, ...card fields}` → new draft; no label names it "Profile N", and no age starts it at the owner's |
| `GET /profiles/{id}` | optional | owner: any status but deleted; others: a public account's submitted profile in the top half only, unless its owner is suspended; admins: any submitted profile |
| `PATCH /profiles/{id}` | required, owner only | `label` any time; card fields drafts only (409 otherwise) |
| `PUT /profiles/{id}/photos` | required, owner only | drafts only: `{photos: [{photo_id, caption}]}` in display order |
| `DELETE /profiles/{id}` | required, owner only | a draft is removed; a submitted profile is stripped and hidden for good (its votes still count for others) |
| `POST /profiles/{id}/duplicate` | required, owner only | new draft with the same content and (shared) photos, recording the original as its previous version |
| `GET /profiles/{id}/versions` | required, owner only | every version of the profile, oldest first; deleted ones left out |
| `POST /profiles/{id}/submit` | required, owner only | `{use_karma?}` (optional body). Draft → submitted: enters the pool, locked from here on. With `use_karma: true`, every vote's worth of karma in the wallet is allocated to it as well |
| `POST /profiles/{id}/allocation` | required, owner only | `{currency: "karma" \| "credits", votes}`: moves that many votes' worth from the wallet to the profile; switching currency returns the other's unspent allocation first; 409 if the wallet is short or karma already funds another profile |
| `DELETE /profiles/{id}/allocation` | required, owner only | returns the unspent allocation to the wallet |
| `POST /contact` | optional | `{message, contact_email?, page?}` — saved, then emailed to `CONTACT_EMAIL_TO`; 429 after 5 an hour per user (per IP when logged out) |
| `GET /feedback/next` | required | the next profile in the feedback queue (`card`, `owner_username` if public); 404 when none is left |
| `POST /feedback/skip` | required | `{profile_id}`: not shown again for 7 days |
| `DELETE /feedback/skip/{profile_id}` | required | take back a skip, so the queue can show it again; 204 even if it wasn't skipped |
| `POST /profiles/{id}/feedback` | required | `{text, source?}`: give feedback on someone else's submitted profile; 409 if you already have; 30 a day. The owner is notified in the app at once, and by email no sooner than 2 minutes later, so deleting it before then means no email |
| `PATCH /feedback/{id}` · `DELETE /feedback/{id}` | required, writer only | edit (marked "edited") or delete your entry |
| `GET /profiles/{id}/feedback` | required, owner only | every entry on your submitted profile with its thread, newest activity first |
| `GET /feedback/mine?profile_ids=` | required | your own feedback, if any, on up to 10 profiles (the voting page's pair) |
| `GET /feedback/received` · `GET /feedback/given` | required | threads on your profiles, or ones you wrote, newest activity first |
| `POST /feedback/{id}/replies` | required, owner or writer | `{text}` (1-2000 characters, 100 a day); notifies the other person |
| `DELETE /replies/{id}` | required, author only | delete your reply |
| `GET /notifications` | required | the latest 30, with unread counts |
| `POST /notifications/read` | required | `{ids?, feedback_ids?, all?}` |
| `POST /notifications/unsubscribe` | none | `{token}` from the link at the foot of every email to a user: turns feedback emails off |
| `POST /notifications/unsubscribe/one-click?token=` | none | the same, for the `List-Unsubscribe` header on feedback emails (RFC 8058): the mail app posts here itself; the form body is ignored; 204 |
| `POST` · `DELETE /feedback/{id}/helpful` | required, owner only | mark or unmark helpful |
| `POST /reports` | required | `{target_type: "profile" \| "user" \| "feedback", target_id, text}` (feedback: only on your own profile) (1-2000 characters); emailed to every admin; changes nothing by itself; reporting the same thing again while it's open does nothing; 400 for your own |
| `GET /admin/reports?status=open\|resolved` | admins only | open reports oldest first, or the latest resolved ones, with the reported card |
| `POST /admin/reports/{id}/resolve` | admins only | `{action: "dismiss" \| "warn" \| "suspend", message}`; resolves every open report on the same thing. Warn and suspend need a message, emailed to the account; warn and dismiss (open reports only) email each reporter what came of it, dismiss with the message if any |
| `POST /admin/reports/{id}/lift-suspension` | admins only | lift the suspension of the account behind the report |
| `GET /admin/overview?week=this\|last\|YYYY-MM-DD&include_internal=` | admins only | the dashboard's numbers (`app.admin_stats`); your own use left out as in the weekly report unless `include_internal=true` |
| `GET /admin/users?q=&offset=` | admins only | accounts, 50 at a time, newest first; `q` matches username or email |
| `GET /admin/messages` | admins only | the latest 100 Contact page messages |
| `GET /admin/held-votes` | admins only | guests whose held votes failed the trolling checks: account, count, reasons, median vote time, share picking the profile shown first |
| `POST /admin/held-votes/{guest_id}` | admins only | `{action: "apply" \| "discard"}` → `{applied, dropped}`; apply counts them as of now, skipping the checks |
| `GET /karma/rules` | — | the karma and credit numbers (earned per vote, cost per vote received, karma-test limit or null for none, starting karma, whether checkout is open) |
| `GET /karma/result-cost` | — | how many votes a profile has typically needed to reach a ready result (median and 80th percentile); from real profiles once 20 have got there, from the simulator until then (`source`) |
| `GET /store/packs` | — | the credit packs and their prices |
| `POST /store/intent` | required | `{pack, from?}`: records a click on "Continue to payment" (the price and the user's karma tests looked up server-side); charges nothing; 409 while checkout is closed |
| `POST /store/notify` | required | `{pack?}`: records a request to be emailed when credits go on sale |
| `GET /comparisons/next` | account that can vote, or `X-Guest-Token` | next pair this voter hasn't compared yet, chosen by matchmaking (card content only), plus `subject_id` and the voter's karma. For a voter whose votes are held (no account, or one without a confirmed email): `held_votes`, `max_held_votes` and `held_for_review`; 403 `guest_vote_limit` at the limit, 409 `guest_token_taken` if the token's votes are another account's. 409 `about_you_needed` for a confirmed account without gender and birth date |
| `POST /comparisons` | same | `{winner_id, loser_id, draw?, subject_id?, response_ms?, shown_first_id?}` — records a vote, updates ratings and settles karma; 403 if either profile is your own, 409 unless both are submitted, or for a pair already compared. A held voter's vote is stored instead → `{held: true, held_votes}`; 403 `guest_vote_limit`, 429 past 20 new guests an hour from one IP |
| `POST /comparisons/undo` | same | takes back the voter's latest vote, if cast in the last 2 minutes, and returns its pair (as `/comparisons/next` does, in the order it was shown) to vote on again. A counted vote is undone exactly: both ratings, the voter's karma (never below 0) and the subject's charge, back to its allocation or, if that has switched currency, its owner's wallet. A held vote is just deleted. 404 if there's no such vote; 409 if someone else has voted on either profile since, or one is no longer submitted |
