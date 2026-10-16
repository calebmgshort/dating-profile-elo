import uuid
from datetime import datetime, timezone

from sqlmodel import Field, SQLModel

from app.elo import INITIAL_RATING_DEVIATION, STARTING_ELO


def _new_id() -> str:
    return uuid.uuid4().hex


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


# Profile.status values. A profile starts as a draft, which its owner can edit
# freely. Submitting it for rating locks it for good: from then on its card
# content and photos never change, so every vote it receives is about the
# same profile. Retiring takes it out of the comparison pool but keeps its
# rating and history.
DRAFT = "draft"
SUBMITTED = "submitted"
RETIRED = "retired"

# Karma a new account starts with, so its first profile gets a few votes
# before its owner has voted much themselves.
STARTING_KARMA = 5


class User(SQLModel, table=True):
    id: str = Field(default_factory=_new_id, primary_key=True)
    email: str = Field(unique=True, index=True)
    password_hash: str
    # Earned 1 per vote cast; spent 1 per vote one of this user's active
    # profiles receives as the subject (see app.matchmaking). Never negative.
    karma: int = Field(default=STARTING_KARMA)
    created_at: datetime = Field(default_factory=_utcnow)


class Photo(SQLModel, table=True):
    """One image in a user's photo library. A photo isn't rated on its own;
    it's attached to any number of that user's profiles via ProfilePhoto.

    Deleting a photo that a submitted (or retired) profile uses would change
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

    status: str = Field(default=DRAFT, index=True)
    submitted_at: datetime | None = None
    # Whether the profile is shown on the public leaderboard. Private
    # profiles are still compared and rated; only their owner sees where
    # they rank. Changeable at any time, since it isn't card content.
    is_public: bool = Field(default=True)
    # Whether the owner wants their karma spent on this profile. Active
    # profiles whose owner has karma are shown to voters first. Changeable at
    # any time; inactive profiles still get votes, just less often.
    is_active: bool = Field(default=True)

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
    # Who cast this vote. Every vote is tied to a logged-in user; anonymous
    # users can't vote.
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
    # Whether the subject's owner was actually charged 1 karma.
    karma_charged: bool = Field(default=False)
    # Recorded to spot careless voting later; not used for anything yet.
    # Milliseconds from the pair appearing to the vote, measured by the
    # browser, and which profile was shown first (left, or top on a phone).
    response_ms: int | None = None
    shown_first_id: str | None = Field(default=None, foreign_key="profile.id")
    created_at: datetime = Field(default_factory=_utcnow)


class VoterProfileInformation(SQLModel, table=True):
    """How much one voter's votes have told us about one profile: the running
    sum of 1/d^2 over their votes on it (voter_information in app.elo's
    update_ratings_voter_aware). It caps how far one voter can move a profile."""

    profile_id: str = Field(foreign_key="profile.id", primary_key=True)
    voter_id: str = Field(foreign_key="user.id", primary_key=True)
    information: float = 0.0
