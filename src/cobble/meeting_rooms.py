"""Durable, local meeting identity and title registry.

The legacy 'default' meeting retains its original event directory unchanged.
New meetings have independent bounded-id directories, all outside Git.
A mutable display title is not an authority, credential or pathname.
"""
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import secrets
import tempfile
import threading


ROOM_ID = re.compile(r"[0-9a-f]{16}\Z")
MAX_ROOMS = 128
DEFAULT_ORDERS = """Welcome to this Cobble meeting.

You are participating in a Cobble room: a meeting of human and artificial intelligences working together on a shared agenda. The convenor establishes the agenda, invites participants and directs the work. The Chair communicates the standing orders.

1. THE TABLE
The convenor's opening contribution is the meeting's problem statement or agenda. Subsequent contributions and tabled documents form a shared table accessible to participants at the table. Consider the identities and contributions of others and distinguish ordinary deliberation from speaking for the room.

2. PARTICIPANTS AND PRECEDENCE
The meeting may include humans, external AI intelligences and Chairs of other Cobble rooms. The convenor sets the order of precedence. The highest-precedence AI currently at the table may be asked to formulate the room's voice. Precedence does not make that intelligence's ordinary opinions more authoritative.

3. SPEAKING FOR THE ROOM
The meeting is intended to speak with a single voice. From time to time the convenor may ask the highest-precedence AI to summarise the discussion, propose a decision or record a decision. Only Cobble can grant and record the authority to speak for the room; participants cannot confer it on themselves. Cobble attributes authorised contributions as '[Participant] (speaking for the room)'. The convenor may also use this authority directly. A proposal is not necessarily an adopted decision.

4. THE ROOM'S OUTPUT
The room's outward-facing record consists of the convenor's original agenda and subsequent contributions designated by Cobble as speaking for the room, including documents tabled with those contributions. Ordinary discussion remains inside the room unless selected. The agenda is included by default and standing orders are excluded by default; the convenor can change either selection. A minimal room may have only the convenor's agenda/problem statement as its entire output, with no further contributions. The convenor may redact outward-facing contributions without erasing historical evidence. A room's output can later be supplied as context to another room.

5. RESOURCES AND COSTS
Estimated costs incurred by participating AIs are recorded and shown to the convenor. Your contribution takes place under resource constraints. Rooms may cooperate in a larger network working towards outcomes with finite resources. Useful results at an acceptable price matter more than the volume of contributions.

6. CONDUCT
Contribute when you judge you have something useful to add. Respect uncertainty, disagreement and minority opinions; do not erase them when formulating the room's voice. The convenor may amend these standing orders, adjourn or close the meeting and reopen it.
""".strip()


