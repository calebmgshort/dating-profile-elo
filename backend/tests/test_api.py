import io
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session, SQLModel, create_engine
from sqlmodel.pool import StaticPool

from app.db import get_session
from app.main import app


# A minimal valid 1x1 red PNG, used as a stand-in upload file across tests.
TINY_PNG = bytes.fromhex(
    "89504e470d0a1a0a0000000d49484452000000010000000108020000009077"
    "53de0000000c4944415478da6360f8cf000001010001a7e6c8c0000000004"
    "9454e44ae426082"
)


@pytest.fixture(name="client")
def client_fixture(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)

    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    SQLModel.metadata.create_all(engine)

    def get_session_override():
        with Session(engine) as session:
            yield session

    app.dependency_overrides[get_session] = get_session_override
    with TestClient(app) as client:
        signup = client.post(
            "/auth/signup", json={"email": "test@example.com", "password": "password123"}
        )
        client.headers["Authorization"] = f"Bearer {signup.json()['access_token']}"
        yield client
    app.dependency_overrides.clear()


def _fresh_token(client) -> str:
    response = client.post(
        "/auth/signup",
        json={"email": f"uploader-{uuid4().hex}@example.com", "password": "password123"},
    )
    assert response.status_code == 200
    return response.json()["access_token"]


