"""Download and verify fixed public evaluation inputs outside the app library."""

from hashlib import sha256
import os
from pathlib import Path

import httpx


def digest(data: bytes) -> str:
    return sha256(data).hexdigest()


def store(path: Path, data: bytes) -> None:
    if path.is_symlink():
        raise ValueError(f"Unexpected link at {path}")
    if path.exists():
        if path.read_bytes() != data:
            raise ValueError(f"Modified file at {path}")
    else:
        with path.open("xb") as file:
            file.write(data)
        os.utime(path, (946684800, 946684800))


def fetch(
    client: httpx.Client,
    path: Path,
    url: str,
    expected: str,
    length: int,
    offset: int | None = None,
    *,
    offline: bool,
) -> bytes:
    if path.is_symlink():
        raise ValueError(f"Unexpected link at {path}")
    if path.exists():
        data = path.read_bytes()
    else:
        if offline:
            raise FileNotFoundError(path)
        headers = {}
        if offset is not None:
            span = f"{offset}-{offset + length - 1}"
            headers["Range"] = "bytes=" + span
        with client.stream("GET", url, headers=headers) as response:
            response.raise_for_status()
            if offset is not None and (
                response.status_code != 206
                or not response.headers.get("content-range", "").startswith(
                    f"bytes {span}/"
                )
            ):
                raise ValueError("Server did not honor the pinned byte range")
            body = bytearray()
            for chunk in response.iter_raw(65536):
                body.extend(chunk)
                if len(body) > length:
                    raise ValueError("Oversized download")
            data = bytes(body)
    if len(data) != length or digest(data) != expected:
        raise ValueError(f"Content hash mismatch at {path.name}")
    if not path.exists():
        store(path, data)
    return data
