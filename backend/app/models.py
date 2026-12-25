import uuid
from datetime import date, datetime, timezone

from sqlalchemy import JSON, Column, UniqueConstraint
from sqlmodel import Field, SQLModel

from app.elo import INITIAL_RATING_DEVIATION, STARTING_ELO

# Give every constraint a predictable name. SQLite migrations (Alembic batch
# mode) can only drop or change a constraint they can name.
SQLModel.metadata.naming_convention = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_N_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


def _new_id() -> str:
    return uuid.uuid4().hex


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


# Profile.status values. A profile starts as a draft, which its owner can edit
# freely. Submitting it for rating locks it for good: from then on its card
# content and photos never change, so every vote it receives is about the
# same profile. Deleting a submitted profile (or its owner's account) strips
# its content but keeps the row, because past votes point at it (see
# app.account_deletion.strip_rated_profile); nobody can see it any more.
DRAFT = "draft"
SUBMITTED = "submitted"
DELETED = "deleted"

# Gender values, for both a user (who they are, as a voter) and a profile
# (who's on the card). A vote's voter_id, winner_id and loser_id lead to both
# sides' gender and age, so ratings can later be split by who voted on whom.
MALE = "male"
FEMALE = "female"
NON_BINARY = "non-binary"
GENDERS = (MALE, FEMALE, NON_BINARY)

# Nobody younger can sign up, and a profile can't claim a younger age.
MINIMUM_AGE = 18


def age_on(birth_date: date, today: date) -> int:
    """Whole years from birth_date to today."""
    before_birthday = (today.month, today.day) < (birth_date.month, birth_date.day)
    return today.year - birth_date.year - before_birthday


# The two currencies a profile's votes can be paid in (app.allocation).
# Karma is earned by voting; credits will be bought. An owner allocates one
# or the other from their wallet to a profile, and each vote the profile
# receives as the subject is paid from that allocation.
KARMA = "karma"
CREDITS = "credits"
CURRENCIES = (KARMA, CREDITS)

# What casting a vote earns, and what a vote received costs in each
# currency. Credits buy priority (app.matchmaking); karma buys half as many
# votes as it took to earn, which leaves spare votes for credits to buy.
KARMA_PER_VOTE_CAST = 1
VOTE_COST = {KARMA: 2, CREDITS: 1}

# How many profiles one user can fund with karma at once, or None for no
# limit. Once credits are on sale, 1 makes testing several variants at the
# same time what credits are for. Until then there's nothing to steer people
# toward, and the limit would only block comparing variants, the site's core
# use, so it's off (docs/design/karma-store.md, "Before critical mass").
KARMA_TEST_LIMIT: int | None = None

# Karma a new account starts with: enough to allocate 5 votes to its first
# profile before its owner has voted.
STARTING_KARMA = 10


class User(SQLModel, table=True):
    id: str = Field(default_factory=_new_id, primary_key=True)
    # Both None once the account is deleted (app.account_deletion): nobody
    # can log in as it, and the email is free to sign up with again.
    email: str | None = Field(default=None, unique=True, index=True)
    password_hash: str | None = None
    # The account's public name (app.usernames), as typed. Only a face:
    # everything else - reports, feedback - points at the id, so
    # renaming dodges nothing. username_key is it lowercased, for
    # uniqueness ignoring case. Both None once the account is deleted.
    username: str | None = None
    username_key: str | None = Field(default=None, unique=True, index=True)
    # Whether to email them about feedback and replies. Chosen at signup.
    email_notifications: bool = Field(default=True)
    # When they clicked the link in the verification email
    # (app.email_verification); None until then. Unverified accounts can
    # prepare profiles but not vote, submit one, give feedback or reply, and
    # aren't sent notification emails.
    email_verified_at: datetime | None = None
    # When the last verification email went out, to rate-limit resending.
    verification_email_sent_at: datetime | None = None
    # When the password was last reset or changed (app.auth.change_password);
    # None if never. Login tokens issued before it no longer work.
    password_changed_at: datetime | None = None
    # When the last password reset email went out, to rate-limit them
    # (app.password_reset).
    password_reset_email_sent_at: datetime | None = None
    # When they were last sent a notification email: they get at most one
    # an hour (app.notifications).
    last_notification_email_at: datetime | None = None
    # Public accounts' profiles appear on the leaderboard (top half only)
    # and on their page, /u/:username. Private accounts' profiles are still
    # compared, rated and given feedback; only their owner sees where they
    # rank. Chosen at signup, public by default.
    is_public: bool = Field(default=True)
    # When they last chose public or private on /account or in answer to
    # the top-half question; None if never. Private accounts that haven't
    # chosen since signup are asked once, when a profile first does well.
    visibility_chosen_at: datetime | None = None
    # Who they are, as a voter: gender is one of GENDERS. None until they say
    # (docs/design/lighter-signup.md); once given they can't be cleared, and
    # a birth date under MINIMUM_AGE is turned away. Kept after deletion, the
    # birth date cut to its month, so the votes this user cast can still be
    # split by who cast them.
    gender: str | None = None
    birth_date: date | None = None
    # The wallet. Karma is earned by voting, credits bought; both are spent
    # by allocating them to profiles (app.allocation). Never negative.
    karma: int = Field(default=STARTING_KARMA)
    credits: int = Field(default=0)
    created_at: datetime = Field(default_factory=_utcnow)
    deleted_at: datetime | None = None
    # Set by an admin (app.routers.admin): they can't log in, and nothing
    # they submitted is shown to anyone, until an admin lifts it.
    suspended_at: datetime | None = None


