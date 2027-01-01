"""Synthetic-only tests for the email sense. No network, no real mailbox."""
import json
import os
import stat
import tempfile
import unittest
from datetime import datetime, timezone
from email.message import EmailMessage
from pathlib import Path

from cobble.local_search import build, search, show
from cobble.mail_import import (ArchiveMailbox, account_slug, folder_id, import_mailbox,
                                load_credentials, message_text, parse_list_line)

CREDS = {"imap_host": "imap.example.test", "imap_port": 993, "smtp_host": "smtp.example.test",
         "smtp_port": 465, "username": "ros", "password": "not-a-real-secret",
         "address": "Rosalind.Claude@Inky.Tech"}


def letter(subject, body, sender="joe@inky.tech", html=False):
    msg = EmailMessage()
    msg["From"] = sender
    msg["To"] = "rosalind.claude@inky.tech"
    msg["Subject"] = subject
    msg["Date"] = "Sat, 26 Dec 2026 09:00:00 +1100"
    if html:
        msg.set_content("<html><body><p>" + body + "</p><script>x()</script></body></html>",
                        subtype="html")
    else:
        msg.set_content(body)
    return msg.as_bytes()


class FakeMailbox:
    """Folders of {uid: raw}; records every call so tests can see what was fetched."""

    def __init__(self, folders, validity=None):
        self.data = folders
        self.validity_of = validity or {name: 7 for name in folders}
        self.fetched = []
        self.examined = []
        self.current = None

    def __call__(self):
        return self

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def folders(self):
        return sorted(self.data)

    def examine(self, folder):
        self.examined.append(folder)
        self.current = folder
        return self.validity_of[folder]

    def uids(self):
        return sorted(self.data[self.current])

    def sizes(self, uids):
        return {u: len(self.data[self.current][u]) for u in uids if u in self.data[self.current]}

    def fetch(self, uid):
        self.fetched.append((self.current, uid))
        return self.data[self.current].get(uid)


class MailImportTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.store = Path(tmp.name) / "cobble-data"
        self.root = self.store / "mail" / "rosalind.claude@inky.tech"
        self.hello = letter("Hello Ros", "Saffron lighthouse")
        self.reply = letter("Re: Hello Ros", "Sandstone answer", sender="rosalind.claude@inky.tech")
        self.box = FakeMailbox({"INBOX": {1: self.hello, 2: letter("Second", "Koala")},
                                "INBOX.Sent": {5: self.reply, 6: self.hello}})
        self.clock = lambda: datetime(2026, 12, 27, 7, 30, tzinfo=timezone.utc)

    def run_import(self, **kw):
        kw.setdefault("mailbox_factory", self.box)
        kw.setdefault("clock", self.clock)
        return import_mailbox(CREDS, self.store, **kw)

    def test_archives_every_folder_once_per_message(self):
        summary = self.run_import()
        self.assertEqual(summary["folders"], 2)
        self.assertEqual(summary["new"], 4)
        self.assertEqual(summary["stored"], 3)        # hello appears in two folders
        self.assertEqual(summary["duplicates"], 1)
        stored = sorted(p.read_bytes() for p in (self.root / "messages").iterdir())
        self.assertEqual(sorted([self.hello, self.reply, self.box.data["INBOX"][2]]), stored)

    def test_messages_are_kept_byte_for_byte_and_privately(self):
        self.run_import()
        for path in (self.root / "messages").iterdir():
            self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o600)
        self.assertEqual(stat.S_IMODE((self.root / "messages").stat().st_mode), 0o700)
        fmap = json.loads((self.root / "folders" / folder_id("INBOX") / "uidvalidity-7.json")
                          .read_text())
        self.assertEqual(fmap["folder"], "INBOX")
        digest = fmap["uids"]["1"]
        self.assertEqual((self.root / "messages" / f"{digest}.eml").read_bytes(), self.hello)

    def test_rerun_fetches_nothing_and_new_mail_only_once(self):
        self.run_import()
        self.box.fetched.clear()
        again = self.run_import()
        self.assertEqual((again["new"], self.box.fetched), (0, []))
        self.box.data["INBOX"][3] = letter("Third", "Willow")
        third = self.run_import()
        self.assertEqual(self.box.fetched, [("INBOX", 3)])
        self.assertEqual((third["new"], third["stored"]), (1, 1))

    def test_uidvalidity_change_rereads_without_duplicating_content(self):
        self.run_import()
        self.box.validity_of["INBOX"] = 8
        changed = self.run_import()
        self.assertEqual(changed["new"], 2)
        self.assertEqual((changed["stored"], changed["duplicates"]), (0, 2))
        self.assertTrue((self.root / "folders" / folder_id("INBOX") / "uidvalidity-7.json").exists())
        self.assertTrue((self.root / "folders" / folder_id("INBOX") / "uidvalidity-8.json").exists())

    def test_dry_run_writes_and_fetches_nothing(self):
        summary = self.run_import(dry_run=True)
        self.assertEqual(summary["new"], 4)
        self.assertEqual(self.box.fetched, [])
        self.assertFalse(self.store.exists())

    def test_too_large_is_recorded_then_fetched_when_limit_rises(self):
        big = letter("Big", "x" * 5000)
        self.box.data["INBOX"][9] = big
        first = self.run_import(max_bytes=2000)
        self.assertEqual(first["too_large"], 1)
        self.assertNotIn(("INBOX", 9), self.box.fetched)
        second = self.run_import(max_bytes=10_000)
        self.assertEqual((second["new"], second["stored"]), (1, 1))
        self.assertIn(("INBOX", 9), self.box.fetched)

    def test_held_back_letters_stay_visible_beside_complete(self):
        # Puck's operator note on #205: complete=true can coexist with letters
        # left out as too large. A rerun at the same limit reports too_large=0,
        # so held_back carries the standing count.
        self.box.data["INBOX"][9] = letter("Big", "x" * 5000)
        first = self.run_import(max_bytes=2000)
        self.assertEqual((first["too_large"], first["held_back"], first["complete"]), (1, 1, True))
        self.box.fetched.clear()
        again = self.run_import(max_bytes=2000)
        self.assertEqual((again["too_large"], again["held_back"], again["complete"]), (0, 1, True))
        self.assertEqual(self.box.fetched, [])
        self.assertEqual(again["held_back_eligible"], 0)
        dry = self.run_import(max_bytes=2000, dry_run=True)
        self.assertEqual((dry["held_back"], dry["complete"]), (1, None))
        raised = self.run_import(max_bytes=10_000)
        self.assertEqual((raised["stored"], raised["held_back"], raised["complete"]), (1, 0, True))
        self.assertEqual(raised["held_back_eligible"], 0)

    def test_raised_limit_dry_run_still_reports_held_back(self):
        # Puck's review on #206: a raised-limit dry run fetches nothing, so the
        # placeholder is still in the map and must still be counted.
        self.box.data["INBOX"][9] = letter("Big", "x" * 5000)
        self.run_import(max_bytes=2000)
        self.box.fetched.clear()
        dry = self.run_import(max_bytes=10_000, dry_run=True)
        self.assertEqual((dry["held_back"], dry["held_back_eligible"], dry["complete"]),
                         (1, 1, None))
        self.assertEqual(self.box.fetched, [])
        # And the dry run changed nothing: a real run at that limit archives it.
        real = self.run_import(max_bytes=10_000)
        self.assertEqual((real["stored"], real["held_back"], real["held_back_eligible"]), (1, 0, 0))

    def test_raised_limit_fetch_that_vanishes_keeps_held_back(self):
        self.box.data["INBOX"][9] = letter("Big", "x" * 5000)
        self.run_import(max_bytes=2000)

        class Vanishing(FakeMailbox):
            def fetch(self, uid):
                return None if uid == 9 else super().fetch(uid)
        box = Vanishing(self.box.data)
        failed = self.run_import(mailbox_factory=box, max_bytes=10_000)
        self.assertEqual((failed["vanished"], failed["held_back"], failed["held_back_eligible"]),
                         (1, 1, 1))

    def test_named_folders_only_and_unknown_folder_refused(self):
        summary = self.run_import(folders=["INBOX.Sent"])
        self.assertEqual(self.box.examined, ["INBOX.Sent"])
        self.assertEqual(summary["folders"], 1)
        with self.assertRaises(ValueError):
            self.run_import(folders=["Nope"])

    def test_vanished_message_is_counted_not_recorded(self):
        class Vanishing(FakeMailbox):
            def fetch(self, uid):
                return None if uid == 2 else super().fetch(uid)
        box = Vanishing({"INBOX": {1: self.hello, 2: b"gone"}})
        summary = self.run_import(mailbox_factory=box)
        self.assertEqual((summary["stored"], summary["vanished"]), (1, 1))
        box.fetched.clear()
        self.run_import(mailbox_factory=box)          # 2 is retried, 1 is not
        self.assertEqual(box.fetched, [])              # Vanishing never records uid 2 as fetched

    def test_summary_and_run_manifest_hold_counts_not_content(self):
        dry = self.run_import(dry_run=True)
        summary = self.run_import()
        manifest = next((self.root / "imports").iterdir()).read_text()
        for secret in ("Saffron", "Hello Ros", "joe@inky.tech", "INBOX.Sent", "not-a-real-secret",
                       "rosalind.claude", "Rosalind.Claude", "inky.tech"):
            for text in (json.dumps(dry), json.dumps(summary), manifest):
                self.assertNotIn(secret, text)
        self.assertTrue(summary["complete"])

    def test_lost_letter_is_restored_from_the_same_uid(self):
        self.run_import()
        fmap = json.loads((self.root / "folders" / folder_id("INBOX") / "uidvalidity-7.json")
                          .read_text())
        lost = self.root / "messages" / (fmap["uids"]["2"] + ".eml")
        lost.unlink()
        self.assertEqual(self.run_import(dry_run=True)["missing"], 1)
        self.box.fetched.clear()
        summary = self.run_import()
        self.assertEqual(self.box.fetched, [("INBOX", 2)])
        self.assertEqual((summary["missing"], summary["restored"], summary["missing_unresolved"]),
                         (1, 1, 0))
        self.assertEqual(lost.read_bytes(), self.box.data["INBOX"][2])
        self.assertTrue(summary["complete"])

    def test_lost_letter_gone_from_server_is_reported_unresolved(self):
        self.run_import()
        fmap = json.loads((self.root / "folders" / folder_id("INBOX") / "uidvalidity-7.json")
                          .read_text())
        (self.root / "messages" / (fmap["uids"]["2"] + ".eml")).unlink()
        del self.box.data["INBOX"][2]
        summary = self.run_import()
        self.assertEqual((summary["missing"], summary["restored"], summary["missing_unresolved"]),
                         (1, 0, 1))
        self.assertFalse(summary["complete"])

    def test_lost_letter_with_changed_content_is_not_accepted(self):
        self.run_import()
        fmap = json.loads((self.root / "folders" / folder_id("INBOX") / "uidvalidity-7.json")
                          .read_text())
        expected = fmap["uids"]["2"]
        (self.root / "messages" / (expected + ".eml")).unlink()
        self.box.data["INBOX"][2] = letter("Second", "Tampered koala")
        summary = self.run_import()
        self.assertEqual(summary["missing_unresolved"], 1)
        self.assertFalse((self.root / "messages" / (expected + ".eml")).exists())

    def test_rollover_does_not_clear_a_loss(self):
        # Puck's regression: lose a letter, lose it from the server, then the
        # folder's UIDVALIDITY changes. The old map still names it.
        self.run_import()
        fmap = json.loads((self.root / "folders" / folder_id("INBOX") / "uidvalidity-7.json")
                          .read_text())
        lost = self.root / "messages" / (fmap["uids"]["2"] + ".eml")
        lost.unlink()
        del self.box.data["INBOX"][2]
        self.assertFalse(self.run_import()["complete"])
        self.box.validity_of["INBOX"] = 8
        self.box.fetched.clear()
        rolled = self.run_import()
        self.assertEqual(rolled["missing"], 0)          # nothing missing in the new generation
        self.assertEqual(rolled["store_missing"], 1)    # but the store is not whole
        self.assertFalse(rolled["complete"])
        self.assertNotIn(("INBOX", 2), self.box.fetched)  # old UID never used on new generation

    def test_rollover_heals_when_the_new_generation_still_has_the_letter(self):
        self.run_import()
        fmap = json.loads((self.root / "folders" / folder_id("INBOX") / "uidvalidity-7.json")
                          .read_text())
        lost = self.root / "messages" / (fmap["uids"]["2"] + ".eml")
        lost.unlink()
        self.box.validity_of["INBOX"] = 8
        rolled = self.run_import()
        self.assertEqual((rolled["store_missing"], rolled["complete"]), (0, True))
        self.assertTrue(lost.exists())

    def test_dry_run_never_claims_completeness(self):
        self.run_import()
        fmap = json.loads((self.root / "folders" / folder_id("INBOX") / "uidvalidity-7.json")
                          .read_text())
        (self.root / "messages" / (fmap["uids"]["2"] + ".eml")).unlink()
        dry = self.run_import(dry_run=True)
        self.assertEqual((dry["missing"], dry["restored"], dry["complete"]), (1, 0, None))
        self.assertIsNone(self.run_import(dry_run=True, mailbox_factory=FakeMailbox({}))["complete"])

    def test_unknown_size_is_never_fetched_and_stays_retryable(self):
        class NoSizes(FakeMailbox):
            def sizes(self, uids):
                return {}
        box = NoSizes({"INBOX": {1: self.hello, 2: letter("Second", "Koala")}})
        summary = self.run_import(mailbox_factory=box, max_bytes=1)
        self.assertEqual(box.fetched, [])
        self.assertEqual((summary["size_unknown"], summary["stored"]), (2, 0))
        self.assertFalse(summary["complete"])
        self.assertFalse((self.root / "messages").exists())
        later = self.run_import(mailbox_factory=self.box)
        self.assertEqual(later["new"], 4)           # nothing was recorded, so all retried

    def test_refuses_a_store_inside_git(self):
        (self.store.parent / ".git").mkdir()
        with self.assertRaises(ValueError):
            self.run_import()

    def test_search_indexes_archived_mail(self):
        self.box.data["INBOX"][4] = letter("Formatted", "Eucalyptus &amp; gum", html=True)
        self.run_import()
        index = self.store / "index" / "search.sqlite3"
        report = build(self.store, index)
        self.assertEqual(report["mail"], {"indexed": 4, "skipped": 0, "present": True})
        hit = search(index, "saffron")[0]
        self.assertEqual((hit["source"], hit["title"]), ("mail", "Hello Ros"))
        self.assertTrue(hit["reference"].startswith("rosalind.claude@inky.tech/"))
        html_hit = search(index, "eucalyptus")[0]
        self.assertNotIn("x()", show(index, html_hit["id"])["text"])
        self.assertIn("From: joe@inky.tech", show(index, hit["id"])["text"])

    def test_index_survives_retiring_the_importer(self):
        # The archive is plain files: deleting the run records and folder maps
        # (the importer's own bookkeeping) leaves every letter searchable.
        self.run_import()
        for sub in ("imports", "folders"):
            for path in sorted((self.root / sub).rglob("*"), reverse=True):
                path.unlink() if path.is_file() else path.rmdir()
        index = self.store / "index" / "search.sqlite3"
        self.assertEqual(build(self.store, index)["mail"]["indexed"], 3)


