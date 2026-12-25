from concurrent.futures import ThreadPoolExecutor

import pytest

from app import login_limit
from tests.helpers import signup_body

EMAIL = "owner@example.com"


@pytest.fixture(name="client")
def client_fixture(anon_client):
    anon_client.post("/auth/signup", json=signup_body(EMAIL))
    return anon_client


@pytest.fixture(autouse=True)
def low_limits(monkeypatch):
    monkeypatch.setattr(login_limit, "MAX_FAILURES_PER_IP", 3)
    monkeypatch.setattr(login_limit, "MAX_FAILURES_PER_ACCOUNT", 5)


def _login(client, email=EMAIL, password="wrong password") -> int:
    return client.post("/auth/login", json={"email": email, "password": password}).status_code


def test_too_many_wrong_passwords_are_refused_even_once_right(client):
    assert [_login(client) for _ in range(4)] == [401, 401, 401, 429]
    assert _login(client, password="password123") == 429


def test_one_ip_cannot_go_on_to_other_accounts(client):
    assert [_login(client, f"{n}@example.com") for n in range(4)] == [401, 401, 401, 429]


def test_the_limit_ends_with_its_window(client, monkeypatch):
    for _ in range(4):
        _login(client)
    later = login_limit.time.monotonic() + login_limit.WINDOW_SECONDS
    monkeypatch.setattr(login_limit.time, "monotonic", lambda: later)
    assert _login(client, password="password123") == 200


def test_right_passwords_do_not_count_but_do_not_wipe_the_wrong_ones(client):
    assert [_login(client, password="password123") for _ in range(6)] == [200] * 6
    assert [_login(client), _login(client)] == [401, 401]
    assert _login(client, password="password123") == 200
    assert [_login(client), _login(client)] == [401, 429]


def test_an_account_is_limited_across_ips():
    assert [login_limit.start_attempt(f"203.0.113.{n}", EMAIL) for n in range(6)] == [True] * 5 + [False]
    # That says nothing about other accounts.
    assert login_limit.start_attempt("203.0.113.9", "other@example.com")


def test_ipv6_is_limited_by_its_64_and_ipv4_by_address():
    assert [login_limit.start_attempt(f"2001:db8::{n}", f"{n}@x.com") for n in range(4)] == [True] * 3 + [False]
    assert login_limit.start_attempt("2001:db8:0:1::1", "a@x.com")
    # IPv4 written as IPv6 isn't all one network.
    assert [login_limit.start_attempt(f"::ffff:203.0.113.{n}", f"{n}@y.com") for n in range(4)] == [True] * 4


def test_attempts_at_once_cannot_slip_under_the_limit():
    with ThreadPoolExecutor(8) as pool:
        allowed = list(pool.map(lambda n: login_limit.start_attempt("203.0.113.7", f"{n}@x.com"), range(40)))
    assert allowed.count(True) == 3


def test_resetting_the_password_still_works_when_limited(client):
    for _ in range(4):
        _login(client)
    assert client.post("/auth/forgot-password", json={"email": EMAIL}).status_code == 204
