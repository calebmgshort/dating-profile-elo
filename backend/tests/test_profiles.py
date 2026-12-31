from datetime import date

from app.models import age_on
from tests.helpers import auth, create_draft, create_profile, fresh_token, upload_photo, win_a_vote


# ---- drafts ----


def test_new_profile_is_an_unrated_draft(client):
    token = fresh_token(client)
    draft = create_draft(client, token, photos=0)
    assert draft["status"] == "draft"
    assert draft["submitted_at"] is None
    assert draft["ranking"] is None
    assert draft["is_mine"] is True
    assert draft["label"] == "variant"


def test_a_profile_made_without_a_label_is_named_profile_n(client):
    token = fresh_token(client)
    first = client.post("/profiles", json={}, headers=auth(token)).json()
    second = client.post("/profiles", json={"label": "  "}, headers=auth(token)).json()
    assert (first["label"], second["label"]) == ("Profile 1", "Profile 2")

    # Deleted profiles aren't counted, and a number still in use is skipped.
    assert client.delete(f"/profiles/{first['id']}", headers=auth(token)).status_code == 204
    third = client.post("/profiles", json={}, headers=auth(token)).json()
    assert third["label"] == "Profile 3"


def test_label_cant_be_cleared(client):
    token = fresh_token(client)
    draft = create_draft(client, token)
    response = client.patch(f"/profiles/{draft['id']}", json={"label": "  "}, headers=auth(token))
    assert response.status_code == 400


def test_draft_card_fields_can_be_edited(client):
    token = fresh_token(client)
    draft = create_draft(client, token)
    response = client.patch(
        f"/profiles/{draft['id']}", json={"bio": "Hi there", "city": "Boston"}, headers=auth(token)
    )
    assert response.status_code == 200
    assert response.json()["bio"] == "Hi there"
    assert response.json()["city"] == "Boston"


def test_languages_are_cleaned_and_kept_in_order(client):
    token = fresh_token(client)
    draft = create_draft(client, token)
    assert draft["languages"] == []
    response = client.patch(
        f"/profiles/{draft['id']}",
        json={"languages": [" Spanish ", "English", "", "spanish", "Sign  language"]},
        headers=auth(token),
    )
    assert response.status_code == 200
    assert response.json()["languages"] == ["Spanish", "English", "Sign language"]

    # Leaving it out keeps the list; null clears it.
    response = client.patch(f"/profiles/{draft['id']}", json={"bio": "hi"}, headers=auth(token))
    assert response.json()["languages"] == ["Spanish", "English", "Sign language"]
    response = client.patch(f"/profiles/{draft['id']}", json={"languages": None}, headers=auth(token))
    assert response.json()["languages"] == []


def test_languages_are_limited(client):
    token = fresh_token(client)
    draft = create_draft(client, token)
    too_many = [f"Language {i}" for i in range(11)]
    assert client.patch(
        f"/profiles/{draft['id']}", json={"languages": too_many}, headers=auth(token)
    ).status_code == 422
    assert client.patch(
        f"/profiles/{draft['id']}", json={"languages": ["x" * 41]}, headers=auth(token)
    ).status_code == 422


def test_photos_are_set_in_order_with_captions(client):
    token = fresh_token(client)
    draft = create_draft(client, token, photos=0)
    a, b = upload_photo(client, token), upload_photo(client, token)

    response = client.put(
        f"/profiles/{draft['id']}/photos",
        json={"photos": [{"photo_id": b["id"], "caption": " beach "}, {"photo_id": a["id"]}]},
        headers=auth(token),
    )
    assert response.status_code == 200
    photos = response.json()["photos"]
    assert [p["photo_id"] for p in photos] == [b["id"], a["id"]]
    assert [p["position"] for p in photos] == [0, 1]
    assert photos[0]["caption"] == "beach"
    assert photos[1]["caption"] is None


def test_one_photo_can_be_on_several_profiles(client):
    token = fresh_token(client)
    photo = upload_photo(client, token)
    first = create_draft(client, token, photos=0)
    second = create_draft(client, token, photos=0)
    for profile in (first, second):
        response = client.put(
            f"/profiles/{profile['id']}/photos",
            json={"photos": [{"photo_id": photo["id"]}]},
            headers=auth(token),
        )
        assert response.status_code == 200

    library = client.get("/photos", headers=auth(token)).json()
    assert set(library[0]["profile_ids"]) == {first["id"], second["id"]}


