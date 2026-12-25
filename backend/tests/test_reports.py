from datetime import date, datetime, timedelta, timezone

import pytest

from app import reports
from app.models import Comparison, Event, User
from app.reports import Exclusions, Week, build_report, build_week, load_exclusions, week_containing

WEEK = Week(date(2026, 11, 16))  # a Monday
NOW = datetime(2026, 11, 25, 12, tzinfo=timezone.utc)


def _at(hours: float, week: Week = WEEK) -> datetime:
    return week.start + timedelta(hours=hours)


def _user(session, email: str, created_hours: float = -1000, **fields) -> User:
    user = User(email=email, gender="male", birth_date=date(1990, 1, 1), created_at=_at(created_hours), **fields)
    session.add(user)
    session.commit()
    return user


def _event(session, name: str, hours: float, *, visitor="v1", visit="s1", user=None, week: Week = WEEK, **fields):
    session.add(
        Event(
            name=name,
            occurred_at=_at(hours, week),
            visitor_id=visitor,
            session_id=visit,
            user_id=user.id if user else None,
            source="client" if name in ("page_view", "click") else "server",
            **fields,
        )
    )
    session.commit()


def _vote(session, voter: User, hours: float, *, response_ms=None, karma_charged=0, credits_charged=0):
    session.add(
        Comparison(
            voter_id=voter.id, winner_id="p1", loser_id="p2",
            winner_elo_before=1500, loser_elo_before=1500, winner_elo_after=1510, loser_elo_after=1490,
            winner_rd_before=350, loser_rd_before=350, winner_rd_after=340, loser_rd_after=340,
            response_ms=response_ms, karma_charged=karma_charged, credits_charged=credits_charged,
            created_at=_at(hours),
        )
    )
    session.commit()


def test_weeks_run_monday_to_sunday_pacific():
    assert week_containing(date(2026, 11, 22)) == WEEK  # a Sunday
    # Midnight Pacific is 08:00 UTC in winter and 07:00 UTC in summer.
    assert WEEK.start == datetime(2026, 11, 16, 8, tzinfo=timezone.utc)
    assert week_containing(date(2026, 6, 3)).start == datetime(2026, 6, 1, 7, tzinfo=timezone.utc)
    assert WEEK.label == "Mon Nov 16 – Sun Nov 22, 2026"


def test_headline_counts(session):
    alice = _user(session, "alice@example.com")
    _event(session, "page_view", 1, path="/welcome", referrer="google.com")
    _event(session, "page_view", 2, path="/login")
    _event(session, "page_view", 3, visit="s2", user=alice, path="/compare")
    _event(session, "page_view", 4, visitor="v2", visit="s3", path="/leaderboard")
    _event(session, "page_view", 200, visitor="v3", visit="s4", path="/welcome")  # the next week
    _vote(session, alice, 3, karma_charged=2)
    _vote(session, alice, 3.1)

    stats = build_week(session, WEEK, Exclusions())
    assert (stats.visitors, stats.visits, stats.active_users) == (2, 3, 1)
    assert (stats.votes, stats.voters) == (2, 1)
    assert stats.referrers == {"google.com": 1, "direct": 2}
    assert stats.landing_pages == {"/welcome": 1, "/compare": 1, "/leaderboard": 1}
    assert stats.exit_pages == {"/login": 1, "/compare": 1, "/leaderboard": 1}
    assert stats.single_page_visits == 2


def test_total_users_counts_accounts_alive_at_the_end_of_the_week(session):
    _user(session, "old@example.com")
    _user(session, "gone@example.com", deleted_at=_at(10))
    _user(session, "gone-later@example.com", deleted_at=_at(500))
    _user(session, "new-later@example.com", created_hours=500)

    stats = build_week(session, WEEK, Exclusions())
    assert (stats.total_users, stats.deleted_users) == (2, 1)


def test_login_page_visits(session):
    alice = _user(session, "alice@example.com")
    _event(session, "page_view", 1, visit="gave-up", path="/login")
    _event(session, "page_view", 2, visit="got-in", path="/login")
    # The server's clock can be a little behind the browser's.
    _event(session, "login", 2 - 0.5 / 3600, visit="got-in", user=alice)
    _event(session, "page_view", 3, visit="logged-in-earlier", path="/compare")
    _event(session, "login", 2.9, visit="logged-in-earlier", user=alice)
    _event(session, "page_view", 4, visit="logged-in-earlier", path="/login")

    stats = build_week(session, WEEK, Exclusions())
    assert (stats.login_visits, stats.login_visits_completed) == (3, 1)


def test_failed_login_visits(session):
    alice = _user(session, "alice@example.com")
    _event(session, "login_failed", 1, visit="locked-out")
    _event(session, "login_failed", 1.1, visit="locked-out")
    _event(session, "login_failed", 2, visit="got-in")
    _event(session, "login", 2.1, visit="got-in", user=alice)
    _event(session, "login", 3, visit="fine", user=alice)

    stats = build_week(session, WEEK, Exclusions())
    assert (stats.failed_login_visits, stats.failed_login_visits_recovered) == (2, 1)
    assert "Visits with a wrong email or password: 2, of which 1 then logged in or signed up" in build_report(
        session, WEEK, NOW
    )


