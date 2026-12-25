from datetime import date, datetime
from typing import Literal

from pydantic import Field, field_validator
from sqlmodel import SQLModel

# Mirrors app.models.GENDERS; validated by pydantic on the way in.
Gender = Literal["male", "female", "non-binary"]

# ---- auth ----


class LoginRequest(SQLModel):
    email: str
    password: str


class SignupRequest(LoginRequest):
    # The one checkbox on the form: "I'm 18 or older and agree to the Terms
    # of use and Privacy policy". Everything else is asked later or has a
    # default (docs/design/lighter-signup.md).
    adult_and_agrees: bool = False


class AccountUpdate(SQLModel):
    # Each is left as it is when missing.
    username: str | None = None
    email_notifications: bool | None = None
    is_public: bool | None = None
    # Where is_public was chosen, for the metrics: the Account page, or the
    # one-time question when a private profile first reaches the top half.
    source: Literal["account", "top_half_question"] = "account"
    # Asked after signup (app.about_you). Once set, they can't change.
    gender: Gender | None = None
    birth_date: date | None = None
    # What opened the "Tell us about you" dialog, for the metrics.
    about_you_where: Literal["compare", "give_feedback", "new_profile", "checklist", "account", "api"] = "account"


class AccountDelete(SQLModel):
    # Asked for again, so a stolen or left-open session can't delete the account.
    password: str


class HeldVoteCountsRead(SQLModel):
    """What happened to held votes when the account became able to vote
    (app.guest_votes.apply_held_votes)."""

    applied: int = 0
    dropped: int = 0
    in_review: int = 0


class UserRead(SQLModel):
    id: str
    email: str
    username: str
    email_notifications: bool
    # Clicked the link in the verification email.
    email_verified: bool = False
    is_public: bool
    # In ADMIN_EMAILS: sees the Admin tab (/admin).
    is_admin: bool = False
    # None until they've said (docs/design/lighter-signup.md).
    gender: str | None = None
    birth_date: date | None = None
    karma: int
    credits: int
    # Comparisons they've voted on: the Home checklist's last step.
    votes_cast: int = 0
    # Only on the response that made held votes count (signup, login,
    # verify-email, reset-password, saving gender and birth date), so the
    # page can say "Your 12 votes now count". None otherwise.
    held_votes: HeldVoteCountsRead | None = None


class Token(SQLModel):
    access_token: str
    token_type: str = "bearer"
    user: UserRead


# ---- events ----

# Every event the browser may send. New ones are added here first. Those the
# server records itself (app.analytics.ServerEventName) can't be sent.
EventName = Literal["page_view", "click"]

# A random id the browser made up: 32 hex digits, like a uuid4().hex.
BROWSER_ID_PATTERN = r"^[0-9a-f]{32}$"


class EventIn(SQLModel):
    name: EventName
    path: str | None = Field(default=None, max_length=200)
    properties: dict = Field(default_factory=dict)
    referrer: str | None = Field(default=None, max_length=200)
    # How long before the batch was sent this happened. The server subtracts
    # it from its own clock, which keeps events in order without trusting the
    # browser's.
    ms_ago: int = Field(default=0, ge=0)


class EventBatch(SQLModel):
    visitor_id: str = Field(pattern=BROWSER_ID_PATTERN)
    session_id: str = Field(pattern=BROWSER_ID_PATTERN)
    events: list[EventIn] = Field(max_length=50)
    # The browser is marked as the site owner's (see app.models.Event.internal).
    internal: bool = False


# ---- contact ----


class ContactMessageCreate(SQLModel):
    message: str
    contact_email: str | None = None
    page: str | None = None
    # Hidden from people; only bots fill it in.
    website: str | None = None


# ---- photo library ----


class LibraryPhotoRead(SQLModel):
    id: str
    created_at: datetime
    # Every profile (any status) this photo is on.
    profile_ids: list[str]
    # True once a submitted profile uses it: deleting it then only
    # archives it, since that profile is locked.
    locked: bool


# ---- profiles ----

# A card lists at most this many languages, each at most this long.
MAX_LANGUAGES = 10
MAX_LANGUAGE_LENGTH = 40


