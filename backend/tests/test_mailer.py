import httpx
import pytest

from app import mailer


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