def test_refreshes_are_not_new_page_views(session):
    # Landed on /store, refreshed it, left: still a single-page visit.
    _event(session, "page_view", 1, visit="refresher", path="/store")
    _event(session, "page_view", 1.1, visit="refresher", path="/store")
    # Coming back to a page after another one is a new view.
    _event(session, "page_view", 2, visit="browser", path="/store")
    _event(session, "page_view", 2.1, visit="browser", path="/leaderboard")
    _event(session, "page_view", 2.2, visit="browser", path="/store")

    stats = build_week(session, WEEK, Exclusions())
    assert stats.single_page_visits == 1
    assert stats.store_visits == {"direct": 3}
    assert stats.exit_pages == {"/store": 2}


def test_funnel_and_coming_back(session):
    alice = _user(session, "alice@example.com")
    bob = _user(session, "bob@example.com")
    carol = _user(session, "carol@example.com")
    last_week = WEEK.previous
    # Alice and Bob signed up last week; only Alice came back this week.
    _event(session, "signup", 1, week=last_week, visit="a1", user=alice)
    _event(session, "photo_uploaded", 2, week=last_week, visit="a1", user=alice)
    _event(session, "signup", 1, week=last_week, visit="b1", user=bob)
    _event(session, "page_view", 1, visit="a2", user=alice, path="/profiles")
    # Carol signed up this week, and has got as far as voting by now, out of order.
    _event(session, "signup", 5, visit="c1", user=carol)
    _event(session, "about_you_saved", 5.5, visit="c1", user=carol)
    _event(session, "profile_created", 6, visit="c1", user=carol)
    _event(session, "profile_created", 190, visit="c2", user=carol)
    _vote(session, carol, 7)

    stats = build_week(session, WEEK, Exclusions())
    assert stats.funnel == [1, 1, 0, 1, 0, 1]
    assert (stats.returning, stats.previous_signups) == (1, 2)
    assert build_week(session, last_week, Exclusions()).funnel == [2, 0, 1, 0, 0, 0]


def test_signing_up_does_not_count_as_coming_back(session):
    alice = _user(session, "alice@example.com")
    _event(session, "signup", 167, week=WEEK.previous, visit="late-sunday", user=alice)
    _event(session, "page_view", 0.1, visit="late-sunday", user=alice, path="/profiles")

    assert build_week(session, WEEK, Exclusions()).returning == 0


def test_especially_active_and_fast_voters(session):
    voters = [_user(session, f"voter{i}@example.com") for i in range(4)]
    heavy, fast = _user(session, "heavy@example.com"), _user(session, "fast@example.com")
    for voter in voters:
        for i in range(2):
            _vote(session, voter, i, response_ms=4000)
    for i in range(30):
        _vote(session, heavy, i * 0.1, response_ms=5000)
    for i in range(12):
        _vote(session, fast, i * 0.1, response_ms=900)

    flagged = {user.user_id: user for user in build_week(session, WEEK, Exclusions()).flagged_users}
    assert set(flagged) == {heavy.id, fast.id}
    assert flagged[heavy.id].reasons == ["votes 15x the median"]
    assert flagged[fast.id].reasons == ["votes fast (0.9s at the median)"]


def test_the_owner_is_left_out(session, monkeypatch):
    me = _user(session, "me@example.com")
    test_account = _user(session, "test@example.com")
    stranger = _user(session, "stranger@example.com")
    # My laptop: logged out, as me, then as a test account.
    _event(session, "page_view", 1, visitor="laptop", visit="l1", path="/welcome")
    _event(session, "page_view", 2, visitor="laptop", visit="l1", user=me, path="/profiles")
    _event(session, "signup", 3, visitor="laptop", visit="l1", user=test_account)
    # A browser I marked with ?internal=1, never logged in.
    _event(session, "page_view", 4, visitor="phone", visit="p1", path="/welcome", internal=True)
    _event(session, "page_view", 5, visitor="other", visit="o1", user=stranger, path="/compare")
    _vote(session, test_account, 3)
    _vote(session, stranger, 5)

    exclusions = load_exclusions(session, ["Me@Example.com ", ""])
    assert exclusions.user_ids == {me.id, test_account.id}
    assert exclusions.visitor_ids == {"laptop", "phone"}
    stats = build_week(session, WEEK, exclusions)
    assert (stats.visitors, stats.visits, stats.signups, stats.votes, stats.total_users) == (1, 1, 0, 1, 1)

    monkeypatch.setenv("ANALYTICS_EXCLUDE_EMAILS", "me@example.com")
    assert "Visitors (browsers)                        1" in build_report(session, WEEK, NOW)
    included = build_report(session, WEEK, NOW, include_internal=True)
    assert "Your own use is INCLUDED" in included
    assert "Visitors (browsers)                        3" in included


def test_percentages_only_for_large_groups(session):
    for i in range(SMALL := reports.SMALL_SAMPLE):
        _event(session, "page_view", 1, visitor=f"v{i}", visit=f"s{i}", path="/welcome")
    report = build_report(session, WEEK, NOW)
    assert f"Single-page visits: {SMALL} of {SMALL} (100%)" in report
    assert "Visits that reached the login page: 0, of which 0 logged in or signed up\n" in report


