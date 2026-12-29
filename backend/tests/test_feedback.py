"""Feedback on profiles, the feedback queue and Helpful
(docs/design/qualitative-feedback.md, "Feedback";
docs/design/feedback-reputation.md)."""
from datetime import datetime, timedelta, timezone

import pytest
from sqlmodel import select

from app.feedback import DAILY_LIMIT, Standing, standings
from app.models import Feedback, FeedbackSkip, User
from tests.helpers import auth, create_draft, create_profile, fresh_token, signup_body

ADMIN_EMAIL = "boss@example.com"


@pytest.fixture(autouse=True)
def admins(monkeypatch):
    monkeypatch.setenv("ADMIN_EMAILS", ADMIN_EMAIL)


def _me(client, token):
    return client.get("/auth/me", headers=auth(token)).json()


def _give(client, token, profile_id, text="Lead with the beach photo.", **extra):
    return client.post(f"/profiles/{profile_id}/feedback", json={"text": text, **extra}, headers=auth(token))


def _next(client, token):
    return client.get("/feedback/next", headers=auth(token))


def _age(session, feedback_id, days):
    """Pretend a feedback entry was written `days` ago."""
    row = session.get(Feedback, feedback_id)
    row.created_at = datetime.now(timezone.utc) - timedelta(days=days)
    session.add(row)
    session.commit()


# ---- writing ----


def test_giving_feedback(anon_client):
    owner = fresh_token(anon_client)
    profile = create_profile(anon_client, token=owner)
    writer = fresh_token(anon_client)
    response = _give(anon_client, writer, profile["id"], "  Smile more in the first photo.  ")
    assert response.status_code == 201, response.text
    entry = response.json()
    assert entry["text"] == "Smile more in the first photo."
    assert entry["helpful"] is False and entry["edited_at"] is None
    assert entry["writer_username"] == _me(anon_client, writer)["username"]


@pytest.mark.parametrize("text", ["", "   ", "x" * 2001])
def test_feedback_is_1_to_2000_characters(anon_client, text):
    profile = create_profile(anon_client)
    assert _give(anon_client, fresh_token(anon_client), profile["id"], text).status_code == 400


def test_one_entry_per_person_per_profile(anon_client):
    profile = create_profile(anon_client)
    writer = fresh_token(anon_client)
    assert _give(anon_client, writer, profile["id"]).status_code == 201
    assert _give(anon_client, writer, profile["id"], "Again").status_code == 409


def test_only_on_someone_elses_submitted_profile(anon_client):
    owner = fresh_token(anon_client)
    draft = create_draft(anon_client, owner)
    profile = create_profile(anon_client, token=owner)
    assert _give(anon_client, owner, profile["id"]).status_code == 400
    assert _give(anon_client, fresh_token(anon_client), draft["id"]).status_code == 404
    assert _give(anon_client, fresh_token(anon_client), "nope").status_code == 404
    assert anon_client.post(f"/profiles/{profile['id']}/feedback", json={"text": "x"}).status_code == 401


def test_daily_limit(anon_client):
    writer = fresh_token(anon_client)
    for _ in range(DAILY_LIMIT):
        assert _give(anon_client, writer, create_profile(anon_client)["id"]).status_code == 201
    assert _give(anon_client, writer, create_profile(anon_client)["id"]).status_code == 429


def test_the_writer_can_edit_and_delete(anon_client, session):
    owner = fresh_token(anon_client)
    profile = create_profile(anon_client, token=owner)
    writer = fresh_token(anon_client)
    entry = _give(anon_client, writer, profile["id"]).json()
    anon_client.post(f"/feedback/{entry['id']}/helpful", headers=auth(owner))

    edited = anon_client.patch(f"/feedback/{entry['id']}", json={"text": "Better: lead with the dog."}, headers=auth(writer))
    assert edited.status_code == 200
    assert edited.json()["text"] == "Better: lead with the dog."
    assert edited.json()["edited_at"] is not None
    assert edited.json()["helpful"] is True  # a helpful mark stays

    # Nobody else can.
    assert anon_client.patch(f"/feedback/{entry['id']}", json={"text": "x"}, headers=auth(owner)).status_code == 404
    assert anon_client.delete(f"/feedback/{entry['id']}", headers=auth(owner)).status_code == 404

    assert anon_client.delete(f"/feedback/{entry['id']}", headers=auth(writer)).status_code == 204
    assert session.get(Feedback, entry["id"]) is None
    # They can give feedback on it again.
    assert _give(anon_client, writer, profile["id"]).status_code == 201


