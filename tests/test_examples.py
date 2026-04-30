import contextlib
import io
import os
import tempfile
import unittest
from pathlib import Path

from origpy import Track, from_json

from examples.api_response_cleanup import build_order_summary
from examples.cli_inspection import write_tracked_blob
from examples.config_provenance import build_config
from examples.serialization_roundtrip import build_payload
from examples.traced_logic import build_invoice
from origpy.cli import main as cli_main


class ExampleTests(unittest.TestCase):
    def test_config_provenance_example(self) -> None:
        old_timeout = os.environ.get("ORIGPY_EXAMPLE_TIMEOUT")
        os.environ["ORIGPY_EXAMPLE_TIMEOUT"] = "12"
        try:
            with tempfile.TemporaryDirectory() as tmp:
                example = build_config(Path(tmp))
        finally:
            if old_timeout is None:
                os.environ.pop("ORIGPY_EXAMPLE_TIMEOUT", None)
            else:
                os.environ["ORIGPY_EXAMPLE_TIMEOUT"] = old_timeout

        public_config = example["public_config"]
        runtime_config = example["runtime_config"]

        self.assertEqual(public_config.value["timeout_seconds"], 12)
        self.assertIn("timeout override", public_config.lineage())
        self.assertTrue(runtime_config.origin.redacted)
        self.assertNotIn("PAYMENT_API_TOKEN", repr(runtime_config))
        self.assertNotIn("PAYMENT_API_TOKEN", runtime_config.lineage())

    def test_api_response_cleanup_example(self) -> None:
        summary = build_order_summary()

        self.assertEqual(summary.value, "USD 42.50")
        self.assertIn("GET /v1/orders/ord_1001", summary.lineage())
        self.assertIn("format_order_total", summary.lineage())

    def test_traced_logic_example(self) -> None:
        invoice = build_invoice()

        self.assertEqual(invoice.value["subtotal_cents"], 12_000)
        self.assertEqual(invoice.value["discount_cents"], 1_500)
        self.assertEqual(invoice.value["total_cents"], 11_366)
        self.assertIn("invoice total", invoice.lineage())
        self.assertEqual(len(invoice.origin.parents), 2)

    def test_serialization_roundtrip_example(self) -> None:
        payload, loaded, redacted_payload = build_payload()

        self.assertIsInstance(loaded, Track)
        self.assertIn("daily-settlement", payload)
        self.assertEqual(loaded.value["records"], 128)
        self.assertIn("settlement:daily", loaded.lineage())
        self.assertNotIn("PAYMENT_API_TOKEN", redacted_payload)
        self.assertTrue(from_json(redacted_payload).origin.redacted)

    def test_cli_inspection_example(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = write_tracked_blob(Path(tmp) / "tracked.json")
            stdout = io.StringIO()
            with contextlib.redirect_stdout(stdout):
                code = cli_main(["inspect", str(path)])

        output = stdout.getvalue()
        self.assertEqual(code, 0)
        self.assertIn("Track(", output)
        self.assertNotIn("PAYMENT_API_TOKEN", output)
        self.assertNotIn("<not-set>", output)


if __name__ == "__main__":
    unittest.main()
