import io

import pytest
from PIL import Image

from app import storage
from tests.helpers import auth, create_draft, create_profile, fresh_token, upload_photo


def test_upload_is_reencoded_as_jpeg_without_metadata(client):
    token = fresh_token(client)
    source = Image.new("RGB", (40, 20), "red")
    exif = Image.Exif()
    exif[0x010F] = "Phone Maker"  # Make
    buffer = io.BytesIO()
    source.save(buffer, format="JPEG", exif=exif)

    response = client.post(
        "/photos",
        files={"file": ("photo.jpg", io.BytesIO(buffer.getvalue()), "image/jpeg")},
        headers=auth(token),
    )
    assert response.status_code == 201

    image = client.get(f"/photos/{response.json()['id']}/image", headers=auth(token))
    assert image.headers["content-type"] == "image/jpeg"
    stored = Image.open(io.BytesIO(image.content))
    assert stored.size == (40, 20)
    assert len(stored.getexif()) == 0


def _upload(client, token, image, **crop):
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    return client.post(
        "/photos",
        files={"file": ("photo.png", io.BytesIO(buffer.getvalue()), "image/png")},
        data={f"crop_{key}": str(value) for key, value in crop.items()},
        headers=auth(token),
    )


def _stored(client, token, response):
    image = client.get(f"/photos/{response.json()['id']}/image", headers=auth(token))
    return Image.open(io.BytesIO(image.content))


def test_upload_keeps_only_the_chosen_crop(client):
    token = fresh_token(client)
    # Left half red, right half blue: crop to the blue half.
    source = Image.new("RGB", (80, 40), "red")
    source.paste(Image.new("RGB", (40, 40), "blue"), (40, 0))

    response = _upload(client, token, source, x=40, y=0, width=40, height=40)
    assert response.status_code == 201
    stored = _stored(client, token, response)
    assert stored.size == (40, 40)
    red, green, blue = stored.getpixel((20, 20))
    assert blue > 200 and red < 50


def test_crop_is_clipped_to_the_image_edge(client):
    token = fresh_token(client)
    response = _upload(client, token, Image.new("RGB", (40, 40), "red"), x=10, y=10, width=31, height=31)
    assert response.status_code == 201
    assert _stored(client, token, response).size == (30, 30)


def test_crop_applies_to_the_upright_image(client):
    token = fresh_token(client)
    # Stored 80x40 but tagged "rotate 90", so it is shown 40x80.
    source = Image.new("RGB", (80, 40), "red")
    exif = Image.Exif()
    exif[0x0112] = 6  # Orientation
    buffer = io.BytesIO()
    source.save(buffer, format="JPEG", exif=exif)
    response = client.post(
        "/photos",
        files={"file": ("photo.jpg", io.BytesIO(buffer.getvalue()), "image/jpeg")},
        data={"crop_x": "0", "crop_y": "0", "crop_width": "40", "crop_height": "60"},
        headers=auth(token),
    )
    assert response.status_code == 201
    assert _stored(client, token, response).size == (40, 60)


def test_upload_rejects_a_partial_or_empty_crop(client):
    token = fresh_token(client)
    image = Image.new("RGB", (40, 40), "red")
    assert _upload(client, token, image, x=0, y=0, width=10).status_code == 400
    assert _upload(client, token, image, x=50, y=0, width=10, height=10).status_code == 400
    assert _upload(client, token, image, x=0, y=0, width=0, height=10).status_code == 400


def test_upload_rejects_unsupported_type_and_unreadable_bytes(client):
    token = fresh_token(client)
    wrong_type = client.post(
        "/photos",
        files={"file": ("notes.txt", io.BytesIO(b"hello"), "text/plain")},
        headers=auth(token),
    )
    assert wrong_type.status_code == 400
    not_an_image = client.post(
        "/photos",
        files={"file": ("photo.png", io.BytesIO(b"not really a png"), "image/png")},
        headers=auth(token),
    )
    assert not_an_image.status_code == 400


@pytest.mark.parametrize("format", ["TIFF", "BMP", "GIF"])
def test_upload_rejects_other_formats_labelled_as_png(client, format):
    buffer = io.BytesIO()
    Image.new("RGB", (10, 10), "red").save(buffer, format=format)
    response = client.post("/photos", files={"file": ("photo.png", buffer.getvalue(), "image/png")})
    assert response.status_code == 400


@pytest.mark.parametrize("format", ["JPEG", "PNG", "WEBP", "MPO"])
def test_upload_accepts_every_allowed_format(client, format):
    """MPO is what some phones save as .jpg: a JPEG with extra pictures."""
    image = Image.new("RGB", (10, 10), "red")
    extra = {"save_all": True, "append_images": [image]} if format == "MPO" else {}
    buffer = io.BytesIO()
    image.save(buffer, format=format, **extra)
    content_type = "image/jpeg" if format == "MPO" else f"image/{format.lower()}"
    response = client.post("/photos", files={"file": ("photo", buffer.getvalue(), content_type)})
    assert response.status_code == 201


