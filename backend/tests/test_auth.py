import io

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session, SQLModel, create_engine
from sqlmodel.pool import StaticPool

from app.db import get_session
from app.main import app
from tests.test_api import TINY_PNG


@pytest.fixture(name="client")
def client_fixture(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)

    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    SQLModel.metadata.create_all(engine)

    def get_session_override():
        with Session(engine) as session:
            yield session

    app.dependency_overrides[get_session] = get_session_override
    with TestClient(app) as client:
        yield client
    app.dependency_overrides.clear()


def test_signup_creates_account_and_returns_token(client):
    response = client.post(
        "/auth/signup", json={"email": "new@example.com", "password": "password123"}
    )
    assert response.status_code == 200
    body = response.json()
    assert body["user"]["email"] == "new@example.com"
    assert body["access_token"]


def test_signup_rejects_duplicate_email(client):
    client.post("/auth/signup", json={"email": "dupe@example.com", "password": "password123"})
    response = client.post(
        "/auth/signup", json={"email": "dupe@example.com", "password": "password123"}
    )
    assert response.status_code == 400


def test_signup_rejects_invalid_email(client):
    response = client.post(
        "/auth/signup", json={"email": "not-an-email", "password": "password123"}
    )
    assert response.status_code == 400


def test_signup_rejects_short_password(client):
    response = client.post(
        "/auth/signup", json={"email": "short@example.com", "password": "short"}
    )
    assert response.status_code == 400


def test_signup_rejects_password_over_72_bytes(client):
    response = client.post(
        "/auth/signup", json={"email": "long@example.com", "password": "a" * 73}
    )
    assert response.status_code == 400


def test_login_with_oversized_password_is_rejected_not_500(client):
    client.post("/auth/signup", json={"email": "login3@example.com", "password": "password123"})
    response = client.post(
        "/auth/login", json={"email": "login3@example.com", "password": "a" * 100}
    )
    assert response.status_code == 401


def test_login_with_correct_credentials_returns_token(client):
    client.post("/auth/signup", json={"email": "login@example.com", "password": "password123"})
    response = client.post(
        "/auth/login", json={"email": "login@example.com", "password": "password123"}
    )
    assert response.status_code == 200
    assert response.json()["user"]["email"] == "login@example.com"


def test_login_with_wrong_password_is_rejected(client):
    client.post("/auth/signup", json={"email": "login2@example.com", "password": "password123"})
    response = client.post(
        "/auth/login", json={"email": "login2@example.com", "password": "wrongpassword"}
    )
    assert response.status_code == 401


def test_login_with_unknown_email_is_rejected(client):
    response = client.post(
        "/auth/login", json={"email": "ghost@example.com", "password": "password123"}
    )
    assert response.status_code == 401


def test_me_returns_current_user_when_authenticated(client):
    signup = client.post(
        "/auth/signup", json={"email": "me@example.com", "password": "password123"}
    )
    token = signup.json()["access_token"]
    response = client.get("/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 200
    assert response.json()["email"] == "me@example.com"


def test_me_without_token_is_unauthorized(client):
    response = client.get("/auth/me")
    assert response.status_code == 401


def test_upload_without_token_is_unauthorized(client):
    response = client.post(
        "/photos",
        files={"file": ("photo.png", io.BytesIO(TINY_PNG), "image/png")},
    )
    assert response.status_code == 401


def test_uploaded_photo_is_owned_by_uploader(client):
    signup = client.post(
        "/auth/signup", json={"email": "owner@example.com", "password": "password123"}
    )
    token = signup.json()["access_token"]
    user_id = signup.json()["user"]["id"]

    response = client.post(
        "/photos",
        files={"file": ("photo.png", io.BytesIO(TINY_PNG), "image/png")},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert response.status_code == 200
    assert response.json()["owner_id"] == user_id
