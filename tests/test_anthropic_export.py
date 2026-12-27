"""Synthetic-only tests for the Claude export importer. No real export is used."""
import json
import stat
import tempfile
import unittest
from pathlib import Path
from zipfile import ZipFile

from cobble.anthropic_export import import_export, read_export, record_text
from cobble.local_search import build, search, show

CONV_ID = "11111111-2222-3333-4444-555555555555"
PROJ_ID = "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee"


def conversation(name="Basketweave paving", extra=""):
    return {
        "uuid": CONV_ID, "name": name, "summary": "model-written summary",
        "created_at": "2026-12-20T00:00:00Z", "updated_at": "2026-12-27T00:00:00Z",
        "account": {"uuid": "acct"},
        "chat_messages": [
            {"uuid": "m1", "sender": "human", "text": "How do setts make a pattern?" + extra,
             "content": [{"type": "text", "text": "How do setts make a pattern?" + extra}],
             "attachments": [], "files": [], "parent_message_uuid": "root",
             "created_at": "2026-12-27T00:00:00Z", "updated_at": "2026-12-27T00:00:00Z"},
            {"uuid": "m2", "sender": "assistant", "text": "",
             "content": [{"type": "thinking", "thinking": "secret-reasoning-zebra"},
                         {"type": "tool_use", "name": "search", "input": {"q": "tool-input-yak"}},
                         {"type": "tool_result", "content": [{"text": "tool-output-gnu"}]},
                         {"type": "injected_prompt_block", "prompt": "injected-okapi"},
                         {"type": "text", "text": "Lay pairs at right angles: basketweave."}],
             "attachments": [], "files": [], "parent_message_uuid": "m1",
             "created_at": "2026-12-27T00:00:01Z", "updated_at": "2026-12-27T00:00:01Z"},
        ]}


def project():
    return {"uuid": PROJ_ID, "name": "Cobble", "description": "Meeting rooms",
            "is_private": True, "is_starter_project": False,
            "prompt_template": "Be calm and scannable", "created_at": "x", "updated_at": "y",
            "creator": {"uuid": "c", "full_name": "Someone"},
            "docs": [{"uuid": "d", "filename": "notes.md", "content": "Bluestone laneways",
                      "created_at": "z"}]}


class AnthropicExportTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        self.export = self.base / "exports" / "2026-12-24"
        self.export.mkdir(parents=True)
        self.store = self.base / "cobble-data"
        self.write_export([conversation()])

    def write_export(self, conversations, directory=None):
        directory = directory or self.export
        directory.mkdir(parents=True, exist_ok=True)
        with ZipFile(directory / "conversations-000.zip", "w") as z:
            z.writestr("conversations.json", json.dumps(conversations))
        with ZipFile(directory / "projects-000.zip", "w") as z:
            z.writestr(f"projects/{PROJ_ID}.json", json.dumps(project()))
        with ZipFile(directory / "memories-000.zip", "w") as z:     # archived, not read
            z.writestr("memories.json", "not even json")
        return directory

    def test_imports_conversations_and_projects(self):
        summary = import_export(self.export, self.store)
        self.assertEqual((summary["conversations"], summary["projects"], summary["created"]),
                         (1, 1, 2))
        latest = self.store / "anthropic" / "conversations" / CONV_ID / "latest.json"
        pointer = json.loads(latest.read_text())
        version = latest.parent / pointer["version"]
        self.assertEqual(json.loads(version.read_text()), conversation())
        self.assertEqual(stat.S_IMODE(version.stat().st_mode), 0o600)

    def test_reimport_is_a_noop_and_revision_keeps_history(self):
        import_export(self.export, self.store)
        self.assertTrue(import_export(self.export, self.store)["already_imported"])
        newer = self.write_export([conversation(extra=" Also cobbles?")],
                                  self.base / "exports" / "2027-01-24")
        summary = import_export(newer, self.store)
        self.assertEqual((summary["revised"], summary["unchanged"]), (1, 1))
        versions = list((self.store / "anthropic" / "conversations" / CONV_ID / "versions").iterdir())
        self.assertEqual(len(versions), 2)

    def test_omitted_record_is_never_deleted(self):
        import_export(self.export, self.store)
        later = self.write_export([], self.base / "exports" / "later")
        import_export(later, self.store)
        self.assertTrue((self.store / "anthropic" / "conversations" / CONV_ID / "latest.json").exists())

    def test_dry_run_writes_nothing(self):
        summary = import_export(self.export, self.store, dry_run=True)
        self.assertEqual(summary["created"], 2)
        self.assertFalse(self.store.exists())

    def test_rejects_unsafe_ids_and_duplicates(self):
        bad = conversation()
        bad["uuid"] = "../escape"
        with self.assertRaises(ValueError):
            read_export(self.write_export([bad], self.base / "bad"))
        with self.assertRaises(ValueError):
            read_export(self.write_export([conversation(), conversation()], self.base / "dup"))

    def test_refuses_a_store_inside_git(self):
        (self.base / ".git").mkdir()
        with self.assertRaises(ValueError):
            import_export(self.export, self.store)

    def test_summary_holds_counts_not_content(self):
        text = json.dumps(import_export(self.export, self.store))
        for secret in ("Basketweave", "setts", "Bluestone", "Cobble", CONV_ID):
            self.assertNotIn(secret, text)

    def test_index_has_what_was_said_not_how(self):
        import_export(self.export, self.store)
        index = self.store / "index" / "search.sqlite3"
        report = build(self.store, index)
        self.assertEqual(report["claude"], {"indexed": 2, "skipped": 0, "present": True})
        hit = search(index, "basketweave")[0]
        self.assertEqual((hit["source"], hit["reference"]), ("claude", f"conversations/{CONV_ID}"))
        body = show(index, hit["id"], max_chars=12_000)["text"]
        self.assertIn("assistant: Lay pairs at right angles", body)
        for hidden in ("zebra", "yak", "gnu", "okapi", "model-written"):
            self.assertEqual(search(index, hidden), [])
            self.assertNotIn(hidden, body)
        self.assertEqual(search(index, "bluestone")[0]["reference"], f"projects/{PROJ_ID}")

    def test_plain_text_fallback_when_no_content_blocks(self):
        record = conversation()
        record["chat_messages"][0]["content"] = []
        title, body = record_text("conversations", record)
        self.assertEqual(title, "Basketweave paving")
        self.assertIn("human: How do setts make a pattern?", body)


if __name__ == "__main__":
    unittest.main()
