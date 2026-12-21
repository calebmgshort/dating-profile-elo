"""Resetting a forgotten password, and changing a known one
(app.password_reset, docs/design/password-reset.md)."""
import re
import time
from datetime import datetime, timedelta, timezone

import jwt
import pytest
from sqlmodel import Session, select

from app import auth as app_auth
from app import email_verification, password_reset
from app.auth import ALGORITHM
from app.models import Event, User
from tests.helpers import auth, signup_body

EMAIL = "forgetful@example.com"


@pytest.fixture(autouse=True)
def site(monkeypatch):
    monkeypatch.setenv("SITE_URL", "https://site.example")


@pytest.fixture(autouse=True)
def fresh_rate_limit():
    password_reset._windows.clear()
    yield
    password_reset._windows.clear()


def _signup(client, email=EMAIL, password="password123"):
    response = client.post("/auth/signup", json=signup_body(email, password=password))
    assert response.status_code == 200, response.text
    return response.json()


def _forgot(client, email=EMAIL):
    return client.post("/auth/forgot-password", json={"email": email})


def _reset_emails(sent_emails):
    return [email for email in sent_emails if email["subject"] == password_reset.SUBJECT]


def _changed_emails(sent_emails):
    return [email for email in sent_emails if email["subject"] == password_reset.CHANGED_SUBJECT]


def _link_token(email) -> str:
    match = re.search(r"https://site\.example/reset-password\?token=(\S+)", email["body"])
    assert match, email["body"]
    return match.group(1)


def _request_link(client, sent_emails, email=EMAIL) -> str:
    assert _forgot(client, email).status_code == 204
    return _link_token(_reset_emails(sent_emails)[-1])


def _reset(client, token, password="newpassword456"):
    return client.post("/auth/reset-password", json={"token": token, "password": password})


def _login(client, email=EMAIL, password="password123"):
    return client.post("/auth/login", json={"email": email, "password": password})


def _me(client, token):
    return client.get("/auth/me", headers=auth(token))


def _set_user(engine, email=EMAIL, **fields):
    with Session(engine) as session:
        user = session.exec(select(User).where(User.email == email)).one()
        for name, value in fields.items():
            setattr(user, name, value)
        session.add(user)
        session.commit()


def _allow_resend(engine, email=EMAIL):
    _set_user(engine, email, password_reset_email_sent_at=datetime.now(timezone.utc) - timedelta(minutes=2))


def test_a_link_sets_a_new_password_and_logs_in(anon_client, sent_emails):
    _signup(anon_client)
    token = _request_link(anon_client, sent_emails)
    [email] = _reset_emails(sent_emails)
    assert email["to"] == EMAIL

    response = _reset(anon_client, token)
    assert response.status_code == 200, response.text
    assert response.json()["user"]["email"] == EMAIL
    assert _me(anon_client, response.json()["access_token"]).status_code == 200

    assert _login(anon_client).status_code == 401
    assert _login(anon_client, password="newpassword456").status_code == 200
    assert len(_changed_emails(sent_emails)) == 1


def test_a_link_works_once(anon_client, sent_emails):
    _signup(anon_client)
    token = _request_link(anon_client, sent_emails)
    assert _reset(anon_client, token).status_code == 200
    response = _reset(anon_client, token, password="thirdpassword789")
    assert response.status_code == 400
    assert "used already" in response.json()["detail"]


def test_using_a_newer_link_stops_older_ones(anon_client, sent_emails, engine):
    _signup(anon_client)
    older = _request_link(anon_client, sent_emails)
    _allow_resend(engine)
    newer = _request_link(anon_client, sent_emails)
    assert older != newer
    assert _reset(anon_client, newer).status_code == 200
    assert _reset(anon_client, older).status_code == 400


def test_changing_the_password_stops_outstanding_links(anon_client, sent_emails):
    signup = _signup(anon_client)
    token = _request_link(anon_client, sent_emails)
    response = anon_client.post(
        "/auth/change-password",
        json={"current_password": "password123", "new_password": "newpassword456"},
        headers=auth(signup["access_token"]),
    )
    assert response.status_code == 200, response.text
    assert _reset(anon_client, token).status_code == 400


