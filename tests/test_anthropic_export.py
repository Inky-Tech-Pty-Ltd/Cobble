"""Synthetic-only tests for the Claude export importer. No real export is used."""
import json
import stat
import tempfile
import unittest
from pathlib import Path
from zipfile import ZipFile, ZipInfo

from cobble.anthropic_export import import_export, read_export, record_text
from cobble.local_search import build, search, show

CONV_ID = "11111111-2222-3333-4444-555555555555"
PROJ_ID = "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee"


ZIP_TIME = (2026, 12, 24, 0, 0, 0)     # equal across exports unless a test says otherwise


def conversation(name="Basketweave paving", extra="", updated="2026-12-27T00:00:00Z"):
    return {
        "uuid": CONV_ID, "name": name, "summary": "model-written summary",
        "created_at": "2026-12-20T00:00:00Z", "updated_at": updated,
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

    def write_export(self, conversations, directory=None, zip_time=ZIP_TIME, extra_member=None):
        directory = directory or self.export
        directory.mkdir(parents=True, exist_ok=True)
        with ZipFile(directory / "conversations-000.zip", "w") as z:
            z.writestr(ZipInfo("conversations.json", zip_time), json.dumps(conversations))
            if extra_member:                    # repackaging: same records, different bytes
                z.writestr(ZipInfo(extra_member, zip_time), "")
        with ZipFile(directory / "projects-000.zip", "w") as z:
            z.writestr(ZipInfo(f"projects/{PROJ_ID}.json", zip_time), json.dumps(project()))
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
        newer = self.write_export([conversation(extra=" Also cobbles?",
                                               updated="2027-01-20T00:00:00Z")],
                                  self.base / "exports" / "2027-01-24")
        summary = import_export(newer, self.store)
        self.assertEqual((summary["revised"], summary["unchanged"]), (1, 1))
        versions = list((self.store / "anthropic" / "conversations" / CONV_ID / "versions").iterdir())
        self.assertEqual(len(versions), 2)

    def latest(self, kind="conversations", rid=CONV_ID):
        return json.loads((self.store / "anthropic" / kind / rid / "latest.json").read_text())

    def versions(self):
        return len(list((self.store / "anthropic" / "conversations" / CONV_ID
                         / "versions").iterdir()))

    def test_older_export_imported_late_never_rolls_back(self):
        # Puck's review on #207: equal ZIP timestamps, different content.
        newer = self.write_export([conversation(extra=" Newer", updated="2027-01-20T00:00:00Z")],
                                  self.base / "exports" / "newer")
        import_export(newer, self.store)
        pointer = self.latest()
        summary = import_export(self.export, self.store)            # the older one, late
        self.assertEqual((summary["older"], summary["revised"], summary["unchanged"]), (1, 0, 1))
        self.assertEqual(self.latest(), pointer)
        self.assertEqual(self.versions(), 2)                         # history kept
        manifests = list((self.store / "anthropic" / "imports").iterdir())
        kept = [json.loads(m.read_text())["pointer_kept"] for m in manifests]
        self.assertIn({"conversations": {CONV_ID: "older"}, "projects": {}}, kept)

    def test_repackaged_older_export_never_rolls_back(self):
        newer = self.write_export([conversation(extra=" Newer", updated="2027-01-20T00:00:00Z")],
                                  self.base / "exports" / "newer", zip_time=(2027, 1, 24, 0, 0, 0))
        import_export(newer, self.store)
        pointer = self.latest()
        # Same old records, re-zipped later: a new fingerprint and a later ZIP time.
        repacked = self.write_export([conversation()], self.base / "exports" / "repacked",
                                     zip_time=(2027, 2, 1, 0, 0, 0), extra_member="README")
        summary = import_export(repacked, self.store)
        self.assertFalse(summary["already_imported"])
        self.assertEqual(summary["older"], 1)
        self.assertEqual(self.latest(), pointer)

    def test_equal_updated_at_with_different_content_is_ambiguous(self):
        import_export(self.export, self.store)
        pointer = self.latest()
        other = self.write_export([conversation(extra=" Rival")], self.base / "exports" / "rival")
        summary = import_export(other, self.store)
        self.assertEqual((summary["ambiguous"], summary["revised"]), (1, 0))
        self.assertEqual(self.latest(), pointer)
        self.assertEqual(self.versions(), 2)

    def test_without_updated_at_zip_time_never_moves_the_pointer(self):
        # Puck's second review on #207: ZIP time is provenance, not freshness.
        first = conversation(updated="no date")
        import_export(self.write_export([first], self.base / "exports" / "a"), self.store)
        pointer = self.latest()
        same_time = self.write_export([conversation(extra=" B", updated="no date")],
                                      self.base / "exports" / "b")
        self.assertEqual(import_export(same_time, self.store)["ambiguous"], 1)
        self.assertEqual(self.latest(), pointer)
        later = self.write_export([conversation(extra=" C", updated="no date")],
                                  self.base / "exports" / "c", zip_time=(2027, 3, 1, 0, 0, 0))
        summary = import_export(later, self.store)
        self.assertEqual((summary["ambiguous"], summary["revised"]), (1, 0))
        self.assertEqual(self.latest(), pointer)
        self.assertEqual(self.versions(), 3)                         # every revision kept

    def test_repackaged_older_undated_record_never_wins_on_zip_time(self):
        dated = self.write_export([conversation(extra=" Newer", updated="2027-01-20T00:00:00Z")],
                                  self.base / "exports" / "dated")
        import_export(dated, self.store)
        pointer = self.latest()
        repacked = self.write_export([conversation(updated="no date")],
                                     self.base / "exports" / "repacked",
                                     zip_time=(2027, 2, 1, 0, 0, 0), extra_member="README")
        summary = import_export(repacked, self.store)
        self.assertEqual((summary["ambiguous"], summary["revised"]), (1, 0))
        self.assertEqual(self.latest(), pointer)

    def test_dated_revision_over_undated_pointer_is_ambiguous(self):
        import_export(self.write_export([conversation(updated="no date")],
                                        self.base / "exports" / "a"), self.store)
        pointer = self.latest()
        dated = self.write_export([conversation(extra=" D", updated="2027-01-20T00:00:00Z")],
                                  self.base / "exports" / "d", zip_time=(2027, 3, 1, 0, 0, 0))
        self.assertEqual(import_export(dated, self.store)["ambiguous"], 1)
        self.assertEqual(self.latest(), pointer)

    def test_naive_updated_at_is_not_trusted(self):
        import_export(self.write_export([conversation(updated="2027-01-20T00:00:00")],
                                        self.base / "exports" / "a"), self.store)
        self.assertIsNone(self.latest()["record_updated_at"])

    def assert_refuses_symlink(self, link_relative, *, dry_run=False):
        outside = self.base / "outside"
        outside.mkdir(exist_ok=True)
        link = self.store / link_relative
        link.parent.mkdir(parents=True, exist_ok=True)
        link.symlink_to(outside, target_is_directory=True)
        with self.assertRaises(ValueError):
            import_export(self.export, self.store, dry_run=dry_run)
        self.assertEqual(list(outside.rglob("*")), [])               # nothing written outside

    def test_refuses_symlinked_record_directory(self):
        self.assert_refuses_symlink(f"anthropic/conversations/{CONV_ID}")

    def test_refuses_symlinked_versions_directory(self):
        self.assert_refuses_symlink(f"anthropic/conversations/{CONV_ID}/versions")

    def test_refuses_symlinked_kind_folder_even_in_dry_run(self):
        self.assert_refuses_symlink("anthropic/projects", dry_run=True)

    def test_refuses_symlinked_imports_directory(self):
        self.assert_refuses_symlink("anthropic/imports")

    def test_refuses_symlinked_store_subfolder(self):
        self.assert_refuses_symlink("anthropic")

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
