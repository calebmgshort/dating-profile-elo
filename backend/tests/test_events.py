from datetime import datetime, timedelta, timezone

import pytest
from sqlmodel import select

from app.models import Event, User
from app.routers import events
from tests.helpers import auth, create_draft, create_profile, fresh_token, signup_body, upload_photo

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
    assert session.exec(select(Event).where(Event.source == "client")).one().user_id == user.id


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
    event = session.exec(select(Event).where(Event.source == "client")).one()
    assert event.user_id is None
    assert event.visitor_id == VISITOR
    assert all(event.user_id is None for event in session.exec(select(Event)).all())


def test_clicks_carry_their_properties(anon_client, session):
    click = {"name": "click", "path": "/compare", "properties": {"target": "vote_pick", "side": "first"}}
    assert _send(anon_client, click).status_code == 204
    event = session.exec(select(Event)).one()
    assert (event.name, event.source, event.properties) == ("click", "client", {"target": "vote_pick", "side": "first"})


def test_browser_cant_send_server_events(anon_client, session):
    assert _send(anon_client, {"name": "vote"}).status_code == 422
    assert session.exec(select(Event)).all() == []


# ---- events the server records itself ----

VISIT_HEADERS = {"X-Visitor-Id": VISITOR, "X-Session-Id": SESSION}


def _server_events(session) -> list[Event]:
    session.expire_all()
    return list(session.exec(select(Event).where(Event.source == "server").order_by(Event.id)).all())


def test_signup_and_login_are_recorded_with_the_visit(anon_client, session):
    anon_client.post("/auth/signup", json=signup_body("new@example.com"), headers=VISIT_HEADERS)
    anon_client.post("/auth/login", json={"email": "new@example.com", "password": "password123"}, headers=VISIT_HEADERS)
    anon_client.post("/auth/login", json={"email": "new@example.com", "password": "wrong-password"}, headers=VISIT_HEADERS)

    user = session.exec(select(User)).one()
    signup, login, failed = _server_events(session)
    assert (signup.name, login.name) == ("signup", "login")
    for event in (signup, login):
        assert (event.visitor_id, event.session_id, event.user_id) == (VISITOR, SESSION, user.id)
        assert event.path is None
    # A wrong password says which browser, but not whose account.
    assert (failed.name, failed.visitor_id, failed.session_id, failed.user_id) == (
        "login_failed", VISITOR, SESSION, None
    )


def test_a_login_with_an_unknown_email_is_recorded_as_failed(anon_client, session):
    response = anon_client.post(
        "/auth/login", json={"email": "nobody@example.com", "password": "password123"}, headers=VISIT_HEADERS
    )
    assert response.status_code == 401
    [failed] = _server_events(session)
    assert (failed.name, failed.user_id) == ("login_failed", None)


def test_missing_or_malformed_ids_are_left_empty(anon_client, session):
    anon_client.post("/auth/signup", json=signup_body("a@example.com"))
    anon_client.post("/auth/signup", json=signup_body("b@example.com"), headers={"X-Visitor-Id": "nope"})
    anon_client.post(
        "/auth/signup", json=signup_body("c@example.com"), headers={"X-Visitor-Id": VISITOR, "X-Session-Id": "nope"}
    )
    ids = [(event.visitor_id, event.session_id) for event in _server_events(session)]
    assert ids == [(None, None), (None, None), (VISITOR, None)]


def test_the_profile_funnel_is_recorded(client, session):
    token = fresh_token(client)
    upload_photo(client, token)
    draft = create_draft(client, token, photos=1)
    client.post(f"/profiles/{draft['id']}/submit", headers=auth(token))
    client.post(f"/profiles/{draft['id']}/duplicate", headers=auth(token))
    winner, loser = create_profile(client), create_profile(client)
    client.post("/comparisons", json={"winner_id": winner["id"], "loser_id": loser["id"]}, headers=VISIT_HEADERS)
    client.post("/comparisons", json={"winner_id": winner["id"], "loser_id": loser["id"], "draw": True})

    owner_id = client.get("/auth/me", headers=auth(token)).json()["id"]
    owner_events = [
        (event.name, event.properties)
        for event in _server_events(session)
        if event.name != "signup" and event.user_id == owner_id
    ]
    assert owner_events == [
        ("photo_uploaded", {}),
        ("profile_created", {"duplicate": False}),
        ("photo_uploaded", {}),
        ("profile_submitted", {"karma_allocated": 0}),
        ("profile_created", {"duplicate": True}),
    ]
    votes = [event for event in _server_events(session) if event.name == "vote"]
    assert [vote.properties for vote in votes] == [{"draw": False}, {"draw": True}]
    assert votes[0].visitor_id == VISITOR


def test_events_from_the_owners_browser_are_marked(anon_client, session):
    _send(anon_client, _page_view(), internal=True)
    anon_client.post(
        "/auth/signup", json=signup_body("me@example.com"), headers={**VISIT_HEADERS, "X-Analytics-Internal": "1"}
    )
    anon_client.post("/auth/signup", json=signup_body("someone@example.com"), headers=VISIT_HEADERS)

    session.expire_all()
    assert [(event.name, event.internal) for event in session.exec(select(Event).order_by(Event.id)).all()] == [
        ("page_view", True),
        ("signup", True),
        ("signup", False),
    ]
