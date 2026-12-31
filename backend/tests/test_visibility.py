"""Public and private accounts, user pages, the top-half question and
version history (docs/design/qualitative-feedback.md, section 2)."""
from app.models import Profile, User
from tests.helpers import account, auth, create_draft, create_profile, fresh_token, signup, win_a_vote


def _me(client, token):
    return client.get("/auth/me", headers=auth(token)).json()


def _username(client, token):
    return _me(client, token)["username"]


def _beat(client, winner, loser, voter_token):
    response = client.post(
        "/comparisons", json={"winner_id": winner["id"], "loser_id": loser["id"]}, headers=auth(voter_token)
    )
    assert response.status_code == 200, response.text


# ---- the account setting ----


def test_accounts_start_public_and_can_go_private(anon_client):
    body = signup(anon_client, "loud@example.com")
    assert body["user"]["is_public"] is True
    assert account(anon_client, body["access_token"], is_public=False)["is_public"] is False


def test_visibility_can_be_changed_and_records_the_choice(anon_client, session):
    token = fresh_token(anon_client, is_public=False)
    response = anon_client.patch("/auth/me", json={"is_public": True}, headers=auth(token))
    assert response.json()["is_public"] is True

    user = session.get(User, response.json()["id"])
    session.refresh(user)
    assert user.visibility_chosen_at is not None


def test_private_accounts_profiles_stay_off_the_leaderboard_and_profile_page(anon_client):
    token = fresh_token(anon_client, is_public=False)
    profile = create_profile(anon_client, token=token)
    win_a_vote(anon_client, profile)

    assert anon_client.get("/profiles").json() == []
    assert anon_client.get(f"/profiles/{profile['id']}").status_code == 404
    assert anon_client.get(f"/profiles/{profile['id']}", headers=auth(fresh_token(anon_client))).status_code == 404

    anon_client.patch("/auth/me", json={"is_public": True}, headers=auth(token))
    assert [p["id"] for p in anon_client.get("/profiles").json()] == [profile["id"]]
    assert anon_client.get(f"/profiles/{profile['id']}").status_code == 200


def test_owner_username_is_shown_only_for_public_accounts_and_the_owner(anon_client):
    private_owner = fresh_token(anon_client, is_public=False)
    profile = create_profile(anon_client, token=private_owner)
    win_a_vote(anon_client, profile)

    own = anon_client.get(f"/profiles/{profile['id']}", headers=auth(private_owner)).json()
    assert own["owner_username"] == _username(anon_client, private_owner)

    anon_client.patch("/auth/me", json={"is_public": True}, headers=auth(private_owner))
    seen = anon_client.get(f"/profiles/{profile['id']}").json()
    assert seen["owner_username"] == _username(anon_client, private_owner)


# ---- user pages ----


def test_user_page_shows_every_submitted_profile_and_ratings_only_for_the_top_half(anon_client):
    owner = fresh_token(anon_client)
    winner = create_profile(anon_client, token=owner, label="winner")
    loser = create_profile(anon_client, token=owner, label="loser")
    create_profile(anon_client, token=fresh_token(anon_client), label="someone else's")
    _beat(anon_client, winner, loser, fresh_token(anon_client))
    create_draft(anon_client, owner)

    page = anon_client.get(f"/users/{_username(anon_client, owner)}")
    assert page.status_code == 200
    body = page.json()
    by_id = {item["card"]["id"]: item for item in body["profiles"]}
    assert set(by_id) == {winner["id"], loser["id"]}
    assert by_id[winner["id"]]["leaderboard"]["ranking"]["rank"] == 1
    assert by_id[loser["id"]]["leaderboard"] is None
    # A card carries nothing that gives a rating away.
    assert "elo" not in by_id[loser["id"]]["card"]
    assert body["joined"].endswith("-01")


def test_user_page_lookup_ignores_case(anon_client):
    token = fresh_token(anon_client)
    assert anon_client.get(f"/users/{_username(anon_client, token).upper()}").status_code == 200


def test_private_and_unknown_user_pages_are_not_found(anon_client):
    private = fresh_token(anon_client, is_public=False)
    assert anon_client.get(f"/users/{_username(anon_client, private)}").status_code == 404
    assert anon_client.get(f"/users/{_username(anon_client, private)}", headers=auth(private)).status_code == 404
    assert anon_client.get("/users/nobody_here").status_code == 404