def clean_languages(languages: list[str]) -> list[str]:
    """Trimmed, blanks dropped, and each language once (ignoring case),
    keeping the owner's order. The editor offers a list to pick from, but
    any name is accepted, so a language missing from it can still be added."""
    cleaned: list[str] = []
    seen: set[str] = set()
    for language in languages:
        language = " ".join(language.split())
        if not language or language.casefold() in seen:
            continue
        if len(language) > MAX_LANGUAGE_LENGTH:
            raise ValueError(f"A language can be at most {MAX_LANGUAGE_LENGTH} characters")
        seen.add(language.casefold())
        cleaned.append(language)
    if len(cleaned) > MAX_LANGUAGES:
        raise ValueError(f"A profile can list at most {MAX_LANGUAGES} languages")
    return cleaned


# All card fields are optional on write so the editor can save partial drafts.
# `label` is required only when creating.


class ProfileCreate(SQLModel):
    # Omitted or blank: "Profile N" (routers/profiles.py, _default_label).
    label: str = ""
    display_name: str = ""
    # Omitted: the owner's own gender.
    gender: Gender | None = None
    age: int | None = None
    height_cm: int | None = None
    city: str | None = None
    relationship_intent: str | None = None
    drinking: str | None = None
    smoking: str | None = None
    kids: str | None = None
    religion: str | None = None
    politics: str | None = None
    languages: list[str] = []
    bio: str = ""

    @field_validator("languages")
    @classmethod
    def _clean_languages(cls, languages: list[str]) -> list[str]:
        return clean_languages(languages)


class ProfileUpdate(SQLModel):
    # Changeable at any time.
    label: str | None = None
    # Card content: drafts only.
    display_name: str | None = None
    gender: Gender | None = None
    age: int | None = None
    height_cm: int | None = None
    city: str | None = None
    relationship_intent: str | None = None
    drinking: str | None = None
    smoking: str | None = None
    kids: str | None = None
    religion: str | None = None
    politics: str | None = None
    languages: list[str] | None = None
    bio: str | None = None

    @field_validator("languages")
    @classmethod
    def _clean_languages(cls, languages: list[str] | None) -> list[str] | None:
        # None (sent explicitly) clears the list, like the other fields.
        return [] if languages is None else clean_languages(languages)


class ProfilePhotoIn(SQLModel):
    photo_id: str
    caption: str | None = None


class ProfilePhotosSet(SQLModel):
    """The profile's complete photo list, in display order (first = cover)."""

    photos: list[ProfilePhotoIn]


class ProfilePhotoRead(SQLModel):
    photo_id: str
    position: int
    caption: str | None


class ProfileCardRead(SQLModel):
    """Exactly what appears on the card, and nothing else: what a voter is
    shown, so no rating, label or owner can sway the vote."""

    id: str
    display_name: str
    gender: str | None
    age: int | None
    height_cm: int | None
    city: str | None
    relationship_intent: str | None
    drinking: str | None
    smoking: str | None
    kids: str | None
    religion: str | None
    politics: str | None
    languages: list[str]
    bio: str
    photos: list[ProfilePhotoRead]


class RankingRead(SQLModel):
    rank: int
    total_profiles: int
    rank_best: int
    rank_worst: int
    # The min/max elo over every rated profile (public or private, any
    # owner) - not just the ones returned in this response. Lets clients
    # calibrate a rating scale correctly even when the top- or bottom-rated
    # profile isn't one they're allowed to see.
    global_min_elo: float
    global_max_elo: float


class ProfileRead(ProfileCardRead):
    # Blank unless the viewer owns the profile.
    label: str
    is_mine: bool
    status: str
    submitted_at: datetime | None
    # The owner's username, for a link to their page: set only when the
    # account is public, or for the owner themself.
    owner_username: str | None = None
    # Owner only: true when this is a good moment to ask them to make their
    # account public - it's private, they haven't chosen since signup, and
    # this profile has a ready result in the top half.
    suggest_going_public: bool = False
    # What its owner has allocated to it (app.allocation): "karma",
    # "credits" or None, and how many votes' worth is left. Owner only:
    # None and 0 for anyone else.
    funding: str | None
    votes_remaining: int
    elo: float
    rating_deviation: float
    games_played: int
    created_at: datetime
    updated_at: datetime
    # None for drafts, which aren't rated.
    ranking: RankingRead | None