class UsernameHold(SQLModel, table=True):
    """A username someone let go of, by renaming or deleting their account.
    Nobody else can take it for USERNAME_HOLD (app.usernames), so nobody can
    pose as its previous owner straight away. The previous owner can take it
    back."""

    username_key: str = Field(primary_key=True)
    user_id: str = Field(foreign_key="user.id", index=True)
    released_at: datetime = Field(default_factory=_utcnow)


class Photo(SQLModel, table=True):
    """One image in a user's photo library. A photo isn't rated on its own;
    it's attached to any number of that user's profiles via ProfilePhoto.

    Deleting a photo that a submitted profile uses would change
    that locked profile, so it is archived instead: hidden from the library,
    but the file stays so the profile still renders."""

    id: str = Field(default_factory=_new_id, primary_key=True)
    owner_id: str = Field(foreign_key="user.id", index=True)
    filename: str
    content_type: str
    archived: bool = Field(default=False)
    created_at: datetime = Field(default_factory=_utcnow)


class Profile(SQLModel, table=True):
    """A dating profile: what gets compared and rated. Many per user, so a
    man can try variants against each other (and against everyone else)."""

    id: str = Field(default_factory=_new_id, primary_key=True)
    owner_id: str = Field(foreign_key="user.id", index=True)

    # Private nickname so the owner can tell his variants apart ("suit photo
    # first", "outdoorsy"). Never shown on the card or to anyone else.
    label: str

    # Card content - locked once the profile is submitted.
    display_name: str = ""
    # One of GENDERS. Defaults to the owner's own gender on creation.
    gender: str | None = None
    age: int | None = None
    height_cm: int | None = None
    city: str | None = None
    relationship_intent: str | None = None
    drinking: str | None = None
    smoking: str | None = None
    kids: str | None = None
    religion: str | None = None
    politics: str | None = None
    # Languages spoken, in the owner's order (cleaned by app.schemas.clean_languages).
    languages: list[str] = Field(default_factory=list, sa_column=Column(JSON, nullable=False))
    bio: str = ""

    status: str = Field(default=DRAFT, index=True)
    submitted_at: datetime | None = None
    # The profile this one was duplicated from, if any: its previous
    # version. Only its owner sees the chain (GET /profiles/{id}/versions).
    duplicated_from_id: str | None = Field(default=None, foreign_key="profile.id", index=True)
    # What its owner has allocated to it from their wallet (app.allocation):
    # the currency (KARMA, CREDITS, or None for nothing allocated) and how
    # much of it is left, always a whole number of votes' worth. Funded
    # profiles are shown to voters first (app.matchmaking).
    funding: str | None = None
    allocation_remaining: int = 0

    elo: float = STARTING_ELO
    rating_deviation: float = INITIAL_RATING_DEVIATION
    games_played: int = 0

    created_at: datetime = Field(default_factory=_utcnow)
    updated_at: datetime = Field(default_factory=_utcnow)


class ProfilePhoto(SQLModel, table=True):
    """A photo's place on one profile. Position 0 is the cover photo - the
    first thing anyone sees, so it carries most of a profile's weight."""

    profile_id: str = Field(foreign_key="profile.id", primary_key=True)
    photo_id: str = Field(foreign_key="photo.id", primary_key=True, index=True)
    position: int = 0
    caption: str | None = None


