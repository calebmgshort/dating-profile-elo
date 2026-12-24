"""Reporting and moderation (docs/design/qualitative-feedback.md,
section 6)."""

import pytest
from sqlmodel import select

from app.models import Report
from app.pairing import votable_profiles
from tests.helpers import auth, create_draft, create_profile, fresh_token, signup_body

ADMIN_EMAIL = "boss@example.com"


@pytest.fixture(autouse=True)
def admins(monkeypatch):
    monkeypatch.setenv("ADMIN_EMAILS", f"{ADMIN_EMAIL}, second@example.com")
    monkeypatch.setenv("SITE_URL", "https://site.example")


@pytest.fixture(name="admin")
def admin_fixture(anon_client):
    response = anon_client.post("/auth/signup", json=signup_body(ADMIN_EMAIL))
    assert response.json()["user"]["is_admin"] is True
    return response.json()["access_token"]


def _me(client, token):
    return client.get("/auth/me", headers=auth(token)).json()


def _report(client, token, target_type, target_id, text="This isn't a real person"):
    return client.post(
        "/reports", json={"target_type": target_type, "target_id": target_id, "text": text}, headers=auth(token)
    )


def _open_reports(client, admin):
    response = client.get("/admin/reports", headers=auth(admin))
    assert response.status_code == 200, response.text
    return response.json()


def _resolve(client, admin, report_id, action, message=None):
    if message is None:
        message = "You broke the rules" if action == "suspend" else ""
    response = client.post(
        f"/admin/reports/{report_id}/resolve", json={"action": action, "message": message}, headers=auth(admin)
    )
    assert response.status_code == 200, response.text
    return response.json()


def _report_and_get(client, admin, target_type, target_id):
    assert _report(client, fresh_token(client), target_type, target_id).status_code == 204
    return _open_reports(client, admin)[-1]


# ---- reporting ----


def test_a_report_is_saved_and_emailed_to_every_admin(anon_client, session, sent_emails):
    owner = fresh_token(anon_client)
    profile = create_profile(anon_client, token=owner, display_name="Jordan", bio="Hi there")
    reporter = fresh_token(anon_client)

    assert _report(anon_client, reporter, "profile", profile["id"], "  Photos are of a celebrity  ").status_code == 204

    report = session.exec(select(Report)).one()
    assert report.text == "Photos are of a celebrity"
    assert report.target_user_id == _me(anon_client, owner)["id"]
    assert report.status == "open"

    reports = [e for e in sent_emails if "Report" in e["subject"]]
    assert sorted(e["to"] for e in reports) == [ADMIN_EMAIL, "second@example.com"]
    email = reports[0]
    assert email["subject"] == "[Profile Lab] Report: Photos are of a celebrity"
    assert "Photos are of a celebrity" in email["body"]
    assert _me(anon_client, owner)["username"] in email["body"]
    assert _me(anon_client, reporter)["username"] in email["body"]
    assert "Jordan" in email["body"] and "Hi there" in email["body"]
    assert "https://site.example/admin/reports" in email["body"]


def test_a_long_reports_subject_is_cut_short(anon_client, sent_emails):
    profile = create_profile(anon_client)
    _report(anon_client, fresh_token(anon_client), "profile", profile["id"], "x" * 500)
    subject = sent_emails[-1]["subject"]
    assert subject.endswith("...") and len(subject) < 100


def test_reporting_the_same_thing_twice_does_nothing(anon_client, session, sent_emails):
    profile = create_profile(anon_client)
    reporter = fresh_token(anon_client)
    _report(anon_client, reporter, "profile", profile["id"])
    sent = len(sent_emails)
    assert _report(anon_client, reporter, "profile", profile["id"], "again").status_code == 204
    assert len(session.exec(select(Report)).all()) == 1
    assert len(sent_emails) == sent


@pytest.mark.parametrize("text", ["", "   ", "x" * 2001])
def test_report_text_is_1_to_2000_characters(anon_client, text):
    profile = create_profile(anon_client)
    assert _report(anon_client, fresh_token(anon_client), "profile", profile["id"], text).status_code == 400