class UserPageProfileRead(SQLModel):
    """One profile on a public user page. Every submitted profile shows its
    card; only those in the top half show their rating, as on the
    leaderboard (`leaderboard` is then what the leaderboard returns)."""

    card: ProfileCardRead
    submitted_at: datetime | None
    leaderboard: ProfileRead | None


class UserPageRead(SQLModel):
    # For reporting, which points at the account, not the name.
    id: str
    username: str
    # The first day of the month they joined; the page shows the month only.
    joined: date
    # Feedback they've written, and how much of it owners marked helpful,
    # all time (docs/design/feedback-reputation.md, "What's public").
    feedback_written: int = 0
    feedback_helpful: int = 0
    # Submitted profiles, newest first.
    profiles: list[UserPageProfileRead]


class AllocationCreate(SQLModel):
    currency: Literal["karma", "credits"]
    votes: int


class ProfileSubmit(SQLModel):
    # Put every vote's worth of karma in the wallet onto the profile as it's
    # submitted.
    use_karma: bool = False


class KarmaRules(SQLModel):
    """The numbers the karma and credit rules are built from (app.models),
    so the frontend never hard-codes them."""

    karma_per_vote_cast: int
    karma_per_vote_received: int
    credits_per_vote_received: int
    # None: karma can fund any number of profiles at once.
    karma_test_limit: int | None
    starting_karma: int
    # Whether the store offers packs and "Continue to payment" (app.store.CHECKOUT_OPEN).
    checkout_open: bool


class ResultCost(SQLModel):
    """What a ready result typically takes, in votes (app.result_cost)."""

    median_votes: int
    # 4 in 5 results were ready by this many votes.
    p80_votes: int
    # "real" (the site's own profiles) or "simulation" (too few real ones yet).
    source: Literal["real", "simulation"]
    results_counted: int


# ---- the fake-door store ----


class PackRead(SQLModel):
    id: str
    credits: int
    price_cents: int


class PurchaseIntent(SQLModel):
    pack: str
    # Where the link to the store was (app.store.STORE_SOURCES). "from" is
    # a Python keyword, hence the alias.
    from_: str | None = Field(default=None, alias="from", max_length=40)


class NotifyOptIn(SQLModel):
    # The pack they were looking at, or None when asked from the store page
    # while checkout is closed.
    pack: str | None = None


# ---- comparisons ----


class ComparisonPair(SQLModel):
    # In display order: profile_a is shown first (left, or top on a phone).
    profile_a: ProfileCardRead
    profile_b: ProfileCardRead
    # Which of the two the vote is for; its owner pays for it in karma.
    # Sent back with the vote.
    subject_id: str
    # The voter's own balance, so the page can show it without another request.
    # 0 for a guest with no account.
    voter_karma: int
    # For a voter whose votes are held until their account can vote
    # (docs/design/guest-voting.md): how many they hold, the most they can,
    # and whether some are being checked for trolling. None/False otherwise.
    held_votes: int | None = None
    max_held_votes: int | None = None
    held_for_review: bool = False


class HeldVoteRead(SQLModel):
    """The answer to a vote that was held rather than counted."""

    held: bool = True
    # How many votes this voter now holds.
    held_votes: int


class ComparisonCreate(SQLModel):
    winner_id: str
    loser_id: str
    # When True, winner_id/loser_id are just the two profiles compared (order
    # doesn't matter) and both are scored as a tie rather than a win/loss.
    draw: bool = False
    # From the ComparisonPair. Optional so a vote without it still counts;
    # then nobody is charged karma for it.
    subject_id: str | None = None
    # Milliseconds from the pair appearing to the vote, and which profile was
    # shown first. Recorded only, to help spot careless voting later.
    response_ms: int | None = None
    shown_first_id: str | None = None


# ---- feedback (docs/design/qualitative-feedback.md, "Feedback") ----


class FeedbackCreate(SQLModel):
    # 1-2000 characters, plain text.
    text: str
    # Where it was written, for the metrics.
    source: Literal["queue", "compare"] = "queue"


class FeedbackUpdate(SQLModel):
    text: str


class FeedbackSkipCreate(SQLModel):
    profile_id: str


