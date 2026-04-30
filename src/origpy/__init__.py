"""Origpy: small origin-aware value wrappers for Python."""

from importlib.metadata import PackageNotFoundError, version

from .core import Track, is_tracked, track, untrack
from .decorators import traced
from .io import from_env, read_json, read_text
from .origin import Origin
from .serialization import SerializationError, from_dict, from_json, to_dict, to_json

try:
    __version__ = version("origpy")
except PackageNotFoundError:  # pragma: no cover - useful from a source checkout
    __version__ = "0.1.2"

__all__ = [
    "Origin",
    "SerializationError",
    "Track",
    "__version__",
    "from_dict",
    "from_env",
    "from_json",
    "is_tracked",
    "read_json",
    "read_text",
    "to_dict",
    "to_json",
    "track",
    "traced",
    "untrack",
]
