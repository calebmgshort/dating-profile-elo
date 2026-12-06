import os
import time
from pathlib import Path

import bcrypt
import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlmodel import Session

from app.db import get_session
from app.models import User

ALGORITHM = "HS256"
TOKEN_TTL_SECONDS = 60 * 60 * 24 * 30  # 30 days

# Local hobby-project secret: use SECRET_KEY from the environment if set,
# otherwise persist a randomly generated one next to the db so tokens survive
# server restarts without requiring any setup.
_SECRET_KEY_FILE = Path(__file__).resolve().parent.parent / ".secret_key"


def _load_secret_key() -> str:
    env_key = os.environ.get("SECRET_KEY")
    if env_key:
        return env_key
    if _SECRET_KEY_FILE.exists():
        return _SECRET_KEY_FILE.read_text().strip()
    key = os.urandom(32).hex()
    _SECRET_KEY_FILE.write_text(key)
    return key


SECRET_KEY = _load_secret_key()

_bearer_scheme = HTTPBearer(auto_error=False)


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def verify_password(password: str, password_hash: str | None) -> bool:
    if password_hash is None:  # a deleted account
        return False
    # bcrypt raises rather than truncating past 72 bytes; a real account's
    # password can never be longer (signup rejects it), so this can only be
    # a wrong/oversized guess and should fail closed instead of 500ing.
    if len(password.encode("utf-8")) > 72:
        return False
    return bcrypt.checkpw(password.encode("utf-8"), password_hash.encode("utf-8"))


def create_access_token(user_id: str) -> str:
    payload = {"sub": user_id, "exp": time.time() + TOKEN_TTL_SECONDS}
    return jwt.encode(payload, SECRET_KEY, algorithm=ALGORITHM)


def _decode_user(credentials: HTTPAuthorizationCredentials | None, session: Session) -> User | None:
    if credentials is None:
        return None
    try:
        payload = jwt.decode(credentials.credentials, SECRET_KEY, algorithms=[ALGORITHM])
    except jwt.PyJWTError:
        return None
    user = session.get(User, payload.get("sub"))
    # A deleted or suspended account's tokens stop working at once, not
    # when they expire.
    if user is None or user.deleted_at is not None or user.suspended_at is not None:
        return None
    return user


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer_scheme),
    session: Session = Depends(get_session),
) -> User:
    user = _decode_user(credentials, session)
    if user is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Not authenticated")
    return user


def get_current_user_optional(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer_scheme),
    session: Session = Depends(get_session),
) -> User | None:
    """Like get_current_user, but returns None for anonymous/invalid requests
    instead of raising, for endpoints that serve both logged-out and logged-in
    users but tailor the response when an identity is available."""
    return _decode_user(credentials, session)
