"""BeReal-style step proofs: decode, check and store the photos of a mission step.

The browser sends each photo as a data URL (the frontend has already downscaled it to a JPEG). Code checks the bytes are
a real JPEG / PNG / WebP image under MAX_BYTES and writes it to data/photos/<trip_id>/<name>; the SUBQUEST_PROOF event
keeps only the file name, so the event log stays small and replay never touches the files. Pure storage: no learning,
no LLM (a photo is never sent to the AI).
"""
from __future__ import annotations

import base64
import binascii
import hashlib
import re
from pathlib import Path

from . import config

MAX_BYTES = 6 * 1024 * 1024  # per photo, after decoding (a downscaled phone photo is ~0.2-0.5 MB)
_DATA_URL = re.compile(r"^data:image/(?:jpeg|jpg|png|webp);base64,(?P<b64>[A-Za-z0-9+/=\s]+)$")
_SAFE_ID = re.compile(r"^[A-Za-z0-9_.-]{1,80}$")
SAFE_NAME = re.compile(r"^[A-Za-z0-9_-]{1,120}\.(?:jpg|png|webp)$")
_MAGIC = {b"\xff\xd8\xff": "jpg", b"\x89PNG\r\n\x1a\n": "png"}


class BadPhoto(ValueError):
    """The upload is not a usable image (the route answers 422 with this message)."""


def photos_dir() -> Path:
    return config.get_settings().data_path / "photos"


def image_ext(data: bytes) -> str | None:
    """'jpg' / 'png' / 'webp' from the file's first bytes, or None for anything else."""
    for magic, ext in _MAGIC.items():
        if data.startswith(magic):
            return ext
    if len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "webp"
    return None


def decode_photo(data_url: str) -> tuple[bytes, str]:
    """A `data:image/...;base64,` URL → (bytes, extension). Raises BadPhoto."""
    m = _DATA_URL.match(data_url.strip()) if data_url else None
    if not m:
        raise BadPhoto("a photo must be a JPEG, PNG or WebP data URL")
    if len(m["b64"]) > MAX_BYTES * 4 // 3 + 16:
        raise BadPhoto(f"the photo is too large (max {MAX_BYTES // (1024 * 1024)} MB)")
    try:
        data = base64.b64decode(m["b64"], validate=False)
    except (binascii.Error, ValueError):
        raise BadPhoto("the photo is not valid base64") from None
    if not data or len(data) > MAX_BYTES:
        raise BadPhoto(f"the photo is empty or too large (max {MAX_BYTES // (1024 * 1024)} MB)")
    ext = image_ext(data)
    if ext is None:
        raise BadPhoto("the file is not a JPEG, PNG or WebP image")
    return data, ext


def save_photo(trip_id: str, quest_id: str, step: int, side: str, data: bytes, ext: str) -> str:
    """Write one photo and return its file name (content-addressed, so a retake never overwrites an older file)."""
    if not _SAFE_ID.match(trip_id) or not _SAFE_ID.match(quest_id):
        raise BadPhoto("unsafe trip or quest id")
    digest = hashlib.sha256(data).hexdigest()[:12]
    name = f"{re.sub(r'[^A-Za-z0-9_-]', '_', quest_id)}-s{step}-{side}-{digest}.{ext}"
    folder = photos_dir() / trip_id
    folder.mkdir(parents=True, exist_ok=True)
    (folder / name).write_bytes(data)
    return name


def photo_path(trip_id: str, name: str) -> Path | None:
    """The file of a stored photo, or None for an unknown or unsafe name (no path tricks)."""
    if not _SAFE_ID.match(trip_id) or not SAFE_NAME.match(name):
        return None
    p = photos_dir() / trip_id / name
    return p if p.is_file() else None
