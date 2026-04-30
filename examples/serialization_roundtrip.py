"""Serialize tracked data safely and load it back."""

from __future__ import annotations

from origpy import Track, from_json, to_json, track


def build_payload() -> tuple[str, Track[dict[str, object]], str]:
    report = track(
        {"job": "daily-settlement", "records": 128, "ok": True},
        source_type="job",
        source="settlement:daily",
        tags=("report",),
    )
    payload = to_json(report, indent=2)
    loaded = from_json(payload)

    credential = track("<not-set>", source_type="env", source="PAYMENT_API_TOKEN").redact()
    redacted_payload = to_json(credential)

    return payload, loaded, redacted_payload


def main() -> None:
    payload, loaded, redacted_payload = build_payload()
    print(payload)
    print()
    print(loaded.lineage())
    print()
    print(redacted_payload)


if __name__ == "__main__":
    main()