def test_photo_list_rejects_duplicates_too_many_and_other_peoples_photos(client):
    token = fresh_token(client)
    draft = create_draft(client, token, photos=0)
    mine = [upload_photo(client, token) for _ in range(7)]
    theirs = upload_photo(client, fresh_token(client))

    def put(ids):
        return client.put(
            f"/profiles/{draft['id']}/photos",
            json={"photos": [{"photo_id": photo_id} for photo_id in ids]},
            headers=auth(token),
        )

    assert put([mine[0]["id"], mine[0]["id"]]).status_code == 400
    assert put([p["id"] for p in mine]).status_code == 400
    assert put([theirs["id"]]).status_code == 404


def test_only_the_owner_can_see_or_edit_a_draft(client):
    token = fresh_token(client)
    draft = create_draft(client, token)
    assert client.get(f"/profiles/{draft['id']}").status_code == 404
    assert client.patch(f"/profiles/{draft['id']}", json={"bio": "x"}).status_code == 404
    assert client.post(f"/profiles/{draft['id']}/submit").status_code == 404


def test_draft_can_be_deleted(client):
    token = fresh_token(client)
    draft = create_draft(client, token)
    assert client.delete(f"/profiles/{draft['id']}", headers=auth(token)).status_code == 204
    assert client.get(f"/profiles/{draft['id']}", headers=auth(token)).status_code == 404
    # The photo stays in the library.
    assert len(client.get("/photos", headers=auth(token)).json()) == 1


# ---- submitting ----


def test_new_profile_starts_at_its_owners_age_unless_given_one(client):
    token = fresh_token(client)
    birth_date = date.fromisoformat(client.get("/auth/me", headers=auth(token)).json()["birth_date"])
    default = client.post("/profiles", json={}, headers=auth(token)).json()
    explicit = client.post("/profiles", json={"age": 25}, headers=auth(token)).json()
    assert default["age"] == age_on(birth_date, date.today())
    assert explicit["age"] == 25


def test_submit_requires_name_age_and_a_photo(client):
    token = fresh_token(client)
    draft = client.post("/profiles", json={"label": "empty"}, headers=auth(token)).json()
    # It starts at the owner's age; clear that to see it asked for.
    client.patch(f"/profiles/{draft['id']}", json={"age": None}, headers=auth(token))

    response = client.post(f"/profiles/{draft['id']}/submit", headers=auth(token))
    assert response.status_code == 400
    assert "a name" in response.json()["detail"]
    assert "an age" in response.json()["detail"]
    assert "at least one photo" in response.json()["detail"]


def test_submit_requires_an_adult_age(client):
    token = fresh_token(client)
    draft = create_draft(client, token, age=17)
    response = client.post(f"/profiles/{draft['id']}/submit", headers=auth(token))
    assert response.status_code == 400


def test_new_profile_takes_its_owners_gender_unless_given_one(client):
    token = fresh_token(client)  # signs up as male
    default = client.post("/profiles", json={"label": "a"}, headers=auth(token)).json()
    explicit = client.post(
        "/profiles", json={"label": "b", "gender": "female"}, headers=auth(token)
    ).json()
    assert default["gender"] == "male"
    assert explicit["gender"] == "female"


def test_profile_gender_must_be_a_known_value(client):
    token = fresh_token(client)
    response = client.post(
        "/profiles", json={"label": "a", "gender": "other"}, headers=auth(token)
    )
    assert response.status_code == 422


def test_submit_requires_a_gender(client):
    token = fresh_token(client)
    draft = create_draft(client, token)
    client.patch(f"/profiles/{draft['id']}", json={"gender": None}, headers=auth(token))
    response = client.post(f"/profiles/{draft['id']}/submit", headers=auth(token))
    assert response.status_code == 400
    assert "a gender" in response.json()["detail"]


def test_duplicate_keeps_gender(client):
    token = fresh_token(client)
    profile = create_profile(client, token=token, gender="non-binary")
    copy = client.post(f"/profiles/{profile['id']}/duplicate", headers=auth(token)).json()
    assert copy["gender"] == "non-binary"


def test_duplicate_keeps_languages(client):
    token = fresh_token(client)
    draft = create_draft(client, token)
    client.patch(f"/profiles/{draft['id']}", json={"languages": ["French", "Arabic"]}, headers=auth(token))
    copy = client.post(f"/profiles/{draft['id']}/duplicate", headers=auth(token)).json()
    assert copy["languages"] == ["French", "Arabic"]