class FeedbackRead(SQLModel):
    """A feedback entry, as its profile's owner or its writer sees it."""

    id: str
    profile_id: str
    # None once removed (the writer deleted their account).
    text: str | None
    created_at: datetime
    edited_at: datetime | None
    helpful: bool
    # None once the writer's account is deleted.
    writer_username: str | None
    # Whether to link the writer's name to their page.
    writer_is_public: bool


class FeedbackQueueRead(SQLModel):
    """The next profile in the feedback queue."""

    card: ProfileCardRead
    # Whose profile it is (docs/design/qualitative-feedback.md, "The feedback
    # queue"); linked to their page only when the account is public.
    owner_username: str | None
    owner_is_public: bool


class ReplyCreate(SQLModel):
    # 1-2000 characters, plain text.
    text: str


class ReplyRead(SQLModel):
    id: str
    # None once removed (its author deleted their account).
    text: str | None
    created_at: datetime
    # None once the author's account is deleted.
    author_username: str | None
    author_is_public: bool
    # Whether the viewer wrote it (and so can delete it).
    mine: bool


class FeedbackThreadRead(SQLModel):
    """A feedback entry with its thread, as one of its two people sees it."""

    entry: FeedbackRead
    replies: list[ReplyRead]
    # "owner" (it's on your profile) or "writer" (you wrote it).
    role: Literal["owner", "writer"]
    # The profile it's about, as voters see it.
    card: ProfileCardRead
    # Owner only: the profile's private label.
    profile_label: str | None
    # Writer only: whose profile it is, linked only if the account is public.
    owner_username: str | None
    owner_is_public: bool
    # The entry's or its latest reply's time, whichever is later.
    last_activity: datetime
    # Whether the viewer has an unread notification about it.
    unread: bool


class NotificationRead(SQLModel):
    id: str
    kind: str
    # What it says and where it leads, worked out when read
    # (app.notifications.describe).
    text: str
    link: str
    created_at: datetime
    read: bool


class NotificationsRead(SQLModel):
    notifications: list[NotificationRead]
    unread: int
    # Unread notifications about feedback and replies, for the badge on the
    # Feedback nav link.
    unread_feedback: int


class NotificationsMarkRead(SQLModel):
    # Mark these read; or every one about these feedback entries; or all.
    ids: list[str] = []
    feedback_ids: list[str] = []
    all: bool = False


class UnsubscribeRequest(SQLModel):
    token: str


# ---- reporting and moderation ----

ReportTarget = Literal["profile", "user", "feedback", "reply"]
ReportAction = Literal["dismiss", "warn", "suspend"]


class ReportCreate(SQLModel):
    target_type: ReportTarget
    # A profile id, a user's account id (UserPageRead.id), or a feedback
    # or reply id.
    target_id: str
    # What's wrong, in the reporter's words: 1-2000 characters.
    text: str


class ReportRead(SQLModel):
    """A report, as the admins see it on /admin/reports."""

    id: str
    created_at: datetime
    text: str
    reporter_username: str | None
    target_type: str
    target_id: str
    target_user_id: str
    target_username: str | None
    # The reported profile's card, or for feedback, the card it was about.
    card: ProfileCardRead | None = None
    # The reported feedback's or reply's text (None once removed).
    feedback_text: str | None = None
    # Where things stand now, whatever this report's resolution.
    target_user_suspended: bool = False
    # How many times an admin has warned the account behind it, all reports.
    target_user_warnings: int = 0
    # Open reports about the same thing, this one included.
    open_reports_on_target: int = 1
    status: str
    action: str | None
    resolved_by_username: str | None
    resolved_at: datetime | None
    # What the admin wrote, which went into the email about it.
    resolution_note: str | None = None


class ReportResolve(SQLModel):
    action: ReportAction
    # Required to warn or suspend (it goes in the email to the account);
    # optional to dismiss (added to the email to the reporter). Up to 2000
    # characters.
    message: str = ""


# ---- admin dashboard (/admin, app.admin_stats) ----


class NamedCount(SQLModel):
    name: str
    count: int


class AdminRow(SQLModel):
    """One line of a this-week-against-last-week table."""

    label: str
    this: int
    last: int


class AdminFlaggedUser(SQLModel):
    user_id: str
    username: str | None
    votes: int
    visits: int
    median_response_ms: int | None
    reasons: list[str]


