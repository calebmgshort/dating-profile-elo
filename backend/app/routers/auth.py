from datetime import date, datetime, timezone

from fastapi import APIRouter, BackgroundTasks, Depends, Header, HTTPException, Request, Response
from sqlmodel import Session, func, select

from app.about_you import check_details, has_details
from app.account_deletion import delete_account
from app.analytics import Visit, get_visit, record_event
from app.auth import (
    change_password,
    check_new_password,
    create_access_token,
    get_current_user,
    hash_password,
    verify_password,
)
from app.db import begin_write, get_session
from app.email_verification import (
    InvalidToken,
    auto_verify,
    can_resend,
    is_verified,
    send_verification_email,
    send_verification_email_now,
    user_for_token,
)
from app.guest_votes import HeldVoteCounts, apply_held_votes, link_guest
from app.login_limit import attempt_succeeded, start_attempt
from app.models import MINIMUM_AGE, Comparison, User
from app.moderation import is_admin
from app.password_reset import (
    InvalidResetToken,
    over_rate_limit,
    send_password_changed_email_now,
    send_reset_email_now,
    user_for_reset_token,
)
from app.schemas import (
    AccountDelete,
    AccountUpdate,
    ForgotPasswordRequest,
    HeldVoteCountsRead,
    LoginRequest,
    PasswordChange,
    ResetPasswordRequest,
    SignupRequest,
    Token,
    UserRead,
    VerifyEmailRequest,
)
from app.storage import delete_photo_file
from app.usernames import check_username, made_up_username, set_username

router = APIRouter(prefix="/auth", tags=["auth"])


def _normalize_email(email: str) -> str:
    email = email.strip().lower()
    if "@" not in email or email.startswith("@") or email.endswith("@"):
        raise HTTPException(status_code=400, detail="Invalid email address")
    return email


def _user_read(session: Session, user: User, held: HeldVoteCounts | None = None) -> UserRead:
    """held: what apply_held_votes did in this request, if it did anything,
    so the page can say how many held votes now count."""
    votes_cast = session.exec(select(func.count()).select_from(Comparison).where(Comparison.voter_id == user.id)).one()
    held_read = (
        HeldVoteCountsRead(applied=held.applied, dropped=held.dropped, in_review=held.in_review)
        if held is not None and (held.applied or held.dropped or held.in_review)
        else None
    )
    return UserRead(
        id=user.id, email=user.email, username=user.username, email_notifications=user.email_notifications,
        email_verified=is_verified(user),
        is_public=user.is_public, is_admin=is_admin(user),
        gender=user.gender, birth_date=user.birth_date, karma=user.karma, credits=user.credits, votes_cast=votes_cast,
        held_votes=held_read,
    )


@router.post("/signup", response_model=Token)
def signup(
    user_in: SignupRequest,
    background_tasks: BackgroundTasks,
    session: Session = Depends(get_session),
    visit: Visit = Depends(get_visit),
    x_guest_token: str | None = Header(default=None),
):
    email = _normalize_email(user_in.email)
    check_new_password(user_in.password)
    if not user_in.adult_and_agrees:
        raise HTTPException(
            status_code=400,
            detail=f"You must be {MINIMUM_AGE} or older and agree to the Terms of use to sign up",
        )

    password_hash = hash_password(user_in.password)  # slow, so before the lock
    begin_write(session)
    existing = session.exec(select(User).where(User.email == email)).first()
    if existing is not None:
        raise HTTPException(status_code=400, detail="An account with that email already exists")
    # Made up for them, so the first email can greet them by it; they can
    # change it in "Tell us about you" or on /account. Gender and birth date
    # are asked the first time they're needed (app.about_you).
    username = made_up_username(session)

    user = User(email=email, password_hash=password_hash)
    auto_verified = auto_verify(user, datetime.now(timezone.utc))
    set_username(session, user, username)
    record_event(session, visit, "signup", user.id)
    session.flush()
    # This browser's guest votes are theirs now (app.guest_votes); they
    # count once the account can vote.
    link_guest(session, x_guest_token, user)
    held = apply_held_votes(session, user, visit)
    session.commit()
    session.refresh(user)
    if not auto_verified:
        background_tasks.add_task(send_verification_email_now, session.get_bind(), user.id)

    token = create_access_token(user.id)
    return Token(access_token=token, user=_user_read(session, user, held))


@router.post("/login", response_model=Token)
def login(
    user_in: LoginRequest,
    request: Request,
    session: Session = Depends(get_session),
    visit: Visit = Depends(get_visit),
    x_guest_token: str | None = Header(default=None),
):
    email = _normalize_email(user_in.email)
    ip = request.client.host if request.client else ""
    if not start_attempt(ip, email):
        raise HTTPException(
            status_code=429,
            detail="Too many wrong passwords. Wait 15 minutes and try again, or reset your password.",
        )
    user = session.exec(select(User).where(User.email == email)).first()
    if user is None or not verify_password(user_in.password, user.password_hash):
        record_event(session, visit, "login_failed", None)
        session.commit()
        raise HTTPException(status_code=401, detail="Invalid email or password")
    attempt_succeeded(ip, email)
    if user.suspended_at is not None:
        raise HTTPException(
            status_code=403,
            detail="This account has been suspended. If you think that's a mistake, use the Contact page.",
        )

    begin_write(session)
    if auto_verify(user, datetime.now(timezone.utc)):
        session.add(user)
    record_event(session, visit, "login", user.id)
    link_guest(session, x_guest_token, user)
    held = apply_held_votes(session, user, visit)
    session.commit()
    token = create_access_token(user.id)
    return Token(access_token=token, user=_user_read(session, user, held))


