import unittest
from threading import Lock
from types import SimpleNamespace

from cobble.snug_live import LiveChatService


class HistoryTests(unittest.TestCase):
    def page(self, n, before=None):
        records = [dict(turn_id=str(i), provider="operator", status="posted",
                        speaker="Guest" if i == 0 else "Joe") for i in range(n)]
        service = SimpleNamespace(_lock=Lock(), _turns=lambda: records, operator_name="Joe",
                                  _adapters={}, _inflight=False)
        return LiveChatService.session(service, before=before)

    def test_real_agenda_survives_paging(self):
        recent = self.page(121)
        self.assertEqual(recent["agenda_id"], "1")
        self.assertTrue(recent["has_earlier"])
        older = self.page(122, recent["turns"][0]["turn_id"])
        self.assertFalse(older["has_earlier"])
        self.assertEqual([int(t["turn_id"]) for t in older["turns"] + recent["turns"]],
                         list(range(121)))

    def test_boundary_and_missing_cursor(self):
        self.assertIsNone(self.page(0)["agenda_id"])
        self.assertFalse(self.page(100)["has_earlier"])
        self.assertTrue(self.page(101)["has_earlier"])
        with self.assertRaises(ValueError):
            self.page(121, "unknown")
