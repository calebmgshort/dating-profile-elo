"""Slowing down password guessing at /auth/login.

Only wrong passwords count, against two limits: one per IP address, which
stops one machine trying many accounts, and a higher one per account, which
stops many machines trying one. Over either, logging in is refused before the
password is even checked, right or wrong, until the window ends.

Someone could use up an account's limit to keep its owner out for a while, so
it's set high enough to take several IP addresses. The owner can still get in
by resetting their password, which this doesn't limit.

It counts any address typed in, with an account or not, so being refused
doesn't say whether there is one."""
import ipaddress
import threading
import time

WINDOW_SECONDS = 15 * 60
MAX_FAILURES_PER_IP = 20
MAX_FAILURES_PER_ACCOUNT = 100

# Kept in memory, like the other per-IP limits: the server runs as one
# process, and a restart forgetting them is fine. Key: ("ip" or "account",
# which one). Value: when its window started, and the failures in it.
_windows: dict[tuple[str, str], tuple[float, int]] = {}
# Logins run on several threads at once.
_lock = threading.Lock()


def _network(ip: str) -> str:
    """The address, or for IPv6 its /64: one home or server usually has all
    of those to itself, so limiting single addresses would limit nothing."""
    try:
        address = ipaddress.ip_address(ip)
    except ValueError:
        return ip
    if address.version == 6:
        return str(address.ipv4_mapped or ipaddress.ip_network((address, 64), strict=False))
    return ip


def _limits(ip: str, email: str) -> list[tuple[tuple[str, str], int]]:
    return [(("ip", _network(ip)), MAX_FAILURES_PER_IP), (("account", email), MAX_FAILURES_PER_ACCOUNT)]


def start_attempt(ip: str, email: str) -> bool:
    """Whether this login may go ahead. If so it's counted as a failure
    straight away, so that many sent at once can't all slip in under the
    limit; call attempt_succeeded to take that back."""
    now = time.monotonic()
    with _lock:
        if len(_windows) > 10_000:  # forget finished windows now and then
            for key, (start, _) in list(_windows.items()):
                if now - start >= WINDOW_SECONDS:
                    del _windows[key]
        counted = {}
        for key, limit in _limits(ip, email):
            start, failures = _windows.get(key, (now, 0))
            if now - start >= WINDOW_SECONDS:
                start, failures = now, 0
            if failures >= limit:
                return False
            counted[key] = (start, failures + 1)
        _windows.update(counted)
        return True


def attempt_succeeded(ip: str, email: str) -> None:
    """The password was right: this attempt doesn't count. Earlier failures
    still do, or logging in to your own account now and then would let you
    go on guessing at others."""
    with _lock:
        for key, _ in _limits(ip, email):
            if key in _windows:
                start, failures = _windows[key]
                _windows[key] = (start, max(failures - 1, 0))