class Comparison(SQLModel, table=True):
    id: str = Field(default_factory=_new_id, primary_key=True)
    # Who cast this vote. Every counted vote is tied to a verified account.
    # Votes cast before that (as a guest, or before confirming the email)
    # are HeldVotes until then (app.guest_votes).
    voter_id: str = Field(foreign_key="user.id", index=True)
    winner_id: str = Field(foreign_key="profile.id")
    loser_id: str = Field(foreign_key="profile.id")
    winner_elo_before: float
    loser_elo_before: float
    winner_elo_after: float
    loser_elo_after: float
    winner_rd_before: float
    loser_rd_before: float
    winner_rd_after: float
    loser_rd_after: float
    draw: bool = Field(default=False)
    # The profile this vote was for (app.matchmaking): its owner pays for it.
    # None for votes cast before matchmaking existed.
    subject_id: str | None = Field(default=None, foreign_key="profile.id")
    # What the subject's allocation paid for this vote: at most one of these
    # is non-zero, and both are 0 for a free vote.
    karma_charged: int = Field(default=0)
    credits_charged: int = Field(default=0)
    # Recorded to spot careless voting later; not used for anything yet.
    # Milliseconds from the pair appearing to the vote, measured by the
    # browser, and which profile was shown first (left, or top on a phone).
    response_ms: int | None = None
    shown_first_id: str | None = Field(default=None, foreign_key="profile.id")
    # When the vote was applied to the ratings. Replays (app.replay) go in
    # this order, so they reproduce the live ratings exactly.
    created_at: datetime = Field(default_factory=_utcnow)
    # When a held vote was actually cast, if it was held (app.guest_votes);
    # None for a vote counted as it was cast.
    cast_at: datetime | None = None


class GuestVoter(SQLModel, table=True):
    """Someone voting before their votes can count: a visitor with no
    account, or an account that hasn't confirmed its email or given its
    gender and birth date yet (docs/design/guest-voting.md). Known only by a
    random token their browser made up; only its hash is stored."""

    id: str = Field(default_factory=_new_id, primary_key=True)
    token_hash: str = Field(unique=True, index=True)
    # Set once the guest signs up or logs in with this browser. Their held
    # votes are applied to this account once it's ready to vote.
    user_id: str | None = Field(default=None, foreign_key="user.id", index=True)
    created_at: datetime = Field(default_factory=_utcnow)
    # Held votes are deleted once this is GUEST_VOTES_KEPT_FOR old, unless
    # the guest is under review.
    last_vote_at: datetime = Field(default_factory=_utcnow, index=True)
    # Set when its held votes failed the trolling checks: they wait for an
    # admin to apply or discard them, and why is in review_reasons.
    review_since: datetime | None = Field(default=None, index=True)
    review_reasons: list[str] = Field(default_factory=list, sa_column=Column(JSON, nullable=False))


class HeldVote(SQLModel, table=True):
    """A guest's vote, not yet counted: the same facts as a Comparison's,
    without any ratings. Applied in cast order once the guest's account is
    ready (app.guest_votes.apply_held_votes), then deleted."""

    id: str = Field(default_factory=_new_id, primary_key=True)
    guest_id: str = Field(foreign_key="guestvoter.id", index=True)
    winner_id: str = Field(foreign_key="profile.id")
    loser_id: str = Field(foreign_key="profile.id")
    draw: bool = Field(default=False)
    subject_id: str | None = Field(default=None, foreign_key="profile.id")
    shown_first_id: str | None = Field(default=None, foreign_key="profile.id")
    response_ms: int | None = None
    cast_at: datetime = Field(default_factory=_utcnow)


class VoterProfileInformation(SQLModel, table=True):
    """How much one voter's votes have told us about one profile: the running
    sum of 1/d^2 over their votes on it (voter_information in app.elo's
    update_ratings_voter_aware). It caps how far one voter can move a profile."""

    profile_id: str = Field(foreign_key="profile.id", primary_key=True)
    voter_id: str = Field(foreign_key="user.id", primary_key=True)
    information: float = 0.0


