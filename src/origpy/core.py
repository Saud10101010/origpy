"""Core tracked value API."""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from copy import deepcopy
from dataclasses import dataclass
from typing import Any, Callable, Generic, TypeVar

from .lineage import describe_origin
from .origin import Origin
from .serialization import fingerprint_value, preview_value

T = TypeVar("T")
U = TypeVar("U")
V = TypeVar("V")


def _callable_name(fn: Callable[..., Any]) -> str:
    module = getattr(fn, "__module__", None)
    qualname = getattr(fn, "__qualname__", None) or getattr(fn, "__name__", None)
    if module and qualname:
        return f"{module}.{qualname}"
    if qualname:
        return qualname
    return type(fn).__name__


def _merge_origins(origins: Iterable[Origin]) -> tuple[Origin, ...]:
    merged: list[Origin] = []
    seen_ids: set[int] = set()
    for origin in origins:
        if not isinstance(origin, Origin):
            raise TypeError("expected Origin while merging provenance")
        origin_id = id(origin)
        if origin_id not in seen_ids:
            merged.append(origin)
            seen_ids.add(origin_id)
    return tuple(merged)


def _coerce_tags(tags: Iterable[str] | str) -> tuple[str, ...]:
    if isinstance(tags, str):
        return (tags,)
    return tuple(tags)


def is_tracked(value: object) -> bool:
    """Return True if value is a Track."""

    return isinstance(value, Track)


def untrack(value: Any) -> Any:
    """Recursively unwrap Track objects inside common containers."""

    seen: set[int] = set()

    def walk(item: Any) -> Any:
        if isinstance(item, Track):
            return walk(item.value)
        if isinstance(item, list):
            item_id = id(item)
            if item_id in seen:
                raise ValueError("cannot untrack cyclic containers")
            seen.add(item_id)
            try:
                return [walk(child) for child in item]
            finally:
                seen.remove(item_id)
        if isinstance(item, tuple):
            return tuple(walk(child) for child in item)
        if isinstance(item, dict):
            item_id = id(item)
            if item_id in seen:
                raise ValueError("cannot untrack cyclic containers")
            seen.add(item_id)
            try:
                return {walk(key): walk(child) for key, child in item.items()}
            finally:
                seen.remove(item_id)
        if isinstance(item, set):
            item_id = id(item)
            if item_id in seen:
                raise ValueError("cannot untrack cyclic containers")
            seen.add(item_id)
            try:
                return {walk(child) for child in item}
            finally:
                seen.remove(item_id)
        return item

    return walk(value)


def collect_origins(value: Any, *, max_depth: int = 16) -> tuple[Origin, ...]:
    """Collect Track origins from a possibly nested value."""

    found: list[Origin] = []
    seen: set[int] = set()

    def walk(item: Any, depth: int) -> None:
        if depth > max_depth:
            return
        item_id = id(item)
        if item_id in seen:
            return
        if isinstance(item, (Track, Mapping, list, tuple, set, frozenset)):
            seen.add(item_id)
        if isinstance(item, Track):
            found.append(item.origin)
            walk(item.value, depth + 1)
        elif isinstance(item, Mapping):
            for key, child in item.items():
                walk(key, depth + 1)
                walk(child, depth + 1)
        elif isinstance(item, (list, tuple, set, frozenset)):
            for child in item:
                walk(child, depth + 1)

    walk(value, 0)
    return _merge_origins(found)


