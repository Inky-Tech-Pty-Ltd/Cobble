"""Offline tests for the restricted mail adapter, its policy and its audit.

No network: IMAP and SMTP are replaced by fakes, at two levels. The adapter
tests use an in-memory mailbox; the transport tests drive the real
ImapMailbox and SmtpSender wrappers against fake imaplib/smtplib connections.
These tests do not claim the real mail.inky.tech server behaves like the
fakes; the first live round trip is a separate, recorded step
(docs/mail-adapter.md).
"""
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
import imaplib
import json
import os
import re
from pathlib import Path
import smtplib
import tempfile
import threading
import time
import unittest
from unittest import mock

from cobble import mail_adapter
from cobble.mail_adapter import (ConfigChanged, ImapMailbox, MailAdapter, MailUnavailable,
                                 SendRejected, SmtpSender, parse_fetch_meta)
from cobble.mail_audit import AuditError, MailAudit, safe_domain
from cobble.mail_policy import HEALTH, INITIATE, REPLY, MailPolicy, PolicyError, normalise_address

T0 = datetime(2026, 12, 13, 0, 0, tzinfo=timezone.utc)
ROS, PUCK = "rosalind@inky.tech", "puck@inky.tech"

POLICY = {
    "version": 1,
    "reply_domains": ["inky.tech", "village.link", "sydney.edu.au"],
    "reply_addresses": ["sankarshan@example.org"],
    "initiate_addresses": ["joe@inky.tech", PUCK],
    "health": {"addresses": [PUCK], "per_day": 2},
    "signature": "Rosalind is an AI. Her mail is processed by her model suppliers.",
}
CREDS = {"imap_host": "mail.inky.tech", "imap_port": 993, "smtp_host": "mail.inky.tech",
         "smtp_port": 465, "username": ROS, "password": "correct horse battery staple",
         "address": ROS, "display_name": "Rosalind"}


def message(sender, subject="Hello", body="Hi Ros", reply_to=None, msgid="<m1@example>",
            extra_from=None, cc=None, to=ROS, references=None):
    msg = EmailMessage()
    msg["From"] = sender
    msg["To"] = to
    if cc:
        msg["Cc"] = cc
    if references:
        msg["References"] = references
        msg["In-Reply-To"] = references.split()[-1]
    msg["Subject"] = subject
    msg["Date"] = "Sat, 12 Dec 2026 10:00:00 +1100"
    msg["Message-ID"] = msgid
    if reply_to:
        msg["Reply-To"] = reply_to
    msg.set_content(body)
    raw = msg.as_bytes()
    if extra_from:                    # a second From header, which EmailMessage won't build
        raw = f"From: {extra_from}\n".encode() + raw
    return raw


# ---- adapter-level fakes ------------------------------------------------

class FakeMailbox:
    def __init__(self, world):
        self.world = world

    def __enter__(self):
        if self.world.get("refuse_login"):
            raise PermissionError("IMAP login refused")
        return self

    def __exit__(self, *exc):
        return False

    def select(self, readonly):
        self.world.setdefault("selects", []).append(readonly)
        return self.world["validity"]

    def messages(self, limit):
        out = []
        for uid in sorted(self.world["msgs"])[-limit:]:
            raw = self.world["msgs"][uid]
            out.append({"uid": uid, "flags": set(self.world["flags"].get(uid, ())),
                        "size": len(raw), "header": raw.split(b"\n\n", 1)[0] + b"\n\n"})
        return out

    def size(self, uid):
        raw = self.world["msgs"].get(uid)
        return None if raw is None else self.world.get("sizes", {}).get(uid, len(raw))

    def fetch(self, uid):
        self.world.setdefault("full_fetches", []).append(uid)
        return self.world["msgs"].get(uid)

    def fetch_header(self, uid):
        raw = self.world["msgs"].get(uid)
        if raw is None:
            return None
        head = re.split(rb"\r?\n\r?\n", raw, maxsplit=1)[0] + b"\n\n"
        return head[:mail_adapter.MAX_HEADER_BYTES]     # like a bounded partial FETCH

    def max_uid(self):
        return max(self.world["msgs"], default=0)

    def seen_uids(self):
        return sorted(u for u, f in self.world["flags"].items() if "\\Seen" in f)

    def mark_seen(self, uid):
        if self.world.get("store_no"):
            raise MailUnavailable("IMAP server refused an operation")
        self.world["flags"].setdefault(uid, set()).add("\\Seen")

    def append_sent(self, raw):
        if self.world.get("append_no"):
            raise MailUnavailable("IMAP server refused an operation")
        self.world["sent_folder"].append(raw)


class FakeSender:
    def __init__(self, world, routes=None):
        self.world, self.routes = world, routes or {}

    def send(self, msg, recipients):
        outcome = self.world.get("smtp", "sent")
        if self.world.get("smtp_delay"):
            time.sleep(self.world["smtp_delay"])
        if outcome == "reject":
            raise SendRejected("SMTP server rejected the message")
        if outcome == "crash":
            raise KeyboardInterrupt  # process death after SMTP accepted it
        if outcome == "boom":
            raise RuntimeError("unexpected local failure")
        self.world["outbox"].append((list(recipients), msg))
        for recipient in recipients:
            target = self.routes.get(recipient)
            if target is not None:
                uid = max(target["msgs"], default=0) + 1
                target["msgs"][uid] = msg.as_bytes()
        return outcome


def new_world(validity=7):
    return {"validity": validity, "msgs": {}, "flags": {}, "outbox": [], "sent_folder": []}


def make_store(root, creds=CREDS, policy=POLICY):
    """Build a habitat store with explicit modes, whatever the caller's umask.

    The adapter refuses group- or other-writable ancestors, so a umask such as
    002 must not leak into the fixture (Puck's run on SpionKopje).
    """
    store = Path(root)
    store.mkdir(mode=0o700, parents=True, exist_ok=True)
    os.chmod(store, 0o700)
    mail = store / "mail"
    mail.mkdir(mode=0o700)
    os.chmod(mail, 0o700)
    for name, data in (("credentials.json", creds), ("policy.json", policy)):
        path = mail / name
        path.write_text(json.dumps(data))
        os.chmod(path, 0o600)
    return store


class UmaskTests(unittest.TestCase):
    def test_fixture_is_independent_of_umask(self):
        old = os.umask(0o002)
        try:
            with tempfile.TemporaryDirectory() as tmp:
                store = make_store(Path(tmp) / "habitat")   # as HealthProtocolTests does
                MailAdapter(store)          # must not refuse its own fixture
        finally:
            os.umask(old)


