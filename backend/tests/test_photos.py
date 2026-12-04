import io

from PIL import Image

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
    # A private profile is still shown to logged-in voters, just not to the
    # anonymous public.
    assert anon_client.get(f"/photos/{private_photo}/image", headers=auth(voter)).status_code == 200
    assert anon_client.get(f"/photos/{private_photo}/image").status_code == 404