@router.post("/verify-email", response_model=UserRead)
def verify_email(
    body: VerifyEmailRequest,
    session: Session = Depends(get_session),
    visit: Visit = Depends(get_visit),
):
    """The link in the verification email; works without logging in, and
    again after it has worked."""
    begin_write(session)
    try:
        user = user_for_token(session, body.token)
    except InvalidToken as error:
        raise HTTPException(status_code=400, detail=error.message)
    if not is_verified(user):
        user.email_verified_at = datetime.now(timezone.utc)
        session.add(user)
        record_event(session, visit, "email_verified", user.id)
    held = apply_held_votes(session, user, visit)
    session.commit()
    session.refresh(user)
    return _user_read(session, user, held)


@router.post("/resend-verification", status_code=204)
def resend_verification(
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    """Email a new verification link (an older one keeps working until it
    expires). Sent before responding, so a failure shows on the page."""
    if is_verified(current_user):
        raise HTTPException(status_code=400, detail="Your email address is already confirmed")
    now = datetime.now(timezone.utc)
    if not can_resend(current_user, now):
        raise HTTPException(status_code=429, detail="We just sent one. Give it a minute, and check your spam folder.")
    try:
        send_verification_email(session, current_user, now)
    except Exception:
        raise HTTPException(status_code=502, detail="We couldn't send the email. Please try again later.")
    session.commit()
    return Response(status_code=204)


@router.post("/forgot-password", status_code=204)
def forgot_password(
    body: ForgotPasswordRequest,
    request: Request,
    background_tasks: BackgroundTasks,
    session: Session = Depends(get_session),
    visit: Visit = Depends(get_visit),
):
    """Email a password reset link, if the address has an account. The
    answer is the same either way, and comes before the account is even
    looked up (app.password_reset)."""
    email = _normalize_email(body.email)
    if over_rate_limit(request.client.host if request.client else ""):
        raise HTTPException(status_code=429, detail="That's a lot of requests at once. Please try again later.")
    background_tasks.add_task(send_reset_email_now, session.get_bind(), email, visit)
    return Response(status_code=204)


@router.post("/reset-password", response_model=Token)
def reset_password(
    body: ResetPasswordRequest,
    background_tasks: BackgroundTasks,
    session: Session = Depends(get_session),
    visit: Visit = Depends(get_visit),
):
    """The link in the reset email: set the new password and log in. Every
    other session is logged out, and the link stops working."""
    begin_write(session)
    try:
        user = user_for_reset_token(session, body.token)
    except InvalidResetToken as error:
        raise HTTPException(status_code=400, detail=error.message)
    check_new_password(body.password)
    now = datetime.now(timezone.utc)
    change_password(user, body.password, now)
    # Opening the link proves the address, as the verification link would.
    if not is_verified(user):
        user.email_verified_at = now
        record_event(session, visit, "email_verified", user.id)
    session.add(user)
    record_event(session, visit, "password_reset", user.id)
    held = apply_held_votes(session, user, visit)
    session.commit()
    session.refresh(user)
    background_tasks.add_task(send_password_changed_email_now, session.get_bind(), user.id)
    return Token(access_token=create_access_token(user.id), user=_user_read(session, user, held))


@router.post("/change-password", response_model=Token)
def change_current_password(
    body: PasswordChange,
    background_tasks: BackgroundTasks,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
    visit: Visit = Depends(get_visit),
):
    """Change the password, knowing the current one. Returns a new token for
    this browser; every other session is logged out."""
    if not verify_password(body.current_password, current_user.password_hash):
        raise HTTPException(status_code=403, detail="Incorrect password")
    check_new_password(body.new_password)
    change_password(current_user, body.new_password, datetime.now(timezone.utc))
    session.add(current_user)
    record_event(session, visit, "password_changed", current_user.id)
    session.commit()
    session.refresh(current_user)
    background_tasks.add_task(send_password_changed_email_now, session.get_bind(), current_user.id)
    return Token(access_token=create_access_token(current_user.id), user=_user_read(session, current_user))


@router.get("/me", response_model=UserRead)
def read_current_user(current_user: User = Depends(get_current_user), session: Session = Depends(get_session)):
    return _user_read(session, current_user)


@router.patch("/me", response_model=UserRead)
def update_current_user(
    body: AccountUpdate,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
    visit: Visit = Depends(get_visit),
):
    """Change the username, the email notification setting or whether the
    account is public, or give the gender and birth date asked after signup
    (app.about_you). Choosing public or private here, either way, also
    answers the top-half question for good."""
    begin_write(session)
    check_details(current_user, body.gender, body.birth_date, date.today())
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
    had_details = has_details(current_user)
    if body.gender is not None:
        current_user.gender = body.gender
    if body.birth_date is not None:
        current_user.birth_date = body.birth_date
    held = None
    if not had_details and has_details(current_user):
        record_event(session, visit, "about_you_saved", current_user.id, where=body.about_you_where)
        # Gender and birth date may have been all that held their votes back.
        held = apply_held_votes(session, current_user, visit)
    session.add(current_user)
    session.commit()
    session.refresh(current_user)
    return _user_read(session, current_user, held)


@router.delete("/me", status_code=204)
def delete_current_user(
    body: AccountDelete,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    """Delete the account for good (see app.account_deletion)."""
    if not verify_password(body.password, current_user.password_hash):
        raise HTTPException(status_code=403, detail="Incorrect password")
    begin_write(session)
    filenames = delete_account(session, current_user)
    session.commit()
    for filename in filenames:
        delete_photo_file(filename)
    return Response(status_code=204)
