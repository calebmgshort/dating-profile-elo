"""The weekly report's feedback, threads, moderation and account-choice
numbers (app.feedback_metrics)."""
from datetime import datetime, timedelta, timezone

import pytest

from app.feedback_metrics import build_sections
from app.models import Feedback, Profile
from app.notifications import unsubscribe_token
from app.reports import build_report, local_today, week_containing
from tests.helpers import auth, create_profile, fresh_token, signup_body

ADMIN_EMAIL = "boss@example.com"


@pytest.fixture(autouse=True)
def admins(monkeypatch):
    monkeypatch.setenv("ADMIN_EMAILS", ADMIN_EMAIL)
    monkeypatch.setenv("ANALYTICS_EXCLUDE_EMAILS", "")


def _me(client, token):
    return client.get("/auth/me", headers=auth(token)).json()


def _sections(session, owner_ids=frozenset()):
    now = datetime.now(timezone.utc)
    week = week_containing(local_today(now))
    return {s.title: s for s in build_sections(session, week.start, week.end, set(owner_ids), now)}


def _this(section, label):
    return next(this for row_label, this, _ in section.rows if row_label == label)


def _give(client, token, profile_id, text="Nice", source="queue"):
    return client.post(
        f"/profiles/{profile_id}/feedback", json={"text": text, "source": source}, headers=auth(token)
    ).json()


def test_feedback_counts_split_by_who_and_where(anon_client, session):
    owner_token = fresh_token(anon_client)
    owner_id = _me(anon_client, owner_token)["id"]
    profile_owner = fresh_token(anon_client)
    profile = create_profile(anon_client, token=profile_owner)
    _give(anon_client, owner_token, profile["id"])
    entry = _give(anon_client, fresh_token(anon_client), profile["id"], source="compare")
    anon_client.post(f"/feedback/{entry['id']}/helpful", headers=auth(profile_owner))

    feedback = _sections(session, {owner_id})["Feedback"]
    assert _this(feedback, "Feedback written") == 2
    assert _this(feedback, "...by you") == 1
    assert _this(feedback, "...by everyone else") == 1
    assert _this(feedback, "...from the queue") == 1
    assert _this(feedback, "...from the voting page") == 1
    assert _this(feedback, "...marked helpful so far") == 1


def test_time_to_first_feedback(anon_client, session):
    quick, slow, waiting = (create_profile(anon_client) for _ in range(3))
    quick_entry = _give(anon_client, fresh_token(anon_client), quick["id"])
    slow_entry = _give(anon_client, fresh_token(anon_client), slow["id"])
    # Exact times inside this week: all submitted an hour in, then feedback
    # an hour later for one and 30 hours later for the other.
    start = week_containing(local_today(datetime.now(timezone.utc))).start
    for profile in (quick, slow, waiting):
        row = session.get(Profile, profile["id"])
        row.submitted_at = start + timedelta(hours=1)
        session.add(row)
    for entry, hours in ((quick_entry, 2), (slow_entry, 31)):
        row = session.get(Feedback, entry["id"])
        row.created_at = start + timedelta(hours=hours)
        session.add(row)
    session.commit()

    section = _sections(session)["Feedback"]
    assert _this(section, "Profiles submitted (not yours)") == 3
    assert _this(section, "...first feedback within 24 hours") == 1
    assert section.lines[0].startswith(
        "Time to first feedback, this week's profiles: median 15.5 hours (2 have had some, 1 still waiting);"
        " within 24 hours: 1 of 3."
    )


def test_threads(anon_client, session):
    owner = fresh_token(anon_client)
    profile = create_profile(anon_client, token=owner)
    writer = fresh_token(anon_client)
    entry = _give(anon_client, writer, profile["id"])
    _give(anon_client, fresh_token(anon_client), profile["id"])
    for token in (owner, writer, owner):
        anon_client.post(f"/feedback/{entry['id']}/replies", json={"text": "Hi"}, headers=auth(token))

    threads = _sections(session)["Threads"]
    assert _this(threads, "This week's feedback with a reply") == 1
    assert _this(threads, "Replies written") == 3
    assert threads.lines == ["Replies per thread that has any: 3.0."]


