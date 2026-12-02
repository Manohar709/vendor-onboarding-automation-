"""Safe storage for uploaded files.

- Files are stored under a generated name (never the user's filename) inside
  STORAGE_DIR/<case_id>/, so path traversal via filenames is impossible.
- The type is decided by the file's magic bytes, not by the extension or the
  browser-declared MIME type. Files are only ever read as data, never executed.
"""
from __future__ import annotations

import hashlib
import re
import uuid
from dataclasses import dataclass
from pathlib import Path

from app.config import settings
from app.rules import policy

_MAGIC = [
    (b"%PDF-", "application/pdf"),
    (b"\x89PNG\r\n\x1a\n", "image/png"),
    (b"\xff\xd8\xff", "image/jpeg"),
]
_EXT_FOR_MIME = {"application/pdf": ".pdf", "image/png": ".png", "image/jpeg": ".jpg"}


def sniff_mime(data: bytes) -> str | None:
    for magic, mime in _MAGIC:
        if data.startswith(magic):
            return mime
    return None


def safe_display_name(name: str) -> str:
    base = Path(name or "upload").name  # drop any directory components
    base = re.sub(r"[^A-Za-z0-9._ -]", "_", base)[:120]
    return base or "upload"


@dataclass
class StoredFile:
    stored_path: str | None
    mime: str | None
    size: int
    sha256: str | None
    error: str | None


def store_upload(case_id: int, slot: str, filename: str, data: bytes) -> StoredFile:
    size = len(data)
    max_bytes = int(settings.max_upload_mb * 1024 * 1024)
    ext = Path(filename or "").suffix.lower()
    if size == 0:
        return StoredFile(None, None, 0, None, "The file is empty.")
    if size > max_bytes:
        return StoredFile(None, None, size, None, f"The file is {size / 1048576:.1f} MB; the limit is {settings.max_upload_mb:g} MB.")
    if ext not in policy.ALLOWED_EXTENSIONS:
        return StoredFile(None, None, size, None, f"Unsupported file type '{ext or 'none'}'. Upload a PDF, PNG or JPG.")
    mime = sniff_mime(data)
    if mime is None:
        return StoredFile(None, None, size, None, "The file content is not a valid PDF, PNG or JPG (the extension does not match the content).")
    digest = hashlib.sha256(data).hexdigest()
    folder = settings.storage_dir / str(case_id)
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{slot.lower()}-{uuid.uuid4().hex[:12]}{_EXT_FOR_MIME[mime]}"
    path.write_bytes(data)
    return StoredFile(str(path), mime, size, digest, None)


def read_stored(path: str) -> bytes:
    p = Path(path).resolve()
    root = settings.storage_dir.resolve()
    if root not in p.parents:
        raise PermissionError("Path outside storage directory")
    return p.read_bytes()
