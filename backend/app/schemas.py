from datetime import date, datetime
from typing import Literal

from pydantic import Field
from sqlmodel import SQLModel

# Mirrors app.models.GENDERS; validated by pydantic on the way in.
Gender = Literal["male", "female", "non-binary"]

# ---- auth ----


class LoginRequest(SQLModel):
    email: str
    password: str


class SignupRequest(LoginRequest):
    username: str
    gender: Gender
    birth_date: date
    email_notifications: bool = True
    is_public: bool = True


class AccountUpdate(SQLModel):
    # Each is left as it is when missing.
    username: str | None = None
    email_notifications: bool | None = None
    is_public: bool | None = None


class AccountDelete(SQLModel):
    # Asked for again, so a stolen or left-open session can't delete the account.
    password: str


class UserRead(SQLModel):
    id: str
    email: str
    username: str
    email_notifications: bool
    is_public: bool
    gender: str
    birth_date: date
    karma: int
    credits: int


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

# All card fields are optional on write so the editor can save partial drafts.
# `label` is required only when creating.


class ProfileCreate(SQLModel):
    label: str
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
    bio: str = ""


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
    bio: str | None = None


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
    username: str
    # The first day of the month they joined; the page shows the month only.
    joined: date
    # Submitted profiles, newest first.
    profiles: list[UserPageProfileRead]


class AllocationCreate(SQLModel):
    currency: Literal["karma", "credits"]
    votes: int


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
    voter_karma: int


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
