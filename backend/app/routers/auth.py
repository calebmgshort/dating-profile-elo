from datetime import date, datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlmodel import Session, select

from app.account_deletion import delete_account
from app.analytics import Visit, get_visit, record_event
from app.auth import create_access_token, get_current_user, hash_password, verify_password
from app.db import get_session
from app.models import MINIMUM_AGE, User, age_on
from app.moderation import is_admin
from app.schemas import AccountDelete, AccountUpdate, LoginRequest, SignupRequest, Token, UserRead
from app.storage import delete_photo_file
from app.usernames import check_username, set_username

router = APIRouter(prefix="/auth", tags=["auth"])


def _normalize_email(email: str) -> str:
    email = email.strip().lower()
    if "@" not in email or email.startswith("@") or email.endswith("@"):
        raise HTTPException(status_code=400, detail="Invalid email address")
    return email


def _user_read(user: User) -> UserRead:
    return UserRead(
        id=user.id, email=user.email, username=user.username, email_notifications=user.email_notifications,
        is_public=user.is_public, is_admin=is_admin(user),
        gender=user.gender, birth_date=user.birth_date, karma=user.karma, credits=user.credits,
    )


@router.post("/signup", response_model=Token)
def signup(
    user_in: SignupRequest,
    session: Session = Depends(get_session),
    visit: Visit = Depends(get_visit),
):
    email = _normalize_email(user_in.email)
    if len(user_in.password) < 8:
        raise HTTPException(status_code=400, detail="Password must be at least 8 characters")
    if len(user_in.password.encode("utf-8")) > 72:
        raise HTTPException(status_code=400, detail="Password must be at most 72 characters")
    if user_in.birth_date > date.today():
        raise HTTPException(status_code=400, detail="Birth date can't be in the future")
    if age_on(user_in.birth_date, date.today()) < MINIMUM_AGE:
        raise HTTPException(
            status_code=403, detail=f"You must be at least {MINIMUM_AGE} to sign up"
        )

    existing = session.exec(select(User).where(User.email == email)).first()
    if existing is not None:
        raise HTTPException(status_code=400, detail="An account with that email already exists")
    username = check_username(session, user_in.username)

    user = User(
        email=email,
        password_hash=hash_password(user_in.password),
        gender=user_in.gender,
        birth_date=user_in.birth_date,
        email_notifications=user_in.email_notifications,
        is_public=user_in.is_public,
    )
    set_username(session, user, username)
    # What they chose at signup, for the weekly report.
    record_event(
        session, visit, "signup", user.id, is_public=user.is_public, email_notifications=user.email_notifications
    )
    session.commit()
    session.refresh(user)

    token = create_access_token(user.id)
    return Token(access_token=token, user=_user_read(user))


@router.post("/login", response_model=Token)
def login(
    user_in: LoginRequest,
    session: Session = Depends(get_session),
    visit: Visit = Depends(get_visit),
):
    email = _normalize_email(user_in.email)
    user = session.exec(select(User).where(User.email == email)).first()
    if user is None or not verify_password(user_in.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Invalid email or password")
    if user.suspended_at is not None:
        raise HTTPException(
            status_code=403,
            detail="This account has been suspended. If you think that's a mistake, use the Contact page.",
        )

    record_event(session, visit, "login", user.id)
    session.commit()
    token = create_access_token(user.id)
    return Token(access_token=token, user=_user_read(user))


@router.get("/me", response_model=UserRead)
def read_current_user(current_user: User = Depends(get_current_user)):
    return _user_read(current_user)


@router.patch("/me", response_model=UserRead)
def update_current_user(
    body: AccountUpdate,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
    visit: Visit = Depends(get_visit),
):
    """Change the username, the email notification setting or whether the
    account is public. Choosing public or private here, either way, also
    answers the top-half question for good."""
    if body.username is not None:
        set_username(session, current_user, check_username(session, body.username, current_user))
    if body.email_notifications is not None:
        if body.email_notifications != current_user.email_notifications:
            record_event(
                session, visit, "email_notifications_changed", current_user.id, on=body.email_notifications, via="account"
            )
        current_user.email_notifications = body.email_notifications
    if body.is_public is not None:
        record_event(
            session, visit, "visibility_chosen", current_user.id, is_public=body.is_public, source=body.source
        )
        current_user.is_public = body.is_public
        current_user.visibility_chosen_at = datetime.now(timezone.utc)
    session.add(current_user)
    session.commit()
    session.refresh(current_user)
    return _user_read(current_user)


@router.delete("/me", status_code=204)
def delete_current_user(
    body: AccountDelete,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    """Delete the account for good (see app.account_deletion)."""
    if not verify_password(body.password, current_user.password_hash):
        raise HTTPException(status_code=403, detail="Incorrect password")
    filenames = delete_account(session, current_user)
    session.commit()
    for filename in filenames:
        delete_photo_file(filename)
    return Response(status_code=204)
