from datetime import date

import pytest
from sqlmodel import select

from app.elo import INITIAL_RATING_DEVIATION, STARTING_ELO
from app.models import SUBMITTED, Comparison, Profile, User, VoterProfileInformation
from app.replay import recompute_ratings
from tests.helpers import auth, create_profile, fresh_token


def _snapshot(session):
    profiles = {p.id: (p.elo, p.rating_deviation, p.games_played) for p in session.exec(select(Profile)).all()}
    information = {
        (row.profile_id, row.voter_id): row.information
        for row in session.exec(select(VoterProfileInformation)).all()
    }
    return profiles, information


def test_replay_reproduces_ratings_built_up_vote_by_vote(client, session):
    profiles = [create_profile(client) for _ in range(4)]
    voters = [None, fresh_token(client)]
    for voter in voters:
        headers = {} if voter is None else auth(voter)
        for winner, loser in [(0, 1), (0, 2), (1, 2), (3, 0)]:
            client.post(
                "/comparisons",
                json={"winner_id": profiles[winner]["id"], "loser_id": profiles[loser]["id"]},
                headers=headers,
            )
    client.post(
        "/comparisons",
        json={"winner_id": profiles[1]["id"], "loser_id": profiles[3]["id"], "draw": True},
    )

    before_profiles, before_information = _snapshot(session)

    assert recompute_ratings(session) == 9
    after_profiles, after_information = _snapshot(session)
    assert after_profiles.keys() == before_profiles.keys()
    for profile_id, values in before_profiles.items():
        assert after_profiles[profile_id] == pytest.approx(values)
    assert after_information.keys() == before_information.keys()
    for key, value in before_information.items():
        assert after_information[key] == pytest.approx(value)


def test_replay_overwrites_stale_ratings_and_history(session):
    voter = User(email="v@example.com", password_hash="x", gender="male", birth_date=date(1990, 1, 1))
    owner = User(email="o@example.com", password_hash="x", gender="female", birth_date=date(1990, 1, 1))
    session.add_all([voter, owner])
    session.commit()

    def profile(**rating):
        return Profile(owner_id=owner.id, label="p", status=SUBMITTED, **rating)

    winner = profile(elo=1234.0, rating_deviation=99.0, games_played=7)
    loser = profile()
    untouched = profile(elo=1800.0, rating_deviation=50.0, games_played=3)
    session.add_all([winner, loser, untouched])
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
