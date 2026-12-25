"""Deleting an account: everything personal goes, but the rows votes point
at stay, so other profiles' ratings and the vote history still add up and
votes can still be split by who voted on whom."""
from datetime import datetime, timezone

from sqlmodel import Session, col, select, update

from app.models import (
    DELETED,
    DRAFT,
    SUBMITTED,
    ContactMessage,
    Event,
    Feedback,
    FeedbackReply,
    FeedbackSkip,
    Notification,
    Photo,
    Profile,
    ProfilePhoto,
    Report,
    User,
    VoterProfileInformation,
)
from app.guest_votes import delete_guests_of
from app.usernames import release_username

# What a deleted rated profile keeps: enough to analyse votes by who
# was on the card, little enough not to say who they were.
KEPT_PROFILE_FIELDS = ("gender", "age", "height_cm")

# Everything else is reset to these.
_CLEARED_PROFILE_FIELDS = {
    "label": "",
    "display_name": "",
    "city": None,
    "relationship_intent": None,
    "drinking": None,
    "smoking": None,
    "kids": None,
    "religion": None,
    "politics": None,
    "languages": [],
    "bio": "",
}


def strip_rated_profile(session: Session, profile: Profile, now: datetime) -> None:
    """Delete a profile that has been voted on, without committing. Its
    content and photo links go, but the row stays, because past votes point
    at it and are part of other profiles' ratings. Nobody can see it again.
    The feedback on it goes too, threads and all, but each entry's row stays,
    bare, so its writer's reputation doesn't change
    (docs/design/qualitative-feedback.md)."""
    for link in session.exec(select(ProfilePhoto).where(ProfilePhoto.profile_id == profile.id)).all():
        session.delete(link)
    for field, value in _CLEARED_PROFILE_FIELDS.items():
        setattr(profile, field, value)
    feedback_ids = select(Feedback.id).where(Feedback.profile_id == profile.id)
    for notification in session.exec(
        select(Notification).where(col(Notification.feedback_id).in_(feedback_ids))
    ).all():
        session.delete(notification)
    session.flush()
    for reply in session.exec(select(FeedbackReply).where(col(FeedbackReply.feedback_id).in_(feedback_ids))).all():
        session.delete(reply)
    session.exec(update(Feedback).where(Feedback.profile_id == profile.id).values(text=None))
    profile.status = DELETED
    profile.funding = None
    profile.allocation_remaining = 0
    profile.updated_at = now
    session.add(profile)


def delete_account(session: Session, user: User) -> list[str]:
    """Strip the account and everything it owns, without committing.
    Returns the photo files to delete once the commit succeeds - deleting
    them first could leave a profile pointing at a missing file if the
    commit failed."""
    now = datetime.now(timezone.utc)

    for profile in session.exec(select(Profile).where(Profile.owner_id == user.id)).all():
        if profile.status == DRAFT:
            # Never voted on, so nothing points at it.
            for link in session.exec(select(ProfilePhoto).where(ProfilePhoto.profile_id == profile.id)).all():
                session.delete(link)
            session.delete(profile)
        elif profile.status == SUBMITTED:
            strip_rated_profile(session, profile, now)
    session.flush()

    filenames = []
    for photo in session.exec(select(Photo).where(Photo.owner_id == user.id)).all():
        filenames.append(photo.filename)
        session.delete(photo)

    # Only there to cap how far this voter moves a profile, and they can't
    # vote again.
    for row in session.exec(
        select(VoterProfileInformation).where(VoterProfileInformation.voter_id == user.id)
    ).all():
        session.delete(row)

    # Votes held until the account could vote (app.guest_votes) never
    # counted, so they simply go.
    delete_guests_of(session, user.id)

    # Contact messages are kept, but no longer say who sent them.
    for contact in session.exec(select(ContactMessage).where(ContactMessage.user_id == user.id)).all():
        contact.user_id = None
        contact.contact_email = None
        contact.user_agent = None
        contact.ip = None
        session.add(contact)

    # Feedback and replies they wrote: the text goes, the row stays ("deleted
    # user · removed"), so others' threads still make sense and nobody's
    # reputation counts change. Their skips only steered their own queue.
    session.exec(update(Feedback).where(Feedback.writer_id == user.id).values(text=None))
    session.exec(update(FeedbackReply).where(FeedbackReply.author_id == user.id).values(text=None))
    # Their notifications were only for them.
    for notification in session.exec(select(Notification).where(Notification.user_id == user.id)).all():
        session.delete(notification)
    for skip in session.exec(select(FeedbackSkip).where(FeedbackSkip.giver_id == user.id)).all():
        session.delete(skip)

    # Reports they made stay, without the reporter; reports about them stay
    # as they are.
    session.exec(update(Report).where(Report.reporter_id == user.id).values(reporter_id=None))

    # Usage events stay in the metrics, but no longer lead to the account.
    # One statement, as there can be thousands.
    session.exec(update(Event).where(Event.user_id == user.id).values(user_id=None))

    release_username(session, user)
    user.username = None
    user.is_public = False
    user.email = None
    user.password_hash = None
    if user.birth_date is not None:
        user.birth_date = user.birth_date.replace(day=1)
    user.karma = 0
    user.credits = 0
    user.deleted_at = now
    session.add(user)
    return filenames
