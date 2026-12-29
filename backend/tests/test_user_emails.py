"""The footer on every email to a user, and the List-Unsubscribe header on
feedback emails (app.user_emails)."""
import re
from datetime import datetime, timezone

import pytest
from sqlmodel import Session, select

from app import email_verification, password_reset
from app.models import Event, User
from app.notifications import FEEDBACK_EMAIL_DELAY, send_due_emails
from app.user_emails import unsubscribe_token, user_for_unsubscribe
from tests.helpers import auth, create_profile, signup_body

MANAGE = "Manage your emails: https://site.example/account#emails"


@pytest.fixture(autouse=True)
def site(monkeypatch):
    monkeypatch.setenv("SITE_URL", "https://site.example")
    monkeypatch.delenv("API_PUBLIC_URL", raising=False)


@pytest.fixture(autouse=True)
def fresh_rate_limit():
    password_reset._windows.clear()
    yield
    password_reset._windows.clear()


def _sweep_after_the_delay(engine) -> None:
    """New feedback is emailed once it's FEEDBACK_EMAIL_DELAY old."""
    with Session(engine) as session:
        send_due_emails(session, datetime.now(timezone.utc) + FEEDBACK_EMAIL_DELAY)


def _signup(client, email, **extra) -> str:
    response = client.post("/auth/signup", json=signup_body(email, **extra))
    assert response.status_code == 200, response.text
    return response.json()["access_token"]


def _user_id(client, token) -> str:
    return client.get("/auth/me", headers=auth(token)).json()["id"]


def _assert_footer(email, user_id):
    """Ends with the footer, whose unsubscribe link is this user's."""
    body = email["body"]
    assert "\n-- \n" in body, body
    footer = body.split("\n-- \n")[-1]
    assert MANAGE in footer
    match = re.search(r"Stop feedback emails: https://site\.example/unsubscribe\?token=(\S+)$", footer)
    assert match, footer
    assert user_for_unsubscribe(match.group(1)) == user_id


def test_account_emails_end_with_the_footer(anon_client, unverified, verification_emails, sent_emails):
    token = _signup(anon_client, "new@example.com")
    user_id = _user_id(anon_client, token)
    [verify] = verification_emails
    assert verify["subject"] == email_verification.SUBJECT
    _assert_footer(verify, user_id)

    assert anon_client.post("/auth/forgot-password", json={"email": "new@example.com"}).status_code == 204
    response = anon_client.post(
        "/auth/change-password",
        json={"current_password": "password123", "new_password": "newpassword456"},
        headers=auth(token),
    )
    assert response.status_code == 200, response.text
    by_subject = {email["subject"]: email for email in sent_emails}
    for subject in (password_reset.SUBJECT, password_reset.CHANGED_SUBJECT):
        _assert_footer(by_subject[subject], user_id)
        # Only feedback emails can be turned off, so only they get the header.
        assert by_subject[subject]["headers"] is None


def test_feedback_emails_carry_the_footer_and_the_one_click_header(anon_client, engine, sent_emails):
    owner = _signup(anon_client, "owner@example.com")
    profile = create_profile(anon_client, token=owner)
    writer = _signup(anon_client, "writer@example.com")
    anon_client.post(f"/profiles/{profile['id']}/feedback", json={"text": "Nice."}, headers=auth(writer))
    _sweep_after_the_delay(engine)

    [digest] = [e for e in sent_emails if e["to"] == "owner@example.com"]
    owner_id = _user_id(anon_client, owner)
    _assert_footer(digest, owner_id)
    # The footer replaces the digest's own unsubscribe lines.
    assert digest["body"].count("/unsubscribe?token=") == 1
    assert digest["headers"] == {
        "List-Unsubscribe": "<https://site.example/api/notifications/unsubscribe/one-click"
        f"?token={unsubscribe_token(owner_id)}>",
        "List-Unsubscribe-Post": "List-Unsubscribe=One-Click",
    }


def test_the_api_address_can_be_set_apart_from_the_site(anon_client, engine, sent_emails, monkeypatch):
    monkeypatch.setenv("API_PUBLIC_URL", "http://localhost:8000/")
    owner = _signup(anon_client, "owner@example.com")
    profile = create_profile(anon_client, token=owner)
    writer = _signup(anon_client, "writer@example.com")
    anon_client.post(f"/profiles/{profile['id']}/feedback", json={"text": "Nice."}, headers=auth(writer))
    _sweep_after_the_delay(engine)
    [digest] = [e for e in sent_emails if e["to"] == "owner@example.com"]
    assert digest["headers"]["List-Unsubscribe"].startswith("<http://localhost:8000/notifications/unsubscribe/")


def test_one_click_unsubscribe_needs_no_login_and_ignores_the_form(anon_client, session):
    token = _signup(anon_client, "sub@example.com")
    user_id = _user_id(anon_client, token)
    response = anon_client.post(
        "/notifications/unsubscribe/one-click",
        params={"token": unsubscribe_token(user_id)},
        data={"List-Unsubscribe": "One-Click"},
    )
    assert response.status_code == 204, response.text
    assert session.get(User, user_id).email_notifications is False
    [changed] = session.exec(
        select(Event).where(Event.name == "email_notifications_changed", Event.user_id == user_id)
    ).all()
    assert changed.properties["via"] == "list_unsubscribe"

    # Again is fine, and records nothing more.
    response = anon_client.post("/notifications/unsubscribe/one-click", params={"token": unsubscribe_token(user_id)})
    assert response.status_code == 204
    bad = anon_client.post("/notifications/unsubscribe/one-click", params={"token": "junk"})
    assert bad.status_code == 400
