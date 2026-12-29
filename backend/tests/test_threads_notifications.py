"""Threads on feedback, notifications and the hourly email digest
(docs/design/qualitative-feedback.md, "Threads" and "Notifications")."""
from datetime import datetime, timedelta, timezone

import pytest
from sqlmodel import Session, select

from app.models import FeedbackReply, Notification, User
from app.notifications import EMAIL_INTERVAL, FEEDBACK_EMAIL_DELAY, send_due_emails
from app.user_emails import unsubscribe_token
from tests.helpers import auth, create_profile, signup, signup_body

ADMIN_EMAIL = "boss@example.com"


@pytest.fixture(autouse=True)
def admins(monkeypatch):
    monkeypatch.setenv("ADMIN_EMAILS", ADMIN_EMAIL)
    monkeypatch.setenv("SITE_URL", "https://site.example")


def _signup(client, email, **extra):
    return client.post("/auth/signup", json=signup_body(email, **extra)).json()["access_token"]


def _me(client, token):
    return client.get("/auth/me", headers=auth(token)).json()


@pytest.fixture
def pair(anon_client):
    """An owner with a profile, and a writer who gave feedback on it."""
    owner = _signup(anon_client, "owner@example.com")
    profile = create_profile(anon_client, token=owner, label="beach first")
    writer = _signup(anon_client, "writer@example.com")
    entry = anon_client.post(
        f"/profiles/{profile['id']}/feedback", json={"text": "Lead with the beach photo."}, headers=auth(writer)
    ).json()
    return {"owner": owner, "writer": writer, "profile": profile, "entry": entry}


def _reply(client, token, feedback_id, text="Thanks, will do!"):
    return client.post(f"/feedback/{feedback_id}/replies", json={"text": text}, headers=auth(token))


def _notifications(client, token):
    return client.get("/notifications", headers=auth(token)).json()


# ---- threads ----


def test_owner_and_writer_can_reply_and_see_the_thread(anon_client, pair):
    entry_id = pair["entry"]["id"]
    response = _reply(anon_client, pair["owner"], entry_id, "Which beach photo?")
    assert response.status_code == 201, response.text
    _reply(anon_client, pair["writer"], entry_id, "The one with the dog.")

    [received] = anon_client.get("/feedback/received", headers=auth(pair["owner"])).json()
    assert received["role"] == "owner" and received["profile_label"] == "beach first"
    assert [r["text"] for r in received["replies"]] == ["Which beach photo?", "The one with the dog."]
    assert [r["mine"] for r in received["replies"]] == [True, False]

    [given] = anon_client.get("/feedback/given", headers=auth(pair["writer"])).json()
    assert given["role"] == "writer" and given["profile_label"] is None
    assert given["owner_username"] == _me(anon_client, pair["owner"])["username"]
    assert given["card"]["id"] == pair["profile"]["id"]


def test_nobody_else_can_reply(anon_client, pair):
    stranger = _signup(anon_client, "stranger@example.com")
    assert _reply(anon_client, stranger, pair["entry"]["id"]).status_code == 404
    assert _reply(anon_client, pair["owner"], "nope").status_code == 404
    assert _reply(anon_client, pair["owner"], pair["entry"]["id"], "  ").status_code == 400


def test_replies_cant_be_edited_but_their_author_can_delete_them(anon_client, session, pair):
    thread = _reply(anon_client, pair["owner"], pair["entry"]["id"]).json()
    reply_id = thread["replies"][0]["id"]
    assert anon_client.delete(f"/replies/{reply_id}", headers=auth(pair["writer"])).status_code == 404
    assert anon_client.delete(f"/replies/{reply_id}", headers=auth(pair["owner"])).status_code == 204
    assert session.get(FeedbackReply, reply_id) is None
    # Its notification goes with it.
    assert _notifications(anon_client, pair["writer"])["notifications"] == []


