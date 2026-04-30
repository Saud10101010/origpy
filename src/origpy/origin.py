"""Immutable origin metadata."""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from datetime import UTC, datetime
import re
from typing import Any, Iterable

_MAX_TEXT = 2048
_MAX_TAGS = 64
_MAX_TAG_LENGTH = 128
_MAX_PARENTS = 32
_FINGERPRINT_RE = re.compile(r"^[A-Za-z0-9_.:+/-]{1,160}$")


def utc_now() -> str:
    """Return an ISO-8601 UTC timestamp with second precision."""

    return datetime.now(UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _clean_optional_text(value: str | None, name: str) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str):
        raise TypeError(f"{name} must be a string or None")
    if "\x00" in value:
        raise ValueError(f"{name} must not contain NUL bytes")
    if len(value) > _MAX_TEXT:
        raise ValueError(f"{name} is too long")
    return value


def _clean_required_text(value: str, name: str) -> str:
    if not isinstance(value, str):
        raise TypeError(f"{name} must be a string")
    if not value:
        raise ValueError(f"{name} must not be empty")
    if "\x00" in value:
        raise ValueError(f"{name} must not contain NUL bytes")
    if len(value) > _MAX_TEXT:
        raise ValueError(f"{name} is too long")
    return value


def _clean_tags(tags: Iterable[str]) -> tuple[str, ...]:
    if isinstance(tags, str):
        tags = (tags,)
    try:
        raw_tags = tuple(tags)
    except TypeError as exc:
        raise TypeError("tags must be an iterable of strings") from exc

    if len(raw_tags) > _MAX_TAGS:
        raise ValueError(f"at most {_MAX_TAGS} tags are allowed")

    cleaned: list[str] = []
    seen: set[str] = set()
    for tag in raw_tags:
        if not isinstance(tag, str):
            raise TypeError("tags must contain only strings")
        tag = tag.strip()
        if not tag:
            raise ValueError("tags must not be empty")
        if "\x00" in tag:
            raise ValueError("tags must not contain NUL bytes")
        if len(tag) > _MAX_TAG_LENGTH:
            raise ValueError("tag is too long")
        if tag not in seen:
            cleaned.append(tag)
            seen.add(tag)
    return tuple(cleaned)


def _clean_parents(parents: Iterable["Origin"]) -> tuple["Origin", ...]:
    try:
        raw_parents = tuple(parents)
    except TypeError as exc:
        raise TypeError("parents must be an iterable of Origin objects") from exc

    if len(raw_parents) > _MAX_PARENTS:
        raise ValueError(f"at most {_MAX_PARENTS} parent origins are allowed")
    if not all(isinstance(parent, Origin) for parent in raw_parents):
        raise TypeError("parents must contain only Origin objects")

    # Keep order stable while removing repeated object references.
    cleaned: list[Origin] = []
    seen_ids: set[int] = set()
    for parent in raw_parents:
        parent_id = id(parent)
        if parent_id not in seen_ids:
            cleaned.append(parent)
            seen_ids.add(parent_id)
    return tuple(cleaned)


