import pytest

from tests.helpers import auth, create_draft, create_profile, fresh_token, signup_body


def _get(client, profile: dict, token: str | None = None) -> dict:
    """Pass the owner's token for a profile that may be in the bottom half:
    it's off the leaderboard then, so nobody else can read it."""
    headers = auth(token) if token else {}
    return client.get(f"/profiles/{profile['id']}", headers=headers).json()


def test_submitted_profile_starts_at_1500(client):
    profile = create_profile(client)
    assert profile["elo"] == 1500.0
    assert profile["rating_deviation"] == 350.0
    assert profile["games_played"] == 0


def test_comparison_updates_both_elos_and_rds(client):
    # both profiles are brand new (rd=350), so this is a first-comparison
    # update for both sides.
    owner = fresh_token(client)
    winner = create_profile(client, token=owner)
    loser = create_profile(client, token=owner)

    response = client.post(
        "/comparisons", json={"winner_id": winner["id"], "loser_id": loser["id"]}
    )
    assert response.status_code == 200
    comparison = response.json()

    assert comparison["winner_elo_before"] == 1500.0
    assert comparison["loser_elo_before"] == 1500.0
    assert comparison["winner_rd_before"] == 350.0
    assert comparison["loser_rd_before"] == 350.0
    assert comparison["winner_elo_after"] > 1500.0
    assert comparison["loser_elo_after"] < 1500.0
    assert comparison["winner_rd_after"] < 350.0
    assert comparison["loser_rd_after"] < 350.0

    winner_after = _get(client, winner, owner)
    loser_after = _get(client, loser, owner)
    assert winner_after["elo"] == comparison["winner_elo_after"]
    assert loser_after["elo"] == comparison["loser_elo_after"]
    assert winner_after["rating_deviation"] == comparison["winner_rd_after"]
    assert loser_after["rating_deviation"] == comparison["loser_rd_after"]
    assert winner_after["games_played"] == 1
    assert loser_after["games_played"] == 1


def test_draw_marks_comparison_and_pulls_ratings_together(client):
    profile_a = create_profile(client)
    profile_b = create_profile(client)

    response = client.post(
        "/comparisons",
        json={"winner_id": profile_a["id"], "loser_id": profile_b["id"], "draw": True},
    )
    assert response.status_code == 200
    comparison = response.json()
    assert comparison["draw"] is True
    # equal starting ratings, so a tie leaves both unchanged
    assert comparison["winner_elo_after"] == pytest.approx(comparison["winner_elo_before"])
    assert comparison["loser_elo_after"] == pytest.approx(comparison["loser_elo_before"])
    assert _get(client, profile_a)["games_played"] == 1
    assert _get(client, profile_b)["games_played"] == 1


def test_non_draw_comparison_is_marked_as_such(client):
    winner = create_profile(client)
    loser = create_profile(client)
    response = client.post(
        "/comparisons", json={"winner_id": winner["id"], "loser_id": loser["id"]}
    )
    assert response.json()["draw"] is False


def test_established_profile_moves_less_than_fresh_profile(client):
    veteran = create_profile(client)
    for _ in range(30):
        opponent = create_profile(client)
        client.post(
            "/comparisons", json={"winner_id": veteran["id"], "loser_id": opponent["id"]}
        )

    veteran_before = _get(client, veteran)
    assert veteran_before["games_played"] == 30
    assert veteran_before["rating_deviation"] < 350.0

    newcomer = create_profile(client)
    comparison = client.post(
        "/comparisons", json={"winner_id": veteran["id"], "loser_id": newcomer["id"]}
    ).json()

    # the established veteran (low RD) should move far less than the
    # brand-new newcomer (RD still 350) for this identical result.
    veteran_gain = comparison["winner_elo_after"] - comparison["winner_elo_before"]
    newcomer_loss = comparison["loser_elo_before"] - comparison["loser_elo_after"]
    assert veteran_gain < newcomer_loss


