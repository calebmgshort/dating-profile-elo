import hashlib
import io
import re
from uuid import uuid4

from PIL import Image


def _tiny_png() -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", (1, 1), "red").save(buffer, format="PNG")
    return buffer.getvalue()


# A 1x1 red PNG, used as a stand-in upload file across tests.
TINY_PNG = _tiny_png()


# The demographics every signup needs, for tests that don't care about them.
SIGNUP_DEMOGRAPHICS = {"gender": "male", "birth_date": "1995-06-15"}


def username_for(email: str) -> str:
    """A valid username, different for every email: the start of its local
    part, plus a short hash of the whole address."""
    local = re.sub(r"[^A-Za-z0-9_]", "_", email.split("@")[0])[:12]
    return f"{local}_{hashlib.sha1(email.encode()).hexdigest()[:7]}"


def signup_body(email: str, password: str = "password123", **overrides) -> dict:
    """Public, as the API defaults to; pass is_public=False for a private
    account."""
    return {
        "email": email, "password": password, "username": username_for(email), "is_public": True,
        **SIGNUP_DEMOGRAPHICS, **overrides,
    }


def auth(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def fresh_token(client, **overrides) -> str:
    response = client.post(
        "/auth/signup",
        json=signup_body(f"user-{uuid4().hex}@example.com", **overrides),
    )
    assert response.status_code == 200
    return response.json()["access_token"]


def upload_photo(client, token: str) -> dict:
    response = client.post(
        "/photos",
        files={"file": ("photo.png", io.BytesIO(TINY_PNG), "image/png")},
        headers=auth(token),
    )
    assert response.status_code == 201, response.text
    return response.json()


def create_draft(client, token: str, *, photos: int = 1, **fields) -> dict:
    """A draft that's ready to submit: named, aged, with `photos` new photos."""
    body = {"label": "variant", "display_name": "Sam", "age": 30, **fields}
    response = client.post("/profiles", json=body, headers=auth(token))
    assert response.status_code == 201, response.text
    profile = response.json()
    if photos:
        photo_ids = [upload_photo(client, token)["id"] for _ in range(photos)]
        response = client.put(
            f"/profiles/{profile['id']}/photos",
            json={"photos": [{"photo_id": photo_id} for photo_id in photo_ids]},
            headers=auth(token),
        )
        assert response.status_code == 200, response.text
        profile = response.json()
    return profile


def create_profile(client, *, token: str | None = None, **fields) -> dict:
    """A submitted profile, in the comparison pool. Owned by a throwaway user
    by default, so the client fixture's own user stays a pure voter - never
    blocked from a pair by the "can't vote on your own profile" rule."""
    token = token or fresh_token(client)
    draft = create_draft(client, token, **fields)
    response = client.post(f"/profiles/{draft['id']}/submit", headers=auth(token))
    assert response.status_code == 200, response.text
    return response.json()
