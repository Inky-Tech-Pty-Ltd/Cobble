"""Offline tests for the restricted mail adapter, its policy and its audit.

No network: IMAP and SMTP are replaced by in-memory fakes. These tests do not
claim the real Crazy Domains server behaves like the fakes; the first live
round trip is a separate, recorded step (docs/mail-adapter.md).
"""
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
import json
import os
from pathlib import Path
import smtplib
import tempfile
import unittest
from unittest import mock

from cobble import mail_adapter
from cobble.mail_adapter import MailAdapter, MailUnavailable, parse_fetch_meta
from cobble.mail_audit import AuditError, MailAudit
from cobble.mail_policy import HEALTH, INITIATE, REPLY, MailPolicy, PolicyError

T0 = datetime(2026, 12, 13, 0, 0, tzinfo=timezone.utc)

POLICY = {
    "version": 1,
    "reply_domains": ["inky.tech", "village.link", "sydney.edu.au"],
    "reply_addresses": ["sankarshan@example.org"],
    "initiate_addresses": ["joe@inky.tech", "puck@inky.tech"],
    "health": {"addresses": ["puck@inky.tech"], "subject_prefix": "[cobble-health]",
               "per_day": 2},
    "signature": "Rosalind is an AI. Her mail is processed by her model suppliers.",
}
CREDS = {"imap_host": "mail.example", "imap_port": 993, "smtp_host": "mail.example",
         "smtp_port": 465, "username": "rosalind@inky.tech",
         "password": "correct horse battery staple", "address": "rosalind@inky.tech",
         "display_name": "Rosalind"}


def message(uid_from, subject="Hello", body="Hi Ros", reply_to=None, msgid=None):
    msg = EmailMessage()
    msg["From"] = uid_from
    msg["To"] = "rosalind@inky.tech"
    msg["Subject"] = subject
    msg["Date"] = "Sat, 12 Dec 2026 10:00:00 +1100"
    msg["Message-ID"] = msgid or "<m1@example>"
    if reply_to:
        msg["Reply-To"] = reply_to
    msg.set_content(body)
    return msg.as_bytes()


class FakeMailbox:
    def __init__(self, world):
        self.world = world

    def __enter__(self):
        if self.world.get("refuse_login"):
            raise PermissionError("IMAP login refused")
        return self

    def __exit__(self, *exc):
        return False

    def uidvalidity(self):
        return self.world["validity"]

    def messages(self, limit):
        out = []
        for uid in sorted(self.world["msgs"])[-limit:]:
            raw = self.world["msgs"][uid]
            header = raw.split(b"\n\n", 1)[0]
            out.append({"uid": uid, "flags": set(self.world["flags"].get(uid, ())),
                        "size": len(raw), "header": header})
        return out

    def fetch(self, uid):
        return self.world["msgs"].get(uid)

    def mark_seen(self, uid):
        self.world["flags"].setdefault(uid, set()).add("\\Seen")

    def append_sent(self, raw):
        self.world["sent_folder"].append(raw)


class FakeSender:
    def __init__(self, world):
        self.world = world

    def send(self, msg):
        outcome = self.world.get("smtp", "sent")
        if outcome == "fail":
            raise MailUnavailable("SMTP server rejected the message")
        self.world["outbox"].append(msg)
        return outcome


