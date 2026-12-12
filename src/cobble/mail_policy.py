"""Outbound mail policy for an intelligence's own mailbox.

The policy is data, kept in the private InkyTech repository as the source of
record and copied into the habitat by the operator. This module only decides;
it never sends. Every outbound message is checked here at send time, on its
actual recipients, whatever the incoming From line claimed.

Decisions recorded in the Cobble meeting of 12 December 2026:
- replies go only to approved domains or addresses;
- new conversations are started only with named addresses (no cold outreach
  merely because a domain is approved);
- one message per correspondent per eight hours, at most 2,000 words, at most
  five attachments of 2 MB each and 5 MB in total;
- no BCC (genuine mailing lists are a later, explicit change);
- health challenges between intelligences have their own small allowance.
"""
from dataclasses import dataclass
from datetime import timedelta
from email.utils import parseaddr
import json

REPLY, INITIATE, HEALTH = "reply", "initiate", "health"

DEFAULTS = {
    "per_correspondent_hours": 8,
    "max_words": 2000,
    "max_attachments": 5,
    "max_attachment_bytes": 2 * 1024 * 1024,
    "max_total_bytes": 5 * 1024 * 1024,
    "bcc": False,
    "health": {"addresses": [], "subject_prefix": "[cobble-health]", "per_day": 3},
}


class PolicyError(ValueError):
    """The policy file itself is unusable. Fail closed."""


def normalise_address(raw):
    """Return a lower-case bare address, or None if it isn't one clean address."""
    if not isinstance(raw, str) or "," in raw or ";" in raw or "\n" in raw:
        return None
    _, addr = parseaddr(raw)
    addr = addr.strip().lower()
    local, sep, domain = addr.rpartition("@")
    if not sep or not local or not domain or "." not in domain or " " in addr:
        return None
    return addr


def domain_of(address):
    return address.rpartition("@")[2]


@dataclass(frozen=True)
class Decision:
    allowed: bool
    reason: str


class MailPolicy:
    def __init__(self, data):
        if not isinstance(data, dict) or data.get("version") != 1:
            raise PolicyError("Mail policy must be a version 1 object")
        merged = {**DEFAULTS, **data}
        merged["health"] = {**DEFAULTS["health"], **data.get("health", {})}
        self.reply_domains = self._domains(merged.get("reply_domains", []))
        self.reply_addresses = self._addresses(merged.get("reply_addresses", []))
        self.initiate_addresses = self._addresses(merged.get("initiate_addresses", []))
        self.health_addresses = self._addresses(merged["health"]["addresses"])
        self.health_prefix = str(merged["health"]["subject_prefix"])
        self.health_per_day = int(merged["health"]["per_day"])
        self.window = timedelta(hours=float(merged["per_correspondent_hours"]))
        self.max_words = int(merged["max_words"])
        self.max_attachments = int(merged["max_attachments"])
        self.max_attachment_bytes = int(merged["max_attachment_bytes"])
        self.max_total_bytes = int(merged["max_total_bytes"])
        self.bcc = merged["bcc"] is True
        self.signature = str(merged.get("signature", "")).strip()
        if not self.signature:
            raise PolicyError("Mail policy needs a disclosure signature")

    @classmethod
    def load(cls, path):
        try:
            return cls(json.loads(path.read_text(encoding="utf-8")))
        except (OSError, json.JSONDecodeError) as exc:
            raise PolicyError(f"Cannot read mail policy: {exc}") from None

    @staticmethod
    def _domains(values):
        out = set()
        for value in values:
            value = str(value).strip().lower().lstrip("@")
            if not value or "@" in value or "." not in value:
                raise PolicyError(f"Bad domain in mail policy: {value!r}")
            out.add(value)
        return frozenset(out)

    @staticmethod
    def _addresses(values):
        out = set()
        for value in values:
            addr = normalise_address(str(value))
            if addr is None:
                raise PolicyError(f"Bad address in mail policy: {value!r}")
            out.add(addr)
        return frozenset(out)

    def recipient_allowed(self, address, kind):
        """Exact domain match only: sub-domains are not implied."""
        if kind == HEALTH:
            return address in self.health_addresses
        if kind == INITIATE:
            return address in self.initiate_addresses
        return (address in self.reply_addresses or address in self.initiate_addresses
                or domain_of(address) in self.reply_domains)

    def is_known(self, address):
        """Whether a sender is someone we may answer at all (for listing only)."""
        return address is not None and self.recipient_allowed(address, REPLY)

    def check(self, *, kind, to, cc=(), bcc=(), text, attachments=(),
              last_sent=None, health_sent_today=0, now):
        """Decide one outbound message. `last_sent` maps address -> datetime."""
        if kind not in (REPLY, INITIATE, HEALTH):
            return Decision(False, "unknown_kind")
        if bcc and not self.bcc:
            return Decision(False, "bcc_disabled")
        recipients = list(to) + list(cc)
        if not to:
            return Decision(False, "no_recipient")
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
        if len(text.split()) > self.max_words:
            return Decision(False, "too_many_words")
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
        last_sent = last_sent or {}
        for addr in clean:
            previous = last_sent.get(addr)
            if previous is not None and now - previous < self.window:
                return Decision(False, "rate_limited")
        return Decision(True, "ok")