def test_deleting_feedback_deletes_its_thread(anon_client, session, pair):
    _reply(anon_client, pair["owner"], pair["entry"]["id"])
    anon_client.delete(f"/feedback/{pair['entry']['id']}", headers=auth(pair["writer"]))
    assert session.exec(select(FeedbackReply)).all() == []
    assert _notifications(anon_client, pair["owner"])["notifications"] == []


def test_threads_are_ordered_by_latest_activity(anon_client, pair):
    other_profile = create_profile(anon_client, token=pair["owner"])
    newer = anon_client.post(
        f"/profiles/{other_profile['id']}/feedback", json={"text": "Newer"}, headers=auth(pair["writer"])
    ).json()
    given = anon_client.get("/feedback/given", headers=auth(pair["writer"])).json()
    assert [t["entry"]["id"] for t in given] == [newer["id"], pair["entry"]["id"]]
    _reply(anon_client, pair["owner"], pair["entry"]["id"])
    given = anon_client.get("/feedback/given", headers=auth(pair["writer"])).json()
    assert [t["entry"]["id"] for t in given] == [pair["entry"]["id"], newer["id"]]


def test_a_reply_can_be_reported_by_the_other_person(anon_client, pair, sent_emails):
    admin = _signup(anon_client, ADMIN_EMAIL)
    reply_id = _reply(anon_client, pair["writer"], pair["entry"]["id"], "You're ugly anyway").json()["replies"][0]["id"]

    def report(token):
        body = {"target_type": "reply", "target_id": reply_id, "text": "Abusive"}
        return anon_client.post("/reports", json=body, headers=auth(token))

    assert report(pair["writer"]).status_code == 404  # their own
    assert report(_signup(anon_client, "nosy@example.com")).status_code == 404
    assert report(pair["owner"]).status_code == 204
    [shown] = anon_client.get("/admin/reports", headers=auth(admin)).json()
    assert shown["feedback_text"] == "You're ugly anyway"
    assert shown["card"]["id"] == pair["profile"]["id"]


def test_a_suspended_persons_replies_are_hidden_and_they_cant_be_replied_to(anon_client, session, pair):
    _reply(anon_client, pair["owner"], pair["entry"]["id"], "Hi")
    owner = session.get(User, _me(anon_client, pair["owner"])["id"])
    owner.suspended_at = datetime.now(timezone.utc)
    session.add(owner)
    session.commit()
    assert anon_client.get("/feedback/given", headers=auth(pair["writer"])).json() == []
    assert _reply(anon_client, pair["writer"], pair["entry"]["id"]).status_code == 404


# ---- notifications ----


def test_new_feedback_edits_and_replies_notify_the_other_person(anon_client, pair):
    owner_view = _notifications(anon_client, pair["owner"])
    assert owner_view["unread"] == 1 and owner_view["unread_feedback"] == 1
    [first] = owner_view["notifications"]
    writer_name = _me(anon_client, pair["writer"])["username"]
    assert first["text"] == f'{writer_name} gave feedback on your profile "beach first"'
    assert first["link"] == f"/feedback?thread={pair['entry']['id']}"

    # An edit while that's still unread just moves it up.
    anon_client.patch(f"/feedback/{pair['entry']['id']}", json={"text": "Edited"}, headers=auth(pair["writer"]))
    assert _notifications(anon_client, pair["owner"])["unread"] == 1

    _reply(anon_client, pair["owner"], pair["entry"]["id"])
    [reply] = _notifications(anon_client, pair["writer"])["notifications"]
    assert reply["text"] == f"{_me(anon_client, pair['owner'])['username']} replied about your feedback"

    [thread] = anon_client.get("/feedback/given", headers=auth(pair["writer"])).json()
    assert thread["unread"] is True


