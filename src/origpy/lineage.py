"""Human-readable lineage rendering."""

from __future__ import annotations

from .origin import Origin


def describe_origin(origin: Origin, *, max_depth: int = 16) -> str:
    """Return a compact tree describing an origin and its parents."""

    if not isinstance(origin, Origin):
        raise TypeError("origin must be an Origin")
    if max_depth < 0:
        raise ValueError("max_depth must be non-negative")

    lines: list[str] = []

    def source_label(item: Origin, *, hidden: bool) -> str:
        if hidden and item.source:
            return "<redacted>"
        return item.source or "<unknown>"

    def walk(item: Origin, depth: int, seen: set[int], *, inherited_hidden: bool = False) -> None:
        indent = "  " * depth
        if id(item) in seen:
            lines.append(f"{indent}- {item.source_type}: [cycle]")
            return
        if depth > max_depth:
            lines.append(f"{indent}- ... [max depth reached]")
            return

        seen.add(id(item))
        hidden = inherited_hidden or item.redacted or item.sensitive
        details = [f"{item.source_type}:{source_label(item, hidden=hidden)}"]
        if item.label and not hidden:
            details.append(f"label={item.label}")
        if item.tags and not hidden:
            details.append(f"tags={','.join(item.tags)}")
        if item.fingerprint and not hidden:
            details.append(f"fp={item.fingerprint[:19]}...")
        if hidden and item.redacted:
            details.append("redacted")
        elif hidden:
            details.append("sensitive")
        lines.append(f"{indent}- {' '.join(details)}")
        for parent in item.parents:
            walk(parent, depth + 1, seen, inherited_hidden=hidden)
        seen.remove(id(item))

    walk(origin, 0, set())
    return "\n".join(lines)
