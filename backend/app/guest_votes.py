"""Voting before your votes can count (docs/design/guest-voting.md).

Anyone can vote on /compare. A vote only moves ratings once it comes from an
account that is ready to vote: email confirmed, gender and birth date given
(app.about_you). Until then it's a HeldVote, kept under a GuestVoter: a
random token the browser made up and sends as X-Guest-Token. Only the
token's hash is stored.

When the guest signs up or logs in in that browser, the guest is linked to
the account. Once the account is ready, apply_held_votes checks the held
votes for trolling and applies them in the order they were cast, as if cast
at that moment: ratings have no time decay and submitted profiles never
change, so a late vote is as good evidence as a prompt one. Each applied
vote's Comparison.created_at is the moment it was applied, so replays
(app.replay) reproduce the live ratings exactly; cast_at keeps when it was
cast. Applied votes are never charged to anyone.

Held votes that never count are deleted after GUEST_VOTES_KEPT_FOR."""
import hashlib
import re
import statistics
import threading
import time
from collections import defaultdict, deque
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from fastapi import Depends, Header, HTTPException, Request
from sqlmodel import Session, col, delete, func, select

from app.about_you import has_details
from app.analytics import Visit, record_event
from app.auth import get_current_user_optional
from app.db import get_session
from app.elo import expected_score
from app.email_verification import is_verified
from app.models import GuestVoter, HeldVote, Profile, User
from app.moderation import suspended_user_ids
from app.pairing import active_voter_ids, compared_pairs, ready_target
from app.reports import FAST_VOTE_MEDIAN_MS, MIN_VOTES_FOR_FAST
from app.voting import VoteRejected, check_vote, record_vote

GUEST_TOKEN_HEADER = "X-Guest-Token"
_TOKEN = re.compile(r"[0-9a-f]{32}")

# The most votes one guest can hold. Plenty to get hooked; anyone voting
# more should have an account. The API answers the next one with 403
# GUEST_VOTE_LIMIT, which the page answers with the signup form.
MAX_HELD_VOTES = 100
GUEST_VOTE_LIMIT = "guest_vote_limit"

# New guests (first held vote from a new token) per IP per hour. Counted in
# memory only, so no IP is stored; a restart resets it, which is fine for a
# speed bump.
NEW_GUESTS_PER_IP = 20
NEW_GUESTS_WINDOW_SECONDS = 3600

# Held votes nobody claimed are deleted this long after the guest's last
# vote, unless they're under review. The Privacy page says so.
GUEST_VOTES_KEPT_FOR = timedelta(days=30)
# Expired guests are cleaned up as guests vote, at most this often, and by
# the monthly retention job (app.event_retention) as a backstop.
_CLEANUP_INTERVAL_SECONDS = 3600

# The trolling checks (docs/design/guest-voting.md, "Checking held votes for
# trolling"), tuned with backend/sim/remove_voter.py.
SHOWN_FIRST_MIN_VOTES = 20
SHOWN_FIRST_SHARE = 0.9
FAVOURITE_EXPECTED = 0.8
FAVOURITE_MIN_VOTES = 15
FAVOURITE_MAX_AGREEMENT = 0.6


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def _utc(moment: datetime) -> datetime:
    return moment if moment.tzinfo else moment.replace(tzinfo=timezone.utc)


def can_vote_now(user: User | None) -> bool:
    """Whether this account's votes count as they're cast."""
    return user is not None and is_verified(user) and has_details(user)


# ---- who is voting ----


@dataclass
class Voter:
    """Whoever is asking for a pair or voting. user is the account, if
    logged in. If the account can't vote yet, or there's none, the votes
    are held: token_hash names the guest, and guest is its row once it has
    held a vote."""

    user: User | None
    token_hash: str | None
    guest: GuestVoter | None

    @property
    def held(self) -> bool:
        return self.token_hash is not None


def _guest_for(session: Session, token_hash: str) -> GuestVoter | None:
    return session.exec(select(GuestVoter).where(GuestVoter.token_hash == token_hash)).first()