class AdminPool(SQLModel):
    in_pool: int
    ready: int
    waiting: int
    median_days_waiting: float | None
    waiting_without_votes_this_week: int


class AdminWouldPayPerson(SQLModel):
    user_id: str
    username: str | None
    pay_clicks: int
    opted_in: bool
    last_pack: str | None
    came_from: str | None
    at_karma_test_limit: bool


class AdminWouldPay(SQLModel):
    clickers: int
    opt_ins: int
    # Either one reached means it's time to build real payments.
    clickers_needed: int
    opt_ins_needed: int
    people: list[AdminWouldPayPerson]


class AdminUnsentEmails(SQLModel):
    """Emails to the admins that haven't gone out (app.email_retry), from
    the last app.admin_stats.UNSENT_SHOWN_FOR."""

    contact_messages: int
    report_alerts: int


class AdminServerErrorGroup(SQLModel):
    method: str
    path: str
    error: str
    count: int
    last_at: datetime


class AdminServerErrors(SQLModel):
    """Requests that crashed (app.server_errors) in the last
    app.admin_stats.ERRORS_SHOWN_FOR, most frequent kind first."""

    total: int
    groups: list[AdminServerErrorGroup]


class AdminNow(SQLModel):
    """The site right now, everyone included."""

    users: int
    public_users: int
    suspended_users: int
    submitted_profiles: int
    votes: int
    open_reports: int
    messages_this_week: int
    unsent: AdminUnsentEmails
    server_errors: AdminServerErrors


class AdminDay(SQLModel):
    day: date
    visitors: int
    signups: int
    votes: int


class AdminSection(SQLModel):
    """A part of the weekly report beyond the headline: feedback, threads,
    moderation, account choices (app.feedback_metrics)."""

    title: str
    note: str
    rows: list[AdminRow]
    lines: list[str]


class AdminOverview(SQLModel):
    week_label: str
    week_start: date
    internal_included: bool
    headline: list[AdminRow]
    funnel: list[AdminRow]
    referrers: list[NamedCount]
    landing_pages: list[NamedCount]
    exit_pages: list[NamedCount]
    visits: int
    single_page_visits: int
    login_visits: int
    login_visits_completed: int
    failed_login_visits: int
    failed_login_visits_recovered: int
    returning: int
    previous_signups: int
    flagged_users: list[AdminFlaggedUser]
    votes_paid_with_karma: int
    karma_spent: int
    votes_paid_with_credits: int
    free_votes: int
    store_visits: list[NamedCount]
    pool: AdminPool
    would_pay: AdminWouldPay
    now: AdminNow
    trend: list[AdminDay]
    sections: list[AdminSection]


class AdminUserRow(SQLModel):
    id: str
    username: str | None
    email: str | None
    created_at: datetime
    is_public: bool
    is_admin: bool
    suspended: bool
    deleted: bool
    submitted_profiles: int
    votes_cast: int
    karma: int
    credits: int
    # Reports about them or their things, and how many of those are open.
    reports: int
    open_reports: int
    # Times an admin warned them.
    warnings: int


class AdminUsersPage(SQLModel):
    total: int
    users: list[AdminUserRow]


class AdminMessage(SQLModel):
    id: str
    created_at: datetime
    message: str
    sender_username: str | None
    # The account's email if they were logged in, else the one they gave.
    reply_to: str | None
    page: str | None
    user_agent: str | None


class VerifyEmailRequest(SQLModel):
    token: str


class ForgotPasswordRequest(SQLModel):
    email: str


class ResetPasswordRequest(SQLModel):
    token: str
    password: str


class PasswordChange(SQLModel):
    current_password: str
    new_password: str


class AdminHeldGuest(SQLModel):
    """A guest whose held votes failed the trolling checks
    (docs/design/guest-voting.md), for an admin to apply or discard."""

    guest_id: str
    user_id: str | None
    username: str | None
    held_votes: int
    review_since: datetime
    reasons: list[str]
    median_response_ms: int | None
    # Of non-draw votes with a known order, the share that picked the
    # profile shown first. None if there are none.
    shown_first_share: float | None


class AdminHeldReview(SQLModel):
    action: Literal["apply", "discard"]


class AdminHeldReviewResult(SQLModel):
    applied: int
    dropped: int

