"""Usernames: the public face of an account (docs/design/qualitative-feedback.md,
"Usernames"). Checking one, and what happens to a name its owner lets go of."""
import re
from datetime import datetime, timedelta, timezone

from fastapi import HTTPException
from sqlmodel import Session, select

from app.models import User, UsernameHold

MIN_LENGTH = 3
MAX_LENGTH = 20
_PATTERN = re.compile(rf"[A-Za-z0-9_]{{{MIN_LENGTH},{MAX_LENGTH}}}")

# How long a released name stays out of reach of anyone but its previous owner.
USERNAME_HOLD = timedelta(days=30)

# Names that could pass for the site speaking, or for nobody in particular.
RESERVED = {
    "admin", "administrator", "moderator", "mod", "mods", "staff", "support", "help", "team",
    "official", "system", "root", "contact", "profileranking", "profile_ranking", "profilelab",
    "profile_lab", "deleted", "deleted_user", "anonymous", "null", "undefined", "me", "you",
}
# Refused anywhere in a name: "admin_sam", "the_moderator".
RESERVED_PARTS = ("admin", "moderator")


def username_key(username: str) -> str:
    return username.lower()


def check_username(session: Session, username: str, user: User | None = None) -> str:
    """The username, stripped, if `user` (None for someone signing up) may
    have it; otherwise an HTTPException saying why not."""
    username = username.strip()
    if not _PATTERN.fullmatch(username):
        raise HTTPException(
            status_code=400,
            detail=f"Usernames are {MIN_LENGTH}-{MAX_LENGTH} letters, numbers or underscores",
        )
    key = username_key(username)
    if key in RESERVED or any(part in key for part in RESERVED_PARTS):
        raise HTTPException(status_code=400, detail="That username isn't available")

    owner = session.exec(select(User).where(User.username_key == key)).first()
    if owner is not None and (user is None or owner.id != user.id):
        raise HTTPException(status_code=409, detail="That username is taken")

    hold = session.get(UsernameHold, key)
    if hold is not None and (user is None or hold.user_id != user.id):
        released_at = hold.released_at.replace(tzinfo=hold.released_at.tzinfo or timezone.utc)
        if datetime.now(timezone.utc) - released_at < USERNAME_HOLD:
            raise HTTPException(status_code=409, detail="That username is taken")
    return username


def set_username(session: Session, user: User, username: str) -> None:
    """Give `user` an already checked username, holding their old one."""
    key = username_key(username)
    if user.username_key and user.username_key != key:
        release_username(session, user)
    stale = session.get(UsernameHold, key)
    if stale is not None:
        session.delete(stale)
    user.username = username
    user.username_key = key
    session.add(user)


def release_username(session: Session, user: User) -> None:
    """Hold `user`'s current username for USERNAME_HOLD, without committing.
    The caller changes or clears the user's own fields."""
    if not user.username_key:
        return
    hold = session.get(UsernameHold, user.username_key) or UsernameHold(
        username_key=user.username_key, user_id=user.id
    )
    hold.user_id = user.id
    hold.released_at = datetime.now(timezone.utc)
    session.add(hold)
    # The name is free in the user table as soon as the hold exists.
    user.username_key = None
    session.flush()
