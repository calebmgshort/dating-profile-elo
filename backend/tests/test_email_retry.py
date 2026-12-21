"""The daily retry of emails to the admins that didn't go out
(app.email_retry), and where unsent ones are shown."""
from datetime import datetime, timedelta, timezone

import pytest
from sqlmodel import select

from app import mailer
from app.email_retry import retry_failed_emails, unsent_counts
from app.models import ContactMessage, Report
from app.reports import build_report, local_today, week_containing
from tests.helpers import auth, create_profile, fresh_token, signup_body

ADMIN_EMAIL = "boss@example.com"
OWNER_EMAIL = "owner@example.com"  # CONTACT_EMAIL_TO, from conftest
MESSAGE = "The vote button is hard to find on mobile."


@pytest.fixture(autouse=True)
def admins(monkeypatch):
    monkeypatch.setenv("ADMIN_EMAILS", f"{ADMIN_EMAIL}, second@example.com")


@pytest.fixture(name="mail_down")
def mail_down_fixture(monkeypatch, sent_emails):
    """Addresses in this set can't be emailed; "*" means none can."""
    down: set[str] = set()
    working = mailer.send_email

    def send(to, subject, body, reply_to=None):
        if "*" in down or to in down:
            raise OSError("mail server down")
        working(to, subject, body, reply_to=reply_to)

    monkeypatch.setattr(mailer, "send_email", send)
    return down


def _contact(client):
    assert client.post("/contact", json={"message": MESSAGE}).status_code == 204


def _report(client):
    owner = fresh_token(client)
    profile = create_profile(client, token=owner)
    response = client.post(
        "/reports",
        json={"target_type": "profile", "target_id": profile["id"], "text": "Not a real person"},
        headers=auth(fresh_token(client)),
    )
    assert response.status_code == 204


def _age(session, model, by: timedelta):
    """Move every row's created_at back by `by`, as if saved that long ago."""
    for row in session.exec(select(model)).all():
        row.created_at = datetime.now(timezone.utc) - by
        session.add(row)
    session.commit()


def _retry(session):
    return retry_failed_emails(session, datetime.now(timezone.utc))


def test_a_contact_message_that_failed_is_sent_by_the_retry(anon_client, session, sent_emails, mail_down):
    mail_down.add("*")
    _contact(anon_client)
    row = session.exec(select(ContactMessage)).one()
    assert (row.emailed_at, row.email_attempts) == (None, 1)

    mail_down.clear()
    _age(session, ContactMessage, timedelta(hours=1))
    sent, failed = _retry(session)

    assert (sent.contact_messages, failed.total) == (1, 0)
    session.refresh(row)
    assert row.emailed_at is not None
    [email] = sent_emails
    assert email["to"] == OWNER_EMAIL and MESSAGE in email["body"]


def test_a_message_lost_before_its_first_send_is_retried(anon_client, session, sent_emails, monkeypatch):
    """The server restarted between saving it and emailing it."""
    monkeypatch.setattr("app.routers.contact._email_contact_message", lambda *args: None)
    _contact(anon_client)
    row = session.exec(select(ContactMessage)).one()
    assert (row.emailed_at, row.email_attempts) == (None, 0)

    _age(session, ContactMessage, timedelta(hours=1))
    _retry(session)

    session.refresh(row)
    assert row.emailed_at is not None
    assert [e["to"] for e in sent_emails] == [OWNER_EMAIL]


def test_a_report_alert_that_failed_is_sent_to_every_admin_by_the_retry(
    anon_client, session, sent_emails, mail_down
):
    mail_down.add("*")
    _report(anon_client)
    report = session.exec(select(Report)).one()
    assert (report.emailed_at, report.email_attempts) == (None, 1)

    mail_down.clear()
    _age(session, Report, timedelta(days=2))
    sent, _ = _retry(session)

    assert sent.report_alerts == 1
    session.refresh(report)
    assert report.emailed_at is not None
    assert sorted(e["to"] for e in sent_emails) == [ADMIN_EMAIL, "second@example.com"]


def test_an_alert_that_reached_one_admin_is_not_retried(anon_client, session, sent_emails, mail_down):
    mail_down.add("second@example.com")
    _report(anon_client)
    report = session.exec(select(Report)).one()
    assert report.emailed_at is not None

    _age(session, Report, timedelta(hours=1))
    sent_emails.clear()
    _retry(session)
    assert sent_emails == []


def test_failures_are_counted_and_only_admins_are_ever_emailed(anon_client, session, sent_emails, mail_down):
    mail_down.add("*")
    _contact(anon_client)
    _report(anon_client)
    _age(session, ContactMessage, timedelta(hours=1))
    _age(session, Report, timedelta(hours=1))

    for _ in range(2):
        sent, failed = _retry(session)
        assert (sent.total, failed.contact_messages, failed.report_alerts) == (0, 1, 1)

    assert session.exec(select(ContactMessage)).one().email_attempts == 3
    assert session.exec(select(Report)).one().email_attempts == 3

    mail_down.clear()
    sent_emails.clear()
    _retry(session)
    assert {e["to"] for e in sent_emails} == {OWNER_EMAIL, ADMIN_EMAIL, "second@example.com"}


@pytest.mark.parametrize("age", [timedelta(days=8), timedelta(minutes=2)])
def test_only_unsent_emails_from_ten_minutes_to_a_week_old_are_retried(
    anon_client, session, sent_emails, mail_down, age
):
    """Older ones are given up on; newer ones may still be on their first send."""
    mail_down.add("*")
    _contact(anon_client)
    _age(session, ContactMessage, age)

    mail_down.clear()
    sent, failed = _retry(session)

    assert (sent.total, failed.total) == (0, 0)
    assert session.exec(select(ContactMessage)).one().emailed_at is None
    assert sent_emails == []


def test_unsent_counts(anon_client, session, mail_down):
    mail_down.add("*")
    _contact(anon_client)
    _contact(anon_client)
    _report(anon_client)
    now = datetime.now(timezone.utc)

    counts = unsent_counts(session, now - timedelta(days=1), now + timedelta(seconds=1))
    assert (counts.contact_messages, counts.report_alerts) == (2, 1)
    assert unsent_counts(session, now - timedelta(days=2), now - timedelta(days=1)).total == 0


def test_the_admin_overview_shows_unsent_emails(anon_client, mail_down):
    admin = anon_client.post("/auth/signup", json=signup_body(ADMIN_EMAIL)).json()["access_token"]

    def unsent():
        response = anon_client.get("/admin/overview", headers=auth(admin))
        assert response.status_code == 200, response.text
        return response.json()["now"]["unsent"]

    assert unsent() == {"contact_messages": 0, "report_alerts": 0}
    mail_down.add("*")
    _contact(anon_client)
    _report(anon_client)
    assert unsent() == {"contact_messages": 1, "report_alerts": 1}


def test_the_weekly_report_says_whether_emails_to_you_went_out(anon_client, session, mail_down):
    now = datetime.now(timezone.utc)
    week = week_containing(local_today(now))
    assert "Every contact message and report alert this week was emailed." in build_report(session, week, now)

    mail_down.add("*")
    _contact(anon_client)
    report = build_report(session, week, datetime.now(timezone.utc))
    assert "Couldn't be emailed: 1 contact message from this week." in report

    _contact(anon_client)
    _report(anon_client)
    report = build_report(session, week, datetime.now(timezone.utc))
    assert "Couldn't be emailed: 2 contact messages and 1 report alert from this week." in report