def test_submitted_profile_is_locked(client):
    token = fresh_token(client)
    profile = create_profile(client, token=token)
    assert profile["status"] == "submitted"
    assert profile["submitted_at"] is not None
    assert profile["ranking"] is not None

    photo = upload_photo(client, token)
    assert client.patch(
        f"/profiles/{profile['id']}", json={"bio": "changed"}, headers=auth(token)
    ).status_code == 409
    assert client.put(
        f"/profiles/{profile['id']}/photos",
        json={"photos": [{"photo_id": photo["id"]}]},
        headers=auth(token),
    ).status_code == 409
    assert client.post(f"/profiles/{profile['id']}/submit", headers=auth(token)).status_code == 409


def test_label_can_change_after_submitting(client):
    token = fresh_token(client)
    profile = create_profile(client, token=token)
    response = client.patch(f"/profiles/{profile['id']}", json={"label": "renamed"}, headers=auth(token))
    assert response.status_code == 200
    assert response.json()["label"] == "renamed"


def test_duplicate_makes_an_editable_draft_sharing_the_same_photos(client):
    token = fresh_token(client)
    original = create_profile(client, token=token, photos=2, bio="original bio")

    response = client.post(f"/profiles/{original['id']}/duplicate", headers=auth(token))
    assert response.status_code == 201
    copy = response.json()
    assert copy["status"] == "draft"
    assert copy["id"] != original["id"]
    assert copy["label"] == "variant (copy)"
    assert copy["bio"] == "original bio"
    assert copy["elo"] == 1500.0
    assert [p["photo_id"] for p in copy["photos"]] == [p["photo_id"] for p in original["photos"]]
    # Still exactly two photos in the library: shared, not copied.
    assert len(client.get("/photos", headers=auth(token)).json()) == 2

    assert client.patch(
        f"/profiles/{copy['id']}", json={"bio": "new bio"}, headers=auth(token)
    ).status_code == 200


# ---- deleting a submitted profile ----


def test_deleted_profile_disappears_but_its_votes_still_count(client):
    token = fresh_token(client)
    other_owner = fresh_token(client)
    doomed = create_profile(client, token=token)
    other = create_profile(client, token=other_owner)
    client.post("/comparisons", json={"winner_id": doomed["id"], "loser_id": other["id"]})
    # Fetched as its owner, since losing put it in the bottom half.
    other_after_vote = client.get(f"/profiles/{other['id']}", headers=auth(other_owner)).json()

    assert client.delete(f"/profiles/{doomed['id']}", headers=auth(token)).status_code == 204

    # Gone for everyone, its owner included.
    assert client.get(f"/profiles/{doomed['id']}", headers=auth(token)).status_code == 404
    assert client.get(f"/profiles/{doomed['id']}").status_code == 404
    assert doomed["id"] not in {p["id"] for p in client.get("/profiles/mine", headers=auth(token)).json()}
    assert doomed["id"] not in {p["id"] for p in client.get("/profiles", headers=auth(token)).json()}
    # Nothing more can be done with it.
    assert client.delete(f"/profiles/{doomed['id']}", headers=auth(token)).status_code == 404
    assert client.post(f"/profiles/{doomed['id']}/duplicate", headers=auth(token)).status_code == 404

    # The vote it was in still counts for the other profile, which no longer
    # ranks against it.
    other_now = client.get(f"/profiles/{other['id']}", headers=auth(other_owner)).json()
    assert other_now["elo"] == other_after_vote["elo"]
    assert other_now["ranking"]["total_profiles"] == other_after_vote["ranking"]["total_profiles"] - 1


def test_deleted_profiles_photos_go_back_to_private(client):
    token = fresh_token(client)
    doomed = create_profile(client, token=token)
    photo_id = doomed["photos"][0]["photo_id"]
    assert client.get(f"/photos/{photo_id}/image").status_code == 200

    client.delete(f"/profiles/{doomed['id']}", headers=auth(token))

    assert client.get(f"/photos/{photo_id}/image").status_code == 404
    library = client.get("/photos", headers=auth(token)).json()
    assert [(p["id"], p["locked"]) for p in library] == [(photo_id, False)]
    assert client.get(f"/photos/{photo_id}/image", headers=auth(token)).status_code == 200


def test_only_the_owner_can_delete_a_submitted_profile(client):
    profile = create_profile(client)
    win_a_vote(client, profile)
    assert client.delete(f"/profiles/{profile['id']}").status_code == 404
    assert client.get(f"/profiles/{profile['id']}").status_code == 200


# ---- listing & visibility ----


def test_my_profiles_lists_every_status_and_nobody_elses(client):
    token = fresh_token(client)
    draft = create_draft(client, token)
    submitted = create_profile(client, token=token)
    create_profile(client)

    mine = client.get("/profiles/mine", headers=auth(token)).json()
    assert {p["id"] for p in mine} == {draft["id"], submitted["id"]}


