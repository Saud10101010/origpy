import math
import unittest

from origpy import Origin, Track, from_dict, from_json, to_dict, to_json, track
from origpy.serialization import REDACTED_VALUE, SerializationError


class SerializationTests(unittest.TestCase):
    def test_track_round_trip(self) -> None:
        item = track({"answer": 42, "tags": ["a", "b"]}, source_type="example", source="demo")

        payload = to_json(item)
        loaded = from_json(payload)

        self.assertIsInstance(loaded, Track)
        self.assertEqual(loaded, item)

    def test_origin_round_trip(self) -> None:
        origin = Origin(source_type="manual", source="unit", tags=("x",))

        loaded = from_dict(to_dict(origin))

        self.assertEqual(loaded, origin)

    def test_redacted_serialization_hides_value(self) -> None:
        item = track("secret-password", source="secret-source", tags=("secret-tag",)).redact()

        payload = to_json(item)
        loaded = from_json(payload)

        self.assertNotIn("secret-password", payload)
        self.assertNotIn("secret-source", payload)
        self.assertNotIn("secret-tag", payload)
        self.assertEqual(loaded.value, REDACTED_VALUE)
        self.assertTrue(loaded.origin.redacted)

    def test_redacted_serialization_hides_parent_metadata(self) -> None:
        item = track("secret-token", source="secret-source", tags=("secret-tag",))
        redacted = item.map(lambda value: value, source="secret-transform").redact()

        payload = to_json(redacted)

        self.assertNotIn("secret-source", payload)
        self.assertNotIn("secret-transform", payload)
        self.assertNotIn("secret-tag", payload)

    def test_depth_limited_origin_serialization_is_sensitive(self) -> None:
        parent = Origin(source_type="file", source="settings.json")
        child = Origin(source_type="transform", source="normalize", parents=(parent,))

        data = child.to_dict(max_depth=0)

        self.assertTrue(data["parents"][0]["redacted"])
        self.assertTrue(data["parents"][0]["sensitive"])
        self.assertIsNone(data["parents"][0]["source"])

    def test_nested_track_serialization(self) -> None:
        inner = track(1, source_type="inner", source="value")
        outer = track({"inner": inner}, source_type="outer", source="container")

        loaded = from_json(to_json(outer))

        self.assertIsInstance(loaded.value["inner"], Track)
        self.assertEqual(loaded.value["inner"].value, 1)
        self.assertEqual(loaded.value["inner"].origin.source_type, "inner")

    def test_malformed_payload_is_rejected(self) -> None:
        with self.assertRaises(SerializationError):
            from_dict({})
        with self.assertRaises(SerializationError):
            from_dict({"__origpy_type__": "origpy.Track", "version": 1})
        with self.assertRaises(SerializationError):
            Origin.from_dict(
                {
                    "source_type": "manual",
                    "source": None,
                    "timestamp": "2026-04-29T00:00:00Z",
                    "tags": [],
                    "fingerprint": None,
                    "parents": [],
                    "label": None,
                    "notes": None,
                    "redacted": "false",
                    "sensitive": False,
                }
            )
        with self.assertRaises(SerializationError):
            from_json(
                '{"__origpy_type__":"origpy.Track","__origpy_type__":"origpy.Track",'
                '"version":1,"value":1,"origin":{}}'
            )

    def test_nested_reserved_key_is_rejected_on_deserialization(self) -> None:
        with self.assertRaises(SerializationError):
            from_dict(
                {
                    "__origpy_type__": "origpy.Track",
                    "version": 1,
                    "value": {"__origpy_type__": None},
                    "origin": {
                        "source_type": "manual",
                        "source": None,
                        "timestamp": "2026-04-30T00:00:00Z",
                        "tags": [],
                        "fingerprint": None,
                        "parents": [],
                        "label": None,
                        "notes": None,
                        "redacted": False,
                        "sensitive": False,
                    },
                }
            )

    def test_non_string_nested_key_is_rejected_on_deserialization(self) -> None:
        with self.assertRaises(SerializationError):
            from_dict(
                {
                    "__origpy_type__": "origpy.Track",
                    "version": 1,
                    "value": {1: "bad"},
                    "origin": {
                        "source_type": "manual",
                        "source": None,
                        "timestamp": "2026-04-30T00:00:00Z",
                        "tags": [],
                        "fingerprint": None,
                        "parents": [],
                        "label": None,
                        "notes": None,
                        "redacted": False,
                        "sensitive": False,
                    },
                }
            )

    def test_reserved_user_key_is_rejected(self) -> None:
        item = track({"__origpy_type__": "not allowed"})

        with self.assertRaises(SerializationError):
            to_json(item)

    def test_non_json_values_are_rejected_for_serialization(self) -> None:
        item = track({"bad": object()})

        with self.assertRaises(SerializationError):
            to_json(item)

    def test_non_finite_float_is_rejected_for_serialization(self) -> None:
        item = track(math.nan)

        with self.assertRaises(SerializationError):
            to_json(item)


if __name__ == "__main__":
    unittest.main()
