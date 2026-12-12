"""Private invitation inbox and deliberate local delivery for the 5B pilot.

Only the recipient's operator can accept, decline, read or post. An incoming
envelope is an unverified offer, not permission to enter the recipient's rooms.
No network request is made on receipt. No table is replicated.
"""
import hashlib
import http.client
import json
import os
from pathlib import Path
import re
import tempfile
import threading
from datetime import datetime, timezone

from cobble.instance_identity import ID_PATTERN, PILOT_NAMES, load
from cobble.peer_door import PeerDoor, permitted_seat

MAX_INVITATIONS = 64
MAX_ENVELOPE = 4096
ID = re.compile(r"[0-9a-f]{64}\Z")


def local_request(port, path, data=None):
    if type(port) is not int or not 1024 <= port <= 65535:
        raise ValueError("Specify the recipient's local guest port")
    connection = http.client.HTTPConnection("127.0.0.1", port, timeout=4)
    try:
        headers = {"Content-Type": "application/json",
                   "X-Cobble-Peer": "pilot-5b"}
        connection.request("POST" if data is not None else "GET", path,
                           json.dumps(data) if data is not None else None, headers)
        response = connection.getresponse()
        raw = response.read(MAX_ENVELOPE + 1)
        if response.status != 200 or len(raw) > MAX_ENVELOPE:
            raise PermissionError("Recipient guest endpoint refused the invitation")
        return json.loads(raw)
    finally:
        connection.close()


def recipient(port, speaker):
    """Check a remote recipient's advertised identity against the seat.

    Own-seat only: this passes no bindings, so a recipient habitat named Puck
    matches the Puck seat and nothing else. Remote stores' hosted-seat
    bindings are never learned or trusted here; a hosted seat (the legacy
    Snug arrangement) is set up by its own operator importing the invitation.
    """
    info = local_request(port, "/api/guest/identity")
    if (not isinstance(info, dict) or not permitted_seat(info, speaker)
            or not isinstance(info.get("instance_id"), str)
            or not ID_PATTERN.fullmatch(info["instance_id"])):
        raise PermissionError("Recipient identity does not match the requested seat")
    return info


class InvitationInbox:
    def __init__(self, store):
        self.store = Path(store).expanduser().resolve()
        self.identity = load(self.store)
        self.path = self.store / "peer-invitations.json"
        self.lock = threading.RLock()

    def _read(self):
        if self.path.is_symlink():
            raise PermissionError("Unsafe invitation inbox")
        if not self.path.exists():
            return {}
        if not self.path.is_file() or self.path.stat().st_size > MAX_INVITATIONS * MAX_ENVELOPE * 2:
            raise ValueError("Invalid invitation inbox")
        records = json.loads(self.path.read_text(encoding="utf-8"))
        if not isinstance(records, dict) or len(records) > MAX_INVITATIONS:
            raise ValueError("Invalid invitation inbox")
        return records

    def _write(self, records):
        if self.path.is_symlink():
            raise PermissionError("Unsafe invitation inbox")
        fd, temp = tempfile.mkstemp(prefix=".peer-", dir=self.store)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as stream:
                os.fchmod(stream.fileno(), 0o600)
                json.dump(records, stream, ensure_ascii=False)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temp, self.path)
            directory = os.open(self.store, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
            try:
                os.fsync(directory)
            finally:
                os.close(directory)
        finally:
            Path(temp).unlink(missing_ok=True)

    def receive(self, envelope):
        if (not self.identity or not isinstance(envelope, dict)
                or set(envelope) != {"recipient_id", "host_name", "title", "invitation"}
                or envelope["recipient_id"] != self.identity["instance_id"]
                or envelope["host_name"] not in PILOT_NAMES
                or envelope["host_name"] == self.identity["name"]
                or not isinstance(envelope["title"], str)
                or not 0 < len(envelope["title"]) <= 100):
            raise PermissionError("Invitation does not address this instance")
        invite = envelope["invitation"]
        if (not isinstance(invite, dict)
                or set(invite) != {"speaker", "host_instance_id", "room_id", "guest_url", "expires_utc"}
                or any(not isinstance(v, str) for v in invite.values())):
            raise ValueError("Unexpected invitation fields")
        PeerDoor(self.store, invite)  # validate structure, no network
        expires = datetime.fromisoformat(invite["expires_utc"])
        if expires.tzinfo is None or expires <= datetime.now(timezone.utc):
            raise PermissionError("Expired invitation")
        key = hashlib.sha256(invite["guest_url"].encode()).hexdigest()
        with self.lock:
            records = self._read()
            if key in records:
                return {"received": True}
            # Expired unaccepted offers and declined tombstones need not occupy the inbox.
            now = datetime.now(timezone.utc)
            records = {k: v for k, v in records.items()
                       if v["state"] == "accepted" or
                       datetime.fromisoformat(v["invitation"]["expires_utc"]) > now}
            if len(records) >= MAX_INVITATIONS:
                raise PermissionError("Pilot inbox is full")
            records[key] = {**envelope, "state": "pending"}
            self._write(records)
        return {"received": True}

    def list(self):
        with self.lock:
            return [{"id": key, "host_name": item["host_name"], "title": item["title"],
                     "state": item["state"], "expires_utc": item["invitation"]["expires_utc"]}
                    for key, item in self._read().items()
                    if item["state"] == "accepted" or (item["state"] == "pending" and
                       datetime.fromisoformat(item["invitation"]["expires_utc"]) > datetime.now(timezone.utc))]

    def _entry(self, key, *, state):
        if not isinstance(key, str) or not ID.fullmatch(key):
            raise ValueError("Invalid invitation reference")
        entry = self._read().get(key)
        if not entry or entry["state"] != state:
            raise PermissionError("Invitation is not available for this action")
        return entry

    def decide(self, key, accept):
        with self.lock:
            entry = self._entry(key, state="pending")
            if accept:
                snapshot = PeerDoor(self.store, entry["invitation"]).read()
                if snapshot["meeting"].get("convenor") != entry["host_name"]:
                    raise PermissionError("Host name did not match invitation")
            records = self._read()
            records[key]["state"] = "accepted" if accept else "declined"
            if not accept:
                # Retain only digest as a replay tombstone, not bearer.
                records[key]["invitation"] = {"expires_utc": entry["invitation"]["expires_utc"]}
            self._write(records)
            return {"state": records[key]["state"]}

    def session(self, key):
        with self.lock:
            entry = self._entry(key, state="accepted")
            return PeerDoor(self.store, entry["invitation"]).read()

    def post(self, key, text):
        with self.lock:
            entry = self._entry(key, state="accepted")
            return PeerDoor(self.store, entry["invitation"]).post(text)
