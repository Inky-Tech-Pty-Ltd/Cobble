import json
import os
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from cobble.corpus_access import corpus_status, search_corpus, read_corpus, GRANT


class CorpusAccessTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.index = self.root / "index" / "search.sqlite3"
        self.index.parent.mkdir()
        for parent in ("openai", "github"):
            p = self.root / parent / "conversations" / "one" / "latest.json"
            p.parent.mkdir(parents=True)
            p.write_text("{}")
        manifests = self.root / "openai" / "imports"
        manifests.mkdir()
        (manifests / "example.json").write_text(json.dumps({
            "format": "openai-export-snapshot-1", "conversations": 1}))
        with sqlite3.connect(self.index) as conn:
            conn.execute("CREATE VIRTUAL TABLE memory USING fts5(docid UNINDEXED, source UNINDEXED, ref UNINDEXED, title, body)")
            conn.executemany("INSERT INTO memory VALUES (?,?,?,?,?)", [
                ("a"*24, "chatgpt", "one", "canary", "canary " * 1000),
                ("b"*24, "github", "one", "canary", "canary restricted"),
                ("c"*24, "inkytech", "secret", "canary", "canary private")])

    def test_status_no_content_and_stale(self):
        status = corpus_status(self.root)
        self.assertEqual(status["sources"]["chatgpt"]["freshness"], "counts_and_mtimes_match")
        self.assertEqual(status["chatgpt_imports"]["latest"]["conversations"], 1)
        self.assertNotIn("canary", json.dumps(status))
        self.assertEqual(status["brains"]["state"], "not_tested")
        p = self.root / "openai/conversations/one/latest.json"
        t = self.index.stat().st_mtime_ns + 1000000000
        os.utime(p, ns=(t, t))
        self.assertEqual(corpus_status(self.root)["sources"]["chatgpt"]["freshness"],
                         "possibly_stale_or_incomplete")

    def test_missing_index(self):
        self.index.unlink()
        self.assertEqual(corpus_status(self.root)["index"]["state"], "missing")

    def test_default_deny(self):
        with patch.dict(os.environ, {GRANT: ""}):
            with self.assertRaises(PermissionError):
                search_corpus(self.root, "canary")
            with self.assertRaises(PermissionError):
                read_corpus(self.root, "a"*24)

    def test_granted_scope_and_paging(self):
        with patch.dict(os.environ, {GRANT: "1"}):
            hits = search_corpus(self.root, "canary")["results"]
            self.assertEqual([h["id"] for h in hits], ["a"*24])
            self.assertLessEqual(len(hits[0]["excerpt"]), 600)
            with self.assertRaises(PermissionError):
                search_corpus(self.root, "canary", "github")
            with self.assertRaises(KeyError):
                read_corpus(self.root, "b"*24)
            page = read_corpus(self.root, "a"*24, max_chars=100)
            self.assertEqual(page["next_offset"], 100)
            self.assertEqual(len(page["text"]), 100)
            self.assertEqual(read_corpus(self.root, "a"*24, offset=100, max_chars=100)["next_offset"], 200)
            with self.assertRaises(ValueError):
                search_corpus(self.root, "canary", limit=11)
            with self.assertRaises(ValueError):
                read_corpus(self.root, "../secret")
            self.assertEqual(search_corpus(self.root, 'canary OR restricted')["results"], [])

    def test_symlink_index_refused(self):
        target = self.index.with_suffix(".old")
        self.index.rename(target)
        self.index.symlink_to(target)
        self.assertEqual(corpus_status(self.root)["index"]["state"], "error")
        with patch.dict(os.environ, {GRANT: "1"}):
            with self.assertRaises(ValueError):
                search_corpus(self.root, "canary")