def get_voter(
    session: Session = Depends(get_session),
    user: User | None = Depends(get_current_user_optional),
    x_guest_token: str | None = Header(default=None),
) -> Voter:
    """Logged in and ready: votes count. Logged in but not ready, or not
    logged in: votes are held under the X-Guest-Token. Neither: 401.

    A verified account without gender and birth date is still asked for
    them (409 ABOUT_YOU_NEEDED, app.about_you), as before guest voting:
    that's two taps, not an email to wait for."""
    if user is not None and is_verified(user) and not has_details(user):
        raise HTTPException(status_code=409, detail="about_you_needed")
    if can_vote_now(user):
        return Voter(user, None, None)
    if x_guest_token is None or not _TOKEN.fullmatch(x_guest_token):
        if user is not None:
            raise HTTPException(status_code=400, detail=f"Send an {GUEST_TOKEN_HEADER} to vote before your votes count")
        raise HTTPException(status_code=401, detail="Not authenticated")
    token_hash = hash_token(x_guest_token)
    guest = _guest_for(session, token_hash)
    if guest is not None and user is not None:
        if guest.user_id is None:
            guest.user_id = user.id
            session.add(guest)
        elif guest.user_id != user.id:
            # This browser's guest votes belong to someone else's account.
            # The page drops the token and makes a new one.
            raise HTTPException(status_code=409, detail="guest_token_taken")
    elif guest is not None and guest.user_id is not None:
        # Logged out in a browser whose guest is already someone's: those
        # votes are theirs. Start a new guest.
        raise HTTPException(status_code=409, detail="guest_token_taken")
    return Voter(user, token_hash, guest)


# ---- limits ----

_new_guests: dict[str, deque] = defaultdict(deque)
_new_guests_lock = threading.Lock()


def _allow_new_guest(ip: str) -> bool:
    now = time.monotonic()
    with _new_guests_lock:
        recent = _new_guests[ip]
        while recent and now - recent[0] > NEW_GUESTS_WINDOW_SECONDS:
            recent.popleft()
        if len(recent) >= NEW_GUESTS_PER_IP:
            return False
        recent.append(now)
        return True


def reset_limits() -> None:
    """For tests."""
    global _last_cleanup
    with _new_guests_lock:
        _new_guests.clear()
    _last_cleanup = 0.0


def held_count(session: Session, guest_id: str) -> int:
    return session.exec(select(func.count()).select_from(HeldVote).where(HeldVote.guest_id == guest_id)).one()


# ---- holding a vote ----


def hold_vote(
    session: Session,
    request: Request,
    voter: Voter,
    *,
    winner_id: str,
    loser_id: str,
    draw: bool,
    subject_id: str | None,
    shown_first_id: str | None,
    response_ms: int | None,
) -> tuple[HeldVote, int]:
    """Check and store a held vote, without committing. Returns it and how
    many the guest now holds."""
    user_id = voter.user.id if voter.user is not None else None
    check_vote(
        session, winner_id, loser_id, subject_id=subject_id, shown_first_id=shown_first_id, voter_user_id=user_id
    )
    guest = voter.guest
    if guest is not None and frozenset((winner_id, loser_id)) in compared_pairs(session, user_id, guest.id):
        raise HTTPException(status_code=409, detail="You've already compared these two")
    if guest is not None and held_count(session, guest.id) >= MAX_HELD_VOTES:
        raise HTTPException(status_code=403, detail=GUEST_VOTE_LIMIT)
    if guest is None:
        if user_id is not None and frozenset((winner_id, loser_id)) in compared_pairs(session, user_id):
            raise HTTPException(status_code=409, detail="You've already compared these two")
        if not _allow_new_guest(request.client.host if request.client else ""):
            raise HTTPException(status_code=429, detail="That's a lot of new voters at once. Please try again later.")
        guest = GuestVoter(token_hash=voter.token_hash, user_id=user_id)
        session.add(guest)
        session.flush()
        voter.guest = guest
    now = datetime.now(timezone.utc)
    vote = HeldVote(
        guest_id=guest.id,
        winner_id=winner_id,
        loser_id=loser_id,
        draw=draw,
        subject_id=subject_id,
        shown_first_id=shown_first_id,
        response_ms=response_ms,
        cast_at=now,
    )
    guest.last_vote_at = now
    session.add(guest)
    session.add(vote)
    session.flush()
    _maybe_clean_up(session, now)
    return vote, held_count(session, guest.id)


def latest_held_vote(session: Session, guest_id: str, window: timedelta) -> HeldVote | None:
    """The guest's most recent held vote, if it was cast within window:
    the one they can take back (app.routers.comparisons.undo_last_vote).
    Taking it back is just deleting it: it hasn't changed anything yet."""
    vote = session.exec(
        select(HeldVote).where(HeldVote.guest_id == guest_id).order_by(col(HeldVote.cast_at).desc())
    ).first()
    if vote is None or datetime.now(timezone.utc) - _utc(vote.cast_at) > window:
        return None
    return vote