class ContactMessage(SQLModel, table=True):
    """A bug report or suggestion from a visitor, logged in or not, sent from
    the Contact page. Each one is also emailed to CONTACT_EMAIL_TO (see
    app.routers.contact)."""

    id: str = Field(default_factory=_new_id, primary_key=True)
    # Set when the sender was logged in; cleared, along with the other
    # fields that could identify them, when they delete their account.
    user_id: str | None = Field(default=None, foreign_key="user.id", index=True)
    message: str
    # Asked for only when logged out, so there's a way to reply.
    contact_email: str | None = None
    # The page they came from, for context on bug reports.
    page: str | None = None
    user_agent: str | None = None
    # Rate-limits anonymous senders. Only stored when logged out.
    ip: str | None = Field(default=None, index=True)
    created_at: datetime = Field(default_factory=_utcnow, index=True)
    # None until the email to CONTACT_EMAIL_TO has gone out. The daily
    # retry (app.email_retry) tries again for a week.
    emailed_at: datetime | None = None
    # How many times sending that email has failed.
    email_attempts: int = Field(default=0)


class Event(SQLModel, table=True):
    """One thing a visitor did - viewed a page, clicked a button, voted -
    recorded for usage metrics (see app.analytics). Says nothing about who
    they are beyond the random ids their browser made up, and their user id
    while logged in."""

    id: int | None = Field(default=None, primary_key=True)
    # By the server's clock (see EventIn.ms_ago), so visitors' clocks don't
    # matter.
    occurred_at: datetime = Field(default_factory=_utcnow, index=True)
    # Made up by the browser and kept in its localStorage: one per browser,
    # the stand-in for "a person". Only None on a server event whose request
    # didn't send it (not from the site, say).
    visitor_id: str | None = Field(default=None, index=True)
    # Also made up by the browser: one per visit, ending after 30 minutes
    # without activity. None when visitor_id is.
    session_id: str | None = Field(default=None, index=True)
    # Whoever was logged in, taken from the request's token, never from the
    # event itself. Cleared when they delete their account.
    user_id: str | None = Field(default=None, foreign_key="user.id", index=True)
    # One of app.schemas.EventName from the browser, or app.analytics.ServerEventName.
    name: str = Field(index=True)
    # "client" when the browser sent it, "server" when the server recorded it
    # as it happened. Server events are exact counts; client events go
    # missing when an ad blocker stops them.
    source: str = Field(default="client", index=True)
    # The page it happened on, with ids replaced: "/profiles/:id". None on
    # server events.
    path: str | None = None
    properties: dict = Field(default_factory=dict, sa_column=Column(JSON, nullable=False))
    # The site a visit came from (just its host), on a visit's first page view.
    referrer: str | None = None
    # From a browser marked as the site owner's (visiting any page with
    # ?internal=1), so reports can leave it out (see app.reports).
    internal: bool = Field(default=False)


# What a Report is about.
REPORT_TARGETS = ("profile", "user", "feedback", "reply")
# Report.status values.
REPORT_OPEN = "open"
REPORT_ACTIONED = "actioned"
REPORT_DISMISSED = "dismissed"
# What an admin did about a report (Report.action): nothing (dismiss; the
# reporter is told), warn the account behind it (it's told, and so is the
# reporter), or suspend it (it's told).
REPORT_ACTIONS = ("dismiss", "warn", "suspend")


class Report(SQLModel, table=True):
    """Someone telling the admins something they saw is wrong
    (docs/design/qualitative-feedback.md, "Reporting"). Free text only; each
    one is emailed to ADMIN_EMAILS as it arrives."""

    id: str = Field(default_factory=_new_id, primary_key=True)
    # None once the reporter deletes their account; the report stays.
    reporter_id: str | None = Field(default=None, foreign_key="user.id", index=True)
    # One of REPORT_TARGETS, and that row's id.
    target_type: str
    target_id: str = Field(index=True)
    # The account behind the target: its owner, or the user themself.
    target_user_id: str = Field(foreign_key="user.id", index=True)
    text: str
    created_at: datetime = Field(default_factory=_utcnow, index=True)
    status: str = Field(default=REPORT_OPEN, index=True)
    action: str | None = None
    # What the admin wrote when resolving it: put in the email to the
    # suspended account, or to the reporter of a dismissed report.
    resolution_note: str | None = None
    resolved_by_id: str | None = Field(default=None, foreign_key="user.id")
    resolved_at: datetime | None = None
    # When the alert email reached at least one admin; None until then. The
    # daily retry (app.email_retry) tries again for a week.
    emailed_at: datetime | None = None
    # How many times sending the alert has failed.
    email_attempts: int = Field(default=0)


# Where a feedback entry was written: the feedback queue (/give-feedback),
# or the voting page (step 6 of docs/design/qualitative-feedback.md).
FEEDBACK_SOURCES = ("queue", "compare")