def test_votes_split_by_what_paid_for_them(session):
    alice = _user(session, "alice@example.com")
    _vote(session, alice, 1, karma_charged=2)
    _vote(session, alice, 2, karma_charged=2)
    _vote(session, alice, 3, credits_charged=1)
    _vote(session, alice, 4)

    stats = build_week(session, WEEK, Exclusions())
    assert (stats.votes_paid_with_karma, stats.karma_spent, stats.votes_paid_with_credits, stats.free_votes) == (2, 4, 1, 1)
    assert "Votes: 4 cast. Paid with karma: 2 (4 karma). Paid with credits: 1. Free: 1." in build_report(
        session, WEEK, NOW, include_internal=True
    )


def test_people_who_would_pay(session, monkeypatch):
    monkeypatch.setattr("app.reports.KARMA_TEST_LIMIT", 1)
    alice, bob, carol = (_user(session, f"{name}@example.com") for name in ("alice", "bob", "carol"))
    # Alice clicked to pay twice this week (one person), Bob last week, and
    # Carol asked to be emailed this week.
    _event(session, "purchase_intent", 1, user=alice, properties={"pack": "60", "from": "compare", "karma_tests_active": 0})
    _event(session, "purchase_intent", 2, user=alice, properties={"pack": "150", "from": "header", "karma_tests_active": 1})
    _event(session, "purchase_intent", 3, week=WEEK.previous, user=bob, properties={"pack": "25", "from": "header"})
    _event(session, "purchase_notify_opt_in", 4, user=carol, properties={"pack": "25"})

    this, last = build_week(session, WEEK, Exclusions()), build_week(session, WEEK.previous, Exclusions())
    assert (this.pay_clickers, this.opt_ins) == ({alice.id}, {carol.id})
    assert (last.pay_clickers, last.opt_ins) == ({bob.id}, set())

    people = reports.would_pay(session, Exclusions())
    assert [person.user_id for person in people] == [alice.id, bob.id, carol.id]
    assert (people[0].pay_clicks, people[0].packs, people[0].came_from) == (2, ["60", "150"], ["compare", "header"])
    assert people[0].at_karma_test_limit and not people[1].at_karma_test_limit
    assert people[2].opted_in and people[2].pay_clicks == 0

    report = build_report(session, WEEK, NOW, include_internal=True)
    assert "People who clicked to pay                  1          1" in report
    assert 'Clicked "Continue to payment": 2. Asked to be emailed: 1.' in report
    assert "Not yet; keep growing." in report
    assert f"    {alice.id[:8]}: clicked to pay 2x, pack 150, from header, was using their karma test" in report
    assert f"    {carol.id[:8]}: asked to be emailed" in report


def test_store_visits_by_where_the_link_was(session):
    _event(session, "page_view", 1, path="/store", properties={"from": "header"})
    # Another visit: in the same one, a second identical view is a refresh.
    _event(session, "page_view", 2, visit="s2", path="/store", properties={"from": "header"})
    _event(session, "page_view", 3, path="/store", properties={"from": "compare"})
    _event(session, "page_view", 4, path="/store")
    _event(session, "page_view", 5, path="/checkout", properties={"from": "header"})
    stats = build_week(session, WEEK, Exclusions())
    assert stats.store_visits == {"header": 2, "compare": 1, "direct": 1}
    assert "Store page views this week: 4, from header 2, compare 1, direct 1" in build_report(
        session, WEEK, NOW, include_internal=True
    )


def test_payments_trigger(session):
    for name in ("alice", "bob"):
        _event(session, "purchase_notify_opt_in", 1, user=_user(session, f"{name}@example.com"))
    assert "That's enough to build real payments." in build_report(session, WEEK, NOW, include_internal=True)


def test_the_owner_s_own_pay_clicks_are_left_out(session):
    me = _user(session, "me@example.com")
    _event(session, "purchase_intent", 1, visitor="laptop", user=me)
    exclusions = load_exclusions(session, ["me@example.com"])
    assert build_week(session, WEEK, exclusions).pay_clickers == set()
    assert reports.would_pay(session, exclusions) == []


@pytest.mark.parametrize("week, monday", [("this", date(2026, 11, 23)), ("last", date(2026, 11, 16)), ("2026-11-18", date(2026, 11, 16))])
def test_choosing_the_week(week, monday):
    assert reports._parse_week(week, NOW) == Week(monday)


def test_send_emails_the_report(engine, monkeypatch, sent_emails, capsys):
    monkeypatch.setattr("app.db.engine", engine)
    monkeypatch.setenv("REPORT_EMAIL_TO", "owner@example.com")
    reports.main(["--week", "2026-11-18", "--send"])

    [email] = sent_emails
    assert email["to"] == "owner@example.com"
    assert email["subject"] == "[Profile Lab] Weekly report: Mon Nov 16 – Sun Nov 22, 2026"
    assert email["body"] in capsys.readouterr().out
