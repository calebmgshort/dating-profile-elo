import pytest
from sqlmodel import Session, select

from app.models import Event
from tests.helpers import auth, create_profile, fresh_token


def _events(engine, name: str) -> list[Event]:
    with Session(engine) as session:
        return list(session.exec(select(Event).where(Event.name == name)).all())


@pytest.fixture
def checkout_open(monkeypatch):
    monkeypatch.setattr("app.store.CHECKOUT_OPEN", True)


def test_packs_are_listed_with_their_prices(anon_client):
    assert anon_client.get("/store/packs").json() == [
        {"id": "25", "credits": 25, "price_cents": 500},
        {"id": "60", "credits": 60, "price_cents": 1000},
        {"id": "150", "credits": 150, "price_cents": 2000},
    ]


def test_continue_to_payment_is_recorded_and_charges_nothing(client, engine, checkout_open):
    me = client.get("/auth/me").json()
    response = client.post("/store/intent", json={"pack": "60", "from": "header"})
    assert response.status_code == 204

    [event] = _events(engine, "purchase_intent")
    assert event.user_id == me["id"]
    assert event.source == "server"
    assert event.properties == {
        "pack": "60", "credits": 60, "price_cents": 1000, "from": "header", "karma_tests_active": 0,
    }
    after = client.get("/auth/me").json()
    assert (after["karma"], after["credits"]) == (me["karma"], me["credits"])


def test_intent_looks_up_karma_tests_and_tidies_the_source(client, engine, checkout_open):
    token = fresh_token(client)
    profile = create_profile(client, token=token)
    client.post(f"/profiles/{profile['id']}/allocation", json={"currency": "karma", "votes": 1}, headers=auth(token))
    client.post("/store/intent", json={"pack": "25", "from": "somewhere-made-up"}, headers=auth(token))
    client.post("/store/intent", json={"pack": "25"}, headers=auth(token))
    first, second = _events(engine, "purchase_intent")
    assert (first.properties["from"], first.properties["karma_tests_active"]) == ("other", 1)
    assert second.properties["from"] == "other"


def test_unknown_pack_is_rejected(client, engine, checkout_open):
    assert client.post("/store/intent", json={"pack": "999"}).status_code == 404
    assert client.post("/store/notify", json={"pack": "999"}).status_code == 404
    assert _events(engine, "purchase_intent") == []


def test_store_needs_a_login(anon_client):
    assert anon_client.post("/store/intent", json={"pack": "25"}).status_code == 401
    assert anon_client.post("/store/notify", json={"pack": "25"}).status_code == 401


def test_continue_to_payment_is_refused_while_checkout_is_closed(client, engine):
    assert client.post("/store/intent", json={"pack": "60", "from": "header"}).status_code == 409
    assert _events(engine, "purchase_intent") == []


def test_opting_in_without_a_pack_is_recorded(client, engine):
    assert client.post("/store/notify", json={}).status_code == 204
    [event] = _events(engine, "purchase_notify_opt_in")
    assert event.properties == {}


def test_opting_in_to_the_credits_email_is_recorded(client, engine):
    assert client.post("/store/notify", json={"pack": "150"}).status_code == 204
    [event] = _events(engine, "purchase_notify_opt_in")
    assert event.properties == {"pack": "150"}


def test_hitting_the_karma_test_limit_is_recorded(client, engine, monkeypatch):
    monkeypatch.setattr("app.allocation.KARMA_TEST_LIMIT", 1)
    token = fresh_token(client)
    first, second = create_profile(client, token=token), create_profile(client, token=token)
    client.post(f"/profiles/{first['id']}/allocation", json={"currency": "karma", "votes": 1}, headers=auth(token))
    response = client.post(
        f"/profiles/{second['id']}/allocation", json={"currency": "karma", "votes": 1}, headers=auth(token)
    )
    assert response.status_code == 409
    [event] = _events(engine, "karma_test_limit_hit")
    assert event.properties == {"karma_tests_active": 1}
    # Nothing else changed.
    assert client.get(f"/profiles/{second['id']}", headers=auth(token)).json()["funding"] is None