def test_leaderboard_shows_public_accounts_rated_profiles_without_labels(anon_client):
    owner = fresh_token(anon_client)
    public = create_profile(anon_client, token=owner, label="private nickname")
    win_a_vote(anon_client, public)
    create_profile(anon_client, token=fresh_token(anon_client, is_public=False))
    create_draft(anon_client, owner)

    leaderboard = anon_client.get("/profiles").json()
    assert [p["id"] for p in leaderboard] == [public["id"]]
    assert leaderboard[0]["label"] == ""
    assert leaderboard[0]["is_mine"] is False
    assert leaderboard[0]["owner_username"] is not None


def test_owner_sees_own_private_profiles_on_the_leaderboard(client):
    token = fresh_token(client, is_public=False)
    private = create_profile(client, token=token)
    win_a_vote(client, private)
    create_draft(client, token)

    own_view = client.get("/profiles", headers=auth(token)).json()
    assert [p["id"] for p in own_view] == [private["id"]]
    assert own_view[0]["is_mine"] is True
    assert client.get(f"/profiles/{private['id']}").status_code == 404


def test_private_profile_still_counts_toward_rank_of_public_profiles(client):
    owner = fresh_token(client)
    private = create_profile(client, token=fresh_token(client, is_public=False))
    public_a = create_profile(client, token=owner)
    public_b = create_profile(client, token=owner)

    # The private profile beats both others, so it has the highest elo of the
    # three, but it should never be returned to another viewer. public_a,
    # last of three, is in the bottom half and off the leaderboard too.
    for winner, loser in [(private, public_a), (private, public_b), (public_b, public_a)]:
        response = client.post(
            "/comparisons", json={"winner_id": winner["id"], "loser_id": loser["id"]}
        )
        assert response.status_code == 200

    profiles = client.get("/profiles").json()
    assert [p["id"] for p in profiles] == [public_b["id"]]
    # total_profiles counts every rated profile, including the hidden one,
    # and the visible profile can't claim rank #1 because of it.
    assert profiles[0]["ranking"]["total_profiles"] == 3
    assert profiles[0]["ranking"]["rank"] == 2


def test_a_profile_without_votes_stays_off_the_leaderboard(client):
    owner = fresh_token(client)
    winner = create_profile(client, token=owner)
    loser = create_profile(client, token=owner)
    vote = {"winner_id": winner["id"], "loser_id": loser["id"]}
    assert client.post("/comparisons", json=vote).status_code == 200

    # Its starting rating puts it second of three, which is in the top half.
    newcomer = create_profile(client, token=owner)
    assert newcomer["ranking"]["rank"] == 2
    assert [p["id"] for p in client.get("/profiles").json()] == [winner["id"]]
    assert [p["id"] for p in client.get("/profiles", headers=auth(owner)).json()] == [winner["id"]]
    assert client.get(f"/profiles/{newcomer['id']}").status_code == 404
    assert client.get(f"/profiles/{newcomer['id']}", headers=auth(owner)).status_code == 200

    # It joins once it has a vote and still ranks high enough.
    vote = {"winner_id": newcomer["id"], "loser_id": loser["id"]}
    assert client.post("/comparisons", json=vote).status_code == 200
    assert {p["id"] for p in client.get("/profiles").json()} == {winner["id"], newcomer["id"]}


def test_leaderboard_hides_the_bottom_half(client):
    owner = fresh_token(client)
    profiles = [create_profile(client, token=owner) for _ in range(4)]
    # A strict order: profile i beats every profile after it.
    for i, winner in enumerate(profiles):
        for loser in profiles[i + 1 :]:
            response = client.post(
                "/comparisons", json={"winner_id": winner["id"], "loser_id": loser["id"]}
            )
            assert response.status_code == 200

    leaderboard = client.get("/profiles").json()
    assert [p["id"] for p in leaderboard] == [profiles[0]["id"], profiles[1]["id"]]
    # Nor can anyone else fetch a bottom-half profile directly. Its owner's
    # leaderboard leaves it out too, but they can still open it themselves.
    assert client.get(f"/profiles/{profiles[3]['id']}").status_code == 404
    assert [p["id"] for p in client.get("/profiles", headers=auth(owner)).json()] == [
        profiles[0]["id"],
        profiles[1]["id"],
    ]
    assert client.get(f"/profiles/{profiles[3]['id']}", headers=auth(owner)).status_code == 200