class ImapSurfaceTests(unittest.TestCase):
    def test_list_parsing(self):
        self.assertEqual(parse_list_line(b'(\\HasNoChildren) "." "INBOX.Sent"'), ("INBOX.Sent", True))
        self.assertEqual(parse_list_line(b'(\\HasNoChildren) "." INBOX'), ("INBOX", True))
        self.assertEqual(parse_list_line(b'(\\Noselect \\HasChildren) "/" "[Gmail]"'), ("[Gmail]", False))
        self.assertEqual(parse_list_line(b'() "." "Odd \\"quoted\\" name"'), ('Odd "quoted" name', True))
        self.assertIsNone(parse_list_line((b'() "." {5}', b"Weird")))

    def test_archive_mailbox_is_read_only(self):
        calls = []

        class Conn:
            def list(self):
                calls.append(("LIST",))
                return "OK", [b'(\\HasNoChildren) "." INBOX', b'(\\Noselect) "." "Hidden"']

            def select(self, mailbox, readonly=False):
                calls.append(("SELECT", mailbox, readonly))
                return "OK", [b"1"]

            def response(self, code):
                return code, [b"42"]

            def uid(self, command, *args):
                calls.append(("UID", command) + args)
                if command == "SEARCH":
                    return "OK", [b"1 2"]
                if args[-1] == "(UID RFC822.SIZE)":
                    return "OK", [b"1 (UID 1 RFC822.SIZE 10)", b"2 (UID 2 RFC822.SIZE 20)"]
                return "OK", [(b"1 (UID " + args[0].encode() + b" BODY[] {3}", b"abc"), b")"]

        box = ArchiveMailbox(CREDS)
        box.conn = Conn()
        self.assertEqual(box.folders(), ["INBOX"])
        self.assertEqual(box.examine("INBOX"), 42)
        self.assertEqual(box.uids(), [1, 2])
        self.assertEqual(box.sizes([1, 2]), {1: 10, 2: 20})
        self.assertEqual(box.fetch(2), b"abc")
        self.assertIn(("SELECT", '"INBOX"', True), calls)
        commands = {c[1] for c in calls if c[0] == "UID"}
        self.assertEqual(commands, {"SEARCH", "FETCH"})          # never STORE/COPY/MOVE
        fetches = [c[-1] for c in calls if c[:2] == ("UID", "FETCH")]
        self.assertTrue(all("BODY[]" not in f or "BODY.PEEK[]" in f for f in fetches))
        self.assertIn("(UID BODY.PEEK[])", fetches)


class CredentialTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.habitat = Path(tmp.name) / "habitat"
        self.mail = self.habitat / "mail"
        self.mail.mkdir(parents=True, mode=0o700)
        os.chmod(self.habitat, 0o700)
        os.chmod(tmp.name, 0o700)

    def write(self, creds, mode=0o600):
        path = self.mail / "credentials.json"
        path.write_text(json.dumps(creds))
        os.chmod(path, mode)

    def test_reads_the_adapters_own_credentials(self):
        self.write(CREDS)
        self.assertEqual(load_credentials(self.habitat)["username"], "ros")

    def test_refuses_readable_or_malformed_credentials(self):
        self.write(CREDS, mode=0o644)
        with self.assertRaises(PermissionError):
            load_credentials(self.habitat)
        self.write({**CREDS, "extra": 1})
        with self.assertRaises(ValueError):
            load_credentials(self.habitat)

    def test_account_slug_is_the_normalised_address(self):
        self.assertEqual(account_slug("Rosalind.Claude@Inky.Tech"), "rosalind.claude@inky.tech")

    def test_message_text_survives_garbage(self):
        self.assertEqual(message_text(b"\xff\xfe not mail"), ("(no subject)",
                                                            message_text(b"\xff\xfe not mail")[1]))


if __name__ == "__main__":
    unittest.main()