def test_marking_read(anon_client, pair):
    other = create_profile(anon_client, token=pair["owner"])
    anon_client.post(f"/profiles/{other['id']}/feedback", json={"text": "x"}, headers=auth(pair["writer"]))
    assert _notifications(anon_client, pair["owner"])["unread"] == 2

    read = anon_client.post(
        "/notifications/read", json={"feedback_ids": [pair["entry"]["id"]]}, headers=auth(pair["owner"])
    )
    assert read.status_code == 204
    assert _notifications(anon_client, pair["owner"])["unread"] == 1
    anon_client.post("/notifications/read", json={"all": True}, headers=auth(pair["owner"]))
    assert _notifications(anon_client, pair["owner"])["unread"] == 0
    # Someone else's can't be touched.
    anon_client.post("/notifications/read", json={"all": True}, headers=auth(pair["writer"]))


def test_moderation_outcomes_are_notifications_too(anon_client, pair):
    admin = _signup(anon_client, ADMIN_EMAIL)
    anon_client.post(
        "/reports",
        json={"target_type": "feedback", "target_id": pair["entry"]["id"], "text": "Rude"},
        headers=auth(pair["owner"]),
    )
    [report] = anon_client.get("/admin/reports", headers=auth(admin)).json()
    anon_client.post(
        f"/admin/reports/{report['id']}/resolve",
        json={"action": "warn", "message": "Keep it kind."},
        headers=auth(admin),
    )
    warned = _notifications(anon_client, pair["writer"])["notifications"]
    assert warned[0]["kind"] == "warning" and "Keep it kind." in warned[0]["text"]
    told = _notifications(anon_client, pair["owner"])["notifications"]
    assert told[0]["kind"] == "report_warned" and "warned the account" in told[0]["text"]


# ---- the email digest ----


def _digests(sent_emails, to):
    return [e for e in sent_emails if e["to"] == to and "Report" not in e["subject"]]


def test_new_feedback_is_emailed_after_a_short_wait_then_at_most_hourly(anon_client, engine, pair, sent_emails):
    # Not at once: its writer can still take it back.
    assert _digests(sent_emails, "owner@example.com") == []
    with Session(engine) as session:
        assert send_due_emails(session, datetime.now(timezone.utc) + timedelta(seconds=30)) == 0
        assert send_due_emails(session, datetime.now(timezone.utc) + FEEDBACK_EMAIL_DELAY) == 1
    [first] = _digests(sent_emails, "owner@example.com")
    assert "gave feedback" in first["subject"]
    assert "> Lead with the beach photo." in first["body"]
    assert "https://site.example/feedback" in first["body"]
    assert "https://site.example/unsubscribe?token=" in first["body"]

    # More within the hour wait.
    writer2 = _signup(anon_client, "second@example.com")
    anon_client.post(f"/profiles/{pair['profile']['id']}/feedback", json={"text": "Smile!"}, headers=auth(writer2))
    _reply(anon_client, pair["writer"], pair["entry"]["id"], "Also, crop the group shot.")
    assert len(_digests(sent_emails, "owner@example.com")) == 1

    # An hour after that one, the sweep sends both in one email.
    with Session(engine) as session:
        assert send_due_emails(session, datetime.now(timezone.utc) + FEEDBACK_EMAIL_DELAY + EMAIL_INTERVAL) == 1
    second = _digests(sent_emails, "owner@example.com")[1]
    assert "2 new things" in second["subject"]
    assert "> Smile!" in second["body"] and "> Also, crop the group shot." in second["body"]
    # Nothing's left to send.
    with Session(engine) as session:
        assert send_due_emails(session, datetime.now(timezone.utc) + 3 * EMAIL_INTERVAL) == 0


def test_a_reply_is_emailed_at_once(anon_client, pair, sent_emails):
    _reply(anon_client, pair["owner"], pair["entry"]["id"])
    [email] = _digests(sent_emails, "writer@example.com")
    assert "replied" in email["subject"]


