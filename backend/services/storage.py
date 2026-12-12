"""Shared local disk storage, signed-URL, and HTTP Range streaming helpers."""

from __future__ import annotations

import hashlib
import hmac
import os
import re
import time
from collections.abc import Iterator
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlencode
from uuid import UUID

from fastapi import HTTPException, status
from fastapi.responses import StreamingResponse

from backend.core.config import Settings

_RANGE_RE = re.compile(r"^bytes=(\d*)-(\d*)$")


def resolve_storage_path(storage_root: Path, relative_path: str) -> Path:
    """Resolve a storage-relative path and prevent directory traversal outside `storage_root`."""
    root = storage_root.resolve()
    candidate = (root / relative_path).resolve()
    if not candidate.is_relative_to(root):
        raise ValueError("Resolved asset path escapes configured storage_root.")
    return candidate


def _iter_file_range(file_path: Path, start: int, end: int, chunk_size: int = 65536) -> Iterator[bytes]:
    with file_path.open("rb") as handle:
        handle.seek(start)
        remaining = end - start + 1
        while remaining > 0:
            chunk = handle.read(min(chunk_size, remaining))
            if not chunk:
                break
            remaining -= len(chunk)
            yield chunk


def stream_audio_file(
    file_path: Path,
    mime_type: str,
    download_filename: str,
    range_header: str | None = None,
) -> StreamingResponse:
    """Stream an audio file with full HTTP Range (`206 Partial Content`) support."""
    if not file_path.is_file():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Audio file is missing on disk.")

    file_size = os.path.getsize(file_path)
    if file_size <= 0:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Audio file is empty.")

    base_headers = {
        "Accept-Ranges": "bytes",
        "Cache-Control": "public, max-age=3600",
        "Content-Disposition": f'inline; filename="{download_filename}"',
    }

    if range_header:
        match = _RANGE_RE.match(range_header.strip())
        if not match:
            raise HTTPException(
                status_code=status.HTTP_416_REQUESTED_RANGE_NOT_SATISFIABLE,
                detail="Malformed Range header.",
                headers={"Content-Range": f"bytes */{file_size}"},
            )
        start_raw, end_raw = match.groups()
        if not start_raw and not end_raw:
            raise HTTPException(
                status_code=status.HTTP_416_REQUESTED_RANGE_NOT_SATISFIABLE,
                detail="Empty byte range.",
                headers={"Content-Range": f"bytes */{file_size}"},
            )
        if not start_raw:
            suffix_len = int(end_raw)
            if suffix_len <= 0:
                raise HTTPException(
                    status_code=status.HTTP_416_REQUESTED_RANGE_NOT_SATISFIABLE,
                    headers={"Content-Range": f"bytes */{file_size}"},
                )
            start = max(0, file_size - suffix_len)
            end = file_size - 1
        else:
            start = int(start_raw)
            end = int(end_raw) if end_raw else file_size - 1

        if start >= file_size or end < start:
            raise HTTPException(
                status_code=status.HTTP_416_REQUESTED_RANGE_NOT_SATISFIABLE,
                detail="Requested byte range not satisfiable.",
                headers={"Content-Range": f"bytes */{file_size}"},
            )
        end = min(end, file_size - 1)
        content_length = end - start + 1
        return StreamingResponse(
            _iter_file_range(file_path, start, end),
            status_code=status.HTTP_206_PARTIAL_CONTENT,
            media_type=mime_type,
            headers={
                **base_headers,
                "Content-Range": f"bytes {start}-{end}/{file_size}",
                "Content-Length": str(content_length),
            },
        )

    return StreamingResponse(
        _iter_file_range(file_path, 0, file_size - 1),
        status_code=status.HTTP_200_OK,
        media_type=mime_type,
        headers={
            **base_headers,
            "Content-Length": str(file_size),
        },
    )


def sign_asset_download_url(
    asset_id: UUID,
    settings: Settings,
) -> tuple[str, datetime]:
    """Generate an HMAC-SHA256 signed download URL and its expiration timestamp."""
    ttl = max(30, settings.signed_url_ttl_seconds)
    expires_ts = int(time.time()) + ttl
    expires_dt = datetime.now(timezone.utc) + timedelta(seconds=ttl)
    payload = f"{asset_id}:{expires_ts}".encode("utf-8")
    sig = hmac.new(
        settings.signed_url_secret.encode("utf-8"),
        payload,
        hashlib.sha256,
    ).hexdigest()
    query = urlencode({"expires": expires_ts, "sig": sig})
    url = f"{settings.api_public_url.rstrip('/')}/api/v1/assets/{asset_id}/download?{query}"
    return url, expires_dt


def verify_signed_asset_params(
    asset_id: UUID,
    expires: int,
    sig: str,
    secret: str,
) -> bool:
    """Verify expiration and HMAC signature for cross-node signed asset access."""
    if expires < int(time.time()):
        return False
    expected = hmac.new(
        secret.encode("utf-8"),
        f"{asset_id}:{expires}".encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()
    return hmac.compare_digest(expected, sig)