class Fixture(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = Path(self.tmp.name)
        (self.store / "mail").mkdir()
        self.write_creds(CREDS)
        (self.store / "mail" / "policy.json").write_text(json.dumps(POLICY))
        self.now = T0
        self.world = {"validity": 7, "msgs": {}, "flags": {}, "outbox": [],
                      "sent_folder": []}

    def tearDown(self):
        self.tmp.cleanup()

    def write_creds(self, creds, mode=0o600):
        path = self.store / "mail" / "credentials.json"
        path.write_text(json.dumps(creds))
        os.chmod(path, mode)

    def adapter(self):
        return MailAdapter(self.store, mailbox_factory=lambda: FakeMailbox(self.world),
                           sender_factory=lambda: FakeSender(self.world),
                           clock=lambda: self.now)

    def audit(self):
        return MailAudit(self.store / "mail" / "audit.jsonl").entries()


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

    def test_bcc_refused(self):
        self.assertEqual(self.check(bcc=["joe@inky.tech"]).reason, "bcc_disabled")

    def test_every_cc_must_be_allowed(self):
        self.assertEqual(self.check(cc=["vadym@example.ua"]).reason, "recipient_not_allowed")

    def test_word_and_attachment_limits(self):
        self.assertEqual(self.check(text="w " * 2001).reason, "too_many_words")
        self.assertTrue(self.check(text="w " * 2000).allowed)
        six = [("a", 1)] * 6
        self.assertEqual(self.check(attachments=six).reason, "too_many_attachments")
        self.assertEqual(self.check(attachments=[("a", 2 * 1024 * 1024 + 1)]).reason,
                         "attachment_too_large")
        three = [("a", 2 * 1024 * 1024)] * 3
        self.assertEqual(self.check(attachments=three).reason, "attachments_too_large")

    def test_one_per_correspondent_per_window(self):
        last = {"prof@sydney.edu.au": T0 - timedelta(hours=7, minutes=59)}
        self.assertEqual(self.check(last_sent=last).reason, "rate_limited")
        last = {"prof@sydney.edu.au": T0 - timedelta(hours=8)}
        self.assertTrue(self.check(last_sent=last).allowed)

    def test_health_allowance_is_separate(self):
        recent = {"puck@inky.tech": T0}
        self.assertTrue(self.check(kind=HEALTH, to=["puck@inky.tech"], last_sent=recent,
                                   health_sent_today=1).allowed)
        self.assertEqual(self.check(kind=HEALTH, to=["puck@inky.tech"],
                                    health_sent_today=2).reason, "health_allowance_spent")
        self.assertEqual(self.check(kind=HEALTH, to=["joe@inky.tech"]).reason,
                         "recipient_not_allowed")

    def test_hostile_addresses(self):
        for bad in ["a@inky.tech, b@evil.example", "nobody", "a@inky.tech\nBcc: x@y.z"]:
            self.assertEqual(self.check(to=[bad]).reason, "bad_address", bad)

    def test_policy_fails_closed(self):
        for bad in [{}, {"version": 2}, {**POLICY, "signature": ""},
                    {**POLICY, "reply_domains": ["not a domain"]}]:
            with self.assertRaises(PolicyError):
                MailPolicy(bad)


class AuditTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.audit = MailAudit(Path(self.tmp.name) / "audit.jsonl")

    def tearDown(self):
        self.tmp.cleanup()

    def test_refuses_content(self):
        with self.assertRaises(AuditError):
            self.audit.record("sent", domain="joe@inky.tech")
        with self.assertRaises(AuditError):
            self.audit.record("sent", subject="Lunch?")
        with self.assertRaises(AuditError):
            self.audit.record("sent", reason="x" * 65)
        with self.assertRaises(AuditError):
            self.audit.record("tripwire", reason="made_up")
        with self.assertRaises(AuditError):
            self.audit.record("admin_access", who="Joe", reason="curiosity")

    def test_admin_access_and_summary(self):
        self.audit.record("admin_access", who="Joe", reason="failure", t="2026-12-13T01:00:00")
        self.audit.record("sent", domain="inky.tech", t="2026-12-13T02:00:00")
        summary = self.audit.summary("2026-12-13")
        self.assertEqual(summary["counts"], {"admin_access:failure": 1, "sent": 1})
        self.assertEqual(os.stat(self.audit.path).st_mode & 0o777, 0o600)


class AdapterTests(Fixture):
    def test_loose_or_incomplete_credentials_refused(self):
        self.write_creds(CREDS, mode=0o644)
        with self.assertRaises(PermissionError):
            self.adapter()
        self.write_creds({k: v for k, v in CREDS.items() if k != "password"})
        with self.assertRaises(ValueError):
            self.adapter()

    def test_list_read_reply_round_trip(self):
        self.world["msgs"][1] = message("Prof <prof@sydney.edu.au>", subject="Cobble?")
        adapter = self.adapter()
        listing = adapter.mail_list()
        item = listing["messages"][0]
        self.assertEqual(item["ref"], "7:1")
        self.assertTrue(item["known_correspondent"])
        self.assertFalse(item["read_by_me"])
        self.assertNotIn(1, self.world["flags"])  # listing marks nothing read

        read = adapter.mail_read("7:1")
        self.assertEqual(read["text"].strip(), "Hi Ros")
        self.assertIn("untrusted", read["notice"])
        self.assertIn("\\Seen", self.world["flags"][1])

        result = adapter.mail_reply("7:1", "Happy to explain.")
        self.assertEqual(result, {"status": "sent", "to": "prof@sydney.edu.au"})
        sent = self.world["outbox"][0]
        self.assertEqual(sent["To"], "prof@sydney.edu.au")
        self.assertEqual(sent["Subject"], "Re: Cobble?")
        self.assertEqual(sent["In-Reply-To"], "<m1@example>")
        self.assertIsNone(sent["Bcc"])
        self.assertIn(POLICY["signature"], sent.get_content())
        self.assertEqual(len(self.world["sent_folder"]), 1)

        # A second reply within eight hours is refused, then allowed after.
        self.assertEqual(adapter.mail_reply("7:1", "Also...")["reason"], "rate_limited")
        self.now = T0 + timedelta(hours=8)
        self.assertEqual(adapter.mail_reply("7:1", "Also...")["status"], "sent")

        events = [e["event"] for e in self.audit()]
        self.assertEqual(events, ["received", "read", "sent", "refused", "sent"])

    def test_reply_to_header_cannot_redirect(self):
        self.world["msgs"][1] = message("prof@sydney.edu.au", reply_to="thief@evil.example")
        result = self.adapter().mail_reply("7:1", "Hello")
        self.assertEqual(result["to"], "prof@sydney.edu.au")
        self.assertEqual(self.world["outbox"][0]["To"], "prof@sydney.edu.au")

    def test_stranger_is_read_but_never_answered(self):
        self.world["msgs"][1] = message("Vadym <vadym@example.ua>")
        adapter = self.adapter()
        self.assertFalse(adapter.mail_list()["messages"][0]["known_correspondent"])
        adapter.mail_read("7:1")
        self.assertEqual(adapter.mail_reply("7:1", "Hi")["reason"], "recipient_not_allowed")
        self.assertEqual(self.world["outbox"], [])

    def test_send_only_to_named_addresses(self):
        adapter = self.adapter()
        self.assertEqual(adapter.mail_send("prof@sydney.edu.au", "Hi", "Hello")["reason"],
                         "recipient_not_allowed")
        self.assertEqual(adapter.mail_send("joe@inky.tech", "New contact?", "Vadym wrote.")
                         ["status"], "sent")
        self.assertEqual(adapter.mail_send("joe, b@x.y", "s", "t")["reason"], "bad_address")

    def test_health_challenges_use_their_own_allowance(self):
        adapter = self.adapter()
        self.assertEqual(adapter.mail_send("puck@inky.tech", "Hello", "real mail")["status"],
                         "sent")
        for _ in range(2):
            self.assertEqual(adapter.mail_send("puck@inky.tech", "[cobble-health] ping",
                                               "challenge")["status"], "sent")
        self.assertEqual(adapter.mail_send("puck@inky.tech", "[cobble-health] ping",
                                           "challenge")["reason"], "health_allowance_spent")

    def test_unknown_smtp_outcome_is_not_retried_and_counts(self):
        self.world["smtp"] = "unknown"
        adapter = self.adapter()
        result = adapter.mail_send("joe@inky.tech", "s", "t")
        self.assertEqual(result["status"], "unknown")
        self.assertFalse(result["retry"])
        self.world["smtp"] = "sent"
        self.assertEqual(adapter.mail_send("joe@inky.tech", "s", "t")["reason"], "rate_limited")

    def test_definite_smtp_failure_does_not_consume_budget(self):
        self.world["smtp"] = "fail"
        adapter = self.adapter()
        self.assertEqual(adapter.mail_send("joe@inky.tech", "s", "t")["status"], "failed")
        self.world["smtp"] = "sent"
        self.assertEqual(adapter.mail_send("joe@inky.tech", "s", "t")["status"], "sent")

    def test_tripwire_seen_but_not_read_fires_once(self):
        self.world["msgs"][1] = message("joe@inky.tech")
        self.world["flags"][1] = {"\\Seen"}
        adapter = self.adapter()
        adapter.mail_list()
        adapter.mail_list()
        trips = [e for e in self.audit() if e["event"] == "tripwire"]
        self.assertEqual([t["reason"] for t in trips], ["seen_not_read"])

    def test_tripwire_uidvalidity_and_vanished(self):
        self.world["msgs"][1] = message("joe@inky.tech")
        adapter = self.adapter()
        adapter.mail_list()
        adapter.mail_read("7:1")
        del self.world["msgs"][1]
        with self.assertRaises(ValueError):
            adapter.mail_read("7:1")
        self.world["validity"] = 8
        with self.assertRaises(ValueError):
            adapter.mail_read("7:1")  # stale ref
        reasons = [e["reason"] for e in self.audit() if e["event"] == "tripwire"]
        self.assertEqual(reasons, ["message_vanished", "uidvalidity_changed"])

    def test_tripwire_login_failed_and_credentials_changed(self):
        adapter = self.adapter()
        adapter.mail_list()
        self.write_creds({**CREDS, "password": "changed by someone"})
        self.world["refuse_login"] = True
        with self.assertRaises(PermissionError):
            self.adapter().mail_list()
        reasons = [e["reason"] for e in self.audit() if e["event"] == "tripwire"]
        self.assertEqual(reasons, ["credentials_changed", "login_failed"])
        health = json.loads((self.store / "mail" / "health.json").read_text())
        self.assertEqual(health["last_error"]["reason"], "login_failed")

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
        self.assertNotIn(CREDS["password"], status)
        self.assertEqual(os.stat(self.store / "mail" / "state.json").st_mode & 0o777, 0o600)

    def test_admin_self_report(self):
        mail_adapter.record_admin_access(self.store, "Joe", "failure")
        entry = self.audit()[-1]
        self.assertEqual((entry["event"], entry["who"], entry["reason"]),
                         ("admin_access", "Joe", "failure"))
        with self.assertRaises(AuditError):
            mail_adapter.record_admin_access(self.store, "Joe", "curious")


class TransportTests(unittest.TestCase):
    def test_parse_fetch_meta(self):
        head = (b'3 (UID 42 FLAGS (\\Seen \\Answered) RFC822.SIZE 1234 '
                b'BODY[HEADER.FIELDS (FROM SUBJECT DATE)] {80}')
        self.assertEqual(parse_fetch_meta(head), (42, {"\\Seen", "\\Answered"}, 1234))
        self.assertEqual(parse_fetch_meta(b'1 (UID 5 FLAGS () RFC822.SIZE 9'), (5, set(), 9))

    def test_smtp_outcomes(self):
        creds = CREDS
        msg = EmailMessage()
        msg["To"] = "joe@inky.tech"
        msg.set_content("x")

        def run(side_effect=None, refused=None):
            conn = mock.MagicMock()
            conn.send_message.side_effect = side_effect
            conn.send_message.return_value = refused or {}
            with mock.patch.object(smtplib, "SMTP_SSL", return_value=conn):
                return mail_adapter.SmtpSender(creds).send(msg)

        self.assertEqual(run(), "sent")
        self.assertEqual(run(smtplib.SMTPServerDisconnected("gone")), "unknown")
        with self.assertRaises(MailUnavailable):
            run(smtplib.SMTPDataError(554, b"no"))
        with self.assertRaises(MailUnavailable):
            run(refused={"joe@inky.tech": (550, b"no")})

    def test_smtp_login_refused_hides_password(self):
        conn = mock.MagicMock()
        conn.login.side_effect = smtplib.SMTPAuthenticationError(535, b"bad")
        with mock.patch.object(smtplib, "SMTP_SSL", return_value=conn):
            with self.assertRaises(PermissionError) as ctx:
                mail_adapter.SmtpSender(CREDS).send(EmailMessage())
        self.assertNotIn(CREDS["password"], str(ctx.exception))


try:
    import mcp  # noqa: F401
    HAVE_MCP = True
except ImportError:
    HAVE_MCP = False


@unittest.skipUnless(HAVE_MCP, "MCP SDK not installed")
class McpSurfaceTests(Fixture):
    def test_exactly_five_tools(self):
        import asyncio
        import importlib.util
        spec = importlib.util.spec_from_file_location(
            "mail_mcp", Path(__file__).resolve().parents[1] / "scripts" / "mail_mcp.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        server = module.build(self.adapter())
        tools = asyncio.run(server.list_tools())
        self.assertEqual(sorted(t.name for t in tools),
                         ["mail_list", "mail_read", "mail_reply", "mail_send", "mail_status"])


if __name__ == "__main__":
    unittest.main()