def test_feedback_taken_back_in_time_is_never_emailed(anon_client, engine, pair, sent_emails):
    response = anon_client.delete(f"/feedback/{pair['entry']['id']}", headers=auth(pair["writer"]))
    assert response.status_code == 204
    assert _notifications(anon_client, pair["owner"])["unread"] == 0
    with Session(engine) as session:
        assert send_due_emails(session, datetime.now(timezone.utc) + 2 * EMAIL_INTERVAL) == 0
    assert _digests(sent_emails, "owner@example.com") == []


def test_read_notifications_and_edits_arent_emailed(anon_client, engine, pair, sent_emails):
    with Session(engine) as session:
        owner = session.exec(select(User).where(User.email == "owner@example.com")).one()
        owner.last_notification_email_at = datetime.now(timezone.utc)
        session.add(owner)
        session.commit()
    writer2 = _signup(anon_client, "second@example.com")
    profile_id = pair["profile"]["id"]
    anon_client.post(f"/profiles/{profile_id}/feedback", json={"text": "Seen in the app"}, headers=auth(writer2))
    anon_client.post("/notifications/read", json={"all": True}, headers=auth(pair["owner"]))
    anon_client.patch(f"/feedback/{pair['entry']['id']}", json={"text": "Edited"}, headers=auth(pair["writer"]))
    before = len(_digests(sent_emails, "owner@example.com"))
    with Session(engine) as session:
        assert send_due_emails(session, datetime.now(timezone.utc) + 2 * EMAIL_INTERVAL) == 0
    assert len(_digests(sent_emails, "owner@example.com")) == before


def test_no_emails_when_turned_off(anon_client, sent_emails):
    owner = signup(anon_client, "quiet@example.com", email_notifications=False)["access_token"]
    profile = create_profile(anon_client, token=owner)
    writer = _signup(anon_client, "w@example.com")
    anon_client.post(f"/profiles/{profile['id']}/feedback", json={"text": "Hi"}, headers=auth(writer))
    assert _digests(sent_emails, "quiet@example.com") == []
    assert _notifications(anon_client, owner)["unread"] == 1  # still in the app


def test_unsubscribe_link_turns_emails_off(anon_client, session):
    token = _signup(anon_client, "sub@example.com")
    user_id = _me(anon_client, token)["id"]
    response = anon_client.post("/notifications/unsubscribe", json={"token": unsubscribe_token(user_id)})
    assert response.status_code == 200
    assert _me(anon_client, token)["email_notifications"] is False
    assert anon_client.post("/notifications/unsubscribe", json={"token": "junk"}).status_code == 400
    # It can't be used to log in.
    assert anon_client.get("/auth/me", headers=auth(unsubscribe_token(user_id))).status_code == 401


def test_account_deletion_removes_reply_text_and_their_notifications(anon_client, session, pair):
    _reply(anon_client, pair["writer"], pair["entry"]["id"], "One more thing")
    anon_client.request("DELETE", "/auth/me", json={"password": "password123"}, headers=auth(pair["owner"]))
    owner_id = session.exec(select(User).where(User.username.is_(None))).first().id
    assert session.exec(select(Notification).where(Notification.user_id == owner_id)).all() == []
    session.expire_all()
    # The owner's profile went, and the thread with it.
    assert session.exec(select(FeedbackReply)).all() == []


def test_a_deleted_authors_replies_stay_without_their_text(anon_client, pair):
    _reply(anon_client, pair["owner"], pair["entry"]["id"], "Thanks")
    _reply(anon_client, pair["writer"], pair["entry"]["id"], "Anytime")
    anon_client.request("DELETE", "/auth/me", json={"password": "password123"}, headers=auth(pair["writer"]))
    [thread] = anon_client.get("/feedback/received", headers=auth(pair["owner"])).json()
    assert thread["entry"]["text"] is None
    assert [(r["text"], r["author_username"]) for r in thread["replies"]] == [
        ("Thanks", _me(anon_client, pair["owner"])["username"]),
        (None, None),
    ]
