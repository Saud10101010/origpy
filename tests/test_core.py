import copy
import unittest
from dataclasses import FrozenInstanceError

from origpy import Origin, Track, track, untrack
from origpy.lineage import describe_origin


class CoreTests(unittest.TestCase):
    def test_track_primitive_value(self) -> None:
        item = track(42, source_type="literal", source="unit", tags=("answer",))

        self.assertEqual(item.value, 42)
        self.assertEqual(item.origin.source_type, "literal")
        self.assertEqual(item.origin.source, "unit")
        self.assertIn("answer", item.origin.tags)
        self.assertTrue(item.origin.fingerprint.startswith("sha256:"))
        self.assertIn("42", repr(item))

    def test_track_dict_value(self) -> None:
        item = track({"name": "origpy", "enabled": True}, source_type="json", source="config")

        self.assertEqual(item.value["name"], "origpy")
        self.assertEqual(item.origin.source_type, "json")
        self.assertIsNotNone(item.origin.fingerprint)
        self.assertNotIn("origpy", repr(item))

    def test_origin_is_immutable(self) -> None:
        item = track("value")

        with self.assertRaises(FrozenInstanceError):
            item.origin.source_type = "other"  # type: ignore[misc]

    def test_map_preserves_parent_origin(self) -> None:
        item = track(2, source_type="input", source="test")
        mapped = item.map(lambda value: value * 3, source="triple", tags=("math",))

        self.assertEqual(mapped.value, 6)
        self.assertEqual(mapped.origin.source_type, "transform")
        self.assertEqual(mapped.origin.source, "triple")
        self.assertEqual(mapped.origin.parents, (item.origin,))
        self.assertIn("math", mapped.origin.tags)

    def test_combine_keeps_both_origins(self) -> None:
        left = track(2, source_type="input", source="left")
        right = track(5, source_type="input", source="right")

        combined = left.combine(right, lambda a, b: a + b, source="add")

        self.assertEqual(combined.value, 7)
        self.assertEqual(combined.origin.source_type, "combine")
        self.assertEqual(combined.origin.parents, (left.origin, right.origin))

    def test_combine_wraps_untracked_values(self) -> None:
        item = track(2, source_type="input")

        combined = item.combine(8, lambda a, b: a + b)

        self.assertEqual(combined.value, 10)
        self.assertEqual(len(combined.origin.parents), 2)
        self.assertEqual(combined.origin.parents[1].source_type, "literal")

    def test_tag_is_non_destructive(self) -> None:
        item = track("value", tags=("old",))
        tagged = item.tag("new", "old")

        self.assertEqual(item.origin.tags, ("old",))
        self.assertEqual(tagged.origin.tags, ("old", "new"))
        self.assertEqual(tagged.value, item.value)

    def test_string_tag_is_not_split_into_characters(self) -> None:
        item = track("value", tags="config")
        mapped = item.map(str.upper, tags="upper")

        self.assertEqual(item.origin.tags, ("config",))
        self.assertEqual(mapped.origin.tags, ("upper",))

    def test_redact_hides_value_in_repr(self) -> None:
        item = track("super-secret-token", source="token", tags=("secret-tag-value",)).redact()

        self.assertTrue(item.origin.redacted)
        self.assertTrue(item.origin.sensitive)
        self.assertNotIn("super-secret-token", repr(item))
        self.assertNotIn("token", repr(item))
        self.assertNotIn("secret-tag-value", repr(item))
        self.assertNotIn("secret-tag-value", item.lineage())

    def test_redact_scrubs_parent_lineage(self) -> None:
        item = track("token-value", source="secret-source", tags=("secret-tag",))
        mapped = item.map(lambda value: value.upper(), source="secret-transform")
        redacted = mapped.redact()

        lineage = redacted.lineage()

        self.assertNotIn("secret-source", lineage)
        self.assertNotIn("secret-transform", lineage)
        self.assertNotIn("secret-tag", lineage)
        self.assertTrue(all(parent.redacted for parent in redacted.origin.parents))

    def test_lineage_is_human_readable(self) -> None:
        item = track(3, source_type="input", source="number")
        mapped = item.map(lambda value: value + 1, source="increment")

        lineage = mapped.lineage()

        self.assertIn("transform:increment", lineage)
        self.assertIn("input:number", lineage)

    def test_lineage_handles_cycles(self) -> None:
        origin = Origin(source_type="manual", source="cycle")
        object.__setattr__(origin, "parents", (origin,))

        lineage = describe_origin(origin)

        self.assertIn("[cycle]", lineage)

    def test_invalid_inputs_are_rejected(self) -> None:
        with self.assertRaises(ValueError):
            Origin(source_type="")
        with self.assertRaises(TypeError):
            Track("value", origin="not-origin")  # type: ignore[arg-type]
        with self.assertRaises(TypeError):
            track("value", tags=(object(),))  # type: ignore[arg-type]

    def test_untrack_rejects_cyclic_containers(self) -> None:
        items: list[object] = []
        items.append(items)

        with self.assertRaises(ValueError):
            untrack(items)

    def test_copying_behavior(self) -> None:
        item = track({"items": [1, 2]})

        self.assertIs(copy.copy(item), item)
        cloned = copy.deepcopy(item)

        self.assertEqual(cloned, item)
        self.assertIsNot(cloned.value, item.value)


if __name__ == "__main__":
    unittest.main()
