from fastapi import APIRouter, Depends, File, Form, HTTPException, Response, UploadFile
from fastapi.responses import FileResponse
from sqlmodel import Session, col, select

from app.analytics import Visit, get_visit, record_event
from app.auth import get_current_user, get_current_user_optional
from app.db import get_session
from app.models import DRAFT, Photo, Profile, ProfilePhoto, User
from app.moderation import is_admin, profile_shown
from app.profile_views import ordered_photo_links
from app.schemas import LibraryPhotoRead
from app.storage import (
    ALLOWED_CONTENT_TYPES,
    MAX_UPLOAD_BYTES,
    delete_photo_file,
    photo_file_path,
    process_and_save,
)

router = APIRouter(prefix="/photos", tags=["photos"])


def _profiles_using(photo_id: str, session: Session) -> list[Profile]:
    return list(
        session.exec(
            select(Profile)
            .join(ProfilePhoto, col(ProfilePhoto.profile_id) == col(Profile.id))
            .where(ProfilePhoto.photo_id == photo_id)
        ).all()
    )


def _library_read(photo: Photo, session: Session) -> LibraryPhotoRead:
    profiles = _profiles_using(photo.id, session)
    return LibraryPhotoRead(
        id=photo.id,
        created_at=photo.created_at,
        profile_ids=[profile.id for profile in profiles],
        locked=any(profile.status != DRAFT for profile in profiles),
    )


def _get_owned_photo(photo_id: str, user: User, session: Session) -> Photo:
    photo = session.get(Photo, photo_id)
    if photo is None or photo.owner_id != user.id or photo.archived:
        raise HTTPException(status_code=404, detail="Photo not found")
    return photo


@router.post("", response_model=LibraryPhotoRead, status_code=201)
def upload_photo(
    file: UploadFile = File(...),
    # The crop the uploader chose, in pixels of the upright image. All four
    # or none: with none the whole photo is kept.
    crop_x: int | None = Form(None),
    crop_y: int | None = Form(None),
    crop_width: int | None = Form(None),
    crop_height: int | None = Form(None),
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
    visit: Visit = Depends(get_visit),
):
    if file.content_type not in ALLOWED_CONTENT_TYPES:
        raise HTTPException(status_code=400, detail="Unsupported image type")
    data = file.file.read(MAX_UPLOAD_BYTES + 1)
    if len(data) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=400, detail="Image is too large (10 MB max)")

    crop_fields = (crop_x, crop_y, crop_width, crop_height)
    if all(field is None for field in crop_fields):
        crop = None
    elif any(field is None for field in crop_fields):
        raise HTTPException(status_code=400, detail="Crop needs x, y, width and height")
    else:
        crop = crop_fields

    photo = Photo(owner_id=current_user.id, filename="", content_type="")
    # Give the database connection back while the image is processed, which
    # can take a second or more and may wait behind other uploads.
    session.rollback()
    try:
        photo.filename, photo.content_type = process_and_save(photo.id, data, crop)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    session.add(photo)
    record_event(session, visit, "photo_uploaded", current_user.id)
    session.commit()
    session.refresh(photo)
    return _library_read(photo, session)


@router.get("", response_model=list[LibraryPhotoRead])
def list_library(
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    photos = session.exec(
        select(Photo)
        .where(Photo.owner_id == current_user.id)
        .where(col(Photo.archived).is_(False))
        .order_by(col(Photo.created_at).desc())
    ).all()
    return [_library_read(photo, session) for photo in photos]


@router.delete("/{photo_id}", status_code=204)
def delete_photo(
    photo_id: str,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    """Removes the photo from the library and from every draft using it. If
    a submitted profile uses it, the photo is only archived: that
    profile is locked, so its photo must keep rendering."""
    photo = _get_owned_photo(photo_id, current_user, session)
    profiles = _profiles_using(photo.id, session)

    for profile in profiles:
        if profile.status != DRAFT:
            continue
        session.delete(session.get(ProfilePhoto, (profile.id, photo.id)))
        session.flush()
        # Close the gap so positions stay 0..n-1 (position 0 is the cover).
        for position, link in enumerate(ordered_photo_links(profile.id, session)):
            link.position = position
            session.add(link)

    if any(profile.status != DRAFT for profile in profiles):
        photo.archived = True
        session.add(photo)
    else:
        delete_photo_file(photo.filename)
        session.delete(photo)
    session.commit()
    return Response(status_code=204)


@router.get("/{photo_id}/image")
def get_photo_image(
    photo_id: str,
    session: Session = Depends(get_session),
    current_user: User | None = Depends(get_current_user_optional),
):
    """The owner can always see their photo. Anyone else only through a
    profile that has been submitted for rating: a public account's for
    anybody, a private account's for logged-in users (who may be shown it to
    vote on). Photos used only on drafts, or on no profile, stay private.
    Nor does anyone else see a photo or profile an admin hid, or a suspended
    account's; admins see every photo on a submitted profile."""
    photo = session.get(Photo, photo_id)
    if photo is None:
        raise HTTPException(status_code=404, detail="Photo not found")
    if current_user is None or current_user.id != photo.owner_id:
        owner = session.get(User, photo.owner_id)
        submitted = [profile for profile in _profiles_using(photo.id, session) if profile.status != DRAFT]
        if is_admin(current_user):
            # Whatever moderation hid, so they can judge reports.
            visible = bool(submitted)
        else:
            visible = any(
                profile_shown(profile, owner) and (owner.is_public or current_user is not None)
                for profile in submitted
            )
        if not visible:
            raise HTTPException(status_code=404, detail="Photo not found")
    return FileResponse(photo_file_path(photo.filename), media_type=photo.content_type)
