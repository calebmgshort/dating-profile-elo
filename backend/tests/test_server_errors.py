"""Noticing crashes (app.server_errors): recording 500s, the daily summary
email, deleting old records, and where they're shown."""
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from sqlmodel import select

from app import mailer
from app.main import app
from app.models import ServerError
from app.reports import build_report, local_today, week_containing
from app.server_errors import KEEP_FOR, delete_old_errors, email_new_errors
from tests.helpers import auth, signup_body

ADMIN_EMAIL = "boss@example.com"
CRASH_PATH = "/test-crash/{thing_id}"


@pytest.fixture(autouse=True)
def admins(monkeypatch):
    monkeypatch.setenv("ADMIN_EMAILS", ADMIN_EMAIL)
    monkeypatch.setenv("ANALYTICS_EXCLUDE_EMAILS", "")


@pytest.fixture(name="crashing")
def crashing_fixture(anon_client):
    """A client for an app with one extra route that always crashes. Server
    errors come back as 500 responses, as they would to a browser, instead
    of being raised in the test."""

    def crash(thing_id: str):
        raise ValueError(f"no such thing as {thing_id}")

    app.add_api_route(CRASH_PATH, crash, methods=["GET"])
    route = app.router.routes[-1]
    yield TestClient(app, raise_server_exceptions=False)
    app.router.routes.remove(route)


def _errors(session) -> list[ServerError]:
    session.expire_all()
    return list(session.exec(select(ServerError)).all())


def _add(session, occurred_at: datetime, path: str = "/profiles/{profile_id}", emailed: bool = False) -> None:
    session.add(
        ServerError(
            occurred_at=occurred_at,
            method="GET",
            path=path,
            error="KeyError: 'x'",
            emailed_at=occurred_at if emailed else None,
        )
    )
    session.commit()


def test_a_crash_is_recorded_without_ids_or_who_it_was(crashing, session):
    response = crashing.get("/test-crash/abc123", headers={"X-Visitor-Id": "v" * 32})
    assert response.status_code == 500
    assert response.json() == {"detail": "Internal Server Error"}
    [error] = _errors(session)
    assert (error.method, error.path) == ("GET", CRASH_PATH)
    assert error.error == "ValueError: no such thing as abc123"
    assert error.emailed_at is None


def test_errors_users_cause_are_not_recorded(anon_client, session):
    assert anon_client.get("/profiles/no-such-profile").status_code in (401, 404)
    assert anon_client.post("/auth/login", json={"email": "x@example.com", "password": "wrong"}).status_code == 401
    assert _errors(session) == []


def test_a_crash_is_still_a_500_if_it_cant_be_recorded(crashing, monkeypatch):
    def broken_commit(self):
        raise RuntimeError("database is locked")

    monkeypatch.setattr("sqlmodel.Session.commit", broken_commit)
    assert crashing.get("/test-crash/abc").status_code == 500


def test_the_summary_groups_new_errors_and_is_sent_once(crashing, session, sent_emails):
    for _ in range(3):
        crashing.get("/test-crash/a")
    _add(session, datetime.now(timezone.utc), path="/admin/overview")
    now = datetime.now(timezone.utc)

    assert email_new_errors(session, now) == 4
    [email] = sent_emails
    assert email["to"] == ADMIN_EMAIL
    assert email["subject"] == "[Profile Lab] 4 server errors"
    lines = email["body"].splitlines()
    assert lines[2].startswith(f"- GET {CRASH_PATH}: ValueError: no such thing as a (3 times, last ")
    assert lines[3].startswith("- GET /admin/overview: KeyError: 'x' (once, last ")

    assert email_new_errors(session, now) == 0
    assert len(sent_emails) == 1


def test_an_unsent_summary_waits_for_the_next_day(session, sent_emails, monkeypatch):
    _add(session, datetime.now(timezone.utc))

    def down(to, subject, body, reply_to=None):
        raise OSError("mail server down")

    with monkeypatch.context() as patch:
        patch.setattr(mailer, "send_email", down)
        assert email_new_errors(session, datetime.now(timezone.utc)) == 0
    assert all(error.emailed_at is None for error in _errors(session))

    assert email_new_errors(session, datetime.now(timezone.utc)) == 1
    assert len(sent_emails) == 1


def test_no_errors_means_no_email(session, sent_emails):
    _add(session, datetime.now(timezone.utc), emailed=True)
    assert email_new_errors(session, datetime.now(timezone.utc)) == 0
    assert sent_emails == []


def test_records_are_deleted_after_30_days(session):
    now = datetime.now(timezone.utc)
    _add(session, now - KEEP_FOR - timedelta(minutes=1), path="/old")
    _add(session, now - KEEP_FOR + timedelta(minutes=1), path="/recent")
    assert delete_old_errors(session, now) == 1
    assert [error.path for error in _errors(session)] == ["/recent"]


def test_the_overview_shows_this_weeks_errors(anon_client, session):
    admin = anon_client.post("/auth/signup", json=signup_body(ADMIN_EMAIL)).json()["access_token"]
    now = datetime.now(timezone.utc)
    _add(session, now - timedelta(days=8), path="/too-old")
    for _ in range(2):
        _add(session, now - timedelta(hours=1), emailed=True)
    _add(session, now - timedelta(hours=2), path="/other")

    errors = anon_client.get("/admin/overview", headers=auth(admin)).json()["now"]["server_errors"]
    assert errors["total"] == 3
    assert [(g["path"], g["count"]) for g in errors["groups"]] == [("/profiles/{profile_id}", 2), ("/other", 1)]
    assert errors["groups"][0]["last_at"].endswith(("Z", "+00:00"))


def test_the_weekly_report_lists_the_weeks_errors(session):
    now = datetime.now(timezone.utc)
    week = week_containing(local_today(now))
    assert "SERVER ERRORS\n  None this week." in build_report(session, week, now)

    _add(session, week.start + timedelta(minutes=5))
    report = build_report(session, week, now)
    assert "SERVER ERRORS\n  1 request failed. Details are on the Admin overview." in report
    assert "    GET /profiles/{profile_id}: KeyError: 'x' (once, last " in report