def test_reporting_hides_nothing_until_an_admin_acts(anon_client, session):
    profile = create_profile(anon_client)
    me = fresh_token(anon_client)
    _report(anon_client, me, "profile", profile["id"], "Fake")
    assert profile["id"] in {p.id for p in votable_profiles(session, _me(anon_client, me)["id"])}


def test_a_single_character_is_enough(anon_client):
    profile = create_profile(anon_client)
    assert _report(anon_client, fresh_token(anon_client), "profile", profile["id"], "?").status_code == 204


def test_reporting_needs_a_login(anon_client):
    profile = create_profile(anon_client)
    response = anon_client.post("/reports", json={"target_type": "profile", "target_id": profile["id"], "text": "x"})
    assert response.status_code == 401


def test_cant_report_your_own_things(anon_client):
    owner = fresh_token(anon_client)
    profile = create_profile(anon_client, token=owner)
    assert _report(anon_client, owner, "profile", profile["id"]).status_code == 400
    assert _report(anon_client, owner, "user", _me(anon_client, owner)["id"]).status_code == 400


def test_only_reportable_things_can_be_reported(anon_client):
    owner = fresh_token(anon_client)
    draft = create_draft(anon_client, owner)
    reporter = fresh_token(anon_client)
    assert _report(anon_client, reporter, "profile", draft["id"]).status_code == 404
    assert _report(anon_client, reporter, "profile", "nope").status_code == 404
    assert _report(anon_client, reporter, "user", "nope").status_code == 404
    assert _report(anon_client, reporter, "badge", "nope").status_code == 422
    # Photos aren't reported on their own, only the profile they're on.
    assert _report(anon_client, reporter, "photo", draft["photos"][0]["photo_id"]).status_code == 422


def test_usernames_can_be_reported(anon_client, session):
    owner = fresh_token(anon_client)
    reporter = fresh_token(anon_client)
    assert _report(anon_client, reporter, "user", _me(anon_client, owner)["id"], "Offensive name").status_code == 204
    owner_id = _me(anon_client, owner)["id"]
    assert {r.target_user_id for r in session.exec(select(Report)).all()} == {owner_id}


# ---- admins ----


def test_only_admins_see_reports(anon_client):
    assert anon_client.get("/admin/reports", headers=auth(fresh_token(anon_client))).status_code == 403
    assert anon_client.get("/admin/reports").status_code == 401
    assert _me(anon_client, fresh_token(anon_client))["is_admin"] is False


def test_open_reports_come_oldest_first_with_what_was_reported(anon_client, admin):
    first = create_profile(anon_client, display_name="First")
    second = create_profile(anon_client, display_name="Second")
    _report(anon_client, fresh_token(anon_client), "profile", first["id"], "one")
    _report(anon_client, fresh_token(anon_client), "profile", second["id"], "two")

    reports = _open_reports(anon_client, admin)
    assert [r["text"] for r in reports] == ["one", "two"]
    assert reports[0]["card"]["display_name"] == "First"
    assert reports[0]["reporter_username"] and reports[0]["target_username"]


def test_resolving_resolves_every_open_report_on_the_same_thing(anon_client, admin):
    profile = create_profile(anon_client)
    other = create_profile(anon_client)
    _report(anon_client, fresh_token(anon_client), "profile", profile["id"])
    _report(anon_client, fresh_token(anon_client), "profile", profile["id"])
    _report(anon_client, fresh_token(anon_client), "profile", other["id"])

    reports = _open_reports(anon_client, admin)
    assert reports[0]["open_reports_on_target"] == 2
    resolved = _resolve(anon_client, admin, reports[0]["id"], "dismiss")
    assert resolved["status"] == "dismissed"
    assert resolved["resolved_by_username"] == _me(anon_client, admin)["username"]

    assert [r["target_id"] for r in _open_reports(anon_client, admin)] == [other["id"]]
    done = anon_client.get("/admin/reports?status=resolved", headers=auth(admin)).json()
    assert len(done) == 2 and {r["action"] for r in done} == {"dismiss"}


