"""Gender and birth date, which accounts may not have given yet
(docs/design/lighter-signup.md)."""
from sqlmodel import select

from app.models import User
from tests.helpers import auth, fresh_token


def _forget_details(session):
    """Clear both, as for an account that hasn't said yet."""
    for user in session.exec(select(User)).all():
        user.gender = None
        user.birth_date = None
        session.add(user)
    session.commit()


def test_an_account_without_details_reads_as_null(anon_client, session):
    token = fresh_token(anon_client)
    _forget_details(session)
    me = anon_client.get("/auth/me", headers=auth(token))
    assert me.status_code == 200, me.text
    assert me.json()["gender"] is None and me.json()["birth_date"] is None


def test_a_new_profile_without_the_owners_gender_has_none(anon_client, session):
    token = fresh_token(anon_client)
    _forget_details(session)
    response = anon_client.post("/profiles", json={"label": "first"}, headers=auth(token))
    assert response.status_code == 201, response.text
    assert response.json()["gender"] is None