# ---- linking a guest to an account ----


def link_guest(session: Session, token: str | None, user: User) -> None:
    """At signup or login: this browser's guest votes are this account's,
    unless they're already someone else's. Without committing."""
    if token is None or not _TOKEN.fullmatch(token):
        return
    guest = _guest_for(session, hash_token(token))
    if guest is not None and guest.user_id is None:
        guest.user_id = user.id
        session.add(guest)


# ---- the trolling checks ----


def screen_held_votes(session: Session, votes: list[HeldVote]) -> list[str]:
    """Why this guest's held votes look like trolling; empty if they don't.
    Only ever flags: an admin decides (docs/design/guest-voting.md)."""
    reasons = []

    times = [vote.response_ms for vote in votes if vote.response_ms is not None]
    if len(times) >= MIN_VOTES_FOR_FAST:
        median_ms = statistics.median(times)
        if median_ms < FAST_VOTE_MEDIAN_MS:
            reasons.append(f"votes fast ({median_ms / 1000:.1f}s at the median)")

    sided = [vote for vote in votes if not vote.draw and vote.shown_first_id is not None]
    if len(sided) >= SHOWN_FIRST_MIN_VOTES:
        share = sum(vote.winner_id == vote.shown_first_id for vote in sided) / len(sided)
        if share >= SHOWN_FIRST_SHARE:
            reasons.append(f"picks the profile shown first {share:.0%} of the time")
        elif share <= 1 - SHOWN_FIRST_SHARE:
            reasons.append(f"picks the profile shown second {1 - share:.0%} of the time")

    ids = {profile_id for vote in votes for profile_id in (vote.winner_id, vote.loser_id)}
    profiles = {p.id: p for p in session.exec(select(Profile).where(col(Profile.id).in_(ids))).all()} if ids else {}
    active_voters = active_voter_ids(session)

    def ready(profile: Profile) -> bool:
        return profile.rating_deviation <= ready_target(profile, active_voters)

    agreed = qualified = 0
    for vote in votes:
        if vote.draw:
            continue
        winner, loser = profiles.get(vote.winner_id), profiles.get(vote.loser_id)
        if winner is None or loser is None or not ready(winner) or not ready(loser):
            continue
        if expected_score(winner.elo, loser.elo, loser.rating_deviation) >= FAVOURITE_EXPECTED:
            qualified += 1
            agreed += 1
        elif expected_score(loser.elo, winner.elo, winner.rating_deviation) >= FAVOURITE_EXPECTED:
            qualified += 1
    if qualified >= FAVOURITE_MIN_VOTES and agreed / qualified <= FAVOURITE_MAX_AGREEMENT:
        reasons.append(f"picks the clear favourite only {agreed / qualified:.0%} of the time ({qualified} such pairs)")
    return reasons


# ---- applying held votes ----


@dataclass
class HeldVoteCounts:
    applied: int = 0
    # Couldn't count: a profile was deleted or its owner suspended, it's the
    # account's own profile, or the account had already compared the pair.
    dropped: int = 0
    # Failed the trolling checks; waiting for an admin.
    in_review: int = 0


def votes_of(session: Session, guest_id: str) -> list[HeldVote]:
    return list(
        session.exec(select(HeldVote).where(HeldVote.guest_id == guest_id).order_by(col(HeldVote.cast_at))).all()
    )


def _delete_guest(session: Session, guest: GuestVoter) -> None:
    session.exec(delete(HeldVote).where(HeldVote.guest_id == guest.id))
    session.delete(guest)


def _apply(session: Session, user: User, votes: list[HeldVote], now: datetime) -> HeldVoteCounts:
    """Count these held votes for user, oldest first, dropping any that
    can't count. Doesn't delete them."""
    counts = HeldVoteCounts()
    compared = compared_pairs(session, user.id)
    suspended = suspended_user_ids(session)
    for vote in sorted(votes, key=lambda v: _utc(v.cast_at)):
        pair = frozenset((vote.winner_id, vote.loser_id))
        try:
            winner, loser = check_vote(
                session, vote.winner_id, vote.loser_id,
                subject_id=vote.subject_id, shown_first_id=vote.shown_first_id, voter_user_id=user.id,
            )
        except VoteRejected:
            counts.dropped += 1
            continue
        if pair in compared or winner.owner_id in suspended or loser.owner_id in suspended:
            counts.dropped += 1
            continue
        # A microsecond apart, so a replay keeps them in cast order.
        record_vote(
            session, user, winner, loser,
            draw=vote.draw, subject_id=vote.subject_id, shown_first_id=vote.shown_first_id,
            response_ms=vote.response_ms, charge=False,
            created_at=now + timedelta(microseconds=counts.applied), cast_at=vote.cast_at,
        )
        compared.add(pair)
        counts.applied += 1
    return counts


