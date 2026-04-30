"""Normalize a JSON-like API response while keeping its origin visible."""

from __future__ import annotations

from origpy import Track, track


RAW_ORDER = {
    "id": "ord_1001",
    "customer": {"email": "buyer@example.com"},
    "amount": "42.50",
    "currency": "usd",
    "status": "PAID",
}


def normalize_order(payload: dict[str, object]) -> dict[str, object]:
    return {
        "order_id": payload["id"],
        "amount_cents": int(float(str(payload["amount"])) * 100),
        "currency": str(payload["currency"]).upper(),
        "paid": payload["status"] == "PAID",
    }


def build_order_summary() -> Track[str]:
    response = track(RAW_ORDER, source_type="api", source="GET /v1/orders/ord_1001", tags=("orders",))
    normalized = response.map(normalize_order, source="normalize_order")

    amount = normalized.map(lambda order: order["amount_cents"], source="amount_cents")
    currency = normalized.map(lambda order: order["currency"], source="currency")

    return amount.combine(
        currency,
        lambda cents, code: f"{code} {cents / 100:.2f}",
        source="format_order_total",
    )


def main() -> None:
    summary = build_order_summary()
    print(summary.value)
    print(summary.lineage())


if __name__ == "__main__":
    main()
