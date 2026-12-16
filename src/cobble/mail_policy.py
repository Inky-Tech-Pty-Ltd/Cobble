"""Outbound mail policy for an intelligence's own mailbox.

The policy is data, kept in the private InkyTech repository as the source of
record and copied into the habitat by the operator. This module only decides;
it never sends. Every outbound message is checked here at send time, on its
actual recipients, whatever the incoming From line claimed.

Decisions recorded in the Cobble meeting of 12 December 2026:
- replies go only to approved domains or addresses;
- new conversations are started only with named addresses (no cold outreach
  merely because a domain is approved);
- replies: one message per thread per eight hours (the meeting of 13 December
  2026 changed this from per correspondent), sent reply-all to the whole
  thread only if every address on it is allowed;
- new conversations: one per correspondent per eight hours;
- at most 2,000 words, at most five attachments of 2 MB each and 5 MB in total;
- no BCC (v1 refuses any BCC recipient; mailing lists are a later change);
- health challenges between intelligences have their own small allowance and
  are sent only by the fixed-format health runner, never as free text.

The policy file is validated strictly: unknown keys, wrong types and
out-of-range values are refused, not coerced. A refused policy fails closed.
"""
from dataclasses import dataclass
from datetime import timedelta
from email.utils import parseaddr
import json
import re

REPLY, INITIATE, HEALTH = "reply", "initiate", "health"
KINDS = (REPLY, INITIATE, HEALTH)

MAX_TEXT_CHARS = 20000      # an outbound body, whatever its word count
MAX_SUBJECT_CHARS = 200
MAX_RECIPIENTS = 10         # To + Cc of one outbound message
_CONTROL = re.compile(r"[\x00-\x1f\x7f]")
_DOMAIN = re.compile(r"(?=.{4,253}\Z)([a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}\Z")
_LOCAL = re.compile(r"[a-z0-9!#$%&'*+/=?^_`{|}~.-]{1,64}\Z")

COMMON_KEYS = {"version", "reply_domains", "reply_addresses", "initiate_domains",
               "initiate_addresses", "per_correspondent_hours", "max_words",
               "max_attachments", "max_attachment_bytes", "max_total_bytes", "bcc"}
LOCAL_KEYS = {"signature", "health", "aliases"}
MAX_ALIASES = 5
TOP_KEYS = {"version", "reply_domains", "reply_addresses", "initiate_addresses",
            "per_correspondent_hours", "max_words", "max_attachments",
            "max_attachment_bytes", "max_total_bytes", "bcc", "health", "signature",
            "initiate_domains"}
HEALTH_KEYS = {"addresses", "per_day"}
DEFAULTS = {
    "per_correspondent_hours": 8,
    "max_words": 2000,
    "max_attachments": 5,
    "max_attachment_bytes": 2 * 1024 * 1024,
    "max_total_bytes": 5 * 1024 * 1024,
}

# Every reason code check() can return; the audit accepts only known codes.
REASONS = frozenset({
    "ok", "unknown_kind", "bcc_disabled", "no_recipient", "bad_address",
    "duplicate_recipient", "recipient_not_allowed", "empty", "too_long",
    "too_many_words", "bad_subject", "too_many_attachments", "attachment_too_large",
    "attachments_too_large", "health_allowance_spent", "rate_limited",
    "too_many_recipients", "header_incomplete",
})


class PolicyError(ValueError):
    """The policy file itself is unusable. Fail closed."""


def normalise_address(raw):
    """Return a lower-case bare address, or None unless it is one clean address.

    Refuses lists, control characters, display-name tricks that leave junk,
    and anything whose domain is not a plain DNS name.
    """
    if not isinstance(raw, str) or _CONTROL.search(raw) or "," in raw or ";" in raw:
        return None
    _, addr = parseaddr(raw)
    addr = addr.strip().lower()
    local, sep, domain = addr.rpartition("@")
    if not sep or not _LOCAL.fullmatch(local) or not _DOMAIN.fullmatch(domain):
        return None
    if local.startswith(".") or local.endswith(".") or ".." in local:
        return None
    return addr


def domain_of(address):
    return address.rpartition("@")[2]


