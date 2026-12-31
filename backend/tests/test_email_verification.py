"""Confirming an email address (app.email_verification)."""
import re
import time
from datetime import datetime, timedelta, timezone

import jwt
import pytest
from sqlmodel import Session, select

from app import email_verification
from app.auth import ALGORITHM
from app.models import User
from app.notifications import EMAIL_INTERVAL, send_due_emails
from tests.helpers import auth, create_draft, create_profile, fresh_token, signup_body


@pytest.fixture(autouse=True)
def site(monkeypatch):
    monkeypatch.setenv("SITE_URL", "https://site.example")


def _signup(client, email, **extra):
    response = client.post("/auth/signup", json=signup_body(email, **extra))
    assert response.status_code == 200, response.text
    return response.json()


def _link_token(email) -> str:
    match = re.search(r"https://site\.example/verify-email\?token=(\S+)", email["body"])
    assert match, email["body"]
    return match.group(1)


def _verify(client, token):
    return client.post("/auth/verify-email", json={"token": token})


def _me(client, token):
    return client.get("/auth/me", headers=auth(token)).json()


def _set_user(engine, email, **fields):
    with Session(engine) as session:
        user = session.exec(select(User).where(User.email == email)).one()
        for name, value in fields.items():
            setattr(user, name, value)
        session.add(user)
        session.commit()


def test_signup_emails_a_link_that_confirms_the_address(anon_client, unverified, verification_emails, sent_emails):
    signup = _signup(anon_client, "new@example.com")
    assert signup["user"]["email_verified"] is False
    [email] = verification_emails
    assert email["to"] == "new@example.com"
    assert sent_emails == []

    response = _verify(anon_client, _link_token(email))
    assert response.status_code == 200, response.text
    assert response.json()["email_verified"] is True
    assert _me(anon_client, signup["access_token"])["email_verified"] is True
    # Opening it again is fine.
    assert _verify(anon_client, _link_token(email)).status_code == 200


def test_the_link_cant_be_used_to_log_in(anon_client, unverified, verification_emails):
    _signup(anon_client, "new@example.com")
    response = anon_client.get("/auth/me", headers=auth(_link_token(verification_emails[0])))
    assert response.status_code == 401


def test_bad_and_expired_links_are_turned_away(anon_client, unverified, verification_emails, engine):
    _signup(anon_client, "new@example.com")
    assert _verify(anon_client, "nonsense").status_code == 400

    with Session(engine) as session:
        user = session.exec(select(User).where(User.email == "new@example.com")).one()
        expired = jwt.encode(
            {"verify": user.id, "email": user.email, "exp": time.time() - 1},
            email_verification._KEY,
            algorithm=ALGORITHM,
        )
        other_address = jwt.encode(
            {"verify": user.id, "email": "someone@else.com", "exp": time.time() + 60},
            email_verification._KEY,
            algorithm=ALGORITHM,
        )
    response = _verify(anon_client, expired)
    assert response.status_code == 400 and "expired" in response.json()["detail"]
    assert _verify(anon_client, other_address).status_code == 400


def test_resending_is_rate_limited(anon_client, unverified, verification_emails, engine):
    token = _signup(anon_client, "new@example.com")["access_token"]
    assert anon_client.post("/auth/resend-verification", headers=auth(token)).status_code == 429

    _set_user(engine, "new@example.com", verification_email_sent_at=datetime.now(timezone.utc) - timedelta(minutes=2))
    assert anon_client.post("/auth/resend-verification", headers=auth(token)).status_code == 204
    assert len(verification_emails) == 2
    # Both links work.
    assert _verify(anon_client, _link_token(verification_emails[0])).status_code == 200

    response = anon_client.post("/auth/resend-verification", headers=auth(token))
    assert response.status_code == 400


def test_unconfirmed_accounts_votes_are_held_until_confirmed(anon_client, auto_verify, verification_emails):
    owner = fresh_token(anon_client)
    winner = create_profile(anon_client, token=owner)
    loser = create_profile(anon_client)
    auto_verify["on"] = False
    guest = {"X-Guest-Token": "a" * 32}
    voter = anon_client.post("/auth/signup", json=signup_body("voter@example.com"), headers=guest).json()
    headers = {**auth(voter["access_token"]), **guest}

    # Without a guest token there's nowhere to hold the vote.
    assert anon_client.get("/comparisons/next", headers=auth(voter["access_token"])).status_code == 400
    assert anon_client.get("/comparisons/next", headers=headers).json()["held_votes"] == 0
    vote = {"winner_id": winner["id"], "loser_id": loser["id"]}
    response = anon_client.post("/comparisons", json=vote, headers=headers)
    assert response.status_code == 200
    assert response.json() == {"held": True, "held_votes": 1}
    assert anon_client.get(f"/profiles/{winner['id']}", headers=auth(owner)).json()["games_played"] == 0

    confirmed = _verify(anon_client, _link_token(verification_emails[-1])).json()
    assert confirmed["held_votes"] == {"applied": 1, "dropped": 0, "in_review": 0}
    assert confirmed["votes_cast"] == 1
    assert anon_client.get(f"/profiles/{winner['id']}").json()["games_played"] == 1
    # The applied vote counts as compared: there's no pair left.
    response = anon_client.get("/comparisons/next", headers=headers)
    assert response.status_code == 404
    assert "already compared" in response.json()["detail"]