def test_bad_expired_and_foreign_tokens_are_turned_away(anon_client, sent_emails, engine, verification_emails):
    _signup(anon_client)
    assert _reset(anon_client, "nonsense").status_code == 400

    with Session(engine) as session:
        user = session.exec(select(User).where(User.email == EMAIL)).one()
        good = {"reset": user.id, "email": user.email, "pw": password_reset._fingerprint(user.password_hash)}
        expired = jwt.encode({**good, "exp": time.time() - 1}, password_reset._KEY, algorithm=ALGORITHM)
        other_address = jwt.encode(
            {**good, "email": "someone@else.com", "exp": time.time() + 60}, password_reset._KEY, algorithm=ALGORITHM
        )
        wrong_key = jwt.encode({**good, "exp": time.time() + 60}, app_auth.SECRET_KEY, algorithm=ALGORITHM)
        verification = email_verification.verification_token(user)

    response = _reset(anon_client, expired)
    assert response.status_code == 400 and "expired" in response.json()["detail"]
    for token in (other_address, wrong_key, verification):
        assert _reset(anon_client, token).status_code == 400
    # A reset link can't log in either.
    token = _request_link(anon_client, sent_emails)
    assert _me(anon_client, token).status_code == 401
    assert _login(anon_client).status_code == 200


def test_the_new_password_follows_the_signup_rules(anon_client, sent_emails):
    _signup(anon_client)
    token = _request_link(anon_client, sent_emails)
    assert _reset(anon_client, token, password="short").status_code == 400
    assert _reset(anon_client, token, password="x" * 73).status_code == 400
    # The link still works after a rejected password.
    assert _reset(anon_client, token).status_code == 200


def test_unknown_addresses_get_the_same_answer_and_no_email(anon_client, sent_emails):
    response = _forgot(anon_client, "nobody@example.com")
    assert response.status_code == 204
    assert sent_emails == []


def test_the_address_is_normalized(anon_client, sent_emails):
    _signup(anon_client)
    assert _forgot(anon_client, "  Forgetful@Example.COM ").status_code == 204
    assert len(_reset_emails(sent_emails)) == 1
    assert _forgot(anon_client, "not-an-address").status_code == 400


def test_suspended_accounts_get_no_email(anon_client, sent_emails, engine):
    _signup(anon_client)
    _set_user(engine, suspended_at=datetime.now(timezone.utc))
    assert _forgot(anon_client).status_code == 204
    assert sent_emails == []


def test_a_link_stops_working_if_the_account_is_suspended(anon_client, sent_emails, engine):
    _signup(anon_client)
    token = _request_link(anon_client, sent_emails)
    _set_user(engine, suspended_at=datetime.now(timezone.utc))
    assert _reset(anon_client, token).status_code == 400


def test_at_most_one_email_a_minute_per_account(anon_client, sent_emails, engine):
    _signup(anon_client)
    assert _forgot(anon_client).status_code == 204
    assert _forgot(anon_client).status_code == 204
    assert len(_reset_emails(sent_emails)) == 1
    _allow_resend(engine)
    assert _forgot(anon_client).status_code == 204
    assert len(_reset_emails(sent_emails)) == 2


def test_requests_are_limited_per_ip(anon_client, sent_emails):
    for i in range(password_reset.RATE_LIMIT):
        assert _forgot(anon_client, f"nobody{i}@example.com").status_code == 204
    response = _forgot(anon_client, "one-more@example.com")
    assert response.status_code == 429


def test_a_failed_send_is_logged_and_can_be_retried(anon_client, sent_emails, monkeypatch, engine):
    _signup(anon_client)

    def broken(*args, **kwargs):
        raise RuntimeError("mail server down")

    real_send = password_reset.mailer.send_email
    monkeypatch.setattr(password_reset.mailer, "send_email", broken)
    assert _forgot(anon_client).status_code == 204
    monkeypatch.setattr(password_reset.mailer, "send_email", real_send)
    # The failed one didn't count against the minute.
    assert _forgot(anon_client).status_code == 204
    assert len(_reset_emails(sent_emails)) == 1