def test_moderation(anon_client, session):
    admin = anon_client.post("/auth/signup", json=signup_body(ADMIN_EMAIL)).json()["access_token"]
    owner = fresh_token(anon_client)
    profile = create_profile(anon_client, token=owner)
    entry = _give(anon_client, fresh_token(anon_client), profile["id"])
    for target_type, target_id in (("profile", profile["id"]), ("feedback", entry["id"])):
        reporter = owner if target_type == "feedback" else fresh_token(anon_client)
        anon_client.post(
            "/reports", json={"target_type": target_type, "target_id": target_id, "text": "x"}, headers=auth(reporter)
        )
    first, second = anon_client.get("/admin/reports", headers=auth(admin)).json()
    anon_client.post(f"/admin/reports/{first['id']}/resolve", json={"action": "dismiss"}, headers=auth(admin))
    anon_client.post(
        f"/admin/reports/{second['id']}/resolve", json={"action": "warn", "message": "Be kind"}, headers=auth(admin)
    )

    moderation = _sections(session)["Moderation"]
    assert _this(moderation, "Reports") == 2
    assert _this(moderation, "...about feedback or replies") == 1
    assert _this(moderation, "Reports resolved") == 2
    assert (_this(moderation, "...dismissed"), _this(moderation, "...warned"), _this(moderation, "...suspended")) == (
        1,
        1,
        0,
    )
    assert moderation.lines[1] == "Open right now: 0."


def test_account_choices(anon_client, session):
    anon_client.post("/auth/signup", json=signup_body("pub@example.com"))
    private = anon_client.post(
        "/auth/signup", json=signup_body("priv@example.com", is_public=False, email_notifications=False)
    ).json()["access_token"]
    anon_client.patch(
        "/auth/me", json={"is_public": True, "source": "top_half_question"}, headers=auth(private)
    )
    quiet = fresh_token(anon_client)
    anon_client.patch("/auth/me", json={"email_notifications": False}, headers=auth(quiet))
    anon_client.patch("/auth/me", json={"email_notifications": False}, headers=auth(quiet))  # no change, not counted
    other = fresh_token(anon_client)
    anon_client.post("/notifications/unsubscribe", json={"token": unsubscribe_token(_me(anon_client, other)["id"])})

    accounts = _sections(session)["Account choices"]
    assert _this(accounts, "Chose public at signup") == 3  # pub, quiet, other
    assert _this(accounts, "Left emails on at signup") == 3
    assert _this(accounts, "Top-half question: went public") == 1
    assert _this(accounts, "Top-half question: stayed private") == 0
    assert _this(accounts, "Turned feedback emails off") == 2


def test_resubmissions_after_feedback(anon_client, session):
    owner = fresh_token(anon_client)
    first = create_profile(anon_client, token=owner)
    _give(anon_client, fresh_token(anon_client), first["id"])
    copy = anon_client.post(f"/profiles/{first['id']}/duplicate", headers=auth(owner)).json()
    anon_client.post(f"/profiles/{copy['id']}/submit", headers=auth(owner))

    lines = _sections(session)["Feedback"].lines
    assert "Re-submissions after feedback (all time): 1." in lines


def test_pairs_who_mark_each_other_helpful(anon_client, session):
    a, b = fresh_token(anon_client), fresh_token(anon_client)
    a_profiles = [create_profile(anon_client, token=a) for _ in range(2)]
    b_profiles = [create_profile(anon_client, token=b) for _ in range(2)]
    for profile in b_profiles:  # a writes on b's, b marks helpful
        entry = _give(anon_client, a, profile["id"])
        anon_client.post(f"/feedback/{entry['id']}/helpful", headers=auth(b))
    for profile in a_profiles:
        entry = _give(anon_client, b, profile["id"])
        anon_client.post(f"/feedback/{entry['id']}/helpful", headers=auth(a))

    lines = _sections(session)["Feedback"].lines
    a_id, b_id = sorted([_me(anon_client, a)["id"], _me(anon_client, b)["id"]])
    assert f"  {a_id[:8]} and {b_id[:8]}: 2 and 2 times" in lines


def test_the_report_and_the_dashboard_include_them(anon_client, session):
    admin = anon_client.post("/auth/signup", json=signup_body(ADMIN_EMAIL)).json()["access_token"]
    _give(anon_client, fresh_token(anon_client), create_profile(anon_client)["id"])
    now = datetime.now(timezone.utc)
    text = build_report(session, week_containing(local_today(now)), now, include_internal=True)
    for title in ("FEEDBACK", "THREADS", "MODERATION", "ACCOUNT CHOICES"):
        assert f"\n{title}\n" in text

    overview = anon_client.get("/admin/overview", headers=auth(admin)).json()
    assert [s["title"] for s in overview["sections"]] == ["Feedback", "Threads", "Moderation", "Account choices"]
    feedback = overview["sections"][0]
    assert {"label": "Feedback written", "this": 1, "last": 0} in feedback["rows"]
