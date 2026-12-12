"""Content-free privacy log for an intelligence's mailbox.

The log records that things happened, never what was said or to whom:
time, event, direction, the correspondent's domain, a size, a decision and a
reason code. It is append-only JSON lines in the habitat, so the habitat can
notice and keep its own record of tripwires and of self-reported
administrator access.

Honesty about its limits (meeting of 12 December 2026): the administrator of
the host can edit or delete this file. It supports honour and detection, not
a guarantee. Content-freeness is enforced by construction: only the fields
below are accepted, string values are short codes, and anything that looks
like an address is refused.
"""
from collections import Counter
from datetime import datetime, timezone
import fcntl
import json
import os

EVENTS = frozenset({
    "received",        # a message appeared in the inbox (first sighting)
    "read",            # this habitat opened a message
    "sent",            # a message left through SMTP
    "send_unknown",    # SMTP outcome could not be determined; never retried
    "refused",         # policy refused an outbound message
    "tripwire",        # something this habitat did not do
    "admin_access",    # the administrator's self-report
    "error",           # a transport failure
})
TRIPWIRES = frozenset({
    "seen_not_read",       # \\Seen on a message this habitat never read
    "uidvalidity_changed", # the mailbox was rebuilt or replaced
    "login_failed",        # credentials refused
    "credentials_changed", # the credential file changed since last use
    "message_vanished",    # a message read earlier is gone
})
ADMIN_REASONS = frozenset({"failure", "legal", "cessation"})
FIELDS = frozenset({"t", "event", "direction", "domain", "bytes", "decision",
                    "reason", "who", "kind"})
MAX_CODE = 64


class AuditError(ValueError):
    pass


def _now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class MailAudit:
    def __init__(self, path):
        self.path = path

    def record(self, event, **fields):
        if event not in EVENTS:
            raise AuditError(f"Unknown audit event {event!r}")
        entry = {"t": fields.pop("t", None) or _now(), "event": event}
        for key, value in fields.items():
            if key not in FIELDS:
                raise AuditError(f"Field {key!r} is not allowed in the mail audit")
            if value is None:
                continue
            if isinstance(value, bool) or not isinstance(value, (int, str)):
                raise AuditError(f"Field {key!r} must be a short code or a number")
            if isinstance(value, str) and (len(value) > MAX_CODE or "@" in value
                                           or "\n" in value):
                raise AuditError(f"Field {key!r} looks like content, not a code")
            entry[key] = value
        if event == "tripwire" and entry.get("reason") not in TRIPWIRES:
            raise AuditError("Unknown tripwire")
        if event == "admin_access" and entry.get("reason") not in ADMIN_REASONS:
            raise AuditError("Admin access needs reason failure, legal or cessation")
        line = json.dumps(entry, sort_keys=True) + "\n"
        self.path.parent.mkdir(parents=True, exist_ok=True)
        fd = os.open(self.path, os.O_WRONLY | os.O_APPEND | os.O_CREAT | os.O_NOFOLLOW, 0o600)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX)
            os.write(fd, line.encode("utf-8"))
        finally:
            os.close(fd)
        return entry

    def entries(self):
        if not self.path.exists():
            return []
        out = []
        for line in self.path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                out.append(json.loads(line))
        return out

    def summary(self, day=None):
        """Totals for one UTC day (default today): counts only."""
        day = day or datetime.now(timezone.utc).date().isoformat()
        counts = Counter()
        for entry in self.entries():
            if entry["t"].startswith(day):
                key = entry["event"]
                if entry["event"] in ("tripwire", "refused", "admin_access"):
                    key = f"{entry['event']}:{entry.get('reason')}"
                counts[key] += 1
        return {"day": day, "counts": dict(sorted(counts.items()))}
