"""Offline regression for Rosalind's independent Bogong identity."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from cobble.instance_identity import PILOT_NAMES, load, provision, require_index
from cobble.local_search import build


class RosalindInstanceTests(unittest.TestCase):
    def test_own_identity_empty_private_store_and_index(self):
        self.assertIn("Rosalind", PILOT_NAMES)
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            rosalind = root / "rosalind"
            snug = root / "snug"
            first = provision(rosalind, "Rosalind")
            second = provision(snug, "Joe")
            self.assertEqual(load(rosalind), first)
            self.assertNotEqual(first["instance_id"], second["instance_id"])
            self.assertEqual(first["name"], "Rosalind")
            self.assertEqual(list(rosalind.iterdir()), [rosalind / "cobble-instance.json"])
            self.assertEqual(rosalind.stat().st_mode & 0o777, 0o700)
            self.assertEqual((rosalind / "cobble-instance.json").stat().st_mode & 0o777, 0o600)
            index = rosalind / "index" / "search.sqlite3"
            build(rosalind, index)
            require_index(rosalind, index)
            with self.assertRaises(PermissionError):
                require_index(rosalind, snug / "index" / "search.sqlite3")
            with self.assertRaises(FileExistsError):
                provision(rosalind, "Rosalind")


if __name__ == "__main__":
    unittest.main()