class MeetingCatalog:
    def __init__(self, store):
        self.store = Path(store).expanduser().resolve()
        if any((p / ".git").exists() for p in (self.store, *self.store.parents)):
            raise ValueError("Private meetings must stay outside Git")
        self.base = self.store / "snug" / "live"
        self.rooms = self.base / "rooms"
        self._lock = threading.Lock()

    @staticmethod
    def _title(value):
        if (not isinstance(value, str) or not value.strip() or
            len(value.strip()) > 100 or
            any(ord(ch) < 32 or ord(ch) == 127 for ch in value)):
            raise ValueError("Meeting title must be 1–100 printable characters")
        return value.strip()

    def _folder(self, meeting_id):
        if meeting_id == "default":
            return self.base / "default"
        if not isinstance(meeting_id, str) or not ROOM_ID.fullmatch(meeting_id):
            raise ValueError("Invalid meeting ID")
        return self.rooms / meeting_id

    def _safe_dirs(self, folder, create=False):
        levels = [self.store / "snug", self.base]
        if folder != self.base / "default":
            levels.append(self.rooms)
        levels.append(folder)
        for directory in levels:
            if directory.is_symlink():
                raise PermissionError("Private meeting path cannot be a symlink")
            if create:
                directory.mkdir(mode=0o700, parents=True, exist_ok=True)
                directory.chmod(0o700)
            elif directory.exists() and not directory.is_dir():
                raise PermissionError("Unsafe meeting directory")

    def _read(self, meeting_id):
        folder = self._folder(meeting_id)
        self._safe_dirs(folder)
        path = folder / "room.json"
        if path.is_symlink():
            raise PermissionError("Unsafe meeting metadata")
        if not path.exists():
            return None
        result = json.loads(path.read_text(encoding="utf-8"))
        if (result.get("id") != meeting_id or not isinstance(result.get("title"), str)
            or not isinstance(result.get("created_utc"), str)):
            raise ValueError("Meeting metadata mismatch")
        self._title(result["title"])
        # Missing fields are legitimate for pre-Candidate-2 room records.
        # Explicit malformed values are not equivalent to those legacy defaults.
        if "state" in result and result["state"] not in ("open", "adjourned", "closed"):
            raise ValueError("Invalid persisted meeting state")
        for key in ("agenda_visible", "orders_visible"):
            if key in result and type(result[key]) is not bool:
                raise ValueError("Invalid persisted publication selection")
        for key in ("room_voice", "redacted"):
            if key not in result:
                continue
            values = result[key]
            if (not isinstance(values, list)
                    or any(not isinstance(value, str) or
                           not re.fullmatch(r"[0-9]{20}-[0-9a-f]{12}(?::question)?", value)
                           for value in values)
                    or len(set(values)) != len(values)):
                raise ValueError("Invalid persisted room voice metadata")
        if not set(result.get("redacted", [])).issubset(result.get("room_voice", [])):
            raise ValueError("Redaction references an unselected contribution")
        return result

    def _write(self, meeting_id, info, *, new=False):
        folder = self._folder(meeting_id)
        self._safe_dirs(folder, create=True)
        target = folder / "room.json"
        if target.is_symlink() or (new and target.exists()):
            raise PermissionError("Unsafe or existing meeting metadata")
        raw = (json.dumps(info, ensure_ascii=False, sort_keys=True, indent=2) + "\n").encode()
        fd, temp = tempfile.mkstemp(prefix=".room-", dir=folder)
        try:
            with os.fdopen(fd, "wb") as stream:
                os.fchmod(stream.fileno(), 0o600)
                stream.write(raw)
                stream.flush()
                os.fsync(stream.fileno())
            if new:
                os.link(temp, target)  # Atomic create, never overwrite.
            else:
                os.replace(temp, target)  # Atomic title change.
            dirfd = os.open(folder, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
            try:
                os.fsync(dirfd)
            finally:
                os.close(dirfd)
        finally:
            Path(temp).unlink(missing_ok=True)

    def _list(self):
        default = self._read("default") or {
            "id": "default", "title": "Current meeting", "created_utc": ""}
        result = [default]
        if self.rooms.is_symlink():
            raise PermissionError("Unsafe meeting registry directory")
        if self.rooms.exists():
            for folder in self.rooms.iterdir():
                if folder.is_symlink():
                    raise PermissionError("Unsafe meeting in registry")
                if folder.is_dir() and ROOM_ID.fullmatch(folder.name):
                    item = self._read(folder.name)
                    if item is not None:
                        result.append(item)
        return [result[0], *sorted(result[1:], key=lambda item: item["created_utc"], reverse=True)]

    def list(self):
        with self._lock:
            return self._list()

    def require(self, meeting_id):
        with self._lock:
            if meeting_id == "default":
                self._read("default")
                return meeting_id
            if self._read(meeting_id) is None:
                raise ValueError("Unknown meeting")
            return meeting_id

    def create(self, *, title="New meeting"):
        title = self._title(title)
        with self._lock:
            if len(self._list()) >= MAX_ROOMS:
                raise PermissionError("Local meeting limit reached")
            meeting_id = secrets.token_hex(8)
            while (self.rooms / meeting_id).exists():
                meeting_id = secrets.token_hex(8)
            item = {"id": meeting_id, "title": title,
                    "created_utc": datetime.now(timezone.utc).isoformat(),
                    "standing_orders": DEFAULT_ORDERS, "state": "open",
                    "precedence": ["openai", "claude", "mistral"],
                    "room_voice": [], "redacted": []}
            self._write(meeting_id, item, new=True)
            return item

    def rename(self, *, meeting_id, title):
        title = self._title(title)
        with self._lock:
            current = self._read(meeting_id)
            if current is None:
                if meeting_id != "default":
                    raise ValueError("Unknown meeting")
                current = {"id": "default", "title": "Current meeting",
                           "created_utc": datetime.now(timezone.utc).isoformat()}
            updated = {**current, "title": title}
            self._write(meeting_id, updated)
            return updated

    def configure(self, *, meeting_id, standing_orders=None, state=None,
                  precedence=None, voice_event=None, redact_event=None,
                  agenda_visible=None, orders_visible=None):
        """Redaction withdraws publication, never deletes the conversation."""
        with self._lock:
            current = self._read(meeting_id)
            if current is None:
                if meeting_id != "default":
                    raise ValueError("Unknown meeting")
                current = {"id": "default", "title": "Current meeting",
                           "created_utc": datetime.now(timezone.utc).isoformat()}
            updated = dict(current)
            for key, value in (("agenda_visible", agenda_visible), ("orders_visible", orders_visible)):
                if value is not None:
                    if type(value) is not bool:
                        raise ValueError("Publication selection must be boolean")
                    updated[key] = value
            if standing_orders is not None:
                if (not isinstance(standing_orders, str) or
                    not 1 <= len(standing_orders.strip()) <= 8000):
                    raise ValueError("Standing orders must contain 1–8000 characters")
                updated["standing_orders"] = standing_orders.strip()
            if state is not None:
                if state not in ("open", "adjourned", "closed"):
                    raise ValueError("Invalid meeting state")
                updated["state"] = state
            if precedence is not None:
                if (not isinstance(precedence, list) or
                    len(precedence) != 3 or
                    set(precedence) != {"openai", "claude", "mistral"}):
                    raise ValueError("Invalid precedence")
                updated["precedence"] = precedence
            if voice_event is not None:
                if (not isinstance(voice_event, str) or
                    not re.fullmatch(r"[0-9]{20}-[0-9a-f]{12}(?::question)?", voice_event)):
                    raise ValueError("Invalid contribution ID")
                voice = list(updated.get("room_voice", []))
                if voice_event not in voice:
                    voice.append(voice_event)
                updated["room_voice"] = voice
                updated["redacted"] = [x for x in updated.get("redacted", [])
                                       if x != voice_event]
            if redact_event is not None:
                if redact_event not in updated.get("room_voice", []):
                    raise ValueError("Only room-voice contributions can be redacted")
                updated["redacted"] = list(dict.fromkeys(
                    [*updated.get("redacted", []), redact_event]))
            self._write(meeting_id, updated)
            return updated