class Feedback(SQLModel, table=True):
    """One person's written feedback on someone else's submitted profile
    (docs/design/qualitative-feedback.md, "Feedback"). One per person per
    profile. Only the profile's owner and the writer ever see it."""

    __table_args__ = (UniqueConstraint("profile_id", "writer_id"),)

    id: str = Field(default_factory=_new_id, primary_key=True)
    profile_id: str = Field(foreign_key="profile.id", index=True)
    writer_id: str = Field(foreign_key="user.id", index=True)
    # None once removed: the writer deleted their account, or the owner
    # deleted the profile. The row stays so nobody's reputation counts
    # change after the fact (docs/design/feedback-reputation.md).
    text: str | None
    # One of FEEDBACK_SOURCES.
    source: str = "queue"
    created_at: datetime = Field(default_factory=_utcnow, index=True)
    edited_at: datetime | None = None
    # Set while the profile's owner has it marked helpful.
    helpful_at: datetime | None = None


class FeedbackSkip(SQLModel, table=True):
    """Someone skipped a profile in the feedback queue: it isn't shown to
    them again for SKIP_PERIOD (app.feedback)."""

    giver_id: str = Field(foreign_key="user.id", primary_key=True)
    profile_id: str = Field(foreign_key="profile.id", primary_key=True)
    skipped_at: datetime = Field(default_factory=_utcnow)


class FeedbackReply(SQLModel, table=True):
    """One reply in a feedback entry's thread, between exactly two people:
    the profile's owner and the feedback's writer
    (docs/design/qualitative-feedback.md, "Threads")."""

    id: str = Field(default_factory=_new_id, primary_key=True)
    feedback_id: str = Field(foreign_key="feedback.id", index=True)
    author_id: str = Field(foreign_key="user.id", index=True)
    # None once removed: its author deleted their account.
    text: str | None
    created_at: datetime = Field(default_factory=_utcnow, index=True)


# Notification.kind values. The first three are about feedback; the rest are
# what came of a report (app.routers.admin).
NOTIFY_FEEDBACK = "feedback"  # new feedback on one of your profiles
NOTIFY_FEEDBACK_EDITED = "feedback_edited"  # feedback on your profile was edited
NOTIFY_REPLY = "reply"  # a reply in one of your threads
NOTIFY_WARNING = "warning"  # an admin warned you
NOTIFY_SUSPENSION = "suspension"  # an admin suspended you
NOTIFY_REPORT_DISMISSED = "report_dismissed"  # your report was dismissed
NOTIFY_REPORT_WARNED = "report_warned"  # the account you reported was warned
# The kinds sent by email in the hourly digest. Moderation outcomes are
# emailed straight away instead, whatever the email setting.
EMAILED_KINDS = (NOTIFY_FEEDBACK, NOTIFY_REPLY)


class Notification(SQLModel, table=True):
    """Something to tell a user about: shown in the app until read, and for
    EMAILED_KINDS, emailed in a digest (app.notifications)."""

    id: str = Field(default_factory=_new_id, primary_key=True)
    user_id: str = Field(foreign_key="user.id", index=True)
    kind: str
    # What it's about, depending on the kind.
    feedback_id: str | None = Field(default=None, foreign_key="feedback.id", index=True)
    reply_id: str | None = Field(default=None, foreign_key="feedbackreply.id")
    report_id: str | None = Field(default=None, foreign_key="report.id")
    # An admin's message, for warnings, suspensions and dismissed reports.
    message: str | None = None
    created_at: datetime = Field(default_factory=_utcnow, index=True)
    read_at: datetime | None = None
    # When it went out in an email, or when an email about it was sent some
    # other way (moderation outcomes). None for kinds that aren't emailed.
    emailed_at: datetime | None = None



class ServerError(SQLModel, table=True):
    """A request that crashed with a 500 (app.server_errors). The full
    traceback is only in the server log; this is what's needed to notice it:
    no IP address or account. Emailed to the admins in a daily summary, and
    deleted after app.server_errors.KEEP_FOR, like the logs."""

    id: str = Field(default_factory=_new_id, primary_key=True)
    occurred_at: datetime = Field(default_factory=_utcnow, index=True)
    method: str
    # The route's pattern (/profiles/{profile_id}), not the address asked
    # for, so ids aren't kept and the same bug adds up under one name.
    path: str
    # The exception's type and the start of its message.
    error: str
    # When the daily summary that included it reached an admin.
    emailed_at: datetime | None = None
