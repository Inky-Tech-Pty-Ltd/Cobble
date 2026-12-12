"""A reusable local seat for delegated peer meetings.

The seat is fixed when the adapter starts and is never taken from a tool
argument, so a connected intelligence cannot ask to be someone else. No token
or destination is accepted from MCP. The host remains authoritative.

Each seat derives its delegation folder and opt-in variable from its canonical
name, which keeps Puck's existing ``puck-peer-delegations/`` folder and
``COBBLE_MCP_ALLOW_PUCK_PEER_MEETINGS`` switch unchanged.
"""
import os
import re
import stat
from pathlib import Path

from cobble.instance_identity import PILOT_NAMES, load
from cobble.invitation_inbox import InvitationInbox, ID
from cobble.peer_door import SEATS, seat_bindings

SEAT_NAME = re.compile(r"[A-Z][a-z]{1,31}\Z")


def _reference(key):
    if not isinstance(key, str) or not ID.fullmatch(key):
        raise PermissionError("Invalid invitation reference")


class Seat:
    def __init__(self, store, name):
        """Fail at start-up on an unknown seat or an unusable binding.

        A seat is held by the habitat of the same name, unless the operator
        has bound it to another habitat in this store (``seat_bindings``).
        Construction checks the binding only, not the store's established
        identity. An adapter must call ``require_habitat()`` before it
        advertises any tools.
        """
        if not isinstance(name, str) or name not in SEATS:
            raise ValueError("Unknown seat")
        habitat = seat_bindings(store).get(name, name)
        if (not SEAT_NAME.fullmatch(name) or name not in PILOT_NAMES
                or habitat not in PILOT_NAMES):
            raise ValueError("Invalid seat mapping")
        self.store = store
        self.name = name
        self.habitat = habitat
        self.opt_in = f"COBBLE_MCP_ALLOW_{name.upper()}_PEER_MEETINGS"
        self._folder_name = f"{name.lower()}-peer-delegations"

    def require_habitat(self):
        """Confirm the store is the established habitat this seat is mapped to.

        Re-reads the operator's bindings on every call. If they no longer map
        this seat to the habitat it started with, the running adapter refuses
        and must be restarted; it never carries on under a stale mapping.
        """
        current = seat_bindings(self.store).get(self.name, self.name)
        if current != self.habitat:
            raise PermissionError("Seat binding changed since start-up; restart the adapter")
        identity = load(self.store)
        if not identity or identity["name"] != self.habitat:
            raise PermissionError(f"Expected established {self.habitat} habitat")
        return identity

    def _entry(self, key):
        _reference(key)
        self.require_habitat()
        inbox = InvitationInbox(self.store)
        entry = inbox._entry(key, state="accepted")
        if entry["invitation"]["speaker"] != self.name:
            raise PermissionError(f"Invitation is not a {self.name} seat")
        return inbox

    def _folder(self):
        folder = Path(self.store) / self._folder_name
        if folder.is_symlink():
            raise PermissionError("Unsafe delegation directory")
        if folder.exists() and (not folder.is_dir() or folder.stat().st_mode & 0o077):
            raise PermissionError("Unsafe delegation directory")
        return folder

    def delegate(self, key):
        """Local operator only; never expose this method through MCP."""
        inbox = self._entry(key)
        inbox.session(key)
        folder = self._folder()
        folder.mkdir(mode=0o700, exist_ok=True)
        path = folder / key
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
        with os.fdopen(fd, "w") as stream:
            stream.write(key + "\n")
            stream.flush()
            os.fsync(stream.fileno())

    def withdraw(self, key):
        _reference(key)
        (self._folder() / key).unlink(missing_ok=True)

    def _authorised(self, key):
        if os.environ.get(self.opt_in) != "1":
            raise PermissionError(f"Remote {self.name} participation disabled locally")
        inbox = self._entry(key)
        path = self._folder() / key
        try:
            with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "r") as stream:
                info = os.fstat(stream.fileno())
                if (not stat.S_ISREG(info.st_mode) or info.st_mode & 0o077
                        or info.st_size != 65 or stream.read(66) != key + "\n"):
                    raise PermissionError("Invalid local delegation")
        except FileNotFoundError:
            raise PermissionError(f"No local {self.name} delegation") from None
        return inbox

    def read(self, key):
        return self._authorised(key).session(key)

    def post(self, key, text):
        return self._authorised(key).post(key, text)
