"""Track a runtime config assembled from a file and environment variables."""

from __future__ import annotations

import json
import tempfile
from pathlib import Path

from origpy import from_env, read_json


CONFIG_FILE = {
    "service": {
        "name": "billing-api",
        "endpoint": "https://billing.internal.example",
        "region": "us-east-1",
        "timeout_seconds": 5,
    }
}


def write_example_config(config_dir: Path) -> Path:
    path = config_dir / "service.json"
    path.write_text(json.dumps(CONFIG_FILE, indent=2), encoding="utf-8")
    return path


def build_config(config_dir: Path) -> dict[str, object]:
    """Build a config and keep the file/env provenance attached."""

    config_path = write_example_config(config_dir)
    base = read_json("service.json", base_dir=config_dir)

    service_name = base.map(lambda data: data["service"]["name"], source="service.name")
    endpoint = base.map(lambda data: data["service"]["endpoint"], source="service.endpoint")
    region = base.map(lambda data: data["service"]["region"], source="service.region")

    timeout = from_env(
        "ORIGPY_EXAMPLE_TIMEOUT",
        default=base.value["service"]["timeout_seconds"],
        sensitive=False,
        redacted=False,
    ).tag("override")

    public_config = service_name.combine(
        endpoint,
        lambda name, url: {"service": name, "endpoint": url},
        source="service identity",
    ).combine(
        region,
        lambda current, value: {**current, "region": value},
        source="service region",
    ).combine(
        timeout,
        lambda current, value: {**current, "timeout_seconds": int(value)},
        source="timeout override",
    )

    token = from_env("ORIGPY_EXAMPLE_API_TOKEN", default="<not-set>").tag("credential")
    runtime_config = public_config.combine(
        token,
        lambda current, value: {**current, "api_token": value},
        source="attach credential",
    ).redact(label="runtime config")

    return {
        "base": base,
        "config_path": config_path,
        "public_config": public_config,
        "runtime_config": runtime_config,
        "token": token,
    }


def main() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        example = build_config(Path(tmp))
        public_config = example["public_config"]
        runtime_config = example["runtime_config"]

        print(public_config.value)
        print()
        print(public_config.lineage())
        print()
        print(runtime_config)


if __name__ == "__main__":
    main()