@dataclass(frozen=True, slots=True, eq=False, repr=False)
class Origin:
    """An immutable record describing where a value came from.

    Parents hold prior origins, not prior values. This keeps lineage useful
    without accidentally retaining large or sensitive payloads in metadata.
    """

    source_type: str = "manual"
    source: str | None = None
    timestamp: str = field(default_factory=utc_now)
    tags: tuple[str, ...] = field(default_factory=tuple)
    fingerprint: str | None = None
    parents: tuple["Origin", ...] = field(default_factory=tuple)
    label: str | None = None
    notes: str | None = None
    redacted: bool = False
    sensitive: bool = False

    def __post_init__(self) -> None:
        object.__setattr__(self, "source_type", _clean_required_text(self.source_type, "source_type"))
        object.__setattr__(self, "source", _clean_optional_text(self.source, "source"))
        object.__setattr__(self, "timestamp", _clean_required_text(self.timestamp, "timestamp"))
        object.__setattr__(self, "tags", _clean_tags(self.tags))
        object.__setattr__(self, "label", _clean_optional_text(self.label, "label"))
        object.__setattr__(self, "notes", _clean_optional_text(self.notes, "notes"))
        object.__setattr__(self, "parents", _clean_parents(self.parents))

        if not isinstance(self.redacted, bool):
            raise TypeError("redacted must be a bool")
        if not isinstance(self.sensitive, bool):
            raise TypeError("sensitive must be a bool")

        if self.fingerprint is not None:
            if not isinstance(self.fingerprint, str):
                raise TypeError("fingerprint must be a string or None")
            if not _FINGERPRINT_RE.match(self.fingerprint):
                raise ValueError("fingerprint contains unsupported characters")

        if self.redacted or self.sensitive:
            # Hashes of secrets are often still sensitive. Drop them at the
            # metadata boundary instead of trusting callers to remember.
            object.__setattr__(self, "fingerprint", None)

    def __repr__(self) -> str:
        hide = self.redacted or self.sensitive
        source = "<redacted>" if hide and self.source else self.source
        tags = self.tags
        if hide:
            tags = ("redacted",) if self.redacted else ("sensitive",)
        bits = [f"source_type={self.source_type!r}"]
        if source is not None:
            bits.append(f"source={source!r}")
        if tags:
            bits.append(f"tags={tags!r}")
        if self.redacted:
            bits.append("redacted=True")
        if self.sensitive:
            bits.append("sensitive=True")
        if self.parents:
            bits.append(f"parents={len(self.parents)}")
        return f"Origin({', '.join(bits)})"

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, Origin):
            return NotImplemented
        return self._key(set(), 0) == other._key(set(), 0)

    def __hash__(self) -> int:
        return hash(self._key(set(), 0))

    def _key(self, seen: set[int], depth: int) -> tuple[Any, ...]:
        origin_id = id(self)
        if origin_id in seen:
            return ("cycle", origin_id)
        if depth > 32:
            return ("max-depth",)
        seen.add(origin_id)
        try:
            return (
                self.source_type,
                self.source,
                self.timestamp,
                self.tags,
                self.fingerprint,
                tuple(parent._key(seen, depth + 1) for parent in self.parents),
                self.label,
                self.notes,
                self.redacted,
                self.sensitive,
            )
        finally:
            seen.remove(origin_id)

    def with_tags(self, *tags: str) -> "Origin":
        """Return a copy with additional tags appended in stable order."""

        return replace(self, tags=_clean_tags((*self.tags, *tags)))

    def child(
        self,
        *,
        source_type: str,
        source: str | None = None,
        tags: Iterable[str] = (),
        fingerprint: str | None = None,
        label: str | None = None,
        notes: str | None = None,
        redacted: bool | None = None,
        sensitive: bool | None = None,
        parents: Iterable["Origin"] | None = None,
    ) -> "Origin":
        """Create a child origin that points back to this origin."""

        parent_tuple = (self,) if parents is None else _clean_parents(parents)
        inherited_tags = (*self.tags, *_clean_tags(tags))
        return Origin(
            source_type=source_type,
            source=source,
            tags=inherited_tags,
            fingerprint=fingerprint,
            parents=parent_tuple,
            label=label,
            notes=notes,
            redacted=self.redacted if redacted is None else redacted,
            sensitive=self.sensitive if sensitive is None else sensitive,
        )

    def mark_redacted(self, *, label: str | None = None, notes: str | None = None) -> "Origin":
        """Return a scrubbed copy marked as redacted and sensitive."""

        return self._redacted_copy(label=label, notes=notes, seen=set())

    def _redacted_copy(
        self,
        *,
        label: str | None = None,
        notes: str | None = None,
        seen: set[int],
    ) -> "Origin":
        origin_id = id(self)
        if origin_id in seen:
            return Origin(
                source_type=self.source_type,
                source="<redacted>",
                tags=("redacted", "cycle"),
                redacted=True,
                sensitive=True,
            )

        seen.add(origin_id)
        try:
            parents = tuple(parent._redacted_copy(seen=seen) for parent in self.parents)
        finally:
            seen.remove(origin_id)

        return replace(
            self,
            source="<redacted>" if self.source is not None else None,
            tags=("redacted",),
            fingerprint=None,
            parents=parents,
            label=label,
            notes=notes,
            redacted=True,
            sensitive=True,
        )

    def to_dict(self, *, max_depth: int = 32) -> dict[str, Any]:
        """Serialize this origin to a JSON-compatible dictionary."""

        from .serialization import origin_to_dict

        return origin_to_dict(self, max_depth=max_depth)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Origin":
        """Build an origin from trusted JSON-compatible metadata."""

        from .serialization import origin_from_dict

        return origin_from_dict(data)