# ---- the owner's view and Helpful ----


def test_only_the_owner_sees_the_feedback_on_a_profile(anon_client):
    owner = fresh_token(anon_client)
    profile = create_profile(anon_client, token=owner)
    first, second = fresh_token(anon_client), fresh_token(anon_client)
    _give(anon_client, first, profile["id"], "First")
    _give(anon_client, second, profile["id"], "Second")

    entries = anon_client.get(f"/profiles/{profile['id']}/feedback", headers=auth(owner)).json()
    assert [e["entry"]["text"] for e in entries] == ["Second", "First"]  # newest first
    assert anon_client.get(f"/profiles/{profile['id']}/feedback", headers=auth(first)).status_code == 404
    assert anon_client.get(f"/profiles/{profile['id']}/feedback").status_code == 401


def test_helpful_is_the_owners_and_can_be_undone(anon_client):
    owner = fresh_token(anon_client)
    profile = create_profile(anon_client, token=owner)
    writer = fresh_token(anon_client)
    entry = _give(anon_client, writer, profile["id"]).json()

    assert anon_client.post(f"/feedback/{entry['id']}/helpful", headers=auth(writer)).status_code == 404
    assert anon_client.post(f"/feedback/{entry['id']}/helpful", headers=auth(owner)).json()["helpful"] is True
    assert anon_client.post(f"/feedback/{entry['id']}/helpful", headers=auth(owner)).json()["helpful"] is True
    assert anon_client.delete(f"/feedback/{entry['id']}/helpful", headers=auth(owner)).json()["helpful"] is False


def test_user_pages_show_feedback_written_and_marked_helpful(anon_client):
    writer = fresh_token(anon_client)
    for helpful in (True, False):
        owner = fresh_token(anon_client)
        entry = _give(anon_client, writer, create_profile(anon_client, token=owner)["id"]).json()
        if helpful:
            anon_client.post(f"/feedback/{entry['id']}/helpful", headers=auth(owner))
    page = anon_client.get(f"/users/{_me(anon_client, writer)['username']}").json()
    assert (page["feedback_written"], page["feedback_helpful"]) == (2, 1)


# ---- standing ----


def test_standing_is_a_give_to_get_ratio(anon_client, session):
    assert Standing(given=0, received=0).value == 1.0
    assert Standing(given=3, received=1).value == 2.0
    assert Standing(given=25, received=10).value == pytest.approx(26 / 11)
    assert Standing(given=0, received=4).value == 0.2

    me = fresh_token(anon_client)
    my_id = _me(anon_client, me)["id"]
    mine = create_profile(anon_client, token=me)
    for helpful in (True, False, False):
        owner = fresh_token(anon_client)
        entry = _give(anon_client, me, create_profile(anon_client, token=owner)["id"]).json()
        if helpful:
            anon_client.post(f"/feedback/{entry['id']}/helpful", headers=auth(owner))
    received = _give(anon_client, fresh_token(anon_client), mine["id"]).json()

    now = datetime.now(timezone.utc)
    assert standings(session, {my_id}, now)[my_id] == Standing(given=4, received=1)  # 2 + 1 + 1
    # Only the last 30 days count.
    _age(session, received["id"], 31)
    assert standings(session, {my_id}, now)[my_id] == Standing(given=4, received=0)


# ---- the queue ----


def test_the_queue_serves_the_highest_standing_owner_first(anon_client):
    giver = fresh_token(anon_client)
    taker = fresh_token(anon_client)  # has had feedback, given none
    taker_profile = create_profile(anon_client, token=taker)
    _give(anon_client, fresh_token(anon_client), taker_profile["id"])
    newcomer = fresh_token(anon_client)  # standing 1.0
    newcomer_profile = create_profile(anon_client, token=newcomer)
    helper = fresh_token(anon_client)  # gave more than they got
    helper_profile = create_profile(anon_client, token=helper)
    for _ in range(3):
        _give(anon_client, helper, create_profile(anon_client)["id"])

    # helper: (3 + 1) / (0 + 1) = 4; newcomer: 1; taker and the owners of
    # the profiles helper gave feedback on: (0 + 1) / (1 + 1) = 0.5.
    order = []
    while (response := _next(anon_client, giver)).status_code == 200:
        card = response.json()["card"]
        order.append(card["id"])
        anon_client.post("/feedback/skip", json={"profile_id": card["id"]}, headers=auth(giver))
    assert order[:2] == [helper_profile["id"], newcomer_profile["id"]]
    assert taker_profile["id"] in order[2:]


