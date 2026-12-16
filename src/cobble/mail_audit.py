"""Content-free privacy log for an intelligence's mailbox.

The log records that things happened, never what was said or to whom:
time, event, direction, kind, the correspondent's domain, a size, a reason
code and (for administrator access) who. It is append-only JSON lines in the
habitat, so the habitat can notice and keep its own record of tripwires and
of self-reported administrator access.

Honesty about its limits (meeting of 12 December 2026): the administrator of
the host can edit or delete this file. It supports honour and detection, not
a guarantee. Content-freeness is enforced by construction: every field is
typed and checked against a closed set, domains are reduced to a safe form
or "unknown", and addresses, subjects and bodies have nowhere to go.
"""
from collections import Counter
from datetime import datetime, timezone
import fcntl
import json
import os
import re
import stat

from cobble.mail_policy import KINDS, REASONS

EVENTS = frozenset({
    "received",        # a message appeared in the inbox (first sighting)
    "read",            # this habitat opened a message
    "sent",            # a message left through SMTP
    "send_unknown",    # SMTP outcome could not be determined; never retried
    "refused",         # policy refused an outbound message
    "tripwire",        # something this habitat did not do
    "admin_access",    # the administrator's self-report
    "error",           # a transport or local failure
    "health",          # the fixed-format health runner's own events
})
TRIPWIRES = frozenset({
    "seen_not_read",       # \\Seen on a message this habitat never read
    "uidvalidity_changed", # the mailbox was rebuilt or replaced
    "address_changed",     # credentials now name a different address: new mailbox epoch
    "login_failed",        # credentials refused
    "credentials_changed", # the credential file changed since last use
    "policy_changed",      # the policy file changed under a running adapter
    "message_vanished",    # a message read earlier is gone
})
ADMIN_REASONS = frozenset({"failure", "legal", "cessation"})
ERRORS = frozenset({
    "imap_unavailable", "imap_failed", "smtp_rejected", "smtp_unavailable",
    "sent_copy_failed", "store_failed", "oversized",
})
HEALTH_EVENTS = frozenset({"challenge_sent", "challenge_answered", "challenge_pending",
                           "response_verified", "response_unmatched", "response_stale",
                           "response_wrong_peer"})
ALL_REASONS = REASONS | TRIPWIRES | ADMIN_REASONS | ERRORS | HEALTH_EVENTS
DIRECTIONS = frozenset({"in", "out"})
WHO = re.compile(r"[A-Z][a-z]{1,31}\Z")
SAFE_DOMAIN = re.compile(r"[a-z0-9.-]{1,64}\Z")
MAX_BYTES = 1 << 40


class AuditError(ValueError):
    pass


def safe_domain(value):
    """A domain reduced to a short safe code, or 'unknown'."""
    if isinstance(value, str):
        value = value.strip().lower()
        if SAFE_DOMAIN.fullmatch(value) and "." in value:
            return value
    return "unknown"


def _timestamp(value):
    if value is None:
        return datetime.now(timezone.utc).isoformat(timespec="seconds")
    if not isinstance(value, str) or len(value) > 40:
        raise AuditError("t must be an ISO 8601 timestamp")
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError:
        raise AuditError("t must be an ISO 8601 timestamp") from None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc).isoformat(timespec="seconds")


def _open_private(path, flags):
    """Open without following links or blocking on a FIFO, then insist on a
    private regular file owned by this user."""
    fd = os.open(path, flags | os.O_NOFOLLOW | os.O_NONBLOCK, 0o600)
    try:
        info = os.fstat(fd)
        if (not stat.S_ISREG(info.st_mode) or info.st_mode & 0o077
                or info.st_uid != os.getuid()):
            raise AuditError(f"{path.name} must be a private regular file")
    except BaseException:
        os.close(fd)
        raise
    return fd


def _private_append(path, line):
    try:
        fd = _open_private(path, os.O_WRONLY | os.O_APPEND | os.O_CREAT)
    except OSError:
        raise AuditError(f"{path.name} is not a usable private file") from None
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        os.write(fd, line)
        os.fsync(fd)
    finally:
        os.close(fd)


class MailAudit:
    def __init__(self, path):
        self.path = path

    def record(self, event, *, t=None, direction=None, kind=None, domain=None,
               bytes=None, reason=None, who=None):
        if event not in EVENTS:
            raise AuditError(f"Unknown audit event {event!r}")
        entry = {"t": _timestamp(t), "event": event}
        if direction is not None:
            if direction not in DIRECTIONS:
                raise AuditError("direction must be in or out")
            entry["direction"] = direction
        if kind is not None:
            if kind not in KINDS:
                raise AuditError("Unknown kind")
            entry["kind"] = kind
        if domain is not None:
            entry["domain"] = safe_domain(domain)
        if bytes is not None:
            if type(bytes) is not int or not 0 <= bytes <= MAX_BYTES:
                raise AuditError("bytes must be a non-negative integer")
            entry["bytes"] = bytes
        if reason is not None:
            if reason not in ALL_REASONS:
                raise AuditError(f"Unknown reason code {reason!r}")
            entry["reason"] = reason
        if who is not None:
            if not isinstance(who, str) or not WHO.fullmatch(who):
                raise AuditError("who must be a name such as Joe")
            entry["who"] = who
        expected = {"tripwire": TRIPWIRES, "admin_access": ADMIN_REASONS,
                    "error": ERRORS, "refused": REASONS - {"ok"}, "health": HEALTH_EVENTS}
        if event in expected and entry.get("reason") not in expected[event]:
            raise AuditError(f"{event} needs one of its own reason codes")
        if event == "admin_access" and "who" not in entry:
            raise AuditError("Admin access must say who")
        self.path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        _private_append(self.path, (json.dumps(entry, sort_keys=True) + "\n").encode())
        return entry

    def entries(self):
        try:
            fd = _open_private(self.path, os.O_RDONLY)
        except FileNotFoundError:
            return []
        except OSError:
            raise AuditError(f"{self.path.name} is not a usable private file") from None
        with os.fdopen(fd, "r", encoding="utf-8") as stream:
            return [json.loads(line) for line in stream if line.strip()]

    def summary(self, day=None):
        """Totals for one UTC day (default today): counts only."""
        day = day or datetime.now(timezone.utc).date().isoformat()
        counts = Counter()
        for entry in self.entries():
            if entry["t"].startswith(day):
                key = entry["event"]
                if "reason" in entry and entry["event"] != "sent":
                    key = f"{entry['event']}:{entry['reason']}"
                counts[key] += 1
        return {"day": day, "counts": dict(sorted(counts.items()))}
