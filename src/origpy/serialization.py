"""Safe JSON serialization helpers for Origpy objects."""

from __future__ import annotations

import json
from hashlib import sha256
from math import isfinite
from typing import Any, Mapping, TypeAlias, TYPE_CHECKING

if TYPE_CHECKING:  # pragma: no cover
    from .core import Track
    from .origin import Origin

JSONValue: TypeAlias = str | int | float | bool | None | list["JSONValue"] | dict[str, "JSONValue"]

FORMAT_VERSION = 1
MAX_DEPTH = 32
MAX_ITEMS = 10_000
MAX_JSON_CHARS = 10 * 1024 * 1024
REDACTED_VALUE = "<redacted>"
_TRACK_MARKER = "origpy.Track"
_ORIGIN_MARKER = "origpy.Origin"
_RESERVED_KEY = "__origpy_type__"


class SerializationError(ValueError):
    """Raised when data cannot be safely serialized or deserialized."""


def _reject_constant(value: str) -> None:
    raise SerializationError(f"invalid JSON constant: {value}")


def _reject_duplicate_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    output: dict[str, Any] = {}
    for key, value in pairs:
        if key in output:
            raise SerializationError(f"duplicate JSON key: {key!r}")
        output[key] = value
    return output


def _loads_json_raw(text: str) -> Any:
    """Load strict JSON without accepting duplicate keys or NaN-like values."""

    if not isinstance(text, str):
        raise TypeError("text must be a string")
    if len(text) > MAX_JSON_CHARS:
        raise SerializationError("JSON payload is too large")
    try:
        value = json.loads(
            text,
            object_pairs_hook=_reject_duplicate_keys,
            parse_constant=_reject_constant,
        )
    except json.JSONDecodeError as exc:
        raise SerializationError(str(exc)) from exc
    return value


def loads_json(text: str) -> JSONValue:
    """Load user JSON and normalize it to a safe JSON-compatible value."""

    value = _loads_json_raw(text)
    return ensure_json_value(value)


def _check_size(counter: list[int]) -> None:
    counter[0] += 1
    if counter[0] > MAX_ITEMS:
        raise SerializationError("JSON structure is too large")


def ensure_json_value(value: Any, *, max_depth: int = MAX_DEPTH) -> JSONValue:
    """Return a normalized JSON value or raise SerializationError.

    The function deliberately rejects NaN/Infinity and non-string dict keys so
    serialization stays portable and deterministic.
    """

    counter = [0]

    def walk(item: Any, depth: int) -> JSONValue:
        _check_size(counter)
        if depth > max_depth:
            raise SerializationError("JSON structure is too deeply nested")
        if item is None or isinstance(item, bool) or isinstance(item, str):
            return item
        if isinstance(item, int) and not isinstance(item, bool):
            return item
        if isinstance(item, float):
            if not isfinite(item):
                raise SerializationError("non-finite floats are not JSON-safe")
            return item
        if isinstance(item, list):
            return [walk(child, depth + 1) for child in item]
        if isinstance(item, tuple):
            return [walk(child, depth + 1) for child in item]
        if isinstance(item, dict):
            normalized: dict[str, JSONValue] = {}
            for key, child in item.items():
                if not isinstance(key, str):
                    raise SerializationError("JSON object keys must be strings")
                if key == _RESERVED_KEY:
                    raise SerializationError(f"{_RESERVED_KEY!r} is reserved by origpy")
                normalized[key] = walk(child, depth + 1)
            return normalized
        raise SerializationError(f"{type(item).__name__} is not JSON-serializable by origpy")

    return walk(value, 0)


def stable_json_dumps(value: JSONValue, *, indent: int | None = None) -> str:
    """Dump JSON with stable key ordering and compact separators by default."""

    separators = (",", ":") if indent is None else None
    return json.dumps(value, sort_keys=True, separators=separators, indent=indent)


def fingerprint_value(value: Any) -> str | None:
    """Return a stable sha256 fingerprint for JSON-compatible values."""

    try:
        normalized = ensure_json_value(value)
    except SerializationError:
        return None
    payload = stable_json_dumps(normalized).encode("utf-8")
    return f"sha256:{sha256(payload).hexdigest()}"


def fingerprint_text(text: str) -> str:
    """Return a sha256 fingerprint for text without exposing the text itself."""

    return f"sha256:{sha256(text.encode('utf-8')).hexdigest()}"


def preview_value(value: Any, *, redacted: bool = False) -> str:
    """Return a short, secret-safe value preview for repr output."""

    if redacted:
        return REDACTED_VALUE
    if value is None or isinstance(value, bool):
        return repr(value)
    if isinstance(value, int) and not isinstance(value, bool):
        return repr(value)
    if isinstance(value, float):
        return repr(value) if isfinite(value) else "<float>"
    if isinstance(value, str):
        return f"<str len={len(value)}>"
    if isinstance(value, Mapping):
        return f"<{type(value).__name__} len={len(value)}>"
    if isinstance(value, (list, tuple, set, frozenset)):
        return f"<{type(value).__name__} len={len(value)}>"
    return f"<{type(value).__name__}>"