def test_upload_rejects_too_many_pixels_without_decoding_them(client, monkeypatch):
    monkeypatch.setattr(storage, "MAX_PIXELS", 100)
    assert _upload(client, fresh_token(client), Image.new("RGB", (10, 10))).status_code == 201

    def decoded(self):
        raise AssertionError("decoded the pixels")

    buffer = io.BytesIO()
    Image.new("RGB", (11, 10)).save(buffer, format="PNG")
    monkeypatch.setattr("PIL.PngImagePlugin.PngImageFile.load", decoded)
    with pytest.raises(ValueError, match="megapixels"):
        storage.process_and_save("x", buffer.getvalue())


def test_upload_rejects_a_file_over_the_size_limit(client, monkeypatch):
    monkeypatch.setattr("app.routers.photos.MAX_UPLOAD_BYTES", 10)
    response = _upload(client, fresh_token(client), Image.new("RGB", (10, 10)))
    assert response.status_code == 400
    assert "10 MB" in response.json()["detail"]


def test_deleting_an_unused_photo_removes_it(client):
    token = fresh_token(client)
    photo = upload_photo(client, token)
    assert client.delete(f"/photos/{photo['id']}", headers=auth(token)).status_code == 204
    assert client.get("/photos", headers=auth(token)).json() == []
    assert client.get(f"/photos/{photo['id']}/image", headers=auth(token)).status_code == 404


def test_deleting_a_photo_removes_it_from_drafts_and_closes_the_gap(client):
    token = fresh_token(client)
    draft = create_draft(client, token, photos=3)
    first, middle, last = (p["photo_id"] for p in draft["photos"])

    assert client.delete(f"/photos/{middle}", headers=auth(token)).status_code == 204

    photos = client.get(f"/profiles/{draft['id']}", headers=auth(token)).json()["photos"]
    assert [(p["photo_id"], p["position"]) for p in photos] == [(first, 0), (last, 1)]


def test_deleting_a_photo_on_a_submitted_profile_only_archives_it(client):
    token = fresh_token(client)
    submitted = create_profile(client, token=token)
    photo_id = submitted["photos"][0]["photo_id"]
    draft = create_draft(client, token, photos=0)
    client.put(
        f"/profiles/{draft['id']}/photos",
        json={"photos": [{"photo_id": photo_id}]},
        headers=auth(token),
    )
    assert client.get("/photos", headers=auth(token)).json()[0]["locked"] is True

    assert client.delete(f"/photos/{photo_id}", headers=auth(token)).status_code == 204

    # Gone from the library and the draft...
    assert client.get("/photos", headers=auth(token)).json() == []
    assert client.get(f"/profiles/{draft['id']}", headers=auth(token)).json()["photos"] == []
    # ...but the locked profile is untouched and still renders it.
    locked = client.get(f"/profiles/{submitted['id']}", headers=auth(token)).json()
    assert [p["photo_id"] for p in locked["photos"]] == [photo_id]
    assert client.get(f"/photos/{photo_id}/image").status_code == 200
    # An archived photo can't be put on a new profile, or carried into a copy.
    assert client.put(
        f"/profiles/{draft['id']}/photos",
        json={"photos": [{"photo_id": photo_id}]},
        headers=auth(token),
    ).status_code == 404
    copy = client.post(f"/profiles/{submitted['id']}/duplicate", headers=auth(token)).json()
    assert copy["photos"] == []


def test_non_owner_cannot_delete_a_photo(client):
    photo = upload_photo(client, fresh_token(client))
    assert client.delete(f"/photos/{photo['id']}").status_code == 404


def test_draft_photos_are_private_to_their_owner(anon_client):
    token = fresh_token(anon_client)
    unused = upload_photo(anon_client, token)
    draft = create_draft(anon_client, token)
    other = fresh_token(anon_client)

    for photo_id in (unused["id"], draft["photos"][0]["photo_id"]):
        assert anon_client.get(f"/photos/{photo_id}/image", headers=auth(token)).status_code == 200
        assert anon_client.get(f"/photos/{photo_id}/image", headers=auth(other)).status_code == 404
        assert anon_client.get(f"/photos/{photo_id}/image").status_code == 404


def test_submitted_profile_photos_are_visible_to_its_audience(anon_client):
    token = fresh_token(anon_client)
    public = create_profile(anon_client, token=token)
    private = create_profile(anon_client, token=fresh_token(anon_client, is_public=False))
    voter = fresh_token(anon_client)

    public_photo = public["photos"][0]["photo_id"]
    private_photo = private["photos"][0]["photo_id"]
    assert anon_client.get(f"/photos/{public_photo}/image").status_code == 200
    # A private account's profile is still shown to voters, logged in or not
    # (private only keeps it off the leaderboard and user pages).
    assert anon_client.get(f"/photos/{private_photo}/image", headers=auth(voter)).status_code == 200
    assert anon_client.get(f"/photos/{private_photo}/image").status_code == 200
