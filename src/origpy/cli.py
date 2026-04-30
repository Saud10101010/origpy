"""Command line helpers for inspecting Origpy JSON blobs."""

from __future__ import annotations

import argparse
from pathlib import Path
import sys
from typing import Sequence

from .core import Track
from .io import MAX_READ_BYTES
from .origin import Origin
from .serialization import SerializationError, from_json


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="origpy", description="Inspect Origpy JSON metadata.")
    subcommands = parser.add_subparsers(dest="command", required=True)

    inspect = subcommands.add_parser("inspect", help="Inspect a serialized Track or Origin JSON file.")
    inspect.add_argument("path", type=Path)
    inspect.add_argument("--max-depth", type=int, default=16)
    inspect.add_argument("--max-bytes", type=int, default=MAX_READ_BYTES)
    return parser


def _read_bounded(path: Path, *, max_bytes: int) -> str:
    if max_bytes <= 0:
        raise ValueError("max_bytes must be positive")
    if max_bytes > MAX_READ_BYTES:
        raise ValueError(f"max_bytes cannot exceed {MAX_READ_BYTES}")
    if not path.is_file():
        raise FileNotFoundError(str(path))
    if path.stat().st_size > max_bytes:
        raise ValueError("file is larger than max_bytes")
    return path.read_text(encoding="utf-8")


def main(argv: Sequence[str] | None = None) -> int:
    """Run the origpy CLI."""

    parser = _build_parser()
    args = parser.parse_args(argv)

    if args.command == "inspect":
        try:
            payload = _read_bounded(args.path, max_bytes=args.max_bytes)
            item = from_json(payload)
        except (OSError, SerializationError, TypeError, ValueError) as exc:
            print(f"origpy: {exc}", file=sys.stderr)
            return 2

        print(repr(item))
        if isinstance(item, Track):
            print(item.lineage(max_depth=args.max_depth))
        elif isinstance(item, Origin):
            from .lineage import describe_origin

            print(describe_origin(item, max_depth=args.max_depth))
        return 0

    parser.error("unknown command")
    return 2


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
