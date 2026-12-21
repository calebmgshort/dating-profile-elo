"""Deleting usage events older than about 13 months (app.event_retention)."""
from datetime import datetime, timedelta, timezone

from sqlmodel import select

from app.event_retention import KEEP_FOR, delete_old_events
from app.models import Event

NOW = datetime(2027, 6, 1, 12, tzinfo=timezone.utc)


def _event(session, age: timedelta) -> None:
    session.add(Event(name="page_view", path="/welcome", occurred_at=NOW - age))
    session.commit()


def test_only_events_older_than_keep_for_are_deleted(session):
    _event(session, KEEP_FOR + timedelta(days=30))
    _event(session, KEEP_FOR + timedelta(minutes=1))
    _event(session, KEEP_FOR - timedelta(minutes=1))
    _event(session, timedelta(days=1))

    assert delete_old_events(session, NOW) == 2

    ages = sorted(NOW - event.occurred_at.replace(tzinfo=timezone.utc) for event in session.exec(select(Event)))
    assert ages == [timedelta(days=1), KEEP_FOR - timedelta(minutes=1)]


def test_keeps_about_thirteen_months():
    assert 390 <= KEEP_FOR.days <= 400


def test_nothing_to_delete(session):
    _event(session, timedelta(days=1))
    assert delete_old_events(session, NOW) == 0
    assert len(session.exec(select(Event)).all()) == 1
