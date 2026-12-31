from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlmodel import Session, col, or_, select

from app.about_you import get_ready_user, get_user_with_details
from app.account_deletion import strip_rated_profile
from app.allocation import KarmaTestLimitHit, allocate, karma_tests, take_back
from app.analytics import Visit, get_visit, record_event
from app.auth import get_current_user, get_current_user_optional
from app.db import begin_write, get_session
from app.models import DELETED, DRAFT, KARMA, SUBMITTED, VOTE_COST, Photo, Profile, ProfilePhoto, User, age_on
from app.moderation import is_admin, profile_shown
from app.profile_views import CARD_FIELDS, RankContext, missing_for_submission, ordered_photo_links, to_read
from app.schemas import (
    AllocationCreate,
    ProfileCreate,
    ProfilePhotosSet,
    ProfileRead,
    ProfileSubmit,
    ProfileUpdate,
)

router = APIRouter(prefix="/profiles", tags=["profiles"])

MAX_PHOTOS_PER_PROFILE = 6


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _get_owned_profile(profile_id: str, user: User, session: Session) -> Profile:
    profile = session.get(Profile, profile_id)
    if profile is None or profile.owner_id != user.id or profile.status == DELETED:
        raise HTTPException(status_code=404, detail="Profile not found")
    return profile


def _get_owned_draft(profile_id: str, user: User, session: Session) -> Profile:
    profile = _get_owned_profile(profile_id, user, session)
    if profile.status != DRAFT:
        raise HTTPException(
            status_code=409,
            detail="This profile has been submitted for rating and can't be changed. "
            "Duplicate it to make an editable copy.",
        )
    return profile


def _get_viewable_profile(profile_id: str, user: User | None, session: Session) -> Profile:
    """The owner sees any of their profiles; anyone else only a submitted
    one of a public account, in the top half - the same set the leaderboard
    shows them. Nobody sees a deleted one."""
    profile = session.get(Profile, profile_id)
    if profile is None or profile.status == DELETED:
        raise HTTPException(status_code=404, detail="Profile not found")
    if user is not None and user.id == profile.owner_id:
        return profile
    if is_admin(user) and profile.status == SUBMITTED:
        return profile
    owner = session.get(User, profile.owner_id)
    if (
        profile.status != SUBMITTED
        or not owner.is_public
        or not profile_shown(profile, owner)
        or not RankContext(session).in_top_half(profile)
    ):
        raise HTTPException(status_code=404, detail="Profile not found")
    return profile


def _clean_label(label: str | None) -> str:
    label = (label or "").strip()
    if not label:
        raise HTTPException(status_code=400, detail="Label is required")
    return label


def _default_label(user: User, session: Session) -> str:
    """"Profile N" for a new profile created without a label, so a first
    profile needs no naming. N counts the owner's profiles, skipping any
    number already in use as a label."""
    labels = session.exec(
        select(Profile.label).where(Profile.owner_id == user.id, Profile.status != DELETED)
    ).all()
    n = len(labels) + 1
    while f"Profile {n}" in labels:
        n += 1
    return f"Profile {n}"


@router.get("", response_model=list[ProfileRead])
def list_leaderboard(
    session: Session = Depends(get_session),
    current_user: User | None = Depends(get_current_user_optional),
):
    """The leaders: submitted profiles in the top half of every rated
    profile, limited to public accounts' plus the viewer's own. Nothing in
    the bottom half or without a vote yet appears, not even the viewer's own (they see those ranks
    under /profiles/mine). Drafts and deleted profiles never appear here."""
    statement = (
        select(Profile)
        .join(User, col(User.id) == col(Profile.owner_id))
        .where(
            Profile.status == SUBMITTED,
            col(User.suspended_at).is_(None),
        )
    )
    if current_user is None:
        statement = statement.where(col(User.is_public))
    else:
        statement = statement.where(or_(col(User.is_public), col(Profile.owner_id) == current_user.id))
    ranks = RankContext(session)
    profiles = session.exec(statement.order_by(col(Profile.elo).desc())).all()
    return [
        to_read(profile, session, current_user, ranks)
        for profile in profiles
        if ranks.in_top_half(profile)
    ]


