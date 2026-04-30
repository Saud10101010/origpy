import os
import tempfile
import unittest
from pathlib import Path

from origpy import from_env, read_json, read_text, to_json
from origpy.serialization import SerializationError


class IOTests(unittest.TestCase):
    def test_read_text_tracks_file_origin(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "hello.txt"
            path.write_text("hello", encoding="utf-8")

            item = read_text(path, base_dir=tmp)

            self.assertEqual(item.value, "hello")
            self.assertEqual(item.origin.source_type, "file")
            self.assertTrue(item.origin.source.endswith("hello.txt"))
            self.assertTrue(item.origin.fingerprint.startswith("sha256:"))

    def test_read_text_resolves_relative_paths_from_base_dir(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "hello.txt"
            path.write_text("hello", encoding="utf-8")

            item = read_text("hello.txt", base_dir=tmp)

            self.assertEqual(item.value, "hello")
            self.assertEqual(Path(item.origin.source), path.resolve())

    def test_read_json_tracks_json_origin(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "config.json"
            path.write_text('{"enabled": true, "count": 2}', encoding="utf-8")

            item = read_json(path, base_dir=tmp)

            self.assertEqual(item.value, {"enabled": True, "count": 2})
            self.assertEqual(item.origin.source_type, "json")

    def test_read_json_rejects_non_finite_constants(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "bad.json"
            path.write_text('{"bad": NaN}', encoding="utf-8")

            with self.assertRaises(SerializationError):
                read_json(path, base_dir=tmp)

    def test_read_json_rejects_duplicate_keys(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "bad.json"
            path.write_text('{"key": 1, "key": 2}', encoding="utf-8")

            with self.assertRaises(SerializationError):
                read_json(path, base_dir=tmp)

    def test_read_text_rejects_paths_outside_base_dir(self) -> None:
        with tempfile.TemporaryDirectory() as base, tempfile.TemporaryDirectory() as outside:
            path = Path(outside) / "secret.txt"
            path.write_text("secret", encoding="utf-8")

            with self.assertRaises(ValueError):
                read_text(path, base_dir=base)

    def test_read_text_honors_max_bytes(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "large.txt"
            path.write_text("abcdef", encoding="utf-8")

            with self.assertRaises(ValueError):
                read_text(path, max_bytes=3, base_dir=tmp)

    def test_from_env_is_redacted_by_default(self) -> None:
        key = "ORIGPY_TEST_SECRET"
        os.environ[key] = "very-secret-value"
        try:
            item = from_env(key)
        finally:
            del os.environ[key]

        self.assertEqual(item.value, "very-secret-value")
        self.assertTrue(item.origin.sensitive)
        self.assertTrue(item.origin.redacted)
        self.assertNotIn("very-secret-value", repr(item))
        self.assertNotIn(key, repr(item))
        self.assertNotIn("very-secret-value", to_json(item))

    def test_from_env_default(self) -> None:
        item = from_env("ORIGPY_TEST_MISSING", default="fallback")

        self.assertEqual(item.value, "fallback")
        self.assertIn("default", item.origin.tags)


if __name__ == "__main__":
    unittest.main()
