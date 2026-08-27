import io

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session, SQLModel, create_engine
from sqlmodel.pool import StaticPool

from app.db import get_session
from app.main import app
from tests.test_api import TINY_PNG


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
        yield client
    app.dependency_overrides.clear()


def signup(client, email: str) -> str:
    response = client.post("/auth/signup", json={"email": email, "password": "password123"})
    return response.json()["access_token"]


def upload(client, token: str, is_public: bool | None = None) -> dict:
    data = {} if is_public is None else {"is_public": str(is_public).lower()}
    response = client.post(
        "/photos",
        files={"file": ("photo.png", io.BytesIO(TINY_PNG), "image/png")},
        data=data,
        headers={"Authorization": f"Bearer {token}"},
    )
    assert response.status_code == 200
    return response.json()


def test_anonymous_user_only_sees_public_photos(client):
    token = signup(client, "owner@example.com")
    public_photo = upload(client, token, is_public=True)
    private_photo = upload(client, token, is_public=False)

    response = client.get("/photos")
    assert response.status_code == 200
    ids = {p["id"] for p in response.json()}
    assert ids == {public_photo["id"]}
    assert private_photo["id"] not in ids


def test_owner_sees_own_private_photos_alongside_public_ones(client):
    owner_token = signup(client, "owner2@example.com")
    other_token = signup(client, "other2@example.com")
    own_private = upload(client, owner_token, is_public=False)
    other_public = upload(client, other_token, is_public=True)
    other_private = upload(client, other_token, is_public=False)

    response = client.get("/photos", headers={"Authorization": f"Bearer {owner_token}"})
    assert response.status_code == 200
    ids = {p["id"] for p in response.json()}
    assert ids == {own_private["id"], other_public["id"]}
    assert other_private["id"] not in ids


def test_anonymous_get_on_private_photo_404s(client):
    token = signup(client, "owner3@example.com")
    private_photo = upload(client, token, is_public=False)

    response = client.get(f"/photos/{private_photo['id']}")
    assert response.status_code == 404


def test_owner_can_toggle_photo_visibility(client):
    token = signup(client, "owner4@example.com")
    photo = upload(client, token, is_public=True)

    response = client.patch(
        f"/photos/{photo['id']}",
        json={"is_public": False},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert response.status_code == 200
    assert response.json()["is_public"] is False

    anon_response = client.get(f"/photos/{photo['id']}")
    assert anon_response.status_code == 404


def test_non_owner_cannot_toggle_photo_visibility(client):
    owner_token = signup(client, "owner5@example.com")
    other_token = signup(client, "other5@example.com")
    photo = upload(client, owner_token, is_public=True)

    response = client.patch(
        f"/photos/{photo['id']}",
        json={"is_public": False},
        headers={"Authorization": f"Bearer {other_token}"},
    )
    assert response.status_code == 403


def test_upload_defaults_to_public_when_unspecified(client):
    token = signup(client, "owner6@example.com")
    photo = upload(client, token)
    assert photo["is_public"] is True


def test_private_photo_still_counts_toward_rank_of_public_photos(client):
    token = signup(client, "owner7@example.com")
    private_photo = upload(client, token, is_public=False)
    public_photo_a = upload(client, token, is_public=True)
    public_photo_b = upload(client, token, is_public=True)

    voter_token = signup(client, "voter7@example.com")

    # The private photo beats both public ones, so it has the highest elo of
    # the three, but it should never be returned to an anonymous viewer.
    for loser in (public_photo_a, public_photo_b):
        response = client.post(
            "/comparisons",
            json={"winner_id": private_photo["id"], "loser_id": loser["id"]},
            headers={"Authorization": f"Bearer {voter_token}"},
        )
        assert response.status_code == 200

    response = client.get("/photos")
    assert response.status_code == 200
    photos = {p["id"]: p for p in response.json()}
    assert set(photos) == {public_photo_a["id"], public_photo_b["id"]}

    # total_photos reflects every photo in the system, including the hidden one.
    assert photos[public_photo_a["id"]]["total_photos"] == 3
    assert photos[public_photo_b["id"]]["total_photos"] == 3

    # Neither visible photo can claim rank #1: the unseen private photo
    # outranks both of them, so their displayed rank must account for it.
    assert photos[public_photo_a["id"]]["rank"] > 1
    assert photos[public_photo_b["id"]]["rank"] > 1


def test_owner_can_delete_own_photo(client):
    token = signup(client, "owner8@example.com")
    photo = upload(client, token)

    response = client.delete(
        f"/photos/{photo['id']}", headers={"Authorization": f"Bearer {token}"}
    )
    assert response.status_code == 204

    assert client.get(f"/photos/{photo['id']}").status_code == 404
    assert client.get(f"/photos/{photo['id']}/image").status_code == 404


def test_non_owner_cannot_delete_photo(client):
    owner_token = signup(client, "owner9@example.com")
    other_token = signup(client, "other9@example.com")
    photo = upload(client, owner_token)

    response = client.delete(
        f"/photos/{photo['id']}", headers={"Authorization": f"Bearer {other_token}"}
    )
    assert response.status_code == 403
    assert client.get(f"/photos/{photo['id']}").status_code == 200


def test_deleting_photo_keeps_comparison_while_other_photo_still_exists(client):
    token = signup(client, "owner10@example.com")
    winner = upload(client, token)
    loser = upload(client, token)
    comparison = client.post(
        "/comparisons",
        json={"winner_id": winner["id"], "loser_id": loser["id"]},
        headers={"Authorization": f"Bearer {signup(client, 'voter10@example.com')}"},
    ).json()

    response = client.delete(
        f"/photos/{winner['id']}", headers={"Authorization": f"Bearer {token}"}
    )
    assert response.status_code == 204

    # loser is still around, so its comparison history (including the entry
    # referencing the now-deleted winner) should be preserved.
    remaining = client.get(
        f"/photos/{loser['id']}/comparisons", headers={"Authorization": f"Bearer {token}"}
    )
    assert [c["id"] for c in remaining.json()] == [comparison["id"]]


def test_deleting_both_photos_in_a_comparison_removes_it(client):
    token = signup(client, "owner12@example.com")
    winner = upload(client, token)
    loser = upload(client, token)
    comparison = client.post(
        "/comparisons",
        json={"winner_id": winner["id"], "loser_id": loser["id"]},
        headers={"Authorization": f"Bearer {signup(client, 'voter12@example.com')}"},
    ).json()

    client.delete(f"/photos/{winner['id']}", headers={"Authorization": f"Bearer {token}"})
    client.delete(f"/photos/{loser['id']}", headers={"Authorization": f"Bearer {token}"})

    all_comparisons = client.get(
        "/comparisons", headers={"Authorization": f"Bearer {token}"}
    ).json()
    assert comparison["id"] not in {c["id"] for c in all_comparisons}


def test_anonymous_user_cannot_delete_photo(client):
    token = signup(client, "owner11@example.com")
    photo = upload(client, token)

    response = client.delete(f"/photos/{photo['id']}")
    assert response.status_code == 401
    assert client.get(f"/photos/{photo['id']}").status_code == 200