def test_votes_on_a_profile_are_not_listed(client, anon_client):
    """Votes say who voted and how fast: nobody can list them, not even
    the profile's owner."""
    owner = fresh_token(client)
    winner = create_profile(client, token=owner)
    loser = create_profile(client, token=owner)
    client.post("/comparisons", json={"winner_id": winner["id"], "loser_id": loser["id"]})

    for http in (client, anon_client):
        assert http.get(f"/profiles/{winner['id']}/comparisons", headers=auth(owner)).status_code in (404, 405)


def test_cannot_compare_profile_against_itself(client):
    profile = create_profile(client)
    response = client.post(
        "/comparisons", json={"winner_id": profile["id"], "loser_id": profile["id"]}
    )
    assert response.status_code == 400


def test_comparison_with_unknown_profile_404s(client):
    profile = create_profile(client)
    response = client.post(
        "/comparisons", json={"winner_id": profile["id"], "loser_id": "does-not-exist"}
    )
    assert response.status_code == 404


def test_cannot_vote_on_a_draft(client):
    owner = fresh_token(client)
    draft = create_draft(client, owner)
    submitted = create_profile(client)
    response = client.post(
        "/comparisons", json={"winner_id": submitted["id"], "loser_id": draft["id"]}
    )
    assert response.status_code == 409


def test_cannot_vote_on_a_deleted_profile(client):
    owner = fresh_token(client)
    deleted = create_profile(client, token=owner)
    client.delete(f"/profiles/{deleted['id']}", headers=auth(owner))
    other = create_profile(client)
    response = client.post(
        "/comparisons", json={"winner_id": other["id"], "loser_id": deleted["id"]}
    )
    assert response.status_code == 409


def test_next_comparison_requires_two_submitted_profiles(client):
    assert client.get("/comparisons/next").status_code == 404

    create_profile(client)
    create_draft(client, fresh_token(client))
    assert client.get("/comparisons/next").status_code == 404


def test_next_comparison_returns_two_distinct_profiles(client):
    p1 = create_profile(client)
    p2 = create_profile(client)

    response = client.get("/comparisons/next")
    assert response.status_code == 200
    pair = response.json()
    assert {pair["profile_a"]["id"], pair["profile_b"]["id"]} == {p1["id"], p2["id"]}


def test_next_comparison_shows_only_the_card(client):
    # Nothing that could sway the vote: no rating, no owner's private label.
    create_profile(client, label="secret label")
    create_profile(client)

    pair = client.get("/comparisons/next").json()
    for card in (pair["profile_a"], pair["profile_b"]):
        assert card["display_name"] == "Sam"
        assert len(card["photos"]) == 1
        for hidden in ("elo", "rating_deviation", "label", "ranking", "is_mine"):
            assert hidden not in card


def test_next_comparison_never_repeats_a_compared_pair(client):
    for _ in range(3):
        create_profile(client)
    seen_pairs = set()

    for _ in range(3):
        response = client.get("/comparisons/next")
        assert response.status_code == 200
        pair = response.json()
        a_id, b_id = pair["profile_a"]["id"], pair["profile_b"]["id"]
        pair_key = frozenset({a_id, b_id})
        assert pair_key not in seen_pairs
        seen_pairs.add(pair_key)

        client.post("/comparisons", json={"winner_id": a_id, "loser_id": b_id})

    # all 3 possible pairs among 3 profiles have now been compared
    assert client.get("/comparisons/next").status_code == 404


def test_variants_of_the_same_man_can_be_compared(client):
    owner = fresh_token(client)
    variant_a = create_profile(client, token=owner)
    variant_b = create_profile(client, token=owner)

    pair = client.get("/comparisons/next").json()
    assert {pair["profile_a"]["id"], pair["profile_b"]["id"]} == {variant_a["id"], variant_b["id"]}
    response = client.post(
        "/comparisons", json={"winner_id": variant_a["id"], "loser_id": variant_b["id"]}
    )
    assert response.status_code == 200


def test_cannot_vote_on_a_comparison_involving_your_own_profile(client):
    my_token = fresh_token(client)
    mine = create_profile(client, token=my_token)
    theirs = create_profile(client)

    response = client.post(
        "/comparisons",
        json={"winner_id": mine["id"], "loser_id": theirs["id"]},
        headers=auth(my_token),
    )
    assert response.status_code == 403

    # ...and it doesn't matter which side of the pair the profile is on.
    response = client.post(
        "/comparisons",
        json={"winner_id": theirs["id"], "loser_id": mine["id"]},
        headers=auth(my_token),
    )
    assert response.status_code == 403


