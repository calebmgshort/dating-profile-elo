import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session, SQLModel, create_engine
from sqlmodel.pool import StaticPool

from app import mailer
from app.db import get_session
from app.main import app
from tests.helpers import signup_body


@pytest.fixture(name="sent_emails", autouse=True)
def sent_emails_fixture(monkeypatch):
    """Every test records emails here instead of sending them, whatever
    backend/.env says."""
    sent = []
    monkeypatch.setenv("MAIL_BACKEND", "console")
    monkeypatch.setenv("NOTIFICATION_SWEEP", "off")
    monkeypatch.setenv("CONTACT_EMAIL_TO", "owner@example.com")
    monkeypatch.setattr(
        mailer, "send_email", lambda to, subject, body, reply_to=None: sent.append(
            {"to": to, "subject": subject, "body": body, "reply_to": reply_to}
        )
    )
    return sent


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
