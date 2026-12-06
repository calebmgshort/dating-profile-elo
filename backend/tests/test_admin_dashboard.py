"""The admin dashboard: /admin/overview, /admin/users and /admin/messages."""
import pytest

from tests.helpers import auth, create_profile, fresh_token, signup_body

ADMIN_EMAIL = "boss@example.com"


@pytest.fixture(autouse=True)
def admins(monkeypatch):
    monkeypatch.setenv("ADMIN_EMAILS", ADMIN_EMAIL)
    monkeypatch.setenv("ANALYTICS_EXCLUDE_EMAILS", "")


@pytest.fixture(name="admin")
def admin_fixture(anon_client):
    return anon_client.post("/auth/signup", json=signup_body(ADMIN_EMAIL)).json()["access_token"]


@pytest.mark.parametrize("path", ["/admin/overview", "/admin/users", "/admin/messages"])
def test_only_admins_see_the_dashboard(anon_client, path):
    assert anon_client.get(path).status_code == 401
    assert anon_client.get(path, headers=auth(fresh_token(anon_client))).status_code == 403


def test_the_overview_counts_this_weeks_use(anon_client, admin):
    owner = fresh_token(anon_client)
    first = create_profile(anon_client, token=owner)
    second = create_profile(anon_client, token=owner)
    voter = fresh_token(anon_client)
    vote = anon_client.post(
        "/comparisons", json={"winner_id": first["id"], "loser_id": second["id"]}, headers=auth(voter)
    )
    assert vote.status_code in (200, 201), vote.text

    response = anon_client.get("/admin/overview", headers=auth(admin))
    assert response.status_code == 200, response.text
    data = response.json()
    headline = {row["label"]: row["this"] for row in data["headline"]}
    assert headline["Votes"] == 1
    assert headline["Profiles submitted"] == 2
    assert data["now"]["users"] == 3
    assert data["now"]["submitted_profiles"] == 2
    assert data["pool"]["in_pool"] == 2
    assert len(data["trend"]) == 30
    assert data["trend"][-1]["votes"] == 1
    assert [row["label"] for row in data["funnel"]][0] == "Signed up"


def test_the_overview_takes_a_week(anon_client, admin):
    assert anon_client.get("/admin/overview?week=last", headers=auth(admin)).status_code == 200
    dated = anon_client.get("/admin/overview?week=2026-11-11", headers=auth(admin)).json()
    assert dated["week_start"] == "2026-11-09"
    assert anon_client.get("/admin/overview?week=someday", headers=auth(admin)).status_code == 400


def test_users_are_listed_newest_first_and_searchable(anon_client, admin):
    owner = fresh_token(anon_client)
    create_profile(anon_client, token=owner)
    owner_name = anon_client.get("/auth/me", headers=auth(owner)).json()["username"]

    page = anon_client.get("/admin/users", headers=auth(admin)).json()
    assert page["total"] == 2
    newest = page["users"][0]
    assert newest["username"] == owner_name
    assert newest["submitted_profiles"] == 1
    assert page["users"][1]["is_admin"] is True

    found = anon_client.get(f"/admin/users?q={owner_name.upper()}", headers=auth(admin)).json()
    assert [u["username"] for u in found["users"]] == [owner_name]
    assert anon_client.get("/admin/users?q=nobody-like-this", headers=auth(admin)).json()["total"] == 0


def test_users_show_reports_against_them(anon_client, admin):
    them = fresh_token(anon_client)
    their_id = anon_client.get("/auth/me", headers=auth(them)).json()["id"]
    reporter = fresh_token(anon_client)
    anon_client.post(
        "/reports", json={"target_type": "user", "target_id": their_id, "text": "Rude"}, headers=auth(reporter)
    )

    row = next(u for u in anon_client.get("/admin/users", headers=auth(admin)).json()["users"] if u["id"] == their_id)
    assert (row["reports"], row["open_reports"]) == (1, 1)


def test_contact_messages_are_listed_with_a_way_to_reply(anon_client, admin):
    anon_client.post("/contact", json={"message": "The vote page is broken", "contact_email": "me@example.com"})
    sender = fresh_token(anon_client)
    anon_client.post("/contact", json={"message": "Love it, thanks a lot"}, headers=auth(sender))

    messages = anon_client.get("/admin/messages", headers=auth(admin)).json()
    assert [m["message"] for m in messages] == ["Love it, thanks a lot", "The vote page is broken"]
    assert messages[0]["sender_username"] is not None and messages[0]["reply_to"].endswith("@example.com")
    assert messages[1]["sender_username"] is None and messages[1]["reply_to"] == "me@example.com"