def test_dismissing_emails_every_reporter_with_the_admins_message(anon_client, session, admin, sent_emails):
    owner = fresh_token(anon_client)
    profile = create_profile(anon_client, token=owner)
    reporters = [
        anon_client.post("/auth/signup", json=signup_body(email)).json()["access_token"]
        for email in ("r1@example.com", "r2@example.com")
    ]
    for token in reporters:
        _report(anon_client, token, "profile", profile["id"], "Looks fake\nTo me")
    report = _open_reports(anon_client, admin)[0]

    resolved = _resolve(anon_client, admin, report["id"], "dismiss", "  It's a real person.  ")
    assert resolved["resolution_note"] == "It's a real person."
    told = [e for e in sent_emails if e["subject"] == "[Profile Lab] About your report"]
    assert sorted(e["to"] for e in told) == ["r1@example.com", "r2@example.com"]
    assert "It's a real person." in told[0]["body"] and "> Looks fake\n> To me" in told[0]["body"]
    # The reported account isn't told.
    owner_email = _me(anon_client, owner)["email"]
    assert all(e["to"] != owner_email for e in sent_emails)
    # Nothing changed for the profile.
    assert profile["id"] in {p.id for p in votable_profiles(session, _me(anon_client, fresh_token(anon_client))["id"])}

    # A resolved report can't be dismissed again.
    again = anon_client.post(
        f"/admin/reports/{report['id']}/resolve", json={"action": "dismiss"}, headers=auth(admin)
    )
    assert again.status_code == 400


def test_dismissing_without_a_message_still_tells_the_reporter(anon_client, admin, sent_emails):
    reporter = anon_client.post("/auth/signup", json=signup_body("r@example.com")).json()["access_token"]
    _report(anon_client, reporter, "profile", create_profile(anon_client)["id"])
    _resolve(anon_client, admin, _open_reports(anon_client, admin)[0]["id"], "dismiss")
    told = [e for e in sent_emails if e["to"] == "r@example.com"]
    assert len(told) == 1 and "From the moderators" not in told[0]["body"]


def test_suspending_needs_a_message(anon_client, admin):
    _report(anon_client, fresh_token(anon_client), "profile", create_profile(anon_client)["id"])
    report = _open_reports(anon_client, admin)[0]
    for message in ("", "   ", "x" * 2001):
        response = anon_client.post(
            f"/admin/reports/{report['id']}/resolve",
            json={"action": "suspend", "message": message},
            headers=auth(admin),
        )
        assert response.status_code == 400
    hide = anon_client.post(f"/admin/reports/{report['id']}/resolve", json={"action": "hide"}, headers=auth(admin))
    assert hide.status_code == 422


def test_suspending_locks_them_out_and_hides_everything_they_submitted(anon_client, session, admin, sent_emails):
    owner = anon_client.post("/auth/signup", json=signup_body("bad@example.com")).json()["access_token"]
    profile = create_profile(anon_client, token=owner)
    username = _me(anon_client, owner)["username"]
    report = _report_and_get(anon_client, admin, "profile", profile["id"])
    resolved = _resolve(anon_client, admin, report["id"], "suspend", "Your photos aren't of you.")
    assert resolved["target_user_suspended"] is True and resolved["resolution_note"] == "Your photos aren't of you."

    told = [e for e in sent_emails if e["to"] == "bad@example.com"]
    assert len(told) == 1 and "suspended" in told[0]["subject"]
    assert "one of your profiles" in told[0]["body"] and "/contact" in told[0]["body"]
    assert "Your photos aren't of you." in told[0]["body"]
    # Suspending again (another report, say) doesn't email them twice.
    _resolve(anon_client, admin, report["id"], "suspend")
    assert len([e for e in sent_emails if e["to"] == "bad@example.com"]) == 1

    assert anon_client.get("/auth/me", headers=auth(owner)).status_code == 401
    login = anon_client.post("/auth/login", json={"email": "bad@example.com", "password": "password123"})
    assert login.status_code == 403 and "suspended" in login.json()["detail"]

    assert anon_client.get("/profiles").json() == []
    assert anon_client.get(f"/users/{username}").status_code == 404
    voter = _me(anon_client, fresh_token(anon_client))["id"]
    assert profile["id"] not in {p.id for p in votable_profiles(session, voter)}

    assert anon_client.post(f"/admin/reports/{report['id']}/lift-suspension", headers=auth(admin)).status_code == 200
    assert anon_client.get("/auth/me", headers=auth(owner)).status_code == 200
    assert anon_client.get(f"/users/{username}").status_code == 200