@router.get("/mine", response_model=list[ProfileRead])
def list_my_profiles(
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    ranks = RankContext(session)
    profiles = session.exec(
        select(Profile)
        .where(Profile.owner_id == current_user.id, Profile.status != DELETED)
        .order_by(col(Profile.created_at))
    ).all()
    return [to_read(profile, session, current_user, ranks) for profile in profiles]


@router.post("", response_model=ProfileRead, status_code=201)
def create_profile(
    profile_in: ProfileCreate,
    session: Session = Depends(get_session),
    # Starts from the owner's gender and age, so it needs them.
    current_user: User = Depends(get_user_with_details),
    visit: Visit = Depends(get_visit),
):
    profile = Profile(
        **profile_in.model_dump(exclude={"label", "gender", "age"}),
        gender=profile_in.gender or current_user.gender,
        # Omitted: the owner's own age today.
        age=profile_in.age if profile_in.age is not None else age_on(current_user.birth_date, _utcnow().date()),
        label=(profile_in.label or "").strip() or _default_label(current_user, session),
        owner_id=current_user.id,
    )
    session.add(profile)
    record_event(session, visit, "profile_created", current_user.id, duplicate=False)
    session.commit()
    session.refresh(profile)
    return to_read(profile, session, current_user)


@router.get("/{profile_id}", response_model=ProfileRead)
def get_profile(
    profile_id: str,
    session: Session = Depends(get_session),
    current_user: User | None = Depends(get_current_user_optional),
):
    return to_read(_get_viewable_profile(profile_id, current_user, session), session, current_user)


@router.patch("/{profile_id}", response_model=ProfileRead)
def update_profile(
    profile_id: str,
    update: ProfileUpdate,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    """The label (private) can change at any time. Card content can only
    change while the profile is a draft."""
    data = update.model_dump(exclude_unset=True)
    if any(field in data for field in CARD_FIELDS):
        profile = _get_owned_draft(profile_id, current_user, session)
    else:
        profile = _get_owned_profile(profile_id, current_user, session)

    if "label" in data:
        data["label"] = _clean_label(data["label"])
    for field, value in data.items():
        setattr(profile, field, value)
    profile.updated_at = _utcnow()

    session.add(profile)
    session.commit()
    session.refresh(profile)
    return to_read(profile, session, current_user)


@router.put("/{profile_id}/photos", response_model=ProfileRead)
def set_profile_photos(
    profile_id: str,
    body: ProfilePhotosSet,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    """Replace the draft's photo list in one go - adding, removing, reordering
    and captioning are all just a new list. The first photo is the cover."""
    profile = _get_owned_draft(profile_id, current_user, session)

    if len(body.photos) > MAX_PHOTOS_PER_PROFILE:
        raise HTTPException(
            status_code=400, detail=f"A profile can have at most {MAX_PHOTOS_PER_PROFILE} photos"
        )
    photo_ids = [item.photo_id for item in body.photos]
    if len(set(photo_ids)) != len(photo_ids):
        raise HTTPException(status_code=400, detail="A photo can only appear once per profile")
    for photo_id in photo_ids:
        photo = session.get(Photo, photo_id)
        if photo is None or photo.owner_id != current_user.id or photo.archived:
            raise HTTPException(status_code=404, detail="Photo not found")

    for link in ordered_photo_links(profile.id, session):
        session.delete(link)
    session.flush()
    for position, item in enumerate(body.photos):
        caption = (item.caption or "").strip() or None
        session.add(
            ProfilePhoto(
                profile_id=profile.id, photo_id=item.photo_id, position=position, caption=caption
            )
        )

    profile.updated_at = _utcnow()
    session.add(profile)
    session.commit()
    session.refresh(profile)
    return to_read(profile, session, current_user)


@router.delete("/{profile_id}", status_code=204)
def delete_profile(
    profile_id: str,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
    visit: Visit = Depends(get_visit),
):
    """A draft is removed outright. A submitted profile has been voted on,
    and those votes are part of other profiles' ratings, so its content is
    stripped but its row kept (strip_rated_profile). Either way, nobody can
    see it again. Can't be undone."""
    begin_write(session)
    profile = _get_owned_profile(profile_id, current_user, session)
    if profile.status == DRAFT:
        for link in ordered_photo_links(profile.id, session):
            session.delete(link)
        session.delete(profile)
    else:
        take_back(session, current_user, profile)
        strip_rated_profile(session, profile, _utcnow())
        record_event(session, visit, "profile_deleted", current_user.id)
    session.commit()
    return Response(status_code=204)


@router.post("/{profile_id}/duplicate", response_model=ProfileRead, status_code=201)
def duplicate_profile(
    profile_id: str,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
    visit: Visit = Depends(get_visit),
):
    """A new draft with the same card content and photos, in the same order.
    This is how a submitted profile gets "edited": the copy is a separate
    profile with its own fresh rating. Photos the owner has since deleted
    (archived) aren't carried over."""
    original = _get_owned_profile(profile_id, current_user, session)

    copy = Profile(
        **{field: getattr(original, field) for field in CARD_FIELDS if field != "languages"},
        languages=list(original.languages),
        label=f"{original.label} (copy)",
        owner_id=current_user.id,
        duplicated_from_id=original.id,
    )
    session.add(copy)
    session.flush()

    position = 0
    for link in ordered_photo_links(original.id, session):
        photo = session.get(Photo, link.photo_id)
        if photo is None or photo.archived:
            continue
        session.add(
            ProfilePhoto(
                profile_id=copy.id, photo_id=link.photo_id, position=position, caption=link.caption
            )
        )
        position += 1

    record_event(session, visit, "profile_created", current_user.id, duplicate=True)
    session.commit()
    session.refresh(copy)
    return to_read(copy, session, current_user)


@router.get("/{profile_id}/versions", response_model=list[ProfileRead])
def list_versions(
    profile_id: str,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    """Owner only: every version of this profile, oldest first - the profile
    it was duplicated from, that one's, and so on back to the first, plus
    every profile duplicated from any of them. Deleted versions are left
    out, but the chain runs through them. A profile never duplicated is a
    list of one."""
    profile = _get_owned_profile(profile_id, current_user, session)

    root = profile
    while root.duplicated_from_id is not None:
        parent = session.get(Profile, root.duplicated_from_id)
        if parent is None or parent.owner_id != current_user.id:
            break
        root = parent

    family, frontier = [root], [root.id]
    while frontier:
        children = session.exec(
            select(Profile).where(
                col(Profile.duplicated_from_id).in_(frontier), Profile.owner_id == current_user.id
            )
        ).all()
        family.extend(children)
        frontier = [child.id for child in children]

    ranks = RankContext(session)
    return [
        to_read(version, session, current_user, ranks)
        for version in sorted(family, key=lambda version: version.created_at)
        if version.status != DELETED
    ]


@router.post("/{profile_id}/submit", response_model=ProfileRead)
def submit_profile(
    profile_id: str,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_ready_user),
    visit: Visit = Depends(get_visit),
    submission: ProfileSubmit | None = None,
):
    """Submit a draft for rating: it enters the comparison pool and is
    locked for good, so every vote it gets is about the same profile. With
    use_karma, all the karma in the wallet goes onto it too, so a new user's
    first profile gets votes without having to learn about allocating."""
    begin_write(session)
    profile = _get_owned_draft(profile_id, current_user, session)
    missing = missing_for_submission(profile, session)
    if missing:
        raise HTTPException(
            status_code=400, detail=f"Before submitting, add {', '.join(missing)}"
        )

    profile.status = SUBMITTED
    profile.submitted_at = profile.updated_at = _utcnow()
    session.add(profile)

    karma_votes = current_user.karma // VOTE_COST[KARMA] if submission and submission.use_karma else 0
    if karma_votes:
        try:
            allocate(session, current_user, profile, KARMA, karma_votes)
        except KarmaTestLimitHit:
            # Submitting still goes ahead; the profile just starts unfunded.
            record_event(
                session, visit, "karma_test_limit_hit", current_user.id,
                karma_tests_active=len(karma_tests(session, current_user)),
            )
            karma_votes = 0
    record_event(session, visit, "profile_submitted", current_user.id, karma_allocated=karma_votes)
    session.commit()
    session.refresh(profile)
    return to_read(profile, session, current_user)


@router.post("/{profile_id}/allocation", response_model=ProfileRead)
def allocate_votes(
    profile_id: str,
    allocation: AllocationCreate,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
    visit: Visit = Depends(get_visit),
):
    """Allocate votes' worth of karma or credits from the wallet to this
    profile (see app.allocation)."""
    begin_write(session)
    profile = _get_owned_profile(profile_id, current_user, session)
    try:
        allocate(session, current_user, profile, allocation.currency, allocation.votes)
    except KarmaTestLimitHit:
        # How often the limit sends people toward credits.
        record_event(
            session, visit, "karma_test_limit_hit", current_user.id,
            karma_tests_active=len(karma_tests(session, current_user)),
        )
        session.commit()
        raise
    session.commit()
    session.refresh(profile)
    return to_read(profile, session, current_user)


@router.delete("/{profile_id}/allocation", response_model=ProfileRead)
def take_back_votes(
    profile_id: str,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    """Return the profile's unspent allocation to the wallet."""
    begin_write(session)
    profile = _get_owned_profile(profile_id, current_user, session)
    take_back(session, current_user, profile)
    session.commit()
    session.refresh(profile)
    return to_read(profile, session, current_user)


