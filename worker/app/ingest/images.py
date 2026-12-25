import io
import os
import re
import secrets
import shutil
import time
import warnings
from itertools import zip_longest
from pathlib import Path

from PIL import Image, ImageOps

from app.config import Settings
from app.covers.resolve import save_webp
from app.ingest.models import StoredImage, VaultImage

MEDIA_ID = re.compile(r"[0-9a-f]{32}")
FORMATS = ("JPEG", "PNG", "WEBP")
MAX_PIXELS = 60_000_000
MAX_SIDE = 2000
LONG_RATIO = 2.4
LONG_WIDTH = 1200
LONG_HEIGHT = 16000
SLICE_OVERLAP = 140
MAX_SLICES = 12
WEBP_QUALITY = 88


class InvalidImage(ValueError):
    pass


def new_media_id() -> str:
    return secrets.token_hex(16)


def tmp_path(settings: Settings, name: str) -> Path:
    return settings.ingest_tmp_dir / f"{name}.webp"


def decode(data: bytes) -> Image.Image:
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            image = Image.open(io.BytesIO(data), formats=FORMATS)
            if image.width * image.height > MAX_PIXELS:
                raise InvalidImage("image has too many pixels")
            image.load()
            return flatten(ImageOps.exif_transpose(image))
    except InvalidImage:
        raise
    except Exception as exc:
        raise InvalidImage("image cannot be decoded") from exc


def flatten(image: Image.Image) -> Image.Image:
    if "A" not in image.getbands() and "transparency" not in image.info:
        return image.convert("RGB")
    layer = image.convert("RGBA")
    canvas = Image.new("RGBA", layer.size, "white")
    return Image.alpha_composite(canvas, layer).convert("RGB")


def target_size(width: int, height: int) -> tuple[int, int]:
    if height > width * LONG_RATIO:
        scale = min(1.0, LONG_WIDTH / width, LONG_HEIGHT / height)
    else:
        scale = min(1.0, MAX_SIDE / max(width, height))
    return max(1, round(width * scale)), max(1, round(height * scale))


def store_upload(settings: Settings, data: bytes) -> StoredImage:
    image = decode(data)
    size = target_size(*image.size)
    if size != image.size:
        image = image.resize(size, Image.Resampling.LANCZOS)
    image_id = new_media_id()
    settings.ingest_tmp_dir.mkdir(parents=True, exist_ok=True)
    image.save(tmp_path(settings, image_id), "WEBP", quality=WEBP_QUALITY, method=4)
    return StoredImage(id=image_id, width=image.width, height=image.height)


def load_uploads(settings: Settings, image_ids: list[str]) -> list[StoredImage] | None:
    found = []
    for image_id in image_ids:
        path = tmp_path(settings, image_id)
        if not MEDIA_ID.fullmatch(image_id) or not path.is_file():
            return None
        os.utime(path)
        with Image.open(path) as image:
            found.append(StoredImage(id=image_id, width=image.width, height=image.height))
    return found


def slice_tops(height: int) -> list[int]:
    if height <= MAX_SIDE:
        return [0]
    step = MAX_SIDE - SLICE_OVERLAP
    count = -(-(height - SLICE_OVERLAP) // step)
    return [min(index * step, height - MAX_SIDE) for index in range(count)]


def webp_bytes(image: Image.Image) -> bytes:
    buffer = io.BytesIO()
    image.save(buffer, "WEBP", quality=WEBP_QUALITY, method=4)
    return buffer.getvalue()


def plan_slices(images: list[StoredImage]) -> tuple[list[tuple[int, int]], bool]:
    columns = [[(index, top) for top in slice_tops(image.height)] for index, image in enumerate(images)]
    ordered = [cell for row in zip_longest(*columns) for cell in row if cell is not None]
    return sorted(ordered[:MAX_SLICES]), len(ordered) > MAX_SLICES


def read_slices(settings: Settings, images: list[StoredImage]) -> tuple[list[tuple[int, bytes]], bool]:
    plan, truncated = plan_slices(images)
    slices = []
    for index, top in plan:
        with Image.open(tmp_path(settings, images[index].id)) as image:
            box = (0, top, image.width, min(top + MAX_SIDE, image.height))
            slices.append((index, webp_bytes(image.convert("RGB").crop(box))))
    return slices, truncated


def save_tmp_cover(settings: Settings, image: Image.Image, name: str) -> str:
    save_webp(image, tmp_path(settings, name), settings.cover_width)
    return f"ingest/tmp/{name}.webp"


def media_folder(settings: Settings, media_dir: str) -> Path | None:
    return settings.ingest_dir / media_dir if MEDIA_ID.fullmatch(media_dir) else None


def copy_to_vault(
    settings: Settings, media_dir: str, images: list[StoredImage], cover_file: str | None
) -> tuple[list[VaultImage], str | None]:
    folder = media_folder(settings, media_dir)
    assert folder
    folder.mkdir(parents=True, exist_ok=True)
    kept = []
    for number, image in enumerate(images, 1):
        shutil.copyfile(tmp_path(settings, image.id), folder / f"{number}.webp")
        file = f"ingest/{media_dir}/{number}.webp"
        kept.append(VaultImage(file=file, width=image.width, height=image.height))
    if not cover_file or not cover_file.startswith("ingest/tmp/"):
        return kept, cover_file
    shutil.copyfile(settings.media_dir / cover_file, folder / "cover.webp")
    return kept, f"ingest/{media_dir}/cover.webp"


def remove_media(settings: Settings, media_dir: str) -> None:
    folder = media_folder(settings, media_dir)
    if folder:
        shutil.rmtree(folder, ignore_errors=True)


def sweep_tmp(settings: Settings, max_age_seconds: float) -> int:
    cutoff = time.time() - max_age_seconds
    stale = [path for path in settings.ingest_tmp_dir.glob("*") if path.is_file() and path.stat().st_mtime < cutoff]
    for path in stale:
        path.unlink(missing_ok=True)
    return len(stale)
