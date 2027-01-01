import tempfile
import unittest

from room import pave, render


class GitRoomTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.room = pave(temp.name)
        self.base = self.room.head()

    def offer(self, text):
        return self.room.act(dict(action="offer", base=self.base,
                                  path="results.md", text=text, note="Trial"))

    def decide(self, oid, action, version):
        self.room.act(dict(oid=oid, action=action, version=str(version), note="Evidence"))

    def test_review_and_conflict(self):
        a, b = self.offer("First"), self.offer("Second")
        self.assertEqual(self.room.head(), self.base)
        with self.assertRaises(ValueError):
            self.decide(a, "accept", 1)
        for oid in (a, b):
            self.decide(oid, "approve", 1)
        self.decide(a, "accept", 2)
        with self.assertRaises(ValueError):
            self.decide(b, "accept", 2)
        self.assertEqual(self.room.head(), a)
        self.assertEqual(self.room.files(a)["results.md"], "First\n")
        self.room.git("fsck")

    def test_deferral_and_finality(self):
        oid = self.offer("<script>test</script>")
        self.decide(oid, "defer", 1)
        with self.assertRaises(ValueError):
            self.decide(oid, "approve", 1)
        self.decide(oid, "decline", 2)
        with self.assertRaises(ValueError):
            self.decide(oid, "approve", 3)
        page = render(self.room, "fixture")
        self.assertIn(b"Not yet", page)
        self.assertIn(b"Declined", page)
        self.assertNotIn(b"<script>", page)
        self.assertEqual(self.room.head(), self.base)


if __name__ == "__main__":
    unittest.main()
