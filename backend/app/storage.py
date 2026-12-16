import io
import os
from pathlib import Path

from PIL import Image, ImageOps

# On the server, a directory on the persistent disk, e.g. /var/lib/profilelab/photos.
PHOTOS_DIR = Path(os.environ.get("PHOTOS_DIR", "photos"))

# What the browser <input> is told to accept; everything is re-encoded to JPEG.
ALLOWED_CONTENT_TYPES = {"image/jpeg", "image/png", "image/webp"}
MAX_UPLOAD_BYTES = 10 * 1024 * 1024
MAX_DIMENSION = 1600  # longest edge, px


def init_storage() -> None:
    PHOTOS_DIR.mkdir(parents=True, exist_ok=True)


def process_and_save(photo_id: str, data: bytes) -> tuple[str, str]:
    """Decode an uploaded image, drop all metadata (including EXIF GPS),
    correct orientation, downscale, and re-encode as JPEG. Returns
    (filename, content_type). Raises ValueError if the bytes aren't a
    readable image.
    """
    try:
        image = Image.open(io.BytesIO(data))
        image.load()
    except Exception as exc:  # noqa: BLE001 - Pillow raises many types here
        raise ValueError("Could not read image") from exc

    # Bake in EXIF orientation, then discard everything else by copying pixels
    # into a fresh image that carries no metadata.
    image = ImageOps.exif_transpose(image)
    if image.mode not in ("RGB", "L"):
        image = image.convert("RGB")
    image.thumbnail((MAX_DIMENSION, MAX_DIMENSION))

    clean = Image.new(image.mode, image.size)
    clean.paste(image)

    buffer = io.BytesIO()
    clean.convert("RGB").save(buffer, format="JPEG", quality=88)

    filename = f"{photo_id}.jpg"
    (PHOTOS_DIR / filename).write_bytes(buffer.getvalue())
    return filename, "image/jpeg"


def photo_file_path(filename: str) -> Path:
    return PHOTOS_DIR / filename


def delete_photo_file(filename: str) -> None:
    photo_file_path(filename).unlink(missing_ok=True)