@dataclass(frozen=True, slots=True, repr=False)
class Track(Generic[T]):
    """A value plus immutable origin metadata."""

    value: T
    origin: Origin

    def __post_init__(self) -> None:
        if not isinstance(self.origin, Origin):
            raise TypeError("origin must be an Origin")

    def __repr__(self) -> str:
        redacted = self.origin.redacted or self.origin.sensitive
        return f"Track(value={preview_value(self.value, redacted=redacted)}, origin={self.origin!r})"

    __str__ = __repr__

    def __copy__(self) -> "Track[T]":
        return self

    def __deepcopy__(self, memo: dict[int, Any]) -> "Track[T]":
        return Track(deepcopy(self.value, memo), self.origin)

    def map(
        self,
        fn: Callable[[T], U],
        *,
        source_type: str = "transform",
        source: str | None = None,
        tags: Iterable[str] = (),
        label: str | None = None,
        notes: str | None = None,
    ) -> "Track[U]":
        """Apply fn to the raw value and preserve this value as a parent."""

        if not callable(fn):
            raise TypeError("fn must be callable")
        tag_tuple = _coerce_tags(tags)
        result = fn(self.value)
        parents = [self.origin]
        if isinstance(result, Track):
            parents.append(result.origin)
            raw_result = result.value
        else:
            raw_result = result
        sensitive = self.origin.sensitive or self.origin.redacted
        fingerprint = None if sensitive else fingerprint_value(raw_result)
        origin = Origin(
            source_type=source_type,
            source=source or _callable_name(fn),
            tags=tag_tuple,
            fingerprint=fingerprint,
            parents=_merge_origins(parents),
            label=label,
            notes=notes,
            redacted=self.origin.redacted,
            sensitive=self.origin.sensitive,
        )
        return Track(raw_result, origin)

    def combine(
        self,
        other: "Track[U] | U",
        fn: Callable[[T, U], V],
        *,
        source_type: str = "combine",
        source: str | None = None,
        tags: Iterable[str] = (),
        label: str | None = None,
        notes: str | None = None,
    ) -> "Track[V]":
        """Combine this value with another value while keeping both origins."""

        if not callable(fn):
            raise TypeError("fn must be callable")
        tag_tuple = _coerce_tags(tags)
        other_track = other if isinstance(other, Track) else track(other, source_type="literal")
        result = fn(self.value, other_track.value)
        parents = [self.origin, other_track.origin]
        if isinstance(result, Track):
            parents.append(result.origin)
            raw_result = result.value
        else:
            raw_result = result
        sensitive = (
            self.origin.sensitive
            or self.origin.redacted
            or other_track.origin.sensitive
            or other_track.origin.redacted
        )
        fingerprint = None if sensitive else fingerprint_value(raw_result)
        origin = Origin(
            source_type=source_type,
            source=source or _callable_name(fn),
            tags=tag_tuple,
            fingerprint=fingerprint,
            parents=_merge_origins(parents),
            label=label,
            notes=notes,
            redacted=self.origin.redacted or other_track.origin.redacted,
            sensitive=self.origin.sensitive or other_track.origin.sensitive,
        )
        return Track(raw_result, origin)

    def tag(self, *tags: str) -> "Track[T]":
        """Return a copy with extra origin tags."""

        return Track(self.value, self.origin.with_tags(*tags))

    def redact(self, *, label: str | None = None, notes: str | None = None) -> "Track[T]":
        """Return a copy whose repr and serialization hide sensitive content."""

        return Track(self.value, self.origin.mark_redacted(label=label, notes=notes))

    def lineage(self, *, max_depth: int = 16) -> str:
        """Return a human-readable lineage tree."""

        return describe_origin(self.origin, max_depth=max_depth)

    def to_dict(self) -> dict[str, Any]:
        """Serialize this tracked value to a JSON-compatible dictionary."""

        from .serialization import track_to_dict

        return track_to_dict(self)

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "Track[Any]":
        """Deserialize a Track from a dictionary produced by to_dict."""

        from .serialization import track_from_dict

        return track_from_dict(data)

    def to_json(self, *, indent: int | None = None) -> str:
        """Serialize this tracked value to JSON."""

        from .serialization import to_json

        return to_json(self, indent=indent)


def track(
    value: T,
    *,
    source_type: str = "manual",
    source: str | None = None,
    tags: Iterable[str] = (),
    label: str | None = None,
    notes: str | None = None,
    sensitive: bool = False,
    redacted: bool = False,
    fingerprint: str | None = None,
) -> Track[T]:
    """Wrap any Python value with origin metadata."""

    tag_tuple = _coerce_tags(tags)
    if isinstance(value, Track):
        if (
            source_type == "manual"
            and source is None
            and not tag_tuple
            and label is None
            and notes is None
            and not sensitive
            and not redacted
            and fingerprint is None
        ):
            return value
        inherited_sensitive = value.origin.sensitive or sensitive
        inherited_redacted = value.origin.redacted or redacted
        origin = Origin(
            source_type=source_type,
            source=source,
            tags=tag_tuple,
            fingerprint=None if (inherited_sensitive or inherited_redacted) else fingerprint_value(value.value),
            parents=(value.origin,),
            label=label,
            notes=notes,
            redacted=inherited_redacted,
            sensitive=inherited_sensitive,
        )
        return Track(value.value, origin)

    hide = sensitive or redacted
    origin = Origin(
        source_type=source_type,
        source=source,
        tags=tag_tuple,
        fingerprint=None if hide else (fingerprint or fingerprint_value(value)),
        label=label,
        notes=notes,
        redacted=redacted,
        sensitive=sensitive,
    )
    return Track(value, origin)