def test_private_accounts_photos_are_shown_to_logged_out_voters(anon_client):
    # Private only keeps a profile off the leaderboard and user pages;
    # guests may still be shown it to vote on.
    token = fresh_token(anon_client, is_public=False)
    photo_id = create_profile(anon_client, token=token)["photos"][0]["photo_id"]
    assert anon_client.get(f"/photos/{photo_id}/image").status_code == 200


# ---- the top-half question ----


def _make_ready(session, profile_id):
    profile = session.get(Profile, profile_id)
    profile.rating_deviation = 50.0
    session.add(profile)
    session.commit()


def _private_since_signup(client, session) -> str:
    """An account from before signup stopped asking: private, and never
    chosen since. New accounts start public, so only these are asked."""
    token = fresh_token(client)
    user = session.get(User, _me(client, token)["id"])
    user.is_public = False
    session.add(user)
    session.commit()
    return token


def test_private_owner_is_asked_once_a_profile_has_a_ready_top_half_result(anon_client, session):
    owner = _private_since_signup(anon_client, session)
    winner = create_profile(anon_client, token=owner)
    loser = create_profile(anon_client, token=fresh_token(anon_client))
    _beat(anon_client, winner, loser, fresh_token(anon_client))

    def asked():
        return anon_client.get(f"/profiles/{winner['id']}", headers=auth(owner)).json()["suggest_going_public"]

    assert asked() is False  # top half, but not ready yet
    _make_ready(session, winner["id"])
    assert asked() is True

    anon_client.patch("/auth/me", json={"is_public": False}, headers=auth(owner))
    assert asked() is False  # "not now" is an answer too


def test_nobody_is_asked_about_a_bottom_half_profile_or_someone_elses(anon_client, session):
    owner = fresh_token(anon_client, is_public=False)
    loser = create_profile(anon_client, token=owner)
    winner = create_profile(anon_client, token=fresh_token(anon_client))
    _beat(anon_client, winner, loser, fresh_token(anon_client))
    _make_ready(session, loser["id"])
    _make_ready(session, winner["id"])

    assert anon_client.get(f"/profiles/{loser['id']}", headers=auth(owner)).json()["suggest_going_public"] is False
    assert anon_client.get(f"/profiles/{winner['id']}", headers=auth(owner)).json()["suggest_going_public"] is False


def test_public_accounts_are_never_asked(anon_client, session):
    owner = fresh_token(anon_client)
    profile = create_profile(anon_client, token=owner)
    _make_ready(session, profile["id"])
    assert anon_client.get(f"/profiles/{profile['id']}", headers=auth(owner)).json()["suggest_going_public"] is False


# ---- version history ----


def _duplicate_and_submit(client, token, profile):
    copy = client.post(f"/profiles/{profile['id']}/duplicate", headers=auth(token)).json()
    response = client.post(f"/profiles/{copy['id']}/submit", headers=auth(token))
    assert response.status_code == 200, response.text
    return response.json()


def test_versions_list_the_whole_chain_oldest_first(anon_client):
    token = fresh_token(anon_client)
    first = create_profile(anon_client, token=token)
    second = _duplicate_and_submit(anon_client, token, first)
    third = _duplicate_and_submit(anon_client, token, second)
    create_profile(anon_client, token=token)  # unrelated

    for profile in (first, second, third):
        versions = anon_client.get(f"/profiles/{profile['id']}/versions", headers=auth(token)).json()
        assert [v["id"] for v in versions] == [first["id"], second["id"], third["id"]]


def test_versions_skip_deleted_ones_but_keep_the_chain(anon_client):
    token = fresh_token(anon_client)
    first = create_profile(anon_client, token=token)
    second = _duplicate_and_submit(anon_client, token, first)
    third = _duplicate_and_submit(anon_client, token, second)
    anon_client.delete(f"/profiles/{second['id']}", headers=auth(token))

    versions = anon_client.get(f"/profiles/{third['id']}/versions", headers=auth(token)).json()
    assert [v["id"] for v in versions] == [first["id"], third["id"]]


def test_versions_include_drafts_and_are_owner_only(anon_client):
    token = fresh_token(anon_client)
    first = create_profile(anon_client, token=token)
    draft = anon_client.post(f"/profiles/{first['id']}/duplicate", headers=auth(token)).json()

    versions = anon_client.get(f"/profiles/{first['id']}/versions", headers=auth(token)).json()
    assert [v["id"] for v in versions] == [first["id"], draft["id"]]
    assert anon_client.get(f"/profiles/{first['id']}/versions", headers=auth(fresh_token(anon_client))).status_code == 404
    assert anon_client.get(f"/profiles/{first['id']}/versions").status_code == 401