def origin_to_dict(origin: "Origin", *, max_depth: int = MAX_DEPTH) -> dict[str, Any]:
    """Serialize Origin metadata without recursing forever on malformed cycles."""

    from .origin import Origin

    if not isinstance(origin, Origin):
        raise TypeError("origin must be an Origin")
    if max_depth < 0:
        raise ValueError("max_depth must be non-negative")

    def walk(
        item: Origin,
        depth: int,
        seen: set[int],
        *,
        inherited_redacted: bool = False,
        inherited_sensitive: bool = False,
    ) -> dict[str, Any]:
        if id(item) in seen:
            return {
                "source_type": item.source_type,
                "source": None,
                "timestamp": item.timestamp,
                "tags": ["cycle"],
                "fingerprint": None,
                "parents": [],
                "label": None,
                "notes": None,
                "redacted": True,
                "sensitive": True,
                "cycle": True,
            }
        if depth > max_depth:
            return {
                "source_type": item.source_type,
                "source": None,
                "timestamp": item.timestamp,
                "tags": ["max-depth"],
                "fingerprint": None,
                "parents": [],
                "label": None,
                "notes": None,
                "redacted": True,
                "sensitive": True,
            }
        seen.add(id(item))
        redacted = item.redacted or inherited_redacted
        sensitive = item.sensitive or inherited_sensitive or redacted
        hide = redacted or sensitive
        safe_tags = list(item.tags)
        if hide:
            safe_tags = ["redacted"] if redacted else ["sensitive"]
        data = {
            "source_type": item.source_type,
            "source": REDACTED_VALUE if hide and item.source is not None else item.source,
            "timestamp": item.timestamp,
            "tags": safe_tags,
            "fingerprint": None if hide else item.fingerprint,
            "parents": [
                walk(
                    parent,
                    depth + 1,
                    seen,
                    inherited_redacted=redacted,
                    inherited_sensitive=sensitive,
                )
                for parent in item.parents
            ],
            "label": None if hide else item.label,
            "notes": None if hide else item.notes,
            "redacted": redacted,
            "sensitive": sensitive,
        }
        seen.remove(id(item))
        return data

    return walk(origin, 0, set())


def origin_from_dict(data: Mapping[str, Any], *, depth: int = 0) -> "Origin":
    """Deserialize Origin metadata after strict shape validation."""

    from .origin import Origin

    if depth > MAX_DEPTH:
        raise SerializationError("origin metadata is too deeply nested")
    if not isinstance(data, Mapping):
        raise SerializationError("origin must be an object")
    if data.get("cycle") is True:
        raise SerializationError("cyclic origin placeholders cannot be deserialized")

    allowed = {
        "source_type",
        "source",
        "timestamp",
        "tags",
        "fingerprint",
        "parents",
        "label",
        "notes",
        "redacted",
        "sensitive",
    }
    extra = set(data) - allowed
    if extra:
        raise SerializationError(f"unexpected origin fields: {sorted(extra)!r}")

    try:
        parents_raw = data.get("parents", [])
        if not isinstance(parents_raw, list):
            raise SerializationError("origin parents must be a list")
        parents = tuple(origin_from_dict(parent, depth=depth + 1) for parent in parents_raw)
        tags_raw = data.get("tags", [])
        if not isinstance(tags_raw, list):
            raise SerializationError("origin tags must be a list")
        redacted = data.get("redacted", False)
        sensitive = data.get("sensitive", False)
        if not isinstance(redacted, bool):
            raise SerializationError("origin redacted must be a bool")
        if not isinstance(sensitive, bool):
            raise SerializationError("origin sensitive must be a bool")
        return Origin(
            source_type=data.get("source_type", "manual"),
            source=data.get("source"),
            timestamp=data.get("timestamp"),
            tags=tuple(tags_raw),
            fingerprint=data.get("fingerprint"),
            parents=parents,
            label=data.get("label"),
            notes=data.get("notes"),
            redacted=redacted,
            sensitive=sensitive,
        )
    except (TypeError, ValueError) as exc:
        raise SerializationError(str(exc)) from exc


