"""Write a tracked blob and inspect it with the Origpy CLI."""

from __future__ import annotations

import tempfile
from pathlib import Path

from origpy import to_json, track
from origpy.cli import main as cli_main


def write_tracked_blob(path: Path) -> Path:
    item = track(
        {"service": "payments", "credential": "<not-set>"},
        source_type="env",
        source="PAYMENT_API_TOKEN",
    ).redact(label="cli inspection")
    path.write_text(to_json(item, indent=2), encoding="utf-8")
    return path


def main() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        path = write_tracked_blob(Path(tmp) / "tracked.json")
        cli_main(["inspect", str(path)])


if __name__ == "__main__":
    main()