def test_ties_go_to_whoever_has_waited_longest(anon_client):
    giver = fresh_token(anon_client)
    earlier = create_profile(anon_client)
    create_profile(anon_client)
    assert _next(anon_client, giver).json()["card"]["id"] == earlier["id"]


def test_the_owners_profile_with_least_feedback_comes_first(anon_client):
    owner = fresh_token(anon_client)
    busy = create_profile(anon_client, token=owner)
    quiet = create_profile(anon_client, token=owner)
    _give(anon_client, fresh_token(anon_client), busy["id"])
    giver = fresh_token(anon_client)
    assert _next(anon_client, giver).json()["card"]["id"] == quiet["id"]


def test_a_skip_can_be_taken_back(anon_client):
    giver = fresh_token(anon_client)
    profile = create_profile(anon_client)
    anon_client.post("/feedback/skip", json={"profile_id": profile["id"]}, headers=auth(giver))
    assert _next(anon_client, giver).status_code == 404

    assert anon_client.delete(f"/feedback/skip/{profile['id']}", headers=auth(giver)).status_code == 204
    assert _next(anon_client, giver).json()["card"]["id"] == profile["id"]
    # Again, or for a profile that was never skipped: nothing to do.
    assert anon_client.delete(f"/feedback/skip/{profile['id']}", headers=auth(giver)).status_code == 204


def test_the_queue_leaves_out_own_given_skipped_and_suspended(anon_client, session):
    giver = fresh_token(anon_client)
    create_profile(anon_client, token=giver)
    given = create_profile(anon_client)
    _give(anon_client, giver, given["id"])
    skipped = create_profile(anon_client)
    assert anon_client.post("/feedback/skip", json={"profile_id": skipped["id"]}, headers=auth(giver)).status_code == 204
    suspended_owner = fresh_token(anon_client)
    create_profile(anon_client, token=suspended_owner)
    user = session.get(User, _me(anon_client, suspended_owner)["id"])
    user.suspended_at = datetime.now(timezone.utc)
    session.add(user)
    session.commit()

    response = _next(anon_client, giver)
    assert response.status_code == 404
    assert "every profile" in response.json()["detail"]

    # A skip lasts a week.
    skip = session.get(FeedbackSkip, (_me(anon_client, giver)["id"], skipped["id"]))
    skip.skipped_at = datetime.now(timezone.utc) - timedelta(days=8)
    session.add(skip)
    session.commit()
    assert _next(anon_client, giver).json()["card"]["id"] == skipped["id"]


def test_the_queue_names_the_owner_and_says_if_public(anon_client):
    giver = fresh_token(anon_client)
    public = anon_client.post("/auth/signup", json=signup_body("pub@example.com")).json()["access_token"]
    create_profile(anon_client, token=public)
    item = _next(anon_client, giver).json()
    assert item["owner_username"] == _me(anon_client, public)["username"]
    assert "rating" not in item["card"] and "elo" not in item["card"]

    other_giver = fresh_token(anon_client)
    private = fresh_token(anon_client, is_public=False)
    private_profile = create_profile(anon_client, token=private)
    anon_client.post("/feedback/skip", json={"profile_id": _next(anon_client, other_giver).json()["card"]["id"]}, headers=auth(other_giver))
    item = _next(anon_client, other_giver).json()
    # Named, as the design says, but not linked: a private account has no page.
    assert item["card"]["id"] == private_profile["id"]
    assert item["owner_username"] == _me(anon_client, private)["username"] and item["owner_is_public"] is False


def test_the_queue_needs_a_login(anon_client):
    assert anon_client.get("/feedback/next").status_code == 401


# ---- suspension, reports and deletion ----


def test_a_suspended_writers_feedback_is_hidden_from_the_owner(anon_client, session):
    owner = fresh_token(anon_client)
    profile = create_profile(anon_client, token=owner)
    writer = fresh_token(anon_client)
    _give(anon_client, writer, profile["id"])
    user = session.get(User, _me(anon_client, writer)["id"])
    user.suspended_at = datetime.now(timezone.utc)
    session.add(user)
    session.commit()
    assert anon_client.get(f"/profiles/{profile['id']}/feedback", headers=auth(owner)).json() == []