@dataclass(frozen=True)
class Decision:
    allowed: bool
    reason: str


def _int(value, name, low, high):
    if type(value) is not int or not low <= value <= high:
        raise PolicyError(f"{name} must be an integer from {low} to {high}")
    return value


class MailPolicy:
    """The rules for one mailbox.

    Version 2 (decided 13 December 2026) splits the rules in two:
    - the **common policy** (policy.json): Inky Tech's correspondence rules,
      kept in the private InkyTech repository as the single source of truth
      and deployed byte-for-byte to every habitat;
    - the **local configuration** (local.json): what is particular to one
      habitat, namely its disclosure signature, health counterpart and
      aliases (operator-verified addresses that deliver to this mailbox).
    Local configuration can't touch any common rule. Version 1 (one file
    with everything) is still accepted.
    """

    def __init__(self, data, local=None):
        if not isinstance(data, dict) or data.get("version") not in (1, 2):
            raise PolicyError("Mail policy must be a version 1 or 2 object")
        if data["version"] == 2:
            unknown = set(data) - COMMON_KEYS
            if unknown:
                raise PolicyError(f"Unknown common policy keys: {', '.join(sorted(unknown))}")
            if not isinstance(local, dict):
                raise PolicyError("A version 2 policy needs the habitat's local.json")
            unknown = set(local) - LOCAL_KEYS
            if unknown:
                raise PolicyError("local.json may only set signature, health and aliases, not "
                                  f"{', '.join(sorted(unknown))}")
            data = {**data, **local}
        else:
            if local is not None:
                raise PolicyError("local.json is only used with a version 2 policy")
            unknown = set(data) - TOP_KEYS
            if unknown:
                raise PolicyError(f"Unknown policy keys: {', '.join(sorted(unknown))}")
        self.version = data["version"]
        merged = {**DEFAULTS, **data}
        if merged.get("bcc", False) is not False:
            raise PolicyError("BCC is not supported in this version; bcc must be false")
        health = merged.get("health", {})
        if not isinstance(health, dict) or set(health) - HEALTH_KEYS:
            raise PolicyError("health must be an object with addresses and per_day")
        self.reply_domains = self._domains(merged.get("reply_domains", []))
        self.reply_addresses = self._addresses(merged.get("reply_addresses", []))
        self.initiate_addresses = self._addresses(merged.get("initiate_addresses", []))
        self.initiate_domains = self._domains(merged.get("initiate_domains", []))
        self.health_addresses = self._addresses(health.get("addresses", []))
        # This mailbox's other addresses (e.g. rosalind@ for rosalind.claude@).
        # Identity only: an alias is never a recipient and widens nothing.
        self.aliases = self._addresses(merged.get("aliases", []))
        if len(self.aliases) > MAX_ALIASES:
            raise PolicyError(f"At most {MAX_ALIASES} aliases")
        self.health_per_day = _int(health.get("per_day", 3), "health.per_day", 0, 24)
        hours = merged["per_correspondent_hours"]
        if type(hours) not in (int, float) or not 0 < hours <= 24 * 30:
            raise PolicyError("per_correspondent_hours must be a positive number of hours")
        self.window = timedelta(hours=hours)
        self.max_words = _int(merged["max_words"], "max_words", 1, 10000)
        self.max_attachments = _int(merged["max_attachments"], "max_attachments", 0, 20)
        self.max_attachment_bytes = _int(merged["max_attachment_bytes"],
                                         "max_attachment_bytes", 0, 25 * 1024 * 1024)
        self.max_total_bytes = _int(merged["max_total_bytes"], "max_total_bytes",
                                    0, 25 * 1024 * 1024)
        self.bcc = False
        signature = merged.get("signature")
        if not isinstance(signature, str) or not signature.strip() or len(signature) > 1000:
            raise PolicyError("Mail policy needs a disclosure signature (1-1000 characters)")
        self.signature = signature.strip()

    @classmethod
    def from_bytes(cls, raw, local_raw=None):
        try:
            data = json.loads(raw)
            local = None if local_raw is None else json.loads(local_raw)
        except json.JSONDecodeError as exc:
            raise PolicyError(f"Mail policy is not valid JSON: {exc.msg}") from None
        return cls(data, local)

    @staticmethod
    def _list(values, name):
        if not isinstance(values, list) or not all(isinstance(v, str) for v in values):
            raise PolicyError(f"{name} must be a list of strings")
        return values

    def _domains(self, values):
        out = set()
        for value in self._list(values, "domains"):
            value = value.strip().lower()
            if not _DOMAIN.fullmatch(value):
                raise PolicyError(f"Bad domain in mail policy: {value!r}")
            out.add(value)
        return frozenset(out)

    def _addresses(self, values):
        out = set()
        for value in self._list(values, "addresses"):
            addr = normalise_address(value)
            if addr is None or addr != value.strip().lower():
                raise PolicyError(f"Bad address in mail policy: {value!r}")
            out.add(addr)
        return frozenset(out)

    def recipient_allowed(self, address, kind):
        """Exact domain match only: sub-domains are not implied."""
        if kind == HEALTH:
            return address in self.health_addresses
        if kind == INITIATE:
            return (address in self.initiate_addresses
                    or domain_of(address) in self.initiate_domains)
        return (address in self.reply_addresses or address in self.initiate_addresses
                or domain_of(address) in self.reply_domains
                or domain_of(address) in self.initiate_domains)

    def from_matches_allowlist(self, address):
        """Whether a *claimed* From address matches the reply allowlist.

        This is not authentication: a From header can be forged. It only
        decides where a reply may go, and a reply only ever goes to that
        address, never to a Reply-To.
        """
        return address is not None and self.recipient_allowed(address, REPLY)

    def check(self, *, kind, to, cc=(), bcc=(), text, subject="", attachments=(),
              last_sent=None, thread_last_sent=None, health_sent_today=0, now):
        """Decide one outbound message.

        Rate limits: a REPLY is limited per thread (`thread_last_sent`, the
        datetime of our last message in this thread, or None); a new
        conversation (INITIATE) is limited per correspondent (`last_sent` maps
        address -> datetime). HEALTH has its own daily allowance.
        """
        if kind not in KINDS:
            return Decision(False, "unknown_kind")
        if bcc:
            return Decision(False, "bcc_disabled")
        recipients = list(to) + list(cc)
        if not to:
            return Decision(False, "no_recipient")
        if len(recipients) > MAX_RECIPIENTS:
            return Decision(False, "too_many_recipients")
        clean = [normalise_address(r) for r in recipients]
        if any(c is None for c in clean):
            return Decision(False, "bad_address")
        if len(set(clean)) != len(clean):
            return Decision(False, "duplicate_recipient")
        for addr in clean:
            if not self.recipient_allowed(addr, kind):
                return Decision(False, "recipient_not_allowed")
        if not isinstance(text, str) or not text.strip():
            return Decision(False, "empty")
        if len(text) > MAX_TEXT_CHARS:
            return Decision(False, "too_long")
        if len(text.split()) > self.max_words:
            return Decision(False, "too_many_words")
        if (not isinstance(subject, str) or len(subject) > MAX_SUBJECT_CHARS
                or _CONTROL.search(subject)):
            return Decision(False, "bad_subject")
        if len(attachments) > self.max_attachments:
            return Decision(False, "too_many_attachments")
        sizes = [int(size) for _, size in attachments]
        if any(size > self.max_attachment_bytes for size in sizes):
            return Decision(False, "attachment_too_large")
        if sum(sizes) > self.max_total_bytes:
            return Decision(False, "attachments_too_large")
        if kind == HEALTH:
            if health_sent_today >= self.health_per_day:
                return Decision(False, "health_allowance_spent")
            return Decision(True, "ok")
        if kind == REPLY:
            if thread_last_sent is not None and now - thread_last_sent < self.window:
                return Decision(False, "rate_limited")
            return Decision(True, "ok")
        last_sent = last_sent or {}
        for addr in clean:
            previous = last_sent.get(addr)
            if previous is not None and now - previous < self.window:
                return Decision(False, "rate_limited")
        return Decision(True, "ok")
