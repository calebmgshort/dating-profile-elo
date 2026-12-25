"""Gender and birth date, which accounts may not have given yet
(docs/design/lighter-signup.md, app.about_you)."""
from datetime import date, timedelta

from sqlmodel import select

from app.models import Event, User
from tests.helpers import auth, create_draft, create_profile, fresh_token

NEEDED = {"detail": "about_you_needed"}


def _forget_details(session):
    """Clear both on every account, as for ones that haven't said yet."""
    for user in session.exec(select(User)).all():
        user.gender = None
        user.birth_date = None
        session.add(user)
    session.commit()


def _me(client, token):
    return client.get("/auth/me", headers=auth(token)).json()


def _save(client, token, **fields):
    return client.patch("/auth/me", json=fields, headers=auth(token))


def _about_you_events(session):
    session.expire_all()
    return session.exec(select(Event).where(Event.name == "about_you_saved")).all()


def test_an_account_without_details_reads_as_null(anon_client, session):
    token = fresh_token(anon_client)
    _forget_details(session)
    me = _me(anon_client, token)
    assert me["gender"] is None and me["birth_date"] is None


# ---- saving them ----


def test_saving_both_records_where_it_was_asked_once(anon_client, session):
    token = fresh_token(anon_client)
    _forget_details(session)

    response = _save(anon_client, token, gender="female", birth_date="1990-04-02", about_you_where="compare")
    assert response.status_code == 200, response.text
    assert (response.json()["gender"], response.json()["birth_date"]) == ("female", "1990-04-02")
    [event] = _about_you_events(session)
    assert event.properties == {"where": "compare"}

    # Saving the same again changes nothing and records nothing more.
    assert _save(anon_client, token, gender="female", birth_date="1990-04-02").status_code == 200
    assert len(_about_you_events(session)) == 1


def test_one_at_a_time_counts_once_both_are_in(anon_client, session):
    token = fresh_token(anon_client)
    _forget_details(session)
    assert _save(anon_client, token, gender="male").status_code == 200
    assert _about_you_events(session) == []
    assert _save(anon_client, token, birth_date="1990-04-02", about_you_where="account").status_code == 200
    assert [e.properties for e in _about_you_events(session)] == [{"where": "account"}]


def test_once_given_they_cant_change(anon_client):
    token = fresh_token(anon_client)  # signs up as male, born 1995-06-15
    assert _save(anon_client, token, gender="female").status_code == 400
    assert _save(anon_client, token, birth_date="1990-01-01").status_code == 400
    assert (_me(anon_client, token)["gender"], _me(anon_client, token)["birth_date"]) == ("male", "1995-06-15")


def test_under_18_is_turned_away_and_saves_nothing(anon_client, session):
    token = fresh_token(anon_client)
    _forget_details(session)
    before = _me(anon_client, token)["username"]
    too_young = (date.today() - timedelta(days=17 * 365)).isoformat()

    response = _save(anon_client, token, gender="male", birth_date=too_young, username="brand_new_name")
    assert response.status_code == 403
    me = _me(anon_client, token)
    assert (me["gender"], me["birth_date"], me["username"]) == (None, None, before)


def test_a_future_birth_date_is_refused(anon_client, session):
    token = fresh_token(anon_client)
    _forget_details(session)
    tomorrow = (date.today() + timedelta(days=1)).isoformat()
    assert _save(anon_client, token, birth_date=tomorrow).status_code == 400


# ---- the gate ----


def test_without_details_voting_feedback_and_profiles_are_held(anon_client, session):
    owner = fresh_token(anon_client)
    profile = create_profile(anon_client, token=owner)
    create_profile(anon_client, token=fresh_token(anon_client))
    voter = fresh_token(anon_client)
    draft = create_draft(anon_client, voter)
    _forget_details(session)

    headers = auth(voter)
    assert anon_client.get("/comparisons/next", headers=headers).json() == NEEDED
    requests = [
        anon_client.get("/comparisons/next", headers=headers),
        anon_client.post("/comparisons", json={"winner_id": profile["id"], "loser_id": profile["id"]}, headers=headers),
        anon_client.post(f"/profiles/{profile['id']}/feedback", json={"text": "Nice."}, headers=headers),
        anon_client.post("/profiles", json={"label": "second"}, headers=headers),
        anon_client.post(f"/profiles/{draft['id']}/submit", headers=headers),
    ]
    assert [(r.status_code, r.json()) for r in requests] == [(409, NEEDED)] * len(requests)

    # Once given, the same requests go through.
    assert _save(anon_client, voter, gender="male", birth_date="1990-04-02").status_code == 200
    assert anon_client.get("/comparisons/next", headers=headers).status_code == 200
    assert anon_client.post("/profiles", json={"label": "second"}, headers=headers).status_code == 201


def test_replies_are_held_too(anon_client, session):
    owner = fresh_token(anon_client)
    profile = create_profile(anon_client, token=owner)
    writer = fresh_token(anon_client)
    entry = anon_client.post(f"/profiles/{profile['id']}/feedback", json={"text": "Nice."}, headers=auth(writer)).json()
    _forget_details(session)
    response = anon_client.post(f"/feedback/{entry['id']}/replies", json={"text": "Thanks"}, headers=auth(owner))
    assert (response.status_code, response.json()) == (409, NEEDED)


def test_an_unconfirmed_email_is_reported_before_missing_details(anon_client, session, auto_verify):
    profile = create_profile(anon_client)
    auto_verify["on"] = False
    token = fresh_token(anon_client)
    _forget_details(session)
    response = anon_client.post(f"/profiles/{profile['id']}/feedback", json={"text": "Nice."}, headers=auth(token))
    assert response.status_code == 403
    assert "Confirm your email" in response.json()["detail"]
