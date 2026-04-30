import contextlib
import io
import tempfile
import unittest
from pathlib import Path

from origpy import to_json, track
from origpy.cli import main


class CLITests(unittest.TestCase):
    def test_inspect_prints_secret_safe_output(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "track.json"
            path.write_text(to_json(track("secret-token", source="secret-source").redact()), encoding="utf-8")

            stdout = io.StringIO()
            with contextlib.redirect_stdout(stdout):
                code = main(["inspect", str(path)])

            output = stdout.getvalue()
            self.assertEqual(code, 0)
            self.assertIn("Track(", output)
            self.assertNotIn("secret-token", output)
            self.assertNotIn("secret-source", output)

    def test_inspect_rejects_oversized_file(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "track.json"
            path.write_text("{}", encoding="utf-8")

            stderr = io.StringIO()
            with contextlib.redirect_stderr(stderr):
                code = main(["inspect", str(path), "--max-bytes", "1"])

            self.assertEqual(code, 2)
            self.assertIn("larger than max_bytes", stderr.getvalue())


if __name__ == "__main__":
    unittest.main()