def test_comparison_records_the_voter_who_cast_it(client):
    voter = client.post(
        "/auth/signup", json=signup_body("voter@example.com")
    ).json()
    winner = create_profile(client)
    loser = create_profile(client)

    response = client.post(
        "/comparisons",
        json={"winner_id": winner["id"], "loser_id": loser["id"]},
        headers=auth(voter["access_token"]),
    )
    assert response.status_code == 200
    assert response.json()["voter_id"] == voter["user"]["id"]


def test_next_comparison_never_offers_your_own_profile(client):
    my_token = fresh_token(client)
    mine = create_profile(client, token=my_token)
    theirs_a = create_profile(client)
    theirs_b = create_profile(client)

    seen_ids = set()
    for _ in range(5):
        response = client.get("/comparisons/next", headers=auth(my_token))
        assert response.status_code == 200
        pair = response.json()
        seen_ids.update({pair["profile_a"]["id"], pair["profile_b"]["id"]})

    assert mine["id"] not in seen_ids
    assert seen_ids == {theirs_a["id"], theirs_b["id"]}


def test_next_comparison_404s_when_only_your_own_profiles_remain(client):
    my_token = fresh_token(client)
    create_profile(client, token=my_token)
    create_profile(client, token=my_token)

    response = client.get("/comparisons/next", headers=auth(my_token))
    assert response.status_code == 404


def test_another_voter_is_still_offered_a_pair_someone_else_compared(client):
    p1 = create_profile(client)
    p2 = create_profile(client)
    client.post("/comparisons", json={"winner_id": p1["id"], "loser_id": p2["id"]})
    assert client.get("/comparisons/next").status_code == 404

    response = client.get("/comparisons/next", headers=auth(fresh_token(client)))
    assert response.status_code == 200
    pair = response.json()
    assert {pair["profile_a"]["id"], pair["profile_b"]["id"]} == {p1["id"], p2["id"]}


def test_votes_from_many_voters_shrink_rd_more_than_one_voter_repeating(client):
    # Ten wins from one voter tell us mostly about that voter's taste; ten
    # wins from ten different voters tell us about the crowd's.
    one_voter_profile = create_profile(client)
    many_voters_profile = create_profile(client)
    for _ in range(10):
        client.post(
            "/comparisons",
            json={"winner_id": one_voter_profile["id"], "loser_id": create_profile(client)["id"]},
        )
        client.post(
            "/comparisons",
            json={"winner_id": many_voters_profile["id"], "loser_id": create_profile(client)["id"]},
            headers=auth(fresh_token(client)),
        )

    one_voter_after = _get(client, one_voter_profile)
    many_voters_after = _get(client, many_voters_profile)
    assert many_voters_after["rating_deviation"] < one_voter_after["rating_deviation"]
    assert many_voters_after["elo"] > one_voter_after["elo"]


def test_cannot_vote_on_the_same_pair_twice(client):
    owner = fresh_token(client)
    first = create_profile(client, token=owner)
    second = create_profile(client, token=owner)
    vote = {"winner_id": first["id"], "loser_id": second["id"]}
    assert client.post("/comparisons", json=vote).status_code == 200
    karma = client.get("/auth/me").json()["karma"]
    rated = _get(client, first, owner)

    # The same again, the other way round, or as a tie.
    swapped = {"winner_id": second["id"], "loser_id": first["id"]}
    for repeat in (vote, swapped, {**vote, "draw": True}, {**swapped, "draw": True}):
        assert client.post("/comparisons", json=repeat).status_code == 409

    # Nothing earned, and no rating moved.
    assert client.get("/auth/me").json()["karma"] == karma
    after = _get(client, first, owner)
    assert (after["elo"], after["games_played"]) == (rated["elo"], 1)

    # Someone else can still vote on the pair.
    assert client.post("/comparisons", json=vote, headers=auth(fresh_token(client))).status_code == 200