def _value_to_json(value: Any, *, redacted: bool, depth: int, seen: set[int]) -> JSONValue:
    from .core import Track

    if redacted:
        return REDACTED_VALUE
    if depth > MAX_DEPTH:
        raise SerializationError("value is too deeply nested")
    if isinstance(value, Track):
        if id(value) in seen:
            raise SerializationError("nested Track cycle cannot be serialized")
        seen.add(id(value))
        try:
            return {
                _RESERVED_KEY: _TRACK_MARKER,
                "version": FORMAT_VERSION,
                "value": _value_to_json(
                    value.value,
                    redacted=value.origin.redacted or value.origin.sensitive,
                    depth=depth + 1,
                    seen=seen,
                ),
                "origin": origin_to_dict(value.origin),
            }
        finally:
            seen.remove(id(value))
    if isinstance(value, list):
        return [_value_to_json(item, redacted=False, depth=depth + 1, seen=seen) for item in value]
    if isinstance(value, tuple):
        return [_value_to_json(item, redacted=False, depth=depth + 1, seen=seen) for item in value]
    if isinstance(value, dict):
        output: dict[str, JSONValue] = {}
        for key, item in value.items():
            if not isinstance(key, str):
                raise SerializationError("JSON object keys must be strings")
            if key == _RESERVED_KEY:
                raise SerializationError(f"{_RESERVED_KEY!r} is reserved by origpy")
            output[key] = _value_to_json(item, redacted=False, depth=depth + 1, seen=seen)
        return output
    return ensure_json_value(value)


def _value_from_json(value: JSONValue, *, depth: int = 0) -> Any:
    if depth > MAX_DEPTH:
        raise SerializationError("value is too deeply nested")
    if isinstance(value, list):
        return [_value_from_json(item, depth=depth + 1) for item in value]
    if isinstance(value, dict):
        for key in value:
            if not isinstance(key, str):
                raise SerializationError("JSON object keys must be strings")
        if _RESERVED_KEY not in value:
            return {key: _value_from_json(item, depth=depth + 1) for key, item in value.items()}
        marker = value[_RESERVED_KEY]
        if marker != _TRACK_MARKER:
            raise SerializationError("unknown origpy value marker")
        required = {_RESERVED_KEY, "version", "value", "origin"}
        if set(value) != required:
            raise SerializationError("malformed nested Track value")
        if value["version"] != FORMAT_VERSION:
            raise SerializationError("unsupported nested Track version")
        from .core import Track

        return Track(
            _value_from_json(value["value"], depth=depth + 1),
            origin_from_dict(value["origin"], depth=depth + 1),
        )
    ensure_json_value(value)
    return value


def track_to_dict(track: "Track[Any]") -> dict[str, Any]:
    """Serialize a Track to an explicit JSON-compatible object."""

    from .core import Track

    if not isinstance(track, Track):
        raise TypeError("track must be a Track")
    return {
        "__origpy_type__": _TRACK_MARKER,
        "version": FORMAT_VERSION,
        "value": _value_to_json(
            track.value,
            redacted=track.origin.redacted or track.origin.sensitive,
            depth=0,
            seen=set(),
        ),
        "origin": origin_to_dict(track.origin),
    }


def track_from_dict(data: Mapping[str, Any]) -> "Track[Any]":
    """Deserialize a Track from the format produced by track_to_dict."""

    from .core import Track

    if not isinstance(data, Mapping):
        raise SerializationError("Track payload must be an object")
    if data.get("__origpy_type__") != _TRACK_MARKER:
        raise SerializationError("payload is not an origpy Track")
    if data.get("version") != FORMAT_VERSION:
        raise SerializationError("unsupported origpy format version")
    if set(data) != {"__origpy_type__", "version", "value", "origin"}:
        raise SerializationError("malformed Track payload")
    return Track(_value_from_json(data["value"]), origin_from_dict(data["origin"]))


def to_dict(item: Any) -> dict[str, Any]:
    """Serialize a Track or Origin to an explicit dictionary."""

    from .core import Track
    from .origin import Origin

    if isinstance(item, Track):
        return track_to_dict(item)
    if isinstance(item, Origin):
        return {
            "__origpy_type__": _ORIGIN_MARKER,
            "version": FORMAT_VERSION,
            "origin": origin_to_dict(item),
        }
    raise TypeError("to_dict expects a Track or Origin")


def from_dict(data: Mapping[str, Any]) -> Any:
    """Deserialize a Track or Origin from an explicit dictionary."""

    if not isinstance(data, Mapping):
        raise SerializationError("payload must be an object")
    marker = data.get("__origpy_type__")
    if marker == _TRACK_MARKER:
        return track_from_dict(data)
    if marker == _ORIGIN_MARKER:
        if set(data) != {"__origpy_type__", "version", "origin"}:
            raise SerializationError("malformed Origin payload")
        if data.get("version") != FORMAT_VERSION:
            raise SerializationError("unsupported origpy format version")
        return origin_from_dict(data["origin"])
    raise SerializationError("unknown origpy payload type")


def to_json(item: Any, *, indent: int | None = None) -> str:
    """Serialize a Track or Origin to JSON."""

    return stable_json_dumps(to_dict(item), indent=indent)


def from_json(text: str) -> Any:
    """Deserialize a Track or Origin from JSON without executing code."""

    data = _loads_json_raw(text)
    return from_dict(data)
