"""Tracing decorator for origin-aware functions."""

from __future__ import annotations

from functools import wraps
from typing import Callable, Iterable, ParamSpec, TypeVar, overload

from .core import Track, _callable_name, collect_origins, untrack
from .origin import Origin
from .serialization import fingerprint_value

P = ParamSpec("P")
R = TypeVar("R")


@overload
def traced(fn: Callable[P, R]) -> Callable[P, Track[R]]: ...


@overload
def traced(
    *,
    source_type: str = "function",
    source: str | None = None,
    tags: Iterable[str] = (),
    label: str | None = None,
    notes: str | None = None,
) -> Callable[[Callable[P, R]], Callable[P, Track[R]]]: ...


def traced(
    fn: Callable[P, R] | None = None,
    *,
    source_type: str = "function",
    source: str | None = None,
    tags: Iterable[str] = (),
    label: str | None = None,
    notes: str | None = None,
) -> Callable[P, Track[R]] | Callable[[Callable[P, R]], Callable[P, Track[R]]]:
    """Decorate a function so its result is returned as a Track.

    Tracked arguments are unwrapped before the wrapped function is called.
    Their origins become parents of the returned value.
    """

    tag_tuple = (tags,) if isinstance(tags, str) else tuple(tags)

    def decorate(func: Callable[P, R]) -> Callable[P, Track[R]]:
        if not callable(func):
            raise TypeError("traced can only decorate callables")

        @wraps(func)
        def wrapper(*args: P.args, **kwargs: P.kwargs) -> Track[R]:
            parents = collect_origins(args) + collect_origins(kwargs)
            raw_args = untrack(args)
            raw_kwargs = untrack(kwargs)
            result = func(*raw_args, **raw_kwargs)

            result_parents = list(parents)
            if isinstance(result, Track):
                result_parents.append(result.origin)
                raw_result = result.value
            else:
                raw_result = result

            sensitive = any(parent.sensitive or parent.redacted for parent in result_parents)
            origin = Origin(
                source_type=source_type,
                source=source or _callable_name(func),
                tags=tag_tuple,
                fingerprint=None if sensitive else fingerprint_value(raw_result),
                parents=result_parents,
                label=label,
                notes=notes,
                redacted=any(parent.redacted for parent in result_parents),
                sensitive=any(parent.sensitive for parent in result_parents),
            )
            return Track(raw_result, origin)

        return wrapper

    if fn is None:
        return decorate
    return decorate(fn)
