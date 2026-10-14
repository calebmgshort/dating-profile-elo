import pytest
from sqlmodel import Session, SQLModel, create_engine, select
from sqlmodel.pool import StaticPool

from app.elo import INITIAL_RATING_DEVIATION, STARTING_ELO
from app.models import Comparison, Photo, User, VoterPhotoInformation
from app.replay import recompute_ratings
from tests.test_api import client_fixture, create_photo, _fresh_token  # noqa: F401


@pytest.fixture(name="session")
def session_fixture():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    SQLModel.metadata.create_all(engine)
    with Session(engine) as session:
        yield session


def _snapshot(session):
    photos = {p.id: (p.elo, p.rating_deviation, p.games_played) for p in session.exec(select(Photo)).all()}
    information = {
        (row.photo_id, row.voter_id): row.information
        for row in session.exec(select(VoterPhotoInformation)).all()
    }
    return photos, information


def test_replay_reproduces_ratings_built_up_vote_by_vote(client):
    from app.db import get_session
    from app.main import app

    photos = [create_photo(client) for _ in range(4)]
    voters = [None, _fresh_token(client)]
    for voter in voters:
        headers = {} if voter is None else {"Authorization": f"Bearer {voter}"}
        for winner, loser in [(0, 1), (0, 2), (1, 2), (3, 0)]:
            client.post(
                "/comparisons",
                json={"winner_id": photos[winner]["id"], "loser_id": photos[loser]["id"]},
                headers=headers,
            )
    client.post(
        "/comparisons",
        json={"winner_id": photos[1]["id"], "loser_id": photos[3]["id"], "draw": True},
    )

    session = next(app.dependency_overrides[get_session]())
    before_photos, before_information = _snapshot(session)

    assert recompute_ratings(session) == 9
    after_photos, after_information = _snapshot(session)
    assert after_photos.keys() == before_photos.keys()
    for photo_id, values in before_photos.items():
        assert after_photos[photo_id] == pytest.approx(values)
    assert after_information.keys() == before_information.keys()
    for key, value in before_information.items():
        assert after_information[key] == pytest.approx(value)


def test_replay_overwrites_stale_ratings_and_history(session):
    voter = User(email="v@example.com", password_hash="x")
    winner = Photo(filename="a", content_type="image/png", elo=1234.0, rating_deviation=99.0, games_played=7)
    loser = Photo(filename="b", content_type="image/png")
    untouched = Photo(filename="c", content_type="image/png", elo=1800.0, rating_deviation=50.0, games_played=3)
    session.add_all([voter, winner, loser, untouched])
    session.commit()
    session.add(Comparison(
        voter_id=voter.id, winner_id=winner.id, loser_id=loser.id,
        winner_elo_before=0, loser_elo_before=0, winner_elo_after=0, loser_elo_after=0,
        winner_rd_before=0, loser_rd_before=0, winner_rd_after=0, loser_rd_after=0,
    ))
    session.commit()

    recompute_ratings(session)

    assert winner.elo > STARTING_ELO and winner.games_played == 1
    assert loser.elo < STARTING_ELO and loser.games_played == 1
    assert (untouched.elo, untouched.rating_deviation, untouched.games_played) == (
        STARTING_ELO, INITIAL_RATING_DEVIATION, 0,
    )
    comparison = session.exec(select(Comparison)).one()
    assert comparison.winner_elo_before == STARTING_ELO
    assert comparison.winner_elo_after == pytest.approx(winner.elo)
    assert comparison.loser_rd_after == pytest.approx(loser.rating_deviation)
