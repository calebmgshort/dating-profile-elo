import mimetypes
from pathlib import Path

PHOTOS_DIR = Path("photos")

ALLOWED_CONTENT_TYPES = {"image/jpeg", "image/png", "image/webp", "image/gif"}


def init_storage() -> None:
    PHOTOS_DIR.mkdir(exist_ok=True)


def save_photo_file(photo_id: str, content_type: str, data: bytes) -> str:
    extension = mimetypes.guess_extension(content_type) or ""
    filename = f"{photo_id}{extension}"
    (PHOTOS_DIR / filename).write_bytes(data)
    return filename


def photo_file_path(filename: str) -> Path:
    return PHOTOS_DIR / filename


def delete_photo_file(filename: str) -> None:
    photo_file_path(filename).unlink(missing_ok=True)
