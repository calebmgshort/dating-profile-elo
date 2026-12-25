"""Gender and birth date, asked after signup (docs/design/lighter-signup.md,
"Step 2: Tell us about you").

An account can exist without them, but they're needed before the first
vote, piece of feedback or profile: a vote is split by who cast it, and a
profile starts from its owner's gender and age. The dependencies here turn
those requests away with 409 ABOUT_YOU_NEEDED, which the frontend answers
by asking. Once given, neither can be changed or cleared."""
from datetime import date

from fastapi import Depends, HTTPException

from app.auth import get_current_user
from app.email_verification import get_verified_user
from app.models import MINIMUM_AGE, User, age_on

# The 409's detail: a code, not a sentence, since the frontend opens the
# dialog on it rather than showing it.
ABOUT_YOU_NEEDED = "about_you_needed"


def has_details(user: User) -> bool:
    return user.gender is not None and user.birth_date is not None


def _require_details(user: User) -> User:
    if not has_details(user):
        raise HTTPException(status_code=409, detail=ABOUT_YOU_NEEDED)
    return user


def get_user_with_details(current_user: User = Depends(get_current_user)) -> User:
    """Like get_current_user, for things that need gender and birth date but
    not a confirmed email (creating a draft)."""
    return _require_details(current_user)


def get_ready_user(current_user: User = Depends(get_verified_user)) -> User:
    """Like get_verified_user, plus gender and birth date: for voting,
    feedback, replies and submitting. A missing confirmation is reported
    first, since it's the older and more familiar step."""
    return _require_details(current_user)


def check_details(user: User, gender: str | None, birth_date: date | None, today: date) -> None:
    """Raise unless these can be saved for this user: a birth date that's
    real and 18 or more years ago, and nothing already given changing."""
    if gender is not None and user.gender is not None and gender != user.gender:
        raise HTTPException(status_code=400, detail="Your gender can't be changed. Ask us on the Contact page.")
    if birth_date is not None and user.birth_date is not None and birth_date != user.birth_date:
        raise HTTPException(status_code=400, detail="Your birth date can't be changed. Ask us on the Contact page.")
    if birth_date is not None:
        if birth_date > today:
            raise HTTPException(status_code=400, detail="Birth date can't be in the future")
        if age_on(birth_date, today) < MINIMUM_AGE:
            raise HTTPException(status_code=403, detail=f"You must be at least {MINIMUM_AGE} to use Profile Lab")