# ---- account deletion ----


def test_deleting_an_account_keeps_its_reports(anon_client, session):
    leaver = fresh_token(anon_client)
    other = fresh_token(anon_client)
    profile = create_profile(anon_client, token=other)
    _report(anon_client, leaver, "profile", profile["id"])

    anon_client.request("DELETE", "/auth/me", json={"password": "password123"}, headers=auth(leaver))

    report = session.exec(select(Report)).one()
    assert report.reporter_id is None


def test_warning_emails_the_account_and_tells_each_reporter(anon_client, session, admin, sent_emails):
    owner = anon_client.post("/auth/signup", json=signup_body("warned@example.com")).json()["access_token"]
    profile = create_profile(anon_client, token=owner)
    for email in ("r1@example.com", "r2@example.com"):
        reporter = anon_client.post("/auth/signup", json=signup_body(email)).json()["access_token"]
        _report(anon_client, reporter, "profile", profile["id"], "Rude bio")
    report = _open_reports(anon_client, admin)[0]

    resolved = _resolve(anon_client, admin, report["id"], "warn", "Please keep your bio civil.")
    assert resolved["status"] == "actioned" and resolved["action"] == "warn"
    assert resolved["target_user_suspended"] is False
    assert _open_reports(anon_client, admin) == []

    warned = [e for e in sent_emails if e["to"] == "warned@example.com"]
    assert len(warned) == 1 and "warning" in warned[0]["subject"]
    assert "Please keep your bio civil." in warned[0]["body"] and "one of your profiles" in warned[0]["body"]
    told = [e for e in sent_emails if e["subject"] == "[Profile Lab] About your report"]
    assert sorted(e["to"] for e in told) == ["r1@example.com", "r2@example.com"]
    assert "have warned them" in told[0]["body"]
    # The warning itself is between the admin and the account.
    assert "Please keep your bio civil." not in told[0]["body"]
    # Emails to users end with the footer; the admins' don't.
    for email in (*warned, *told):
        assert "Manage your emails: https://site.example/account#emails" in email["body"]
    alerts = [e for e in sent_emails if e["to"] == ADMIN_EMAIL]
    assert alerts and all("Manage your emails" not in e["body"] for e in alerts)
    # Nothing changes for the profile.
    assert anon_client.get("/auth/me", headers=auth(owner)).status_code == 200
    assert profile["id"] in {p.id for p in votable_profiles(session, _me(anon_client, fresh_token(anon_client))["id"])}


def test_warnings_need_a_message_and_an_open_report(anon_client, admin):
    _report(anon_client, fresh_token(anon_client), "profile", create_profile(anon_client)["id"])
    report = _open_reports(anon_client, admin)[0]
    response = anon_client.post(
        f"/admin/reports/{report['id']}/resolve", json={"action": "warn", "message": " "}, headers=auth(admin)
    )
    assert response.status_code == 400 and "warning" in response.json()["detail"]
    _resolve(anon_client, admin, report["id"], "warn", "First warning")
    again = anon_client.post(
        f"/admin/reports/{report['id']}/resolve", json={"action": "warn", "message": "x"}, headers=auth(admin)
    )
    assert again.status_code == 400


def test_reports_show_how_often_the_account_was_warned(anon_client, admin):
    owner = fresh_token(anon_client)
    first, second = create_profile(anon_client, token=owner), create_profile(anon_client, token=owner)
    for profile in (first, second):
        for _ in range(2):
            _report(anon_client, fresh_token(anon_client), "profile", profile["id"])
    _resolve(anon_client, admin, _open_reports(anon_client, admin)[0]["id"], "warn", "One")
    left = _open_reports(anon_client, admin)[0]
    assert left["target_user_warnings"] == 1  # two reports, one warning
    _resolve(anon_client, admin, left["id"], "warn", "Two")
    page = anon_client.get("/admin/users", headers=auth(admin)).json()
    row = next(u for u in page["users"] if u["id"] == _me(anon_client, owner)["id"])
    assert row["warnings"] == 2