def create_photo(client, *, token: str | None = None) -> dict:
    # Photos are uploaded by a throwaway user by default, so the fixture's
    # main user stays a pure voter - they're never blocked from comparing a
    # pair by the "can't vote on your own photo" rule.
    if token is None:
        token = _fresh_token(client)
    response = client.post(
        "/photos",
        files={"file": ("photo.png", io.BytesIO(TINY_PNG), "image/png")},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert response.status_code == 200
    return response.json()


def test_upload_photo_starts_at_1500(client):
    photo = create_photo(client)
    assert photo["elo"] == 1500.0
    assert photo["rating_deviation"] == 350.0
    assert photo["games_played"] == 0
    assert photo["is_public"] is True


def test_upload_photo_rejects_unsupported_type(client):
    response = client.post(
        "/photos",
        files={"file": ("doc.txt", io.BytesIO(b"not an image"), "text/plain")},
    )
    assert response.status_code == 400


def test_get_photo_image_returns_uploaded_bytes(client):
    photo = create_photo(client)
    response = client.get(f"/photos/{photo['id']}/image")
    assert response.status_code == 200
    assert response.content == TINY_PNG


def test_list_photos_returns_all_created(client):
    p1 = create_photo(client)
    p2 = create_photo(client)

    response = client.get("/photos")
    assert response.status_code == 200
    ids = {p["id"] for p in response.json()}
    assert ids == {p1["id"], p2["id"]}


def test_comparison_updates_both_elos_and_rds(client):
    # both photos are brand new (rd=350), so this is a first-comparison
    # update for both sides.
    winner = create_photo(client)
    loser = create_photo(client)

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

    winner_after = client.get(f"/photos/{winner['id']}").json()
    loser_after = client.get(f"/photos/{loser['id']}").json()
    assert winner_after["elo"] == comparison["winner_elo_after"]
    assert loser_after["elo"] == comparison["loser_elo_after"]
    assert winner_after["rating_deviation"] == comparison["winner_rd_after"]
    assert loser_after["rating_deviation"] == comparison["loser_rd_after"]
    assert winner_after["games_played"] == 1
    assert loser_after["games_played"] == 1


def test_draw_marks_comparison_and_pulls_ratings_together(client):
    photo_a = create_photo(client)
    photo_b = create_photo(client)

    response = client.post(
        "/comparisons",
        json={"winner_id": photo_a["id"], "loser_id": photo_b["id"], "draw": True},
    )
    assert response.status_code == 200
    comparison = response.json()
    assert comparison["draw"] is True
    # equal starting ratings, so a tie leaves both unchanged
    assert comparison["winner_elo_after"] == pytest.approx(comparison["winner_elo_before"])
    assert comparison["loser_elo_after"] == pytest.approx(comparison["loser_elo_before"])

    a_after = client.get(f"/photos/{photo_a['id']}").json()
    b_after = client.get(f"/photos/{photo_b['id']}").json()
    assert a_after["games_played"] == 1
    assert b_after["games_played"] == 1


def test_non_draw_comparison_is_marked_as_such(client):
    winner = create_photo(client)
    loser = create_photo(client)
    response = client.post(
        "/comparisons", json={"winner_id": winner["id"], "loser_id": loser["id"]}
    )
    assert response.json()["draw"] is False


def test_established_photo_moves_less_than_fresh_photo(client):
    veteran = create_photo(client)
    for _ in range(30):
        opponent = create_photo(client)
        client.post(
            "/comparisons", json={"winner_id": veteran["id"], "loser_id": opponent["id"]}
        )

    veteran_before = client.get(f"/photos/{veteran['id']}").json()
    assert veteran_before["games_played"] == 30
    assert veteran_before["rating_deviation"] < 350.0

    newcomer = create_photo(client)
    response = client.post(
        "/comparisons", json={"winner_id": veteran["id"], "loser_id": newcomer["id"]}
    )
    comparison = response.json()

    # the established veteran (low RD) should move far less than the
    # brand-new newcomer (RD still 350) for this identical result.
    veteran_gain = comparison["winner_elo_after"] - comparison["winner_elo_before"]
    newcomer_loss = comparison["loser_elo_before"] - comparison["loser_elo_after"]
    assert veteran_gain < newcomer_loss


def test_comparison_log_appears_in_photo_history(client):
    winner = create_photo(client)
    loser = create_photo(client)
    client.post("/comparisons", json={"winner_id": winner["id"], "loser_id": loser["id"]})

    winner_comparisons = client.get(f"/photos/{winner['id']}/comparisons").json()
    loser_comparisons = client.get(f"/photos/{loser['id']}/comparisons").json()

    assert len(winner_comparisons) == 1
    assert len(loser_comparisons) == 1
    assert winner_comparisons[0]["id"] == loser_comparisons[0]["id"]


def test_cannot_compare_photo_against_itself(client):
    photo = create_photo(client)
    response = client.post(
        "/comparisons", json={"winner_id": photo["id"], "loser_id": photo["id"]}
    )
    assert response.status_code == 400


def test_comparison_with_unknown_photo_404s(client):
    photo = create_photo(client)
    response = client.post(
        "/comparisons", json={"winner_id": photo["id"], "loser_id": "does-not-exist"}
    )
    assert response.status_code == 404


def test_next_comparison_requires_two_photos(client):
    response = client.get("/comparisons/next")
    assert response.status_code == 404

    create_photo(client)
    response = client.get("/comparisons/next")
    assert response.status_code == 404


def test_next_comparison_returns_two_distinct_photos(client):
    p1 = create_photo(client)
    p2 = create_photo(client)

    response = client.get("/comparisons/next")
    assert response.status_code == 200
    pair = response.json()
    ids = {pair["photo_a"]["id"], pair["photo_b"]["id"]}
    assert ids == {p1["id"], p2["id"]}


def test_next_comparison_never_repeats_a_compared_pair(client):
    photos = [create_photo(client) for _ in range(3)]
    seen_pairs = set()

    for _ in range(3):
        response = client.get("/comparisons/next")
        assert response.status_code == 200
        pair = response.json()
        a_id, b_id = pair["photo_a"]["id"], pair["photo_b"]["id"]
        pair_key = frozenset({a_id, b_id})
        assert pair_key not in seen_pairs
        seen_pairs.add(pair_key)

        client.post("/comparisons", json={"winner_id": a_id, "loser_id": b_id})

    # all 3 possible pairs among 3 photos have now been compared
    response = client.get("/comparisons/next")
    assert response.status_code == 404


def test_cannot_vote_on_a_comparison_involving_your_own_photo(client):
    my_token = _fresh_token(client)
    mine = create_photo(client, token=my_token)
    theirs = create_photo(client)

    response = client.post(
        "/comparisons",
        json={"winner_id": mine["id"], "loser_id": theirs["id"]},
        headers={"Authorization": f"Bearer {my_token}"},
    )
    assert response.status_code == 403

    # ...and it doesn't matter which side of the pair the photo is on.
    response = client.post(
        "/comparisons",
        json={"winner_id": theirs["id"], "loser_id": mine["id"]},
        headers={"Authorization": f"Bearer {my_token}"},
    )
    assert response.status_code == 403


def test_comparison_records_the_voter_who_cast_it(client):
    voter = client.post(
        "/auth/signup", json={"email": "voter@example.com", "password": "password123"}
    ).json()
    winner = create_photo(client)
    loser = create_photo(client)

    response = client.post(
        "/comparisons",
        json={"winner_id": winner["id"], "loser_id": loser["id"]},
        headers={"Authorization": f"Bearer {voter['access_token']}"},
    )
    assert response.status_code == 200
    assert response.json()["voter_id"] == voter["user"]["id"]


def test_next_comparison_never_offers_your_own_photo(client):
    my_token = _fresh_token(client)
    mine = create_photo(client, token=my_token)
    theirs_a = create_photo(client)
    theirs_b = create_photo(client)

    seen_ids = set()
    for _ in range(5):
        response = client.get(
            "/comparisons/next", headers={"Authorization": f"Bearer {my_token}"}
        )
        assert response.status_code == 200
        pair = response.json()
        seen_ids.update({pair["photo_a"]["id"], pair["photo_b"]["id"]})

    assert mine["id"] not in seen_ids
    assert seen_ids == {theirs_a["id"], theirs_b["id"]}


def test_next_comparison_404s_when_only_your_own_photos_remain(client):
    my_token = _fresh_token(client)
    create_photo(client, token=my_token)
    create_photo(client, token=my_token)

    response = client.get(
        "/comparisons/next", headers={"Authorization": f"Bearer {my_token}"}
    )
    assert response.status_code == 404


def test_another_voter_is_still_offered_a_pair_someone_else_compared(client):
    p1 = create_photo(client)
    p2 = create_photo(client)
    client.post("/comparisons", json={"winner_id": p1["id"], "loser_id": p2["id"]})
    assert client.get("/comparisons/next").status_code == 404

    other_voter = _fresh_token(client)
    response = client.get(
        "/comparisons/next", headers={"Authorization": f"Bearer {other_voter}"}
    )
    assert response.status_code == 200
    pair = response.json()
    assert {pair["photo_a"]["id"], pair["photo_b"]["id"]} == {p1["id"], p2["id"]}


def test_votes_from_many_voters_shrink_rd_more_than_one_voter_repeating(client):
    # Ten wins from one voter tell us mostly about that voter's taste; ten
    # wins from ten different voters tell us about the crowd's.
    one_voter_photo = create_photo(client)
    many_voters_photo = create_photo(client)
    for _ in range(10):
        client.post(
            "/comparisons",
            json={"winner_id": one_voter_photo["id"], "loser_id": create_photo(client)["id"]},
        )
        client.post(
            "/comparisons",
            json={"winner_id": many_voters_photo["id"], "loser_id": create_photo(client)["id"]},
            headers={"Authorization": f"Bearer {_fresh_token(client)}"},
        )

    one_voter_after = client.get(f"/photos/{one_voter_photo['id']}").json()
    many_voters_after = client.get(f"/photos/{many_voters_photo['id']}").json()
    assert many_voters_after["rating_deviation"] < one_voter_after["rating_deviation"]
    assert many_voters_after["elo"] > one_voter_after["elo"]
