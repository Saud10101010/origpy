"""Use @traced around ordinary business logic."""

from __future__ import annotations

from origpy import Track, track, traced


@traced(label="invoice total")
def calculate_invoice(subtotal_cents: int, tax_rate: float, discount_cents: int = 0) -> dict[str, int]:
    taxable = max(subtotal_cents - discount_cents, 0)
    tax_cents = round(taxable * tax_rate)
    return {
        "subtotal_cents": subtotal_cents,
        "discount_cents": discount_cents,
        "tax_cents": tax_cents,
        "total_cents": taxable + tax_cents,
    }


def build_invoice() -> Track[dict[str, int]]:
    subtotal = track(12_000, source_type="cart", source="cart:8421")
    discount = track(1_500, source_type="promotion", source="spring-credit")
    return calculate_invoice(subtotal, 0.0825, discount_cents=discount)


def main() -> None:
    invoice = build_invoice()
    print(invoice.value)
    print(invoice.lineage())


if __name__ == "__main__":
    main()
