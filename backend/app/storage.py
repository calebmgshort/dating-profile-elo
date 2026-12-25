import io
import os
import threading
from pathlib import Path

from PIL import Image, ImageOps

# On the server, a directory on the persistent disk, e.g. /var/lib/profilelab/photos.
PHOTOS_DIR = Path(os.environ.get("PHOTOS_DIR", "photos"))

# What the browser <input> is told to accept; everything is re-encoded to JPEG.
ALLOWED_CONTENT_TYPES = {"image/jpeg", "image/png", "image/webp"}
MAX_UPLOAD_BYTES = 10 * 1024 * 1024
# What the bytes may actually be, whatever type the browser claimed. Pillow
# would otherwise try every format it knows, some of them far riskier to
# decode than these.
ALLOWED_FORMATS = ("JPEG", "PNG", "WEBP")
# A small file can hold an enormous image, and it's the pixels that take up
# memory (about 4 bytes each). Enough for a 50-megapixel phone photo.
MAX_PIXELS = 64_000_000
TOO_MANY_PIXELS = f"Image is too large ({MAX_PIXELS // 1_000_000} megapixels max)"
MAX_DIMENSION = 1600  # longest edge, px

# One image is processed at a time, so that several big ones uploaded at once
# can't use up the server's memory.
_processing = threading.Lock()


def init_storage() -> None:
    PHOTOS_DIR.mkdir(parents=True, exist_ok=True)


# A crop rectangle (x, y, width, height) in pixels of the upright image,
# i.e. after EXIF orientation is applied, which is what the browser shows.
Crop = tuple[int, int, int, int]


def process_and_save(photo_id: str, data: bytes, crop: Crop | None = None) -> tuple[str, str]:
    """Decode an uploaded image, drop all metadata (including EXIF GPS),
    correct orientation, crop if asked, downscale, and re-encode as JPEG.
    Returns (filename, content_type). Raises ValueError, with a message fit
    for the user, if the bytes aren't a readable image, it has too many pixels
    or the crop misses it.
    """
    with _processing:
        jpeg = _process(data, crop)
    filename = f"{photo_id}.jpg"
    (PHOTOS_DIR / filename).write_bytes(jpeg)
    return filename, "image/jpeg"


def _process(data: bytes, crop: Crop | None) -> bytes:
    try:
        # Reads only the header; load() is what decodes the pixels.
        image = Image.open(io.BytesIO(data), formats=ALLOWED_FORMATS)
    except Image.DecompressionBombError as exc:  # Pillow's own, higher limit
        raise ValueError(TOO_MANY_PIXELS) from exc
    except Exception as exc:  # noqa: BLE001 - Pillow raises many types here
        raise ValueError("Could not read image") from exc
    if image.width * image.height > MAX_PIXELS:
        raise ValueError(TOO_MANY_PIXELS)
    try:
        image.load()
    except Exception as exc:  # noqa: BLE001 - Pillow raises many types here
        raise ValueError("Could not read image") from exc

    # Bake in EXIF orientation, then discard everything else by copying pixels
    # into a fresh image that carries no metadata.
    ImageOps.exif_transpose(image, in_place=True)  # in place: no second full-size copy
    if crop is not None:
        image = image.crop(_clamp_crop(crop, image.size))
    if image.mode not in ("RGB", "L"):
        image = image.convert("RGB")
    image.thumbnail((MAX_DIMENSION, MAX_DIMENSION))

    clean = Image.new(image.mode, image.size)
    clean.paste(image)

    buffer = io.BytesIO()
    clean.convert("RGB").save(buffer, format="JPEG", quality=88)
    return buffer.getvalue()


def _clamp_crop(crop: Crop, size: tuple[int, int]) -> tuple[int, int, int, int]:
    """The crop's box clipped to the image. The browser rounds its crop to
    whole pixels, so it can overhang the edge by a pixel; clipping absorbs
    that. A crop that leaves nothing of the image is refused."""
    x, y, width, height = crop
    left, top = max(x, 0), max(y, 0)
    right, bottom = min(x + width, size[0]), min(y + height, size[1])
    if right <= left or bottom <= top:
        raise ValueError("Crop is outside the image")
    return left, top, right, bottom


def photo_file_path(filename: str) -> Path:
    return PHOTOS_DIR / filename


def delete_photo_file(filename: str) -> None:
    photo_file_path(filename).unlink(missing_ok=True)
