from datetime import datetime, timedelta, timezone

import pytest
from sqlmodel import select

from app.models import Event, User
from app.routers import events
from tests.helpers import signup_body

VISITOR = "a" * 32
SESSION = "b" * 32


@pytest.fixture(autouse=True)
def fresh_rate_limit():
    events._windows.clear()


def _send(client, *batch_events, **fields):
    body = {"visitor_id": VISITOR, "session_id": SESSION, "events": list(batch_events), **fields}
    return client.post("/events", json=body)


def _page_view(path="/leaderboard", **fields):
    return {"name": "page_view", "path": path, **fields}


def test_anonymous_events_are_saved_in_order(anon_client, session):
    response = _send(anon_client, _page_view("/welcome", ms_ago=2000, referrer="google.com"), _page_view())
    assert response.status_code == 204

    first, second = session.exec(select(Event).order_by(Event.occurred_at)).all()
    assert (first.path, second.path) == ("/welcome", "/leaderboard")
    assert first.visitor_id == VISITOR and first.session_id == SESSION
    assert first.user_id is None
    assert first.referrer == "google.com"
    assert second.occurred_at - first.occurred_at == pytest.approx(timedelta(seconds=2), abs=timedelta(seconds=1))


def test_logged_in_events_record_the_user(client, session):
    _send(client, _page_view())
    user = session.exec(select(User)).one()
    assert session.exec(select(Event)).one().user_id == user.id


def test_user_id_in_the_event_is_ignored(anon_client, session):
    _send(anon_client, _page_view(user_id="someone"))
    assert session.exec(select(Event)).one().user_id is None


def test_old_events_are_clamped(anon_client, session):
    _send(anon_client, _page_view(ms_ago=10 * 24 * 3600 * 1000))
    occurred_at = session.exec(select(Event)).one().occurred_at.replace(tzinfo=timezone.utc)
    assert datetime.now(timezone.utc) - occurred_at < events.MAX_EVENT_AGE + timedelta(minutes=1)


@pytest.mark.parametrize(
    "fields, batch_events",
    [
        ({"visitor_id": "not-a-browser-id"}, [_page_view()]),
        ({}, [{"name": "made_up_event"}]),
        ({}, [_page_view("/" + "x" * 300)]),
        ({}, [_page_view()] * 51),
    ],
)
def test_invalid_batches_are_rejected(anon_client, session, fields, batch_events):
    assert _send(anon_client, *batch_events, **fields).status_code == 422
    assert session.exec(select(Event)).all() == []


def test_large_properties_are_rejected(anon_client, session):
    assert _send(anon_client, _page_view(properties={"x": "y" * 2000})).status_code == 400
    assert session.exec(select(Event)).all() == []


def test_bots_are_ignored(anon_client, session):
    response = anon_client.post(
        "/events",
        json={"visitor_id": VISITOR, "session_id": SESSION, "events": [_page_view()]},
        headers={"User-Agent": "Mozilla/5.0 (compatible; Googlebot/2.1)"},
    )
    assert response.status_code == 204
    assert session.exec(select(Event)).all() == []


def test_rate_limited_per_ip(anon_client, monkeypatch):
    monkeypatch.setattr(events, "RATE_LIMIT", 3)
    assert _send(anon_client, _page_view(), _page_view()).status_code == 204
    assert _send(anon_client, _page_view(), _page_view()).status_code == 429
    assert _send(anon_client, _page_view()).status_code == 204


def test_deleting_the_account_unlinks_its_events(anon_client, session):
    signup = anon_client.post("/auth/signup", json=signup_body("gone@example.com"))
    token = signup.json()["access_token"]
    anon_client.headers["Authorization"] = f"Bearer {token}"
    _send(anon_client, _page_view())

    response = anon_client.request("DELETE", "/auth/me", json={"password": "password123"})
    assert response.status_code == 204, response.text

    session.expire_all()
    event = session.exec(select(Event)).one()
    assert event.user_id is None
    assert event.visitor_id == VISITOR
