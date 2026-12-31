"""Turning Profile rows into what the API returns: the bare card a voter
sees, and the fuller read (status, rating, rank) for leaderboards and owners."""
from sqlmodel import Session, col, select

from app.elo import STARTING_ELO, confidence_margin
from app.models import MINIMUM_AGE, SUBMITTED, VOTE_COST, Profile, ProfilePhoto, User
from app.pairing import active_voter_ids, ready_target
from app.schemas import ProfileCardRead, ProfilePhotoRead, ProfileRead, RankingRead

CARD_FIELDS = (
    "display_name",
    "gender",
    "age",
    "height_cm",
    "city",
    "relationship_intent",
    "drinking",
    "smoking",
    "kids",
    "religion",
    "politics",
    "languages",
    "bio",
)


def ordered_photo_links(profile_id: str, session: Session) -> list[ProfilePhoto]:
    return list(
        session.exec(
            select(ProfilePhoto)
            .where(ProfilePhoto.profile_id == profile_id)
            .order_by(col(ProfilePhoto.position))
        ).all()
    )


def missing_for_submission(profile: Profile, session: Session) -> list[str]:
    """What still stands between a draft and being submittable; empty when
    it's ready. The bar is what a card needs to make sense to a voter."""
    missing = []
    if not profile.display_name.strip():
        missing.append("a name")
    if profile.gender is None:
        missing.append("a gender")
    if profile.age is None:
        missing.append("an age")
    elif profile.age < MINIMUM_AGE:
        missing.append(f"an age of at least {MINIMUM_AGE}")
    if not ordered_photo_links(profile.id, session):
        missing.append("at least one photo")
    return missing


def to_card(profile: Profile, session: Session) -> ProfileCardRead:
    links = ordered_photo_links(profile.id, session)
    return ProfileCardRead(
        id=profile.id,
        **{field: getattr(profile, field) for field in CARD_FIELDS},
        photos=[
            ProfilePhotoRead(photo_id=link.photo_id, position=link.position, caption=link.caption)
            for link in links
        ],
    )


class RankContext:
    """Every submitted profile's elo, gathered once per request so each
    profile in a response can be ranked against the whole population,
    including profiles the viewer can't see."""

    def __init__(self, session: Session):
        self._session = session
        self._active_voters: set[str] | None = None
        rated = session.exec(select(Profile).where(Profile.status == SUBMITTED)).all()
        self.elos = [profile.elo for profile in rated]
        self.global_min = min(self.elos) if self.elos else STARTING_ELO
        self.global_max = max(self.elos) if self.elos else STARTING_ELO

    def _rank_for(self, value: float) -> int:
        """The rank a profile would have if its elo were exactly `value`: 1
        plus the count of profiles strictly above it - so tied elos share a
        rank. Capped at the population size, since `elos` includes the
        profile's own (non-hypothetical) elo, which can itself count as
        "above" a hypothetical value below its own rating."""
        return min(sum(1 for elo in self.elos if elo > value) + 1, len(self.elos))

    def in_top_half(self, profile: Profile) -> bool:
        """Whether a submitted profile has been voted on and ranks in the top
        half of every submitted profile - the only ones the leaderboard
        shows. Without a vote its rating is only the starting one, which can
        land in the top half by itself. With an odd count the middle profile
        is included; profiles tied at the cut-off share a rank and are all
        included, if they have votes."""
        return (
            profile.status == SUBMITTED
            and profile.games_played > 0
            and 2 * self._rank_for(profile.elo) <= len(self.elos) + 1
        )

    def is_ready(self, profile: Profile) -> bool:
        """Whether a submitted profile's result is ready (app.pairing)."""
        if self._active_voters is None:
            self._active_voters = active_voter_ids(self._session)
        return profile.status == SUBMITTED and profile.rating_deviation <= ready_target(profile, self._active_voters)

    def ranking(self, profile: Profile) -> RankingRead | None:
        if profile.status != SUBMITTED:
            return None
        margin = confidence_margin(profile.rating_deviation)
        return RankingRead(
            rank=self._rank_for(profile.elo),
            total_profiles=len(self.elos),
            rank_best=self._rank_for(profile.elo + margin),
            rank_worst=self._rank_for(profile.elo - margin),
            global_min_elo=self.global_min,
            global_max_elo=self.global_max,
        )


def suggest_going_public(owner: User, profile: Profile, ranks: RankContext) -> bool:
    """Whether to ask the owner of this profile, on its page, to make their
    account public: it's private, they haven't chosen since signup, and the
    profile has a ready result in the top half - good news to ask on."""
    return (
        not owner.is_public
        and owner.visibility_chosen_at is None
        and ranks.in_top_half(profile)
        and ranks.is_ready(profile)
    )


def to_read(
    profile: Profile, session: Session, viewer: User | None, ranks: RankContext | None = None
) -> ProfileRead:
    is_mine = viewer is not None and viewer.id == profile.owner_id
    ranks = ranks or RankContext(session)
    owner = viewer if is_mine else session.get(User, profile.owner_id)
    return ProfileRead(
        **to_card(profile, session).model_dump(),
        label=profile.label if is_mine else "",
        is_mine=is_mine,
        status=profile.status,
        submitted_at=profile.submitted_at,
        owner_username=owner.username if owner is not None and (is_mine or owner.is_public) else None,
        suggest_going_public=is_mine and suggest_going_public(viewer, profile, ranks),
        funding=profile.funding if is_mine else None,
        votes_remaining=profile.allocation_remaining // VOTE_COST[profile.funding]
        if is_mine and profile.funding
        else 0,
        elo=profile.elo,
        rating_deviation=profile.rating_deviation,
        games_played=profile.games_played,
        created_at=profile.created_at,
        updated_at=profile.updated_at,
        ranking=ranks.ranking(profile),
    )