class Fixture(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = make_store(self.tmp.name)
        self.now = T0
        self.world = new_world()

    def tearDown(self):
        self.tmp.cleanup()

    def write(self, name, data, mode=0o600):
        path = self.store / "mail" / name
        path.write_text(json.dumps(data))
        os.chmod(path, mode)

    def adapter(self, store=None, world=None, routes=None):
        world = world or self.world
        return MailAdapter(store or self.store,
                           mailbox_factory=lambda: FakeMailbox(world),
                           sender_factory=lambda: FakeSender(world, routes),
                           clock=lambda: self.now)

    def audit(self, store=None):
        return MailAudit((store or self.store) / "mail" / "audit.jsonl").entries()

    def reasons(self, event, store=None):
        return [e.get("reason") for e in self.audit(store) if e["event"] == event]


# ---- policy -------------------------------------------------------------

class PolicyTests(unittest.TestCase):
    def setUp(self):
        self.policy = MailPolicy(POLICY)

    def check(self, **kw):
        base = dict(kind=REPLY, to=["prof@sydney.edu.au"], text="hello", now=T0)
        base.update(kw)
        return self.policy.check(**base)

    def test_reply_to_approved_domain_and_address(self):
        self.assertTrue(self.check().allowed)
        self.assertTrue(self.check(to=["sankarshan@example.org"]).allowed)

    def test_domain_match_is_exact(self):
        self.assertEqual(self.check(to=["s@uni.sydney.edu.au"]).reason, "recipient_not_allowed")
        self.assertEqual(self.check(to=["x@evilsydney.edu.au"]).reason, "recipient_not_allowed")

    def test_no_cold_outreach_to_domain(self):
        self.assertEqual(self.check(kind=INITIATE).reason, "recipient_not_allowed")
        self.assertTrue(self.check(kind=INITIATE, to=["joe@inky.tech"]).allowed)

    def test_any_bcc_refused(self):
        self.assertEqual(self.check(bcc=["joe@inky.tech"]).reason, "bcc_disabled")

    def test_every_cc_must_be_allowed(self):
        self.assertEqual(self.check(cc=["vadym@example.ua"]).reason, "recipient_not_allowed")

    def test_word_character_subject_and_attachment_limits(self):
        self.assertEqual(self.check(text="w " * 2001).reason, "too_many_words")
        self.assertTrue(self.check(text="w " * 2000).allowed)
        self.assertEqual(self.check(text="x" * 20001).reason, "too_long")
        self.assertEqual(self.check(subject="s" * 201).reason, "bad_subject")
        self.assertEqual(self.check(subject="a\r\nBcc: x@y.z").reason, "bad_subject")
        self.assertEqual(self.check(attachments=[("a", 1)] * 6).reason, "too_many_attachments")
        self.assertEqual(self.check(attachments=[("a", 2 * 1024 * 1024 + 1)]).reason,
                         "attachment_too_large")
        self.assertEqual(self.check(attachments=[("a", 2 * 1024 * 1024)] * 3).reason,
                         "attachments_too_large")

    def test_new_conversations_one_per_correspondent_per_window(self):
        joe = ["joe@inky.tech"]
        last = {"joe@inky.tech": T0 - timedelta(hours=7, minutes=59)}
        self.assertEqual(self.check(kind=INITIATE, to=joe, last_sent=last).reason, "rate_limited")
        last = {"joe@inky.tech": T0 - timedelta(hours=8)}
        self.assertTrue(self.check(kind=INITIATE, to=joe, last_sent=last).allowed)

    def test_replies_one_per_thread_per_window(self):
        recent = T0 - timedelta(hours=7, minutes=59)
        self.assertEqual(self.check(thread_last_sent=recent).reason, "rate_limited")
        self.assertTrue(self.check(thread_last_sent=T0 - timedelta(hours=8)).allowed)
        # The correspondent ledger doesn't limit replies.
        self.assertTrue(self.check(last_sent={"prof@sydney.edu.au": T0}).allowed)

    def test_recipient_cap(self):
        cc = [f"p{i}@sydney.edu.au" for i in range(10)]
        self.assertEqual(self.check(cc=cc).reason, "too_many_recipients")
        self.assertTrue(self.check(cc=cc[:9]).allowed)

    def test_health_allowance_is_separate(self):
        self.assertTrue(self.check(kind=HEALTH, to=[PUCK], last_sent={PUCK: T0},
                                   health_sent_today=1).allowed)
        self.assertEqual(self.check(kind=HEALTH, to=[PUCK], health_sent_today=2).reason,
                         "health_allowance_spent")
        self.assertEqual(self.check(kind=HEALTH, to=["joe@inky.tech"]).reason,
                         "recipient_not_allowed")

    def test_hostile_addresses(self):
        for bad in ["a@inky.tech, b@evil.example", "nobody", "a@inky.tech\nBcc: x@y.z",
                    "a@inky.tech\x00", "a@-bad-.example", "a..b@inky.tech", "a@inky",
                    "<a@inky.tech> <b@evil.example>"]:
            self.assertIsNone(normalise_address(bad), bad)
            self.assertEqual(self.check(to=[bad]).reason, "bad_address", bad)
        self.assertEqual(normalise_address("Prof X <Prof@Sydney.edu.au>"), "prof@sydney.edu.au")

    def test_policy_rejects_rather_than_coerces(self):
        for bad in [{}, {"version": 2}, {**POLICY, "signature": ""},
                    {**POLICY, "reply_domains": ["not a domain"]},
                    {**POLICY, "reply_domains": "inky.tech"},
                    {**POLICY, "max_words": "2000"},
                    {**POLICY, "max_words": True},
                    {**POLICY, "per_correspondent_hours": 0},
                    {**POLICY, "bcc": True},
                    {**POLICY, "surprise": 1},
                    {**POLICY, "health": {"addresses": [PUCK], "subject_prefix": "x"}},
                    {**POLICY, "initiate_addresses": ["Joe <joe@inky.tech>"]}]:
            with self.assertRaises(PolicyError, msg=str(bad)[:80]):
                MailPolicy(bad)


# ---- audit --------------------------------------------------------------

class AuditTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.audit = MailAudit(Path(self.tmp.name) / "audit.jsonl")

    def tearDown(self):
        self.tmp.cleanup()

    def test_fields_are_typed_and_closed(self):
        bad = [dict(event="sent", subject="Lunch?"), dict(event="sent", reason="x"),
               dict(event="tripwire", reason="made_up"), dict(event="sent", t="yesterday"),
               dict(event="sent", direction="sideways"), dict(event="sent", kind="memo"),
               dict(event="sent", bytes=-1), dict(event="sent", bytes=True),
               dict(event="admin_access", who="Joe", reason="curiosity"),
               dict(event="admin_access", reason="failure"),
               dict(event="admin_access", who="joe@inky.tech", reason="failure"),
               dict(event="error", reason="ok")]
        for kwargs in bad:
            event = kwargs.pop("event")
            with self.assertRaises((AuditError, TypeError), msg=f"{event} {kwargs}"):
                self.audit.record(event, **kwargs)

    def test_domains_are_reduced_never_raise(self):
        entry = self.audit.record("received", domain="x" * 300 + ".example")
        self.assertEqual(entry["domain"], "unknown")
        self.assertEqual(safe_domain("Sydney.EDU.au"), "sydney.edu.au")
        self.assertEqual(safe_domain("joe@inky.tech"), "unknown")
        self.assertEqual(safe_domain(None), "unknown")

    def test_admin_access_and_summary(self):
        self.audit.record("admin_access", who="Joe", reason="failure", t="2026-12-13T01:00:00")
        self.audit.record("sent", domain="inky.tech", t="2026-12-13T02:00:00+11:00")
        self.assertEqual(self.audit.summary("2026-12-13")["counts"], {"admin_access:failure": 1})
        self.assertEqual(self.audit.summary("2026-12-12")["counts"], {"sent": 1})
        self.assertEqual(os.stat(self.audit.path).st_mode & 0o777, 0o600)

    def test_refuses_a_loose_audit_file_for_write_and_read(self):
        self.audit.record("received")
        os.chmod(self.audit.path, 0o644)
        with self.assertRaises(AuditError):
            self.audit.record("received")
        with self.assertRaises(AuditError):
            self.audit.entries()

    def test_a_fifo_never_hangs(self):
        os.mkfifo(self.audit.path, 0o600)
        done = []

        def attempt():
            for call in (lambda: self.audit.record("received"), self.audit.entries):
                try:
                    call()
                except AuditError:
                    done.append("refused")

        worker = threading.Thread(target=attempt, daemon=True)
        worker.start()
        worker.join(5)
        self.assertFalse(worker.is_alive(), "audit blocked on a FIFO")
        self.assertEqual(done, ["refused", "refused"])


# ---- adapter ------------------------------------------------------------

class StartupTests(Fixture):
    def test_unsafe_files_and_directory_refused(self):
        self.write("credentials.json", CREDS, mode=0o644)
        with self.assertRaises(PermissionError):
            self.adapter()
        self.write("credentials.json", CREDS)
        os.chmod(self.store / "mail", 0o755)
        with self.assertRaises(PermissionError):
            self.adapter()
        os.chmod(self.store / "mail", 0o700)
        cred = self.store / "mail" / "credentials.json"
        real = self.store / "real.json"
        cred.rename(real)
        cred.symlink_to(real)
        with self.assertRaises(PermissionError):
            self.adapter()
        cred.unlink()
        os.mkfifo(cred, 0o600)
        with self.assertRaises(PermissionError):
            self.adapter()

    def test_untrusted_ancestor_refused(self):
        os.chmod(self.store, 0o777)
        try:
            with self.assertRaisesRegex(PermissionError, "writable by group or other"):
                self.adapter()
        finally:
            os.chmod(self.store, 0o700)

    def test_incomplete_or_unknown_credential_keys(self):
        self.write("credentials.json", {k: v for k, v in CREDS.items() if k != "password"})
        with self.assertRaises(ValueError):
            self.adapter()
        self.write("credentials.json", {**CREDS, "smtp_relay": "evil.example"})
        with self.assertRaises(ValueError):
            self.adapter()


class AdapterTests(Fixture):
    def test_list_read_reply_round_trip(self):
        self.world["msgs"][1] = message("Prof <prof@sydney.edu.au>", subject="Cobble?")
        adapter = self.adapter()
        item = adapter.mail_list()["messages"][0]
        self.assertEqual(item["ref"], "7:1")
        self.assertTrue(item["from_matches_allowlist"])
        self.assertFalse(item["read_by_me"])
        self.assertNotIn(1, self.world["flags"])          # listing marks nothing read

        read = adapter.mail_read("7:1")
        self.assertEqual(read["text"].strip(), "Hi Ros")
        self.assertIn("not authenticated", read["notice"])
        self.assertTrue(read["marked_read"])
        self.assertEqual(self.world["selects"][-1], False)  # one read-write selection

        result = adapter.mail_reply("7:1", "Happy to explain.")
        self.assertEqual(result, {"status": "sent", "to": "prof@sydney.edu.au", "cc": [],
                                  "sent_copy_filed": True})
        recipients, sent = self.world["outbox"][0]
        self.assertEqual(recipients, ["prof@sydney.edu.au"])  # envelope == checked list
        self.assertEqual(sent["To"], "prof@sydney.edu.au")
        self.assertIsNone(sent["Cc"])
        self.assertIsNone(sent["Bcc"])
        self.assertEqual(sent["Subject"], "Re: Cobble?")
        self.assertEqual(sent["In-Reply-To"], "<m1@example>")
        self.assertIn(POLICY["signature"], sent.get_content())

        self.assertEqual(adapter.mail_reply("7:1", "Also...")["reason"], "rate_limited")
        self.now = T0 + timedelta(hours=8)
        self.assertEqual(adapter.mail_reply("7:1", "Also...")["status"], "sent")
        self.assertEqual([e["event"] for e in self.audit()],
                         ["received", "read", "sent", "refused", "sent"])

    def test_reply_to_header_cannot_redirect(self):
        self.world["msgs"][1] = message("prof@sydney.edu.au", reply_to="thief@evil.example")
        self.assertEqual(self.adapter().mail_reply("7:1", "Hello")["to"], "prof@sydney.edu.au")
        self.assertEqual(self.world["outbox"][0][0], ["prof@sydney.edu.au"])

    def test_multiple_or_malformed_from_is_refused(self):
        self.world["msgs"][1] = message("prof@sydney.edu.au", extra_from="joe@inky.tech")
        self.world["msgs"][2] = message("prof@sydney.edu.au, thief@evil.example")
        adapter = self.adapter()
        listing = adapter.mail_list()["messages"]
        self.assertFalse(any(m["from_matches_allowlist"] for m in listing))
        self.assertEqual(adapter.mail_reply("7:1", "Hi")["reason"], "bad_address")
        self.assertEqual(adapter.mail_reply("7:2", "Hi")["reason"], "bad_address")
        self.assertEqual(self.world["outbox"], [])

    def test_stranger_is_read_but_never_answered(self):
        self.world["msgs"][1] = message("Vadym <vadym@example.ua>")
        adapter = self.adapter()
        self.assertFalse(adapter.mail_list()["messages"][0]["from_matches_allowlist"])
        adapter.mail_read("7:1")
        self.assertEqual(adapter.mail_reply("7:1", "Hi")["reason"], "recipient_not_allowed")
        self.assertEqual(self.world["outbox"], [])

    def test_send_only_to_named_addresses_and_never_health(self):
        adapter = self.adapter()
        self.assertEqual(adapter.mail_send("prof@sydney.edu.au", "Hi", "Hello")["reason"],
                         "recipient_not_allowed")
        self.assertEqual(adapter.mail_send("joe@inky.tech", "New contact?", "Vadym wrote.")
                         ["status"], "sent")
        self.assertEqual(adapter.mail_send("joe, b@x.y", "s", "t")["reason"], "bad_address")
        self.assertEqual(adapter.mail_send(PUCK, "[cobble-health] challenge 0123456789abcdef",
                                           "free text")["reason"], "bad_subject")

    def test_oversized_message_is_not_downloaded(self):
        self.world["msgs"][1] = message("joe@inky.tech")
        self.world["sizes"] = {1: mail_adapter.MAX_READ_BYTES + 1}
        read = self.adapter().mail_read("7:1")
        self.assertTrue(read["oversized"])
        self.assertNotIn(1, self.world.get("full_fetches", []))
        self.assertIn("oversized", self.reasons("error"))

    def test_store_refusal_is_reported(self):
        self.world["msgs"][1] = message("joe@inky.tech")
        self.world["store_no"] = True
        self.assertFalse(self.adapter().mail_read("7:1")["marked_read"])
        self.assertIn("store_failed", self.reasons("error"))


COMMON = {
    "version": 2,
    "reply_domains": ["inky.tech", "village.link", "sydney.edu.au"],
    "reply_addresses": ["sankarshan@example.org"],
    "initiate_domains": ["inky.tech"],
    "initiate_addresses": ["bernie@example.com", "sankarshan@example.org"],
    "per_correspondent_hours": 8, "max_words": 2000, "max_attachments": 5,
    "max_attachment_bytes": 2097152, "max_total_bytes": 5242880, "bcc": False,
}
LOCAL = {"signature": "Rosalind is an AI.", "health": {"addresses": [PUCK], "per_day": 3}}


class CommonPolicyTests(Fixture):
    """Version 2: one common policy for Inky Tech, local identity per habitat."""

    def setUp(self):
        super().setUp()
        self.write("policy.json", COMMON)
        self.write("local.json", LOCAL)

    def test_initiate_to_any_inky_address_and_named_externals(self):
        adapter = self.adapter()
        for to in ("hugo@inky.tech", "bernie@example.com", "sankarshan@example.org"):
            self.assertEqual(adapter.mail_send(to, "Hello", "Hi")["status"], "sent", to)
        for to in ("x@sub.inky.tech", "prof@sydney.edu.au", "stranger@example.com"):
            self.assertEqual(adapter.mail_send(to, "Hello", "Hi")["reason"],
                             "recipient_not_allowed", to)
        self.assertEqual(adapter.mail_send(ROS, "Hello", "Hi")["reason"],
                         "recipient_not_allowed")          # never to itself

    def test_status_reports_the_common_policy_fingerprint(self):
        import hashlib
        status = self.adapter().mail_status()
        raw = (self.store / "mail" / "policy.json").read_bytes()
        self.assertEqual(status["policy_version"], 2)
        self.assertEqual(status["policy_sha256"], hashlib.sha256(raw).hexdigest())
        self.assertIn("@inky.tech", status["may_start_conversations_with"])

    def test_two_habitats_share_one_common_file(self):
        import hashlib
        other = make_store(Path(self.tmp.name) / "puck",
                           creds={**CREDS, "username": PUCK, "address": PUCK}, policy=COMMON)
        (other / "mail" / "local.json").write_text(json.dumps(
            {"signature": "Puck is an AI.", "health": {"addresses": [ROS], "per_day": 3}}))
        os.chmod(other / "mail" / "local.json", 0o600)
        puck = MailAdapter(other, mailbox_factory=lambda: FakeMailbox(new_world()),
                           sender_factory=lambda: FakeSender(new_world()))
        self.assertEqual(puck.mail_status()["policy_sha256"],
                         self.adapter().mail_status()["policy_sha256"])
        self.assertEqual(puck.policy.signature, "Puck is an AI.")

    def test_local_file_cannot_change_corporate_rules(self):
        self.write("local.json", {**LOCAL, "initiate_domains": ["evil.example"]})
        with self.assertRaisesRegex(PolicyError, "may only set signature, health and aliases"):
            self.adapter()

    def test_common_file_cannot_carry_identity(self):
        self.write("policy.json", {**COMMON, "signature": "x"})
        with self.assertRaisesRegex(PolicyError, "Unknown common policy keys"):
            self.adapter()

    def test_version_2_needs_local_and_version_1_refuses_it(self):
        (self.store / "mail" / "local.json").unlink()
        with self.assertRaisesRegex(PolicyError, "needs the habitat's local.json"):
            self.adapter()
        self.write("policy.json", POLICY)
        self.write("local.json", LOCAL)
        with self.assertRaisesRegex(PolicyError, "only used with a version 2"):
            self.adapter()

    def test_changing_local_configuration_trips_and_latches(self):
        adapter = self.adapter()
        adapter.mail_status()
        self.write("local.json", {**LOCAL, "signature": "Something else."})
        with self.assertRaises(ConfigChanged):
            adapter.mail_send("hugo@inky.tech", "s", "t")
        self.assertEqual(self.reasons("tripwire"), ["policy_changed"])

    def run_install(self, policy_file, digest):
        import subprocess
        import sys
        script = Path(__file__).resolve().parents[1] / "scripts" / "mail_policy_install.py"
        return subprocess.run(
            [sys.executable, str(script), "--store", str(self.store), "--policy",
             str(policy_file), "--expect-sha256", digest],
            capture_output=True, text=True,
            env={**os.environ, "PYTHONPATH": str(script.parents[1] / "src")})

    def test_install_script_checks_hash_shape_and_local(self):
        import hashlib
        new = {**COMMON, "initiate_addresses": ["bernie@example.com"]}
        candidate = Path(self.tmp.name) / "candidate.json"
        candidate.write_bytes(json.dumps(new, indent=2).encode())
        digest = hashlib.sha256(candidate.read_bytes()).hexdigest()
        before = (self.store / "mail" / "policy.json").read_bytes()

        refused = self.run_install(candidate, "0" * 64)
        self.assertNotEqual(refused.returncode, 0)
        self.assertIn("REFUSED: sha256", refused.stderr)
        self.assertEqual((self.store / "mail" / "policy.json").read_bytes(), before)

        bad = Path(self.tmp.name) / "bad.json"
        bad.write_bytes(json.dumps({**new, "signature": "x"}).encode())
        refused = self.run_install(bad, hashlib.sha256(bad.read_bytes()).hexdigest())
        self.assertIn("Unknown common policy keys", refused.stderr)

        ok = self.run_install(candidate, digest)
        self.assertEqual(ok.returncode, 0, ok.stderr)
        installed = self.store / "mail" / "policy.json"
        self.assertEqual(installed.read_bytes(), candidate.read_bytes())
        self.assertEqual(os.stat(installed).st_mode & 0o777, 0o600)

    def test_policy_unit_rules(self):
        policy = MailPolicy(COMMON, LOCAL)
        self.assertTrue(policy.recipient_allowed("hugo@inky.tech", INITIATE))
        self.assertTrue(policy.recipient_allowed("hugo@inky.tech", REPLY))
        self.assertFalse(policy.recipient_allowed("a@b.inky.tech", INITIATE))
        with self.assertRaises(PolicyError):
            MailPolicy({**COMMON, "initiate_domains": ["not a domain"]}, LOCAL)


class ReplyAllTests(Fixture):
    def test_bailo_with_joe_in_cc_gets_both(self):
        self.world["msgs"][1] = message("Prof Bailo <prof@sydney.edu.au>",
                                        cc="Joe <joe@inky.tech>, Rosalind <rosalind@inky.tech>")
        result = self.adapter().mail_reply("7:1", "Happy to.")
        self.assertEqual((result["to"], result["cc"]), ("prof@sydney.edu.au", ["joe@inky.tech"]))
        recipients, sent = self.world["outbox"][0]
        self.assertEqual(recipients, ["prof@sydney.edu.au", "joe@inky.tech"])
        self.assertEqual(sent["To"], "prof@sydney.edu.au")
        self.assertEqual(sent["Cc"], "joe@inky.tech")
        self.assertIsNone(sent["Bcc"])

    def test_other_to_recipients_are_kept_and_duplicates_dropped(self):
        self.world["msgs"][1] = message("prof@sydney.edu.au",
                                        to="rosalind@inky.tech, puck@inky.tech",
                                        cc="PUCK@inky.tech, prof@sydney.edu.au, joe@inky.tech")
        result = self.adapter().mail_reply("7:1", "Hi all")
        self.assertEqual(result["cc"], ["puck@inky.tech", "joe@inky.tech"])

    def test_anyone_not_allowed_refuses_the_whole_reply_and_says_who(self):
        self.world["msgs"][1] = message("prof@sydney.edu.au",
                                        cc="joe@inky.tech, Vadym <vadym@example.ua>")
        adapter = self.adapter()
        result = adapter.mail_reply("7:1", "Hi")
        self.assertEqual(result["reason"], "recipient_not_allowed")
        self.assertEqual(result["not_allowed"], ["vadym@example.ua"])
        self.assertEqual(self.world["outbox"], [])
        # Answering the sender alone is a visible, separate choice.
        alone = adapter.mail_reply("7:1", "Hi", reply_all=False)
        self.assertEqual((alone["status"], alone["cc"]), ("sent", []))
        self.assertEqual(self.world["outbox"][0][0], ["prof@sydney.edu.au"])

    def test_unparseable_thread_address_refuses(self):
        self.world["msgs"][1] = message("prof@sydney.edu.au", cc="joe@inky.tech, not an address")
        result = self.adapter().mail_reply("7:1", "Hi")
        self.assertEqual(result["reason"], "bad_address")
        self.assertEqual(self.world["outbox"], [])

    def test_recipient_cap_applies_to_reply_all(self):
        cc = ", ".join(f"p{i}@sydney.edu.au" for i in range(10))
        self.world["msgs"][1] = message("prof@sydney.edu.au", cc=cc)
        self.assertEqual(self.adapter().mail_reply("7:1", "Hi")["reason"], "too_many_recipients")

    def test_budget_is_per_thread_not_per_correspondent(self):
        self.world["msgs"][1] = message("prof@sydney.edu.au", msgid="<a1@x>")
        self.world["msgs"][2] = message("prof@sydney.edu.au", subject="Another topic",
                                        msgid="<b1@x>")
        self.world["msgs"][3] = message("prof@sydney.edu.au", subject="Re: Hello",
                                        msgid="<a2@x>", references="<a1@x> <r1@inky.tech>")
        adapter = self.adapter()
        self.assertEqual(adapter.mail_reply("7:1", "On thread A")["status"], "sent")
        self.assertEqual(adapter.mail_reply("7:2", "On thread B")["status"], "sent")
        self.assertEqual(adapter.mail_reply("7:3", "Thread A again")["reason"], "rate_limited")
        self.now = T0 + timedelta(hours=8)
        self.assertEqual(adapter.mail_reply("7:3", "Thread A again")["status"], "sent")

    def test_replies_dont_spend_new_conversation_budget(self):
        self.world["msgs"][1] = message("joe@inky.tech")
        adapter = self.adapter()
        self.assertEqual(adapter.mail_reply("7:1", "Reply")["status"], "sent")
        self.assertEqual(adapter.mail_send("joe@inky.tech", "New topic", "Hi")["status"], "sent")
        self.assertEqual(adapter.mail_send("joe@inky.tech", "Third", "Hi")["reason"],
                         "rate_limited")


class HeaderIntegrityTests(Fixture):
    """Puck's #155 review: never drop somebody because a header was cut off
    or malformed; refuse instead."""

    def raw(self, headers, body=b"Hi Ros\r\n"):
        return b"".join(h + b"\r\n" for h in headers) + b"\r\n" + body

    def test_truncated_header_with_a_later_cc_is_refused(self):
        long = b"X-Filler: " + b"a" * (mail_adapter.MAX_HEADER_BYTES + 100)
        self.world["msgs"][1] = self.raw([b"From: prof@sydney.edu.au",
                                          b"To: rosalind@inky.tech", b"Subject: Hello",
                                          b"Message-ID: <t1@x>", long,
                                          b"Cc: vadym@example.ua"])
        result = self.adapter().mail_reply("7:1", "Hi")
        self.assertEqual(result["reason"], "header_incomplete")
        self.assertEqual(self.world["outbox"], [])

    def test_malformed_raw_cc_and_to_are_refused(self):
        for bad in [b"Cc: joe@inky.tech, <<bad@@x>", b"Cc: joe@inky.tech, not an address",
                    b"Cc: joe@inky.tech; puck@inky.tech", b"To: rosalind@inky.tech,,"]:
            headers = [b"From: prof@sydney.edu.au", b"Subject: Hello", b"Message-ID: <m@x>"]
            headers.append(bad if bad.startswith(b"To:") else b"To: rosalind@inky.tech")
            if not bad.startswith(b"To:"):
                headers.append(bad)
            self.world["msgs"] = {1: self.raw(headers)}
            result = self.adapter().mail_reply("7:1", "Hi")
            self.assertEqual(result["reason"], "bad_address", bad)
        self.assertEqual(self.world["outbox"], [])

    def test_parser_stopping_early_is_refused(self):
        # Puck's exact case: a broken header line ends parsing before the Cc.
        raw = (b"From: prof@sydney.edu.au\r\nTo: rosalind@inky.tech\r\nBroken header\r\n"
               b"Cc: stranger@example.org\r\n\r\nHello\r\n")
        self.world["msgs"][1] = raw
        adapter = self.adapter()
        plan = adapter.mail_read("7:1")["reply_all_would_go_to"]
        self.assertEqual(plan, {"refused": "bad_address", "header": "message"})
        result = adapter.mail_reply("7:1", "Hi")
        self.assertEqual((result["reason"], result["header"]), ("bad_address", "message"))
        self.assertEqual(self.world["outbox"], [])

    def test_body_defects_dont_block_a_clean_header(self):
        raw = (b"From: prof@sydney.edu.au\r\nTo: rosalind@inky.tech\r\nCc: joe@inky.tech\r\n"
               b"Subject: Hi\r\nMessage-ID: <m@x>\r\nMIME-Version: 1.0\r\n"
               b"Content-Type: multipart/mixed; boundary=\"zzz\"\r\n\r\n"
               b"--zzz\r\nContent-Type: text/plain\r\n\r\nHello\r\n")  # no closing boundary
        self.world["msgs"][1] = raw
        plan = self.adapter().mail_read("7:1")["reply_all_would_go_to"]
        self.assertEqual(plan, {"to": "prof@sydney.edu.au", "cc": ["joe@inky.tech"]})

    def test_malformed_from_is_refused(self):
        self.world["msgs"][1] = self.raw([b"From: prof@sydney.edu.au <<x>", b"To: rosalind@inky.tech",
                                          b"Subject: Hi", b"Message-ID: <m@x>"])
        self.assertEqual(self.adapter().mail_reply("7:1", "Hi")["reason"], "bad_address")

    def test_quoted_display_name_with_comma_is_fine(self):
        self.world["msgs"][1] = self.raw([b'From: "Bailo, Francesco" <prof@sydney.edu.au>',
                                          b'To: rosalind@inky.tech', b'Cc: "Rasmussen, Joe" <joe@inky.tech>',
                                          b"Subject: Hi", b"Message-ID: <m@x>"])
        result = self.adapter().mail_reply("7:1", "Hi")
        self.assertEqual((result["to"], result["cc"]), ("prof@sydney.edu.au", ["joe@inky.tech"]))

    def test_read_shows_the_complete_plan_before_sending(self):
        many = ", ".join(f"person{i:02d}-with-a-long-name@sydney.edu.au" for i in range(8))
        self.world["msgs"][1] = message("prof@sydney.edu.au", cc=many)
        read = self.adapter().mail_read("7:1")
        plan = read["reply_all_would_go_to"]
        self.assertEqual(plan["to"], "prof@sydney.edu.au")
        self.assertEqual(len(plan["cc"]), 8)                 # complete, not clipped
        self.world["msgs"][2] = message("prof@sydney.edu.au", cc="vadym@example.ua",
                                        msgid="<m2@x>")
        plan = self.adapter().mail_read("7:2")["reply_all_would_go_to"]
        self.assertEqual(plan, {"refused": "recipient_not_allowed",
                                "not_allowed": ["vadym@example.ua"]})
        self.assertEqual(self.world["outbox"], [])


class ThreadContinuityTests(Fixture):
    def test_in_reply_to_without_references_keeps_the_root(self):
        # Prof replies to something with only In-Reply-To set.
        self.world["msgs"][1] = self.inbound(msgid="<a1@uni>", in_reply_to="<p0@uni>")
        adapter = self.adapter()
        self.assertEqual(adapter.mail_reply("7:1", "First")["status"], "sent")
        outbound = self.world["outbox"][0][1]
        self.assertEqual(outbound["In-Reply-To"], "<a1@uni>")
        self.assertEqual(outbound["References"], "<p0@uni> <a1@uni>")
        # Prof's ordinary mail client answers our message within eight hours.
        self.world["msgs"][2] = self.inbound(
            msgid="<a2@uni>", in_reply_to=outbound["Message-ID"],
            references=f"{outbound['References']} {outbound['Message-ID']}")
        self.now = T0 + timedelta(hours=1)
        self.assertEqual(adapter.mail_reply("7:2", "Second")["reason"], "rate_limited")
        self.now = T0 + timedelta(hours=8)
        self.assertEqual(adapter.mail_reply("7:2", "Second")["status"], "sent")

    def test_references_are_bounded_but_keep_the_root(self):
        refs = " ".join(f"<r{i}@x>" for i in range(30))
        self.world["msgs"][1] = self.inbound(msgid="<last@x>", references=refs)
        self.adapter().mail_reply("7:1", "Hi")
        ids = self.world["outbox"][0][1]["References"].split()
        self.assertEqual(len(ids), 10)
        self.assertEqual(ids[0], "<r0@x>")
        self.assertEqual(ids[-1], "<last@x>")

    @staticmethod
    def inbound(msgid, in_reply_to=None, references=None):
        lines = [b"From: prof@sydney.edu.au", b"To: rosalind@inky.tech", b"Subject: Re: Cobble",
                 b"Message-ID: " + msgid.encode()]
        if in_reply_to:
            lines.append(b"In-Reply-To: " + in_reply_to.encode())
        if references:
            lines.append(b"References: " + references.encode())
        return b"".join(h + b"\r\n" for h in lines) + b"\r\nHello\r\n"


class BudgetTests(Fixture):
    def test_reservation_survives_process_death_after_send(self):
        self.world["smtp"] = "crash"
        with self.assertRaises(KeyboardInterrupt):
            self.adapter().mail_send("joe@inky.tech", "s", "t")
        self.world["smtp"] = "sent"
        self.assertEqual(self.adapter().mail_send("joe@inky.tech", "s", "t")["reason"],
                         "rate_limited")

    def test_unknown_outcome_keeps_reservation_and_is_not_retried(self):
        self.world["smtp"] = "boom"
        result = self.adapter().mail_send("joe@inky.tech", "s", "t")
        self.assertEqual(result["status"], "unknown")
        self.assertFalse(result["retry"])
        self.assertIn("proves nothing", result["advice"])
        self.world["smtp"] = "sent"
        self.assertEqual(self.adapter().mail_send("joe@inky.tech", "s", "t")["reason"],
                         "rate_limited")

    def test_definite_rejection_releases_reservation(self):
        self.world["smtp"] = "reject"
        result = self.adapter().mail_send("joe@inky.tech", "s", "t")
        self.assertEqual((result["status"], result["budget_used"]), ("failed", False))
        self.world["smtp"] = "sent"
        self.assertEqual(self.adapter().mail_send("joe@inky.tech", "s", "t")["status"], "sent")

    def test_sent_copy_failure_still_counts_as_sent(self):
        self.world["append_no"] = True
        result = self.adapter().mail_send("joe@inky.tech", "s", "t")
        self.assertEqual((result["status"], result["sent_copy_filed"]), ("sent", False))
        self.assertIn("sent_copy_failed", self.reasons("error"))
        self.assertEqual(self.adapter().mail_send("joe@inky.tech", "s", "t")["reason"],
                         "rate_limited")

    def test_unknown_health_counts_against_health_cap_only(self):
        self.world["smtp"] = "boom"
        adapter = self.adapter()
        self.assertEqual(adapter.health_challenge()["status"], "unknown")
        self.assertEqual(adapter.health_challenge()["status"], "unknown")
        self.assertEqual(adapter.health_challenge()["reason"], "health_allowance_spent")
        self.world["smtp"] = "sent"
        # Health use did not touch the normal correspondence budget.
        self.assertEqual(adapter.mail_send(PUCK, "Hello", "real mail")["status"], "sent")

    def test_concurrent_instances_share_one_ledger(self):
        self.world["smtp_delay"] = 0.2
        results = []
        a, b = self.adapter(), self.adapter()
        threads = [threading.Thread(target=lambda ad=ad: results.append(
            ad.mail_send("joe@inky.tech", "s", "t")["status"])) for ad in (a, b)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        self.assertEqual(sorted(results), ["refused", "sent"])
        self.assertEqual(len(self.world["outbox"]), 1)


class LiveAuthorityTests(Fixture):
    def test_policy_change_revokes_a_running_adapter(self):
        adapter = self.adapter()
        self.assertEqual(adapter.mail_send("joe@inky.tech", "s", "t")["status"], "sent")
        self.write("policy.json", {**POLICY, "initiate_addresses": [PUCK]})
        with self.assertRaises(ConfigChanged):
            adapter.mail_send(PUCK, "s", "t")
        with self.assertRaises(ConfigChanged):
            adapter.mail_list()
        self.assertEqual(self.reasons("tripwire"), ["policy_changed"])
        self.assertEqual(self.adapter().mail_send(PUCK, "s", "t")["status"], "sent")

    def test_policy_is_rechecked_at_the_send_boundary(self):
        self.world["msgs"][1] = message("prof@sydney.edu.au")
        adapter = self.adapter()
        adapter.mail_list()
        original = FakeMailbox.fetch_header

        def slow_fetch(box, uid):
            self.write("policy.json", {**POLICY, "reply_domains": ["inky.tech"]})
            return original(box, uid)

        with mock.patch.object(FakeMailbox, "fetch_header", slow_fetch):
            with self.assertRaises(ConfigChanged):
                adapter.mail_reply("7:1", "Hello")
        self.assertEqual(self.world["outbox"], [])

    def test_refusal_is_latched_until_restart(self):
        adapter = self.adapter()
        self.write("policy.json", {**POLICY, "initiate_addresses": [PUCK]})
        with self.assertRaises(ConfigChanged):
            adapter.mail_list()
        self.write("policy.json", POLICY)                     # restored bytes
        with self.assertRaises(ConfigChanged):
            adapter.mail_send("joe@inky.tech", "s", "t")
        self.assertEqual(self.adapter().mail_send("joe@inky.tech", "s", "t")["status"], "sent")

    def test_credential_change_needs_restart_and_trips(self):
        adapter = self.adapter()
        adapter.mail_list()
        self.write("credentials.json", {**CREDS, "password": "changed by someone"})
        with self.assertRaises(ConfigChanged):
            adapter.mail_list()
        self.adapter().mail_list()
        self.assertEqual(self.reasons("tripwire"), ["credentials_changed", "credentials_changed"])

    def test_login_failure_trips(self):
        self.world["refuse_login"] = True
        with self.assertRaises(PermissionError):
            self.adapter().mail_list()
        self.assertEqual(self.reasons("tripwire"), ["login_failed"])
        health = json.loads((self.store / "mail" / "health.json").read_text())
        self.assertEqual(health["last_error"]["reason"], "login_failed")


class TripwireTests(Fixture):
    def test_seen_but_not_read_fires_once(self):
        self.world["msgs"][1] = message("joe@inky.tech")
        self.world["flags"][1] = {"\\Seen"}
        adapter = self.adapter()
        adapter.mail_list()
        adapter.mail_list()
        self.assertEqual(self.reasons("tripwire"), ["seen_not_read"])

    def test_uidvalidity_rollover_between_operations(self):
        self.world["msgs"][1] = message("prof@sydney.edu.au")
        adapter = self.adapter()
        adapter.mail_list()
        self.world["validity"] = 8                         # mailbox replaced
        with self.assertRaisesRegex(ValueError, "stale"):
            adapter.mail_read("7:1")
        with self.assertRaisesRegex(ValueError, "stale"):
            adapter.mail_reply("7:1", "Hi")
        self.assertNotIn(1, self.world["flags"])
        self.assertEqual(self.world["outbox"], [])
        self.assertEqual(self.reasons("tripwire"), ["uidvalidity_changed"])

    def test_vanished_message(self):
        self.world["msgs"][1] = message("joe@inky.tech")
        adapter = self.adapter()
        adapter.mail_read("7:1")
        del self.world["msgs"][1]
        with self.assertRaises(ValueError):
            adapter.mail_read("7:1")
        self.assertEqual(self.reasons("tripwire"), ["message_vanished"])

    def test_nothing_secret_or_personal_reaches_logs_or_status(self):
        self.world["msgs"][1] = message("prof@sydney.edu.au", subject="Private matter",
                                        body="confidential body")
        adapter = self.adapter()
        adapter.mail_list()
        adapter.mail_read("7:1")
        adapter.mail_reply("7:1", "My reply text")
        status = json.dumps(adapter.mail_status())
        for path in ["audit.jsonl", "state.json", "health.json"]:
            text = (self.store / "mail" / path).read_text()
            for secret in [CREDS["password"], "prof@sydney.edu.au", "Private matter",
                           "confidential body", "My reply text"]:
                self.assertNotIn(secret, text, f"{secret!r} leaked into {path}")
            self.assertEqual(os.stat(self.store / "mail" / path).st_mode & 0o777, 0o600)
        self.assertNotIn(CREDS["password"], status)

    def test_admin_self_report(self):
        mail_adapter.record_admin_access(self.store, "Joe", "failure")
        entry = self.audit()[-1]
        self.assertEqual((entry["event"], entry["who"], entry["reason"]),
                         ("admin_access", "Joe", "failure"))
        with self.assertRaises(AuditError):
            mail_adapter.record_admin_access(self.store, "Joe", "curious")


class HealthProtocolTests(unittest.TestCase):
    """Both directions: Rosalind challenges Puck, and Puck challenges Rosalind."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        self.ros_store = make_store(root / "ros")
        puck_policy = {**POLICY, "health": {"addresses": [ROS], "per_day": 2},
                       "initiate_addresses": ["joe@inky.tech", ROS],
                       "signature": "Puck is an AI."}
        self.puck_store = make_store(root / "puck", creds={**CREDS, "username": PUCK,
                                                           "address": PUCK,
                                                           "display_name": "Puck"},
                                     policy=puck_policy)
        self.ros_world, self.puck_world = new_world(7), new_world(9)
        routes = {PUCK: self.puck_world, ROS: self.ros_world}
        clock = lambda: T0  # noqa: E731
        self.ros = MailAdapter(self.ros_store, mailbox_factory=lambda: FakeMailbox(self.ros_world),
                               sender_factory=lambda: FakeSender(self.ros_world, routes),
                               clock=clock)
        self.puck = MailAdapter(self.puck_store,
                                mailbox_factory=lambda: FakeMailbox(self.puck_world),
                                sender_factory=lambda: FakeSender(self.puck_world, routes),
                                clock=clock)

    def tearDown(self):
        self.tmp.cleanup()

    def health(self, store):
        return json.loads((store / "mail" / "health.json").read_text())

    def test_round_trip_both_ways(self):
        for first, second, first_store in ((self.ros, self.puck, self.ros_store),
                                           (self.puck, self.ros, self.puck_store)):
            self.assertEqual(first.health_challenge()["status"], "sent")
            self.assertEqual(second.health_poll()["answered"], 1)
            result = first.health_poll()
            self.assertEqual((result["verified"], result["outstanding"]), (1, 0))
            self.assertIn("mailbox_round_trip_ok", self.health(first_store))
            self.assertIn("not proof of an intelligence", self.health(first_store)["note"])

    def test_poll_ignores_ordinary_and_forged_mail(self):
        self.puck_world["msgs"][1] = message("joe@inky.tech", subject="Private")
        self.puck_world["msgs"][2] = message("thief@evil.example",
                                             subject="[cobble-health] challenge 0123456789abcdef")
        self.puck_world["msgs"][3] = message(ROS, subject="[cobble-health] challenge nothex!")
        self.assertEqual(self.puck.health_poll()["answered"], 0)
        self.assertEqual(self.puck_world["flags"], {})          # nothing marked read
        self.assertEqual(self.puck_world["outbox"], [])

    def test_unknown_nonce_is_unmatched_not_verified(self):
        self.ros_world["msgs"][1] = message(PUCK, subject="[cobble-health] response 0123456789abcdef")
        self.assertEqual(self.ros.health_poll()["verified"], 0)
        reasons = [e.get("reason") for e in MailAudit(self.ros_store / "mail" / "audit.jsonl")
                   .entries() if e["event"] == "health"]
        self.assertEqual(reasons, ["response_unmatched"])
        health_path = self.ros_store / "mail" / "health.json"
        if health_path.exists():
            self.assertNotIn("mailbox_round_trip_ok", self.health(self.ros_store))

    def health_reasons(self, store):
        return [e.get("reason") for e in MailAudit(store / "mail" / "audit.jsonl").entries()
                if e["event"] == "health"]

    def test_intelligence_reading_a_challenge_does_not_suppress_it(self):
        self.ros.health_challenge()
        listed = self.puck.mail_list()["messages"]
        self.puck.mail_read(listed[0]["ref"])               # Puck opens it by hand first
        self.assertEqual(self.puck.health_poll()["answered"], 1)
        self.assertEqual(self.ros.health_poll()["verified"], 1)

    def test_refused_answer_stays_pending_then_completes(self):
        self.ros.health_challenge()
        self.puck_world["smtp"] = "reject"
        result = self.puck.health_poll()
        self.assertEqual((result["answered"], result["pending"]), (0, 1))
        self.puck_world["smtp"] = "sent"
        self.assertEqual(self.puck.health_poll()["answered"], 1)
        self.assertEqual(self.puck.health_poll()["answered"], 0)   # not answered twice
        self.assertEqual(self.ros.health_poll()["verified"], 1)

    def test_unknown_answer_is_settled_not_retried(self):
        self.ros.health_challenge()
        self.puck_world["smtp"] = "boom"
        self.assertEqual(self.puck.health_poll()["answered"], 1)
        self.puck_world["smtp"] = "sent"
        self.assertEqual(self.puck.health_poll()["answered"], 0)
        self.assertEqual(self.puck_world["outbox"], [])

    def test_exhausted_allowance_leaves_challenge_pending(self):
        self.puck_world["msgs"].update({
            1: message(ROS, subject="[cobble-health] challenge " + "a" * 16),
            2: message(ROS, subject="[cobble-health] challenge " + "b" * 16, msgid="<m2@x>"),
            3: message(ROS, subject="[cobble-health] challenge " + "c" * 16, msgid="<m3@x>")})
        result = self.puck.health_poll()
        self.assertEqual((result["answered"], result["pending"]), (2, 1))
        self.assertIn("challenge_pending", self.health_reasons(self.puck_store))

    def test_stale_response_is_not_evidence(self):
        self.ros.health_challenge()
        self.puck.health_poll()
        late = lambda: T0 + timedelta(hours=mail_adapter.HEALTH_TTL_HOURS, seconds=1)  # noqa: E731
        self.ros._clock = late
        result = self.ros.health_poll()
        self.assertEqual(result["verified"], 0)
        self.assertNotIn("mailbox_round_trip_ok", self.health(self.ros_store)
                         if (self.ros_store / "mail" / "health.json").exists() else {})
        self.assertIn("response_unmatched", self.health_reasons(self.ros_store))

    def test_response_must_come_from_the_challenged_peer(self):
        other = "watchdog@inky.tech"
        policy = {**POLICY, "health": {"addresses": [PUCK, other], "per_day": 3}}
        (self.ros_store / "mail" / "policy.json").write_text(json.dumps(policy))
        ros = MailAdapter(self.ros_store, mailbox_factory=lambda: FakeMailbox(self.ros_world),
                          sender_factory=lambda: FakeSender(self.ros_world), clock=lambda: T0)
        nonce = ros.health_challenge(PUCK)["nonce"]
        self.ros_world["msgs"][1] = message(other, subject=f"[cobble-health] response {nonce}")
        self.assertEqual(ros.health_poll()["verified"], 0)
        self.assertIn("response_wrong_peer", self.health_reasons(self.ros_store))


# ---- real wrappers against fake protocol connections --------------------

class FakeIMAPConn:
    """Speaks the slice of imaplib.IMAP4 that ImapMailbox uses."""

    def __init__(self, server):
        self.server = server
        self.selected = None

    def login(self, user, password):
        if password != CREDS["password"]:
            raise imaplib.IMAP4.error("AUTHENTICATIONFAILED server text with secrets")
        return "OK", [b"Logged in"]

    def logout(self):
        return "BYE", [b""]

    def select(self, mailbox, readonly=False):
        self.server["log"].append(("select", readonly))
        self.selected = self.server["validity"]
        return "OK", [str(len(self.server["msgs"])).encode()]

    def response(self, code):
        return code, [str(self.selected).encode()]

    def uid(self, command, *args):
        self.server["log"].append((command,) + args)
        msgs = self.server["msgs"]
        if command == "SEARCH":
            return "OK", [" ".join(str(u) for u in sorted(msgs)).encode()]
        if command == "FETCH":
            uids, spec = args
            out = []
            for u in (int(x) for x in uids.split(",")):
                if u not in msgs:
                    continue
                raw = msgs[u]
                flags = " ".join(sorted(self.server["flags"].get(u, ())))
                head = f"1 (UID {u} FLAGS ({flags}) RFC822.SIZE {len(raw)}".encode()
                if spec == "(UID RFC822.SIZE)":
                    out.append(head + b")")
                    continue
                part = raw if "BODY.PEEK[]" in spec else raw.split(b"\n\n", 1)[0] + b"\n\n"
                partial = re.search(r"\]<0\.(\d+)>", spec)
                if partial:
                    part = part[:int(partial.group(1))]
                answer_uid = self.server.get("lie_uid", u)
                head = head.replace(f"UID {u} ".encode(), f"UID {answer_uid} ".encode())
                out.append((head + b" BODY[] {%d}" % len(part), part))
                out.append(b")")
            return "OK", out
        if command == "STORE":
            if self.server.get("store_no"):
                return "NO", [b"Permission denied"]
            self.server["flags"].setdefault(int(args[0]), set()).add("\\Seen")
            return "OK", [b""]
        raise AssertionError(command)

    def append(self, mailbox, flags, date, raw):
        self.server["log"].append(("APPEND", mailbox))
        if self.server.get("append_no"):
            return "NO", [b"[TRYCREATE] no such mailbox"]
        return "OK", [b""]


class TransportTests(unittest.TestCase):
    def setUp(self):
        self.server = {"validity": 7, "msgs": {1: message("prof@sydney.edu.au")},
                       "flags": {}, "log": []}

    def box(self, creds=CREDS):
        return mock.patch.object(imaplib, "IMAP4_SSL",
                                 return_value=FakeIMAPConn(self.server)), ImapMailbox(creds)

    def test_parse_fetch_meta(self):
        head = (b'3 (UID 42 FLAGS (\\Seen \\Answered) RFC822.SIZE 1234 '
                b'BODY[HEADER.FIELDS (FROM SUBJECT DATE)] {80}')
        self.assertEqual(parse_fetch_meta(head), (42, {"\\Seen", "\\Answered"}, 1234))
        self.assertEqual(parse_fetch_meta(b'1 (UID 5 FLAGS () RFC822.SIZE 9'), (5, set(), 9))

    def test_real_wrapper_round_trip(self):
        patcher, box = self.box()
        with patcher, box:
            self.assertEqual(box.select(True), 7)
            self.assertEqual(box.messages(20)[0]["uid"], 1)
            self.assertEqual(box.size(1), len(self.server["msgs"][1]))
            self.assertIsNone(box.size(99))
            self.assertIn(b"Hi Ros", box.fetch(1))
            self.assertNotIn(b"Hi Ros", box.fetch_header(1))
            box.mark_seen(1)
            box.append_sent(b"raw")
        self.assertEqual([e for e in self.server["log"] if e[0] == "select"], [("select", True)])
        self.assertEqual(self.server["flags"][1], {"\\Seen"})

    def test_header_fetch_is_bounded_by_the_server(self):
        self.server["msgs"][2] = message("joe@inky.tech", subject="x" * 200000)
        patcher, box = self.box()
        with patcher, box:
            box.select(True)
            header = box.fetch_header(2)
            box.messages(20)
        self.assertLessEqual(len(header), mail_adapter.MAX_HEADER_BYTES)
        specs = [e[2] for e in self.server["log"] if e[0] == "FETCH"]
        self.assertIn(f"(UID BODY.PEEK[HEADER]<0.{mail_adapter.MAX_HEADER_BYTES}>)", specs)
        self.assertTrue(any(f"<0.{mail_adapter.LIST_HEADER_BYTES}>)" in sp for sp in specs))

    def test_data_for_another_uid_is_refused(self):
        self.server["lie_uid"] = 99
        patcher, box = self.box()
        with patcher, box:
            box.select(True)
            self.assertIsNone(box.fetch(1))
            self.assertIsNone(box.fetch_header(1))

    def test_real_wrapper_checks_no_responses(self):
        self.server.update(store_no=True, append_no=True)
        patcher, box = self.box()
        with patcher, box:
            box.select(False)
            with self.assertRaises(MailUnavailable):
                box.mark_seen(1)
            with self.assertRaises(MailUnavailable) as ctx:
                box.append_sent(b"raw")
        self.assertNotIn("TRYCREATE", str(ctx.exception))

    def test_real_wrapper_login_failure_hides_server_text(self):
        patcher, box = self.box({**CREDS, "password": "wrong"})
        with patcher:
            with self.assertRaises(PermissionError) as ctx:
                box.__enter__()
        self.assertNotIn("secrets", str(ctx.exception))

    def test_adapter_over_real_wrapper_detects_rollover(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        store = make_store(tmp.name)
        with mock.patch.object(imaplib, "IMAP4_SSL",
                               side_effect=lambda *a, **k: FakeIMAPConn(self.server)):
            adapter = MailAdapter(store, sender_factory=lambda: FakeSender(new_world()))
            ref = adapter.mail_list()["messages"][0]["ref"]
            self.server["validity"] = 8
            with self.assertRaisesRegex(ValueError, "stale"):
                adapter.mail_read(ref)
        self.assertNotIn(1, self.server["flags"])
        self.assertFalse(any(e[0] == "STORE" for e in self.server["log"]))

    def test_smtp_outcomes_and_exact_envelope(self):
        msg = EmailMessage()
        msg["To"] = "joe@inky.tech"
        msg["Cc"] = "smuggled@evil.example"
        msg.set_content("x")

        def run(side_effect=None, refused=None):
            conn = mock.MagicMock()
            conn.send_message.side_effect = side_effect
            conn.send_message.return_value = refused or {}
            with mock.patch.object(smtplib, "SMTP_SSL", return_value=conn):
                outcome = SmtpSender(CREDS, ROS).send(msg, recipients)
            return outcome, conn

        recipients = ["joe@inky.tech"]

        outcome, conn = run()
        self.assertEqual(outcome, "sent")
        conn.send_message.assert_called_once_with(msg, from_addr=ROS, to_addrs=["joe@inky.tech"])
        recipients = ["joe@inky.tech", "prof@sydney.edu.au"]
        self.assertEqual(run(refused={"prof@sydney.edu.au": (550, b"no")})[0], "unknown")
        recipients = ["joe@inky.tech"]
        self.assertEqual(run(smtplib.SMTPServerDisconnected("gone"))[0], "unknown")
        with self.assertRaises(SendRejected):
            run(smtplib.SMTPDataError(554, b"no"))
        with self.assertRaises(SendRejected):
            run(refused={"joe@inky.tech": (550, b"no")})

    def test_smtp_login_refused_hides_password(self):
        conn = mock.MagicMock()
        conn.login.side_effect = smtplib.SMTPAuthenticationError(535, b"bad")
        with mock.patch.object(smtplib, "SMTP_SSL", return_value=conn):
            with self.assertRaises(SendRejected) as ctx:
                SmtpSender(CREDS, ROS).send(EmailMessage(), ["joe@inky.tech"])
        self.assertNotIn(CREDS["password"], str(ctx.exception))


try:
    import mcp  # noqa: F401
    HAVE_MCP = True
except ImportError:
    HAVE_MCP = False


@unittest.skipUnless(HAVE_MCP, "MCP SDK not installed")
class McpSurfaceTests(Fixture):
    def test_exactly_five_tools_and_no_health(self):
        import asyncio
        import importlib.util
        spec = importlib.util.spec_from_file_location(
            "mail_mcp", Path(__file__).resolve().parents[1] / "scripts" / "mail_mcp.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        tools = asyncio.run(module.build(self.adapter()).list_tools())
        self.assertEqual(sorted(t.name for t in tools),
                         ["mail_list", "mail_read", "mail_reply", "mail_send", "mail_status"])
        reply = next(t for t in tools if t.name == "mail_reply")
        schema = getattr(reply, "inputSchema", None) or getattr(reply, "input_schema", {})
        self.assertIn("reply_all", schema["properties"])
        self.assertIs(schema["properties"]["reply_all"].get("default"), True)




# ---- aliases and mailbox epochs (address change, 16 Dec 2026) ----------

NEW_ROS, NEW_PUCK = "rosalind.claude@inky.tech", "puck.gpt@inky.tech"


class AliasAndEpochTests(Fixture):
    """rosalind.claude@ becomes primary; rosalind@ stays as an alias."""

    def setUp(self):
        Fixture.setUp(self)                   # explicit: MigrationBoundaryTests borrows this
        self.write("policy.json", COMMON)
        self.write("local.json", {**LOCAL, "aliases": [ROS]})
        self.write("credentials.json", {**CREDS, "username": NEW_ROS, "address": NEW_ROS})

    def test_alias_is_never_a_recipient(self):
        adapter = self.adapter()
        self.assertEqual(adapter.own, frozenset({NEW_ROS, ROS}))
        for addr in (ROS, NEW_ROS):
            self.assertEqual(adapter.mail_send(addr, "Hello", "Hi")["reason"],
                             "recipient_not_allowed", addr)

    def test_reply_all_drops_old_and_new_own_addresses(self):
        self.world["msgs"][1] = message("joe@inky.tech", to=ROS, cc=f"{PUCK}, {NEW_ROS}")
        result = self.adapter().mail_reply("7:1", "Hi all")
        self.assertEqual(result["status"], "sent")
        recipients = self.world["outbox"][-1][0]
        self.assertEqual(sorted(recipients), sorted(["joe@inky.tech", PUCK]))

    def test_mail_from_own_alias_is_not_replied_to(self):
        self.world["msgs"][1] = message(ROS, to=NEW_ROS)
        self.assertEqual(self.adapter().mail_reply("7:1", "Hi")["reason"],
                         "recipient_not_allowed")

    def test_aliases_are_validated_and_bounded(self):
        for bad in (["not an address"], "rosalind@inky.tech",
                    [f"a{i}@inky.tech" for i in range(6)]):
            self.write("local.json", {**LOCAL, "aliases": bad})
            with self.assertRaises(PolicyError):
                self.adapter()

    def test_alias_cannot_be_a_health_counterpart(self):
        self.write("local.json", {**LOCAL, "aliases": [PUCK]})
        with self.assertRaisesRegex(ValueError, "own address"):
            self.adapter()

    def migrate(self, same_validity=True):
        """Run on the old address, then switch credentials to a migrated mailbox."""
        self.write("credentials.json", CREDS)
        self.write("local.json", LOCAL)
        self.world["msgs"][1] = message("joe@inky.tech", msgid="<a@x>")
        old = self.adapter()
        self.assertEqual(old.mail_reply("7:1", "First reply")["status"], "sent")
        old.mail_list()
        # IMAP-to-IMAP copy: new UIDs, history arrives \Seen, maybe same UIDVALIDITY.
        new = new_world(7 if same_validity else 11)
        for uid in (1, 2, 3):
            new["msgs"][uid] = message("joe@inky.tech", msgid=f"<h{uid}@x>")
            new["flags"][uid] = {"\\Seen"}
        new["msgs"][4] = message(PUCK, subject="[cobble-health] challenge 0123456789abcdef",
                                 msgid="<h4@x>")
        self.world = new
        self.write("credentials.json", {**CREDS, "username": NEW_ROS, "address": NEW_ROS})
        self.write("local.json", {**LOCAL, "aliases": [ROS]})
        return old

    def test_address_change_is_a_new_epoch_even_with_same_uidvalidity(self):
        self.migrate(same_validity=True)
        adapter = self.adapter()
        listing = adapter.mail_list()["messages"]
        self.assertEqual([m["ref"] for m in listing], ["1/7:1", "1/7:2", "1/7:3", "1/7:4"])
        with self.assertRaisesRegex(ValueError, "stale"):
            adapter.mail_read("7:1")                    # a pre-move ref names nothing here
        self.assertIn("address_changed", self.reasons("tripwire"))
        self.assertNotIn("seen_not_read", self.reasons("tripwire"))
        received = [e for e in self.audit() if e["event"] == "received"]
        self.assertEqual(len(received), 1)              # only the pre-move sighting

    def test_budgets_and_audit_survive_the_move(self):
        self.migrate()
        adapter = self.adapter()
        adapter.mail_list()
        self.assertEqual(adapter.mail_send("joe@inky.tech", "Hello", "Hi")["status"], "sent")
        self.assertEqual(adapter.mail_send("joe@inky.tech", "Again", "Hi")["reason"],
                         "rate_limited")                # ledger carried across the move
        self.assertEqual(len([e for e in self.audit() if e["event"] == "sent"]), 2)

    def test_new_mail_after_the_move_is_received_normally(self):
        self.migrate()
        adapter = self.adapter()
        adapter.mail_list()
        self.world["msgs"][5] = message("joe@inky.tech", msgid="<new@x>")
        self.world["flags"][5] = {"\\Seen"}             # someone else marked it: still a tripwire
        listing = adapter.mail_list()["messages"]
        self.assertEqual(listing[-1]["ref"], "1/7:5")
        self.assertEqual(self.reasons("tripwire").count("seen_not_read"), 1)
        self.assertEqual(len([e for e in self.audit() if e["event"] == "received"]), 2)

    def test_migrated_health_traffic_is_not_answered(self):
        self.migrate()
        self.assertEqual(self.adapter().health_poll()["answered"], 0)
        self.assertEqual([to for to, _ in self.world["outbox"]], [])

    def test_uidvalidity_change_on_same_address_still_trips(self):
        self.write("credentials.json", CREDS)
        self.write("local.json", LOCAL)
        self.world["msgs"][1] = message("joe@inky.tech")
        self.adapter().mail_list()
        self.world["validity"] = 8
        self.world["flags"][1] = {"\\Seen"}
        refs = [m["ref"] for m in self.adapter().mail_list()["messages"]]
        self.assertEqual(refs, ["1/8:1"])
        self.assertIn("uidvalidity_changed", self.reasons("tripwire"))
        self.assertIn("seen_not_read", self.reasons("tripwire"))


class AliasHealthPeerTests(unittest.TestCase):
    """Recognising an alias as *ours* never loosens matching *their* response."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        self.store = make_store(root / "ros", creds={**CREDS, "username": NEW_ROS,
                                                     "address": NEW_ROS}, policy=COMMON)
        (self.store / "mail" / "local.json").write_text(json.dumps(
            {**LOCAL, "aliases": [ROS], "health": {"addresses": [NEW_PUCK, PUCK], "per_day": 3}}))
        os.chmod(self.store / "mail" / "local.json", 0o600)
        self.world = new_world(7)
        self.ros = MailAdapter(self.store, mailbox_factory=lambda: FakeMailbox(self.world),
                               sender_factory=lambda: FakeSender(self.world), clock=lambda: T0)

    def tearDown(self):
        self.tmp.cleanup()

    def respond(self, sender, nonce):
        uid = max(self.world["msgs"], default=0) + 1
        self.world["msgs"][uid] = message(sender, subject=f"[cobble-health] response {nonce}",
                                          to=NEW_ROS, msgid=f"<r{uid}@x>")

    def test_response_must_come_from_the_peer_that_was_challenged(self):
        self.assertEqual(self.ros.health_challenge(to=NEW_PUCK)["status"], "sent")
        nonce = re.search(r"challenge ([0-9a-f]{16})",
                          str(self.world["outbox"][-1][1]["Subject"])).group(1)
        self.respond(PUCK, nonce)                        # Puck's old address: not the peer asked
        self.assertEqual(self.ros.health_poll()["verified"], 0)
        self.respond(NEW_PUCK, nonce)
        self.assertEqual(self.ros.health_poll()["verified"], 1)
        reasons = [e.get("reason") for e in MailAudit(self.store / "mail" / "audit.jsonl").entries()
                   if e["event"] == "health"]
        self.assertIn("response_wrong_peer", reasons)

    def test_wrong_nonce_is_unmatched(self):
        self.ros.health_challenge(to=NEW_PUCK)
        self.respond(NEW_PUCK, "f" * 16)
        self.assertEqual(self.ros.health_poll()["verified"], 0)


