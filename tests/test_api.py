import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session, SQLModel, create_engine
from sqlmodel.pool import StaticPool

from app.db import get_session
from app.main import app


@pytest.fixture(name="client")
def client_fixture():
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


def create_player(client) -> dict:
    response = client.post("/players")
    assert response.status_code == 200
    return response.json()


def test_create_player_starts_at_1500(client):
    player = create_player(client)
    assert player["elo"] == 1500.0


def test_list_players_returns_all_created(client):
    p1 = create_player(client)
    p2 = create_player(client)

    response = client.get("/players")
    assert response.status_code == 200
    ids = {p["id"] for p in response.json()}
    assert ids == {p1["id"], p2["id"]}


def test_match_updates_both_elos_correctly(client):
    # both players are brand new (0 games played), so both are
    # provisional and use K=40.
    winner = create_player(client)
    loser = create_player(client)

    response = client.post(
        "/matches", json={"winner_id": winner["id"], "loser_id": loser["id"]}
    )
    assert response.status_code == 200
    match = response.json()

    assert match["winner_elo_before"] == 1500.0
    assert match["loser_elo_before"] == 1500.0
    assert match["winner_k_factor"] == 40
    assert match["loser_k_factor"] == 40
    assert match["winner_elo_after"] == 1520.0
    assert match["loser_elo_after"] == 1480.0

    winner_after = client.get(f"/players/{winner['id']}").json()
    loser_after = client.get(f"/players/{loser['id']}").json()
    assert winner_after["elo"] == 1520.0
    assert loser_after["elo"] == 1480.0
    assert winner_after["games_played"] == 1
    assert loser_after["games_played"] == 1


def test_established_player_moves_less_than_provisional_player(client):
    veteran = create_player(client)
    for _ in range(30):
        opponent = create_player(client)
        client.post(
            "/matches", json={"winner_id": veteran["id"], "loser_id": opponent["id"]}
        )

    veteran = client.get(f"/players/{veteran['id']}").json()
    assert veteran["games_played"] == 30

    newcomer = create_player(client)
    response = client.post(
        "/matches", json={"winner_id": veteran["id"], "loser_id": newcomer["id"]}
    )
    match = response.json()

    # veteran is established (K=16), newcomer is provisional (K=40)
    assert match["winner_k_factor"] == 16
    assert match["loser_k_factor"] == 40


def test_match_log_appears_in_player_history(client):
    winner = create_player(client)
    loser = create_player(client)
    client.post("/matches", json={"winner_id": winner["id"], "loser_id": loser["id"]})

    winner_matches = client.get(f"/players/{winner['id']}/matches").json()
    loser_matches = client.get(f"/players/{loser['id']}/matches").json()

    assert len(winner_matches) == 1
    assert len(loser_matches) == 1
    assert winner_matches[0]["id"] == loser_matches[0]["id"]


def test_cannot_match_player_against_self(client):
    player = create_player(client)
    response = client.post(
        "/matches", json={"winner_id": player["id"], "loser_id": player["id"]}
    )
    assert response.status_code == 400


def test_match_with_unknown_player_404s(client):
    player = create_player(client)
    response = client.post(
        "/matches", json={"winner_id": player["id"], "loser_id": "does-not-exist"}
    )
    assert response.status_code == 404
