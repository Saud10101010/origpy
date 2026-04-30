"""Small IO helpers that create tracked values."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any, TypeVar

from .core import Track, track
from .serialization import fingerprint_text, loads_json

T = TypeVar("T")
MAX_READ_BYTES = 10 * 1024 * 1024
_MISSING = object()


def _safe_path(path: str | os.PathLike[str], *, base_dir: str | os.PathLike[str] | None = None) -> Path:
    if not isinstance(path, (str, os.PathLike)):
        raise TypeError("path must be a string or os.PathLike")
    raw_path = os.fspath(path)
    if "\x00" in raw_path:
        raise ValueError("path must not contain NUL bytes")

    candidate = Path(raw_path).expanduser()
    if base_dir is not None:
        base = Path(base_dir).expanduser().resolve()
        if not candidate.is_absolute():
            candidate = base / candidate
        resolved = candidate.resolve()
        try:
            resolved.relative_to(base)
        except ValueError as exc:
            raise ValueError("path is outside base_dir") from exc
    else:
        resolved = candidate.resolve()
    return resolved


def _validate_max_bytes(max_bytes: int) -> int:
    if not isinstance(max_bytes, int):
        raise TypeError("max_bytes must be an integer")
    if max_bytes <= 0:
        raise ValueError("max_bytes must be positive")
    if max_bytes > MAX_READ_BYTES:
        raise ValueError(f"max_bytes cannot exceed {MAX_READ_BYTES}")
    return max_bytes


def _read_bounded(path: Path, *, max_bytes: int) -> bytes:
    if not path.is_file():
        raise FileNotFoundError(str(path))
    size = path.stat().st_size
    if size > max_bytes:
        raise ValueError("file is larger than max_bytes")
    data = path.read_bytes()
    if len(data) > max_bytes:
        raise ValueError("file is larger than max_bytes")
    return data


def read_text(
    path: str | os.PathLike[str],
    *,
    encoding: str = "utf-8",
    max_bytes: int = MAX_READ_BYTES,
    base_dir: str | os.PathLike[str] | None = None,
    sensitive: bool = False,
    redacted: bool = False,
) -> Track[str]:
    """Read a text file and return its content as a tracked value."""

    if not isinstance(encoding, str) or not encoding:
        raise ValueError("encoding must be a non-empty string")
    resolved = _safe_path(path, base_dir=base_dir)
    data = _read_bounded(resolved, max_bytes=_validate_max_bytes(max_bytes))
    text = data.decode(encoding)
    return track(
        text,
        source_type="file",
        source=str(resolved),
        fingerprint=None if (sensitive or redacted) else fingerprint_text(text),
        sensitive=sensitive,
        redacted=redacted,
    )


def read_json(
    path: str | os.PathLike[str],
    *,
    encoding: str = "utf-8",
    max_bytes: int = MAX_READ_BYTES,
    base_dir: str | os.PathLike[str] | None = None,
    sensitive: bool = False,
    redacted: bool = False,
) -> Track[Any]:
    """Read a JSON file and return a tracked JSON-compatible value."""

    text = read_text(
        path,
        encoding=encoding,
        max_bytes=max_bytes,
        base_dir=base_dir,
        sensitive=sensitive,
        redacted=redacted,
    )
    value = loads_json(text.value)
    return track(
        value,
        source_type="json",
        source=text.origin.source,
        fingerprint=text.origin.fingerprint,
        sensitive=sensitive,
        redacted=redacted,
    )


def from_env(
    key: str,
    *,
    default: T | object = _MISSING,
    sensitive: bool = True,
    redacted: bool = True,
) -> Track[str | T]:
    """Read an environment variable as a tracked value.

    Environment reads are treated as sensitive and redacted by default because
    env vars often hold credentials.
    """

    if not isinstance(key, str):
        raise TypeError("key must be a string")
    if not key or "\x00" in key:
        raise ValueError("key must be a non-empty environment variable name")

    if key in os.environ:
        value: str | T = os.environ[key]
        tags = ("env",)
    elif default is not _MISSING:
        value = default  # type: ignore[assignment]
        tags = ("env", "default")
    else:
        raise KeyError(key)

    return track(
        value,
        source_type="env",
        source=key,
        tags=tags,
        sensitive=sensitive,
        redacted=redacted,
    )