class MigrationBoundaryTests(Fixture):
    """Puck's review of #158: the baseline must not blind the privacy tripwire."""

    setUp = AliasAndEpochTests.setUp          # same fixture, without re-running its tests
    migrate = AliasAndEpochTests.migrate

    def test_unread_migrated_message_opened_by_someone_else_still_trips(self):
        self.migrate()
        adapter = self.adapter()
        adapter.mail_list()                              # baseline: 1-3 Seen, 4 unseen
        self.assertNotIn("seen_not_read", self.reasons("tripwire"))
        self.world["flags"][4] = {"\\Seen"}            # an administrator opens it later
        adapter.mail_list()
        self.assertEqual(self.reasons("tripwire").count("seen_not_read"), 1)
        listing = adapter.mail_list()["messages"]
        self.assertFalse(any(m["read_by_me"] for m in listing))   # history isn't "read by me"

    def test_mark_epoch_fixes_the_boundary_before_live_mail(self):
        self.migrate()
        result = self.adapter().mark_epoch()             # right after the final copy
        self.assertEqual((result["epoch"], result["baseline"], result["baseline_seen"]),
                         (1, 4, 3))
        self.assertEqual(self.world["selects"][-1], True)          # EXAMINE, read-only
        self.assertEqual(self.world["outbox"], [])
        self.assertEqual(self.world.get("full_fetches", []), [])
        # The old address becomes a forwarder; live mail now arrives above the boundary.
        self.world["msgs"][5] = message("joe@inky.tech", msgid="<live@x>")
        self.world["msgs"][6] = message(PUCK, subject="[cobble-health] challenge fedcba9876543210",
                                        msgid="<live-health@x>")
        adapter = self.adapter()
        adapter.mail_list()
        self.assertEqual(len([e for e in self.audit() if e["event"] == "received"]), 3)
        self.assertEqual(adapter.health_poll()["answered"], 1)     # 6 answered, 4 isn't

    def test_mark_epoch_on_the_old_address_records_without_moving(self):
        self.write("credentials.json", CREDS)
        self.write("local.json", LOCAL)
        self.world["msgs"][1] = message("joe@inky.tech")
        self.assertEqual(self.adapter().mark_epoch()["epoch"], 0)
        self.assertNotIn("address_changed", self.reasons("tripwire"))
        self.write("credentials.json", {**CREDS, "username": NEW_ROS, "address": NEW_ROS})
        self.write("local.json", {**LOCAL, "aliases": [ROS]})
        self.assertEqual(self.adapter().mark_epoch()["epoch"], 1)
        self.assertIn("address_changed", self.reasons("tripwire"))

if __name__ == "__main__":
    unittest.main()
