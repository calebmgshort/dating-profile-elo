from datetime import date, datetime, timezone

import bcrypt
import pytest
from sqlalchemy import event
from fastapi.testclient import TestClient
from sqlmodel import Session, SQLModel, create_engine
from sqlmodel.pool import StaticPool

from app import email_verification, login_limit, mailer
from app.db import get_session
from app.main import app
from app.models import User
from tests.helpers import DEFAULT_BIRTH_DATE, DEFAULT_GENDER, signup_body


@pytest.fixture(name="verification_emails", autouse=True)
def verification_emails_fixture():
    """The email-verification emails signup sends, kept apart from
    sent_emails so tests counting other emails needn't skip them."""
    return []


@pytest.fixture(name="sent_emails", autouse=True)
def sent_emails_fixture(monkeypatch, verification_emails):
    """Every test records emails here instead of sending them, whatever
    backend/.env says."""
    sent = []
    monkeypatch.setenv("MAIL_BACKEND", "console")
    monkeypatch.setenv("NOTIFICATION_SWEEP", "off")
    monkeypatch.setenv("CONTACT_EMAIL_TO", "owner@example.com")
    # backend/.env may turn this on for local development; tests that
    # want it set it themselves.
    monkeypatch.delenv("AUTO_VERIFY_EMAILS", raising=False)

    def fake_send(to, subject, body, reply_to=None, headers=None):
        email = {"to": to, "subject": subject, "body": body, "reply_to": reply_to, "headers": headers}
        (verification_emails if subject == email_verification.SUBJECT else sent).append(email)

    monkeypatch.setattr(mailer, "send_email", fake_send)
    return sent


@pytest.fixture(name="auto_verify", autouse=True)
def auto_verify_fixture():
    """New accounts start with a confirmed email in tests, so the tests of
    everything else needn't click a link. Tests of verification itself use
    the unverified fixture to turn this off."""
    state = {"on": True}

    def mark_verified(mapper, connection, user):
        if state["on"] and user.email_verified_at is None:
            user.email_verified_at = datetime.now(timezone.utc)

    event.listen(User, "before_insert", mark_verified)
    yield state
    event.remove(User, "before_insert", mark_verified)


@pytest.fixture(autouse=True)
def fresh_login_limit():
    """Every test's requests come from the same address."""
    login_limit._windows.clear()


@pytest.fixture(name="about_you", autouse=True)
def about_you_fixture():
    """New accounts start with a gender and birth date in tests, as if they'd
    answered "Tell us about you" (app.about_you), so the tests of
    everything else needn't. Tests of asking for them use the no_details
    fixture to turn this off."""
    state = {"on": True}

    def fill_in(mapper, connection, user):
        if state["on"]:
            user.gender = user.gender or DEFAULT_GENDER
            user.birth_date = user.birth_date or DEFAULT_BIRTH_DATE

    event.listen(User, "before_insert", fill_in)
    yield state
    event.remove(User, "before_insert", fill_in)


@pytest.fixture(name="no_details")
def no_details_fixture(about_you):
    """Accounts created from here on start without gender or birth date, as
    they really do."""
    about_you["on"] = False


@pytest.fixture(name="unverified")
def unverified_fixture(auto_verify):
    """Accounts created from here on start unconfirmed, as they really do."""
    auto_verify["on"] = False


@pytest.fixture(autouse=True)
def cheap_password_hashing(monkeypatch):
    """Hash passwords at bcrypt's lowest cost. The default cost takes about
    0.2s a hash, which made signups most of the suite's running time.
    Checking a password reads the cost from the hash, so nothing else
    changes."""
    real_gensalt = bcrypt.gensalt
    monkeypatch.setattr(
        bcrypt, "gensalt", lambda rounds=4, prefix=b"2b": real_gensalt(rounds=4, prefix=prefix)
    )


@pytest.fixture(autouse=True)
def no_startup_migrations(monkeypatch):
    """The app migrates its own database (app.db.engine) on startup. Tests
    use their own in-memory database instead, built with create_all, so
    startup must leave the real one alone. tests/test_migrations.py tests
    the migrations themselves."""
    import app.main

    monkeypatch.setattr(app.main, "init_db", lambda: None)


@pytest.fixture(name="engine")
def engine_fixture(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)  # uploaded files land in tmp_path/photos
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    SQLModel.metadata.create_all(engine)
    return engine


@pytest.fixture(name="anon_client")
def anon_client_fixture(engine):
    def get_session_override():
        with Session(engine) as session:
            yield session

    app.dependency_overrides[get_session] = get_session_override
    with TestClient(app) as client:
        yield client
    app.dependency_overrides.clear()


@pytest.fixture(name="client")
def client_fixture(anon_client):
    """A client logged in as a user who owns nothing - a pure voter."""
    signup = anon_client.post(
        "/auth/signup", json=signup_body("test@example.com")
    )
    anon_client.headers["Authorization"] = f"Bearer {signup.json()['access_token']}"
    return anon_client


@pytest.fixture(name="session")
def session_fixture(engine):
    with Session(engine) as session:
        yield session
