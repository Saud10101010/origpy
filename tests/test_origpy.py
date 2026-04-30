import unittest

import origpy


class ImportTests(unittest.TestCase):
    def test_public_imports(self) -> None:
        self.assertTrue(hasattr(origpy, "Origin"))
        self.assertTrue(hasattr(origpy, "SerializationError"))
        self.assertTrue(hasattr(origpy, "Track"))
        self.assertTrue(hasattr(origpy, "track"))
        self.assertFalse(hasattr(origpy, "OriginValue"))


if __name__ == "__main__":
    unittest.main()