def test_unconfirmed_accounts_can_prepare_but_not_submit_a_profile(anon_client, unverified, verification_emails):
    token = _signup(anon_client, "new@example.com")["access_token"]
    draft = create_draft(anon_client, token)
    response = anon_client.post(f"/profiles/{draft['id']}/submit", headers=auth(token))
    assert response.status_code == 403
    assert "new@example.com" in response.json()["detail"]

    _verify(anon_client, _link_token(verification_emails[0]))
    assert anon_client.post(f"/profiles/{draft['id']}/submit", headers=auth(token)).status_code == 200


def test_unconfirmed_accounts_cant_give_feedback_or_reply(anon_client, auto_verify, engine):
    owner = _signup(anon_client, "owner@example.com")["access_token"]
    profile = create_profile(anon_client, token=owner)
    writer = _signup(anon_client, "writer@example.com")["access_token"]
    entry = anon_client.post(
        f"/profiles/{profile['id']}/feedback", json={"text": "Nice"}, headers=auth(writer)
    ).json()

    auto_verify["on"] = False
    stranger = _signup(anon_client, "stranger@example.com")["access_token"]
    response = anon_client.post(f"/profiles/{profile['id']}/feedback", json={"text": "Hi"}, headers=auth(stranger))
    assert response.status_code == 403

    _set_user(engine, "owner@example.com", email_verified_at=None)
    response = anon_client.post(f"/feedback/{entry['id']}/replies", json={"text": "Thanks"}, headers=auth(owner))
    assert response.status_code == 403
    # Reading their threads still works.
    assert anon_client.get("/feedback/received", headers=auth(owner)).status_code == 200


def test_notification_emails_wait_for_a_confirmed_address(anon_client, auto_verify, engine, sent_emails):
    auto_verify["on"] = False
    owner = _signup(anon_client, "owner@example.com")["access_token"]
    auto_verify["on"] = True
    draft = create_draft(anon_client, owner)
    _set_user(engine, "owner@example.com", email_verified_at=datetime.now(timezone.utc))
    anon_client.post(f"/profiles/{draft['id']}/submit", headers=auth(owner))
    _set_user(engine, "owner@example.com", email_verified_at=None)

    writer = _signup(anon_client, "writer@example.com")["access_token"]
    anon_client.post(f"/profiles/{draft['id']}/feedback", json={"text": "Nice"}, headers=auth(writer))
    assert [e for e in sent_emails if e["to"] == "owner@example.com"] == []

    # Once they confirm, what was waiting goes out.
    _set_user(engine, "owner@example.com", email_verified_at=datetime.now(timezone.utc))
    with Session(engine) as session:
        assert send_due_emails(session, datetime.now(timezone.utc) + EMAIL_INTERVAL) == 1
    [digest] = [e for e in sent_emails if e["to"] == "owner@example.com"]
    assert "> Nice" in digest["body"]


def test_auto_verify_confirms_new_accounts_on_localhost_without_an_email(
    anon_client, unverified, verification_emails, monkeypatch
):
    monkeypatch.setenv("SITE_URL", "http://localhost:5173")
    monkeypatch.setenv("AUTO_VERIFY_EMAILS", "on")
    signup = _signup(anon_client, "new@example.com")
    assert signup["user"]["email_verified"] is True
    assert verification_emails == []


def test_auto_verify_confirms_older_accounts_when_they_log_in(anon_client, unverified, verification_emails, monkeypatch):
    monkeypatch.setenv("SITE_URL", "http://localhost:5173")
    _signup(anon_client, "new@example.com")
    assert len(verification_emails) == 1

    monkeypatch.setenv("AUTO_VERIFY_EMAILS", "on")
    login = anon_client.post("/auth/login", json={"email": "new@example.com", "password": signup_body("x")["password"]})
    assert login.status_code == 200, login.text
    assert login.json()["user"]["email_verified"] is True
    assert _me(anon_client, login.json()["access_token"])["email_verified"] is True


def test_auto_verify_is_ignored_off_localhost(anon_client, unverified, verification_emails, monkeypatch):
    # SITE_URL is https://site.example (the site fixture).
    monkeypatch.setenv("AUTO_VERIFY_EMAILS", "on")
    signup = _signup(anon_client, "new@example.com")
    assert signup["user"]["email_verified"] is False
    assert len(verification_emails) == 1