def test_only_the_profiles_owner_can_report_feedback(anon_client, monkeypatch, sent_emails):
    monkeypatch.setenv("ADMIN_EMAILS", ADMIN_EMAIL)
    admin = anon_client.post("/auth/signup", json=signup_body(ADMIN_EMAIL)).json()["access_token"]
    owner = fresh_token(anon_client)
    profile = create_profile(anon_client, token=owner)
    writer = fresh_token(anon_client)
    entry = _give(anon_client, writer, profile["id"], "You look terrible").json()

    def report(token):
        body = {"target_type": "feedback", "target_id": entry["id"], "text": "Rude"}
        return anon_client.post("/reports", json=body, headers=auth(token))

    assert report(writer).status_code == 404
    assert report(fresh_token(anon_client)).status_code == 404
    assert report(owner).status_code == 204

    [shown] = anon_client.get("/admin/reports", headers=auth(admin)).json()
    assert shown["target_type"] == "feedback"
    assert shown["feedback_text"] == "You look terrible"
    assert shown["card"]["id"] == profile["id"]
    assert shown["target_username"] == _me(anon_client, writer)["username"]
    assert "You look terrible" in [e for e in sent_emails if "Report" in e["subject"]][0]["body"]


def test_deleting_a_profile_keeps_bare_feedback_rows(anon_client, session):
    owner = fresh_token(anon_client)
    profile = create_profile(anon_client, token=owner)
    writer = fresh_token(anon_client)
    entry = _give(anon_client, writer, profile["id"]).json()
    anon_client.delete(f"/profiles/{profile['id']}", headers=auth(owner))
    row = session.get(Feedback, entry["id"])
    session.refresh(row)
    assert row.text is None
    writer_id = _me(anon_client, writer)["id"]
    assert standings(session, {writer_id}, datetime.now(timezone.utc))[writer_id].given == 1


def test_deleting_the_writers_account_removes_the_text_but_keeps_the_row(anon_client, session):
    owner = fresh_token(anon_client)
    profile = create_profile(anon_client, token=owner)
    writer = fresh_token(anon_client)
    _give(anon_client, writer, profile["id"])
    anon_client.post("/feedback/skip", json={"profile_id": create_profile(anon_client)["id"]}, headers=auth(writer))
    anon_client.request("DELETE", "/auth/me", json={"password": "password123"}, headers=auth(writer))

    [thread] = anon_client.get(f"/profiles/{profile['id']}/feedback", headers=auth(owner)).json()
    assert thread["entry"]["text"] is None and thread["entry"]["writer_username"] is None
    assert session.exec(select(FeedbackSkip)).all() == []


# ---- from the voting page ----


def test_your_own_feedback_on_a_pair(anon_client, session):
    first, second = create_profile(anon_client), create_profile(anon_client)
    me = fresh_token(anon_client)
    mine = _give(anon_client, me, first["id"], "From the voting page", source="compare").json()
    _give(anon_client, fresh_token(anon_client), second["id"], "Someone else's")

    response = anon_client.get(
        f"/feedback/mine?profile_ids={first['id']}&profile_ids={second['id']}", headers=auth(me)
    )
    assert response.status_code == 200
    assert [(f["id"], f["text"]) for f in response.json()] == [(mine["id"], "From the voting page")]
    assert session.get(Feedback, mine["id"]).source == "compare"
    assert anon_client.get("/feedback/mine", headers=auth(me)).json() == []
    assert anon_client.get(f"/feedback/mine?profile_ids={first['id']}").status_code == 401


def test_feedback_from_the_voting_page_counts_like_any_other(anon_client, session):
    owner = fresh_token(anon_client)
    profile = create_profile(anon_client, token=owner)
    writer = fresh_token(anon_client)
    _give(anon_client, writer, profile["id"], "Nice", source="compare")
    owner_id, writer_id = _me(anon_client, owner)["id"], _me(anon_client, writer)["id"]
    now = datetime.now(timezone.utc)
    result = standings(session, {owner_id, writer_id}, now)
    assert result[writer_id].given == 1 and result[owner_id].received == 1
    assert _give(anon_client, fresh_token(anon_client), profile["id"], source="elsewhere").status_code == 422
