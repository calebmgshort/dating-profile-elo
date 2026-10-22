from sqlmodel import select

from app import mailer
from app.models import Feedback
from app.routers.feedback import RATE_LIMIT
from tests.helpers import auth, signup_body

MESSAGE = "The vote button is hard to find on mobile."


def _send(client, **fields):
    return client.post("/feedback", json={"message": MESSAGE, **fields})


def test_logged_in_feedback_is_saved_and_emailed(client, session, sent_emails):
    response = _send(client, page="/compare")
    assert response.status_code == 204

    feedback = session.exec(select(Feedback)).one()
    assert feedback.user_id is not None
    assert feedback.message == MESSAGE
    assert feedback.page == "/compare"
    assert feedback.emailed_at is not None

    [email] = sent_emails
    assert email["to"] == "owner@example.com"
    assert email["reply_to"] == "test@example.com"
    assert email["subject"] == "[Profile Ranking] Feedback from test@example.com"
    assert MESSAGE in email["body"]
    assert "/compare" in email["body"]


def test_anonymous_feedback_replies_to_contact_email(anon_client, session, sent_emails):
    assert _send(anon_client, contact_email=" Visitor@Example.com ").status_code == 204

    feedback = session.exec(select(Feedback)).one()
    assert feedback.user_id is None
    assert feedback.contact_email == "visitor@example.com"
    assert sent_emails[0]["reply_to"] == "visitor@example.com"


def test_anonymous_feedback_without_email(anon_client, sent_emails):
    assert _send(anon_client).status_code == 204
    assert sent_emails[0]["reply_to"] is None
    assert "anonymous visitor" in sent_emails[0]["subject"]


def test_logged_in_users_contact_email_is_ignored(client, session):
    _send(client, contact_email="someone-else@example.com")
    assert session.exec(select(Feedback)).one().contact_email is None


def test_invalid_contact_email_is_rejected(anon_client):
    assert _send(anon_client, contact_email="not-an-email").status_code == 400


def test_message_length_is_checked(anon_client, session):
    assert _send(anon_client, message="   too short   ").status_code == 400
    assert _send(anon_client, message="x" * 5001).status_code == 400
    assert session.exec(select(Feedback)).all() == []


def test_honeypot_saves_nothing(anon_client, session, sent_emails):
    assert _send(anon_client, website="http://spam.example").status_code == 204
    assert session.exec(select(Feedback)).all() == []
    assert sent_emails == []


def test_rate_limited_per_user(client):
    for _ in range(RATE_LIMIT):
        assert _send(client).status_code == 204
    assert _send(client).status_code == 429


def test_rate_limited_per_ip_when_logged_out(anon_client):
    for _ in range(RATE_LIMIT):
        assert _send(anon_client).status_code == 204
    assert _send(anon_client).status_code == 429


def test_failed_email_keeps_the_feedback(anon_client, session, monkeypatch):
    def broken_mailer(*args, **kwargs):
        raise OSError("mail server down")

    monkeypatch.setattr(mailer, "send_email", broken_mailer)
    assert _send(anon_client).status_code == 204

    feedback = session.exec(select(Feedback)).one()
    assert feedback.message == MESSAGE
    assert feedback.emailed_at is None


def test_account_deletion_unlinks_feedback(anon_client, session):
    token = anon_client.post("/auth/signup", json=signup_body("leaver@example.com")).json()["access_token"]
    anon_client.post("/feedback", json={"message": MESSAGE}, headers=auth(token))

    anon_client.request("DELETE", "/auth/me", json={"password": "password123"}, headers=auth(token))

    feedback = session.exec(select(Feedback)).one()
    assert feedback.message == MESSAGE
    assert feedback.user_id is None
    assert feedback.ip is None
    assert feedback.user_agent is None