def apply_held_votes(session: Session, user: User, visit: Visit | None = None) -> HeldVoteCounts:
    """Once the account can vote: check each linked guest's held votes for
    trolling, put the ones that fail under review, and apply the rest.
    Without committing. Nothing happens while the account can't vote yet.

    Call app.db.begin_write before reading the user: this changes ratings
    and karma, which other people's votes may be changing at the same
    moment."""
    visit = visit or Visit(None, None)
    counts = HeldVoteCounts()
    if not can_vote_now(user) or user.suspended_at is not None:
        return counts
    now = datetime.now(timezone.utc)
    to_apply: list[HeldVote] = []
    passed: list[GuestVoter] = []
    for guest in session.exec(select(GuestVoter).where(GuestVoter.user_id == user.id)).all():
        votes = votes_of(session, guest.id)
        if guest.review_since is not None:
            counts.in_review += len(votes)
            continue
        reasons = screen_held_votes(session, votes)
        if reasons:
            guest.review_since = now
            guest.review_reasons = reasons
            session.add(guest)
            counts.in_review += len(votes)
            record_event(session, visit, "held_votes_flagged", user.id, votes=len(votes), reasons="; ".join(reasons))
            continue
        to_apply.extend(votes)
        passed.append(guest)
    if not passed:
        return counts
    applied = _apply(session, user, to_apply, now)
    counts.applied, counts.dropped = applied.applied, applied.dropped
    for guest in passed:
        _delete_guest(session, guest)
    session.flush()
    record_event(session, visit, "held_votes_applied", user.id, applied=counts.applied, dropped=counts.dropped)
    return counts


def review_guest(session: Session, guest: GuestVoter, apply: bool) -> HeldVoteCounts:
    """An admin's decision on a guest under review: apply its votes as they
    stand now, skipping the checks, or discard them. Either way the guest
    and its held votes go. Without committing; call app.db.begin_write before
    reading the guest."""
    counts = HeldVoteCounts()
    votes = votes_of(session, guest.id)
    user = session.get(User, guest.user_id) if guest.user_id is not None else None
    if apply and user is not None and can_vote_now(user) and user.suspended_at is None:
        counts = _apply(session, user, votes, datetime.now(timezone.utc))
    else:
        counts.dropped = len(votes)
    _delete_guest(session, guest)
    session.flush()
    return counts


# ---- expiry and deletion ----

_last_cleanup = 0.0


def delete_expired_guests(session: Session, now: datetime) -> int:
    """Delete guests whose last vote is older than GUEST_VOTES_KEPT_FOR,
    with their held votes, unless they're under review. Without committing.
    Returns how many guests."""
    cutoff = now - GUEST_VOTES_KEPT_FOR
    expired = session.exec(
        select(GuestVoter).where(col(GuestVoter.last_vote_at) < cutoff, col(GuestVoter.review_since).is_(None))
    ).all()
    for guest in expired:
        _delete_guest(session, guest)
    return len(expired)


def _maybe_clean_up(session: Session, now: datetime) -> None:
    global _last_cleanup
    if time.monotonic() - _last_cleanup < _CLEANUP_INTERVAL_SECONDS and _last_cleanup:
        return
    _last_cleanup = time.monotonic()
    delete_expired_guests(session, now)


def delete_guests_of(session: Session, user_id: str) -> None:
    """For account deletion: the account's guests and their held votes."""
    for guest in session.exec(select(GuestVoter).where(GuestVoter.user_id == user_id)).all():
        _delete_guest(session, guest)


def held_summary(session: Session, voter: Voter) -> tuple[int, bool]:
    """(votes held, whether any are under review) for the voting page."""
    guests = []
    if voter.guest is not None:
        guests.append(voter.guest)
    if voter.user is not None:
        guests += [
            g for g in session.exec(select(GuestVoter).where(GuestVoter.user_id == voter.user.id)).all()
            if voter.guest is None or g.id != voter.guest.id
        ]
    held = sum(held_count(session, guest.id) for guest in guests)
    return held, any(guest.review_since is not None for guest in guests)
