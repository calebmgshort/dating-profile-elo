import httpx
import pytest

from app import mailer

# Taken before conftest swaps in its fake for every test.
REAL_SEND_EMAIL = mailer.send_email


def test_resend_posts_the_email(monkeypatch):
    calls = []

    def fake_post(url, headers, json, timeout):
        calls.append({"url": url, "headers": headers, "json": json})
        return httpx.Response(200, json={"id": "abc"})

    monkeypatch.setattr(httpx, "post", fake_post)
    monkeypatch.setenv("RESEND_API_KEY", "re_test")
    monkeypatch.setenv("MAIL_FROM", "Profile Lab <hello@example.com>")

    mailer._send_resend("someone@example.com", "Hi", "Body", reply_to="sender@example.com")

    assert calls == [{
        "url": "https://api.resend.com/emails",
        "headers": {"Authorization": "Bearer re_test"},
        "json": {
            "from": "Profile Lab <hello@example.com>",
            "to": ["someone@example.com"],
            "subject": "Hi",
            "text": "Body",
            "reply_to": "sender@example.com",
        },
    }]


def test_resend_error_raises(monkeypatch):
    monkeypatch.setattr(httpx, "post", lambda *a, **k: httpx.Response(422, text="bad from"))
    monkeypatch.setenv("RESEND_API_KEY", "re_test")
    monkeypatch.setenv("MAIL_FROM", "hello@example.com")
    with pytest.raises(RuntimeError, match="422"):
        mailer._send_resend("someone@example.com", "Hi", "Body", None)


def test_resend_sends_extra_headers(monkeypatch):
    calls = []
    monkeypatch.setattr(httpx, "post", lambda url, headers, json, timeout: calls.append(json) or httpx.Response(200))
    monkeypatch.setenv("RESEND_API_KEY", "re_test")
    monkeypatch.setenv("MAIL_FROM", "hello@example.com")
    mailer._send_resend("someone@example.com", "Hi", "Body", None, {"List-Unsubscribe": "<https://x.example/u>"})
    assert calls[0]["headers"] == {"List-Unsubscribe": "<https://x.example/u>"}
    assert "reply_to" not in calls[0]


def test_smtp_sets_extra_headers(monkeypatch):
    sent = []

    class FakeSMTP:
        def __init__(self, host, port, timeout):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def starttls(self):
            pass

        def login(self, user, password):
            pass

        def send_message(self, message):
            sent.append(message)

    monkeypatch.setattr(mailer.smtplib, "SMTP", FakeSMTP)
    monkeypatch.setenv("MAIL_BACKEND", "smtp")
    monkeypatch.setenv("SMTP_USER", "me@example.com")
    monkeypatch.setenv("SMTP_PASSWORD", "secret")
    REAL_SEND_EMAIL("someone@example.com", "Hi", "Body", headers={"List-Unsubscribe-Post": "List-Unsubscribe=One-Click"})
    assert sent[0]["List-Unsubscribe-Post"] == "List-Unsubscribe=One-Click"