def test_resetting_confirms_an_unverified_address(anon_client, sent_emails, unverified):
    assert _signup(anon_client)["user"]["email_verified"] is False
    token = _request_link(anon_client, sent_emails)
    response = _reset(anon_client, token)
    assert response.json()["user"]["email_verified"] is True


def test_reset_logs_out_other_sessions(anon_client, sent_emails):
    signup = _signup(anon_client)
    other_session = _login(anon_client).json()["access_token"]
    response = _reset(anon_client, _request_link(anon_client, sent_emails))
    assert _me(anon_client, signup["access_token"]).status_code == 401
    assert _me(anon_client, other_session).status_code == 401
    assert _me(anon_client, response.json()["access_token"]).status_code == 200


def test_change_password_needs_the_current_one(anon_client, sent_emails):
    signup = _signup(anon_client)
    response = anon_client.post(
        "/auth/change-password",
        json={"current_password": "wrongpassword", "new_password": "newpassword456"},
        headers=auth(signup["access_token"]),
    )
    assert response.status_code == 403
    response = anon_client.post(
        "/auth/change-password",
        json={"current_password": "password123", "new_password": "short"},
        headers=auth(signup["access_token"]),
    )
    assert response.status_code == 400
    assert _login(anon_client).status_code == 200
    assert _changed_emails(sent_emails) == []
    assert anon_client.post(
        "/auth/change-password", json={"current_password": "password123", "new_password": "newpassword456"}
    ).status_code == 401


def test_change_password_logs_out_other_sessions_but_not_this_one(anon_client, sent_emails):
    signup = _signup(anon_client)
    other_session = _login(anon_client).json()["access_token"]
    response = anon_client.post(
        "/auth/change-password",
        json={"current_password": "password123", "new_password": "newpassword456"},
        headers=auth(signup["access_token"]),
    )
    assert response.status_code == 200, response.text
    assert _me(anon_client, signup["access_token"]).status_code == 401
    assert _me(anon_client, other_session).status_code == 401
    assert _me(anon_client, response.json()["access_token"]).status_code == 200
    assert _login(anon_client, password="newpassword456").status_code == 200
    [email] = _changed_emails(sent_emails)
    assert email["to"] == EMAIL


def test_tokens_without_an_issue_time_work_until_the_password_changes(anon_client, sent_emails, engine):
    signup = _signup(anon_client)
    old_style = jwt.encode(
        {"sub": signup["user"]["id"], "exp": time.time() + 60}, app_auth.SECRET_KEY, algorithm=ALGORITHM
    )
    assert _me(anon_client, old_style).status_code == 200
    _reset(anon_client, _request_link(anon_client, sent_emails))
    assert _me(anon_client, old_style).status_code == 401


def test_the_changed_email_ignores_the_notification_setting(anon_client, sent_emails, engine):
    _signup(anon_client)
    _set_user(engine, email_notifications=False)
    _reset(anon_client, _request_link(anon_client, sent_emails))
    assert len(_changed_emails(sent_emails)) == 1


def test_events_are_recorded(anon_client, sent_emails, engine):
    signup = _signup(anon_client)
    _forgot(anon_client, "nobody@example.com")
    response = _reset(anon_client, _request_link(anon_client, sent_emails))
    anon_client.post(
        "/auth/change-password",
        json={"current_password": "newpassword456", "new_password": "thirdpassword789"},
        headers=auth(response.json()["access_token"]),
    )
    with Session(engine) as session:
        names = [
            event.name for event in session.exec(select(Event).where(Event.user_id == signup["user"]["id"])).all()
        ]
        anonymous = session.exec(select(Event).where(Event.name == "password_reset_requested", Event.user_id == None)).all()  # noqa: E711
    assert names.count("password_reset_requested") == 1
    assert names.count("password_reset") == 1
    assert names.count("password_changed") == 1
    assert anonymous == []
