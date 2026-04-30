import unittest

from origpy import Track, track, traced


class DecoratorTests(unittest.TestCase):
    def test_traced_unwraps_inputs_and_tracks_result(self) -> None:
        @traced
        def add(left: int, right: int) -> int:
            return left + right

        left = track(2, source_type="input", source="left")
        result = add(left, 3)

        self.assertIsInstance(result, Track)
        self.assertEqual(result.value, 5)
        self.assertEqual(result.origin.source_type, "function")
        self.assertEqual(result.origin.parents, (left.origin,))
        self.assertIn("add", result.origin.source)

    def test_traced_collects_nested_origins(self) -> None:
        @traced(label="nested")
        def read_payload(payload: dict[str, int]) -> int:
            return payload["count"] + 1

        count = track(4, source_type="json", source="payload")
        result = read_payload({"count": count})

        self.assertEqual(result.value, 5)
        self.assertEqual(result.origin.parents, (count.origin,))
        self.assertEqual(result.origin.label, "nested")

    def test_traced_preserves_returned_track_origin(self) -> None:
        returned = track(10, source_type="inner", source="return")

        @traced(tags=("outer",))
        def make_value() -> Track[int]:
            return returned

        result = make_value()

        self.assertEqual(result.value, 10)
        self.assertEqual(result.origin.parents, (returned.origin,))
        self.assertIn("outer", result.origin.tags)

    def test_traced_propagates_sensitive_flags(self) -> None:
        @traced
        def length(value: str) -> int:
            return len(value)

        secret = track("secret-token", sensitive=True, redacted=True)
        result = length(secret)

        self.assertEqual(result.value, 12)
        self.assertTrue(result.origin.sensitive)
        self.assertTrue(result.origin.redacted)
        self.assertIsNone(result.origin.fingerprint)

    def test_traced_rejects_cyclic_arguments_before_calling_function(self) -> None:
        called = False

        @traced
        def identity(value: list[object]) -> list[object]:
            nonlocal called
            called = True
            return value

        value: list[object] = []
        value.append(value)

        with self.assertRaises(ValueError):
            identity(value)
        self.assertFalse(called)


if __name__ == "__main__":
    unittest.main()
