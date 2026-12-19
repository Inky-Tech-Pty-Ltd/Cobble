"""Deliberate local Cobble-to-Cobble participation over the existing guest Door.

No remote HTTP, ambient proxy, automatic posting, retries or supplier calls.
An invitation is a bearer capability, not proof of the holder's identity.
"""
import http.client
import json
from urllib.parse import urlsplit, parse_qs

import os
import stat
from pathlib import Path

from cobble.instance_identity import ID_PATTERN, PILOT_NAMES, load


# Seats a local adapter may take. Changed only in code, never through MCP or an invitation.
SEATS = ("Puck", "Rosalind", "Alma", "Horatio")

# By default, a habitat holds its own seat (Puck in Puck's habitat, Rosalind
# in Rosalind's). An explicit binding in a store is authoritative for its seat
# in that store: it names the one habitat there that holds it. Holding
# *another* named seat is a per-deployment operator decision, recorded in the
# habitat's own store, never a code default: the legacy McKay arrangement
# (Puck's seat in Snug, Puck in the Wild) needs
#     {"Puck": "Snug"}
# in <store>/seat-habitats.json. All of this is per store; no cross-store,
# global uniqueness of seats is implied. See #137 and #143.
BINDINGS = "seat-habitats.json"
MAX_BINDINGS = 1024


def seat_bindings(store):
    """Read the operator's hosted-seat bindings for this store; absent means none."""
    path = Path(store) / BINDINGS
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except FileNotFoundError:
        return {}
    except OSError:
        raise PermissionError("Unsafe seat bindings") from None
    with os.fdopen(fd, "rb") as stream:
        info = os.fstat(stream.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_mode & 0o022:
            raise PermissionError("Unsafe seat bindings")
        raw = stream.read(MAX_BINDINGS + 1)
    if len(raw) > MAX_BINDINGS:
        raise ValueError("Invalid seat bindings")
    try:
        bindings = json.loads(raw)
    except ValueError:
        raise ValueError("Invalid seat bindings") from None
    if (not isinstance(bindings, dict)
            or not all(seat in SEATS and isinstance(habitat, str)
                       and habitat in PILOT_NAMES and habitat != seat
                       for seat, habitat in bindings.items())):
        raise ValueError("Invalid seat bindings")
    return dict(bindings)


def permitted_seat(identity, speaker, bindings=None):
    """Which habitat may take a seat, under this store's operator bindings.

    An explicit binding is authoritative for its seat: ``{"Puck": "Snug"}``
    means only the Snug habitat holds Puck's seat in this store, and a habitat
    named Puck does not, even though the names match. A seat with no binding is
    held only by the habitat of the same name. This keeps ``Seat`` and
    ``PeerDoor`` on one rule, and a binding can only ever narrow who holds a
    seat, never add a second holder.

    ``bindings`` comes from the local operator (``seat_bindings``), never from
    an invitation or a remote party. Callers that pass no bindings (the remote
    recipient discovery check in ``invitation_inbox.recipient``) get the
    own-seat rule only, by design: a host never learns or trusts a remote
    store's bindings.
    """
    name = identity.get("name")
    hosted = bindings or {}
    if not isinstance(speaker, str) or not isinstance(name, str):
        return False
    if speaker in hosted:
        return hosted[speaker] == name
    return speaker == name
from cobble.meeting_door import ROOM_ID, TOKEN

MAX_RESPONSE = 2 * 1024 * 1024
TIMEOUT = 5


class PeerPostOutcomeUnknown(RuntimeError):
    """A contribution may have been tabled in the host room; do not retry."""
    def __init__(self, reason):
        super().__init__(f"Unverified post outcome ({reason}). It may have been recorded: "
                         "read the meeting before deciding; do not retry automatically.")
        self.reason = reason


class PeerDoor:
    def __init__(self, store, invitation):
        local = load(store)
        if not local:
            raise PermissionError("Provision a named local instance first")
        if (not isinstance(invitation, dict)
                or not permitted_seat(local, invitation.get("speaker"), seat_bindings(store))
                or not isinstance(invitation.get("host_instance_id"), str)
                or not ID_PATTERN.fullmatch(invitation["host_instance_id"])
                or invitation["host_instance_id"] == local["instance_id"]
                or not isinstance(invitation.get("room_id"), str)
                or not ROOM_ID.fullmatch(invitation["room_id"])):
            raise PermissionError("Invitation does not address this pilot instance")
        url = urlsplit(invitation.get("guest_url", ""))
        tokens = parse_qs(url.fragment, strict_parsing=True)
        if (url.scheme != "http" or url.hostname != "127.0.0.1"
                or not url.port or url.username is not None or url.password is not None
                or url.path != "/" or url.query or set(tokens) != {"invite"}
                or len(tokens["invite"]) != 1 or not TOKEN.fullmatch(tokens["invite"][0])):
            raise PermissionError("Only explicit loopback guest invitations are supported")
        self.port = url.port
        self._token = tokens["invite"][0]
        self._host_id = invitation["host_instance_id"]
        self._room_id = invitation["room_id"]
        self._speaker = invitation["speaker"]

    def _request(self, path, text=None):
        """GET is read-only, so any failure is a refusal or a plain error.

        A POST that does not come back as a verified 200 may still have been
        recorded: the host can fail after its durable write (and answer 403),
        and the gateway or relay answer 502 after an upstream failure. So every
        such POST outcome is reported as unknown, never as a refusal.
        """
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=TIMEOUT)
        headers = {"X-Cobble-Room-Token": self._token}
        try:
            if text is None:
                conn.request("GET", path, headers=headers)
            else:
                headers.update({"Origin": f"http://127.0.0.1:{self.port}",
                                "Content-Type": "application/json"})
                conn.request("POST", path, json.dumps({"text": text}), headers)
            response = conn.getresponse()
            status = response.status
            raw = response.read(MAX_RESPONSE + 1)
        except (OSError, http.client.HTTPException) as error:
            if text is None:
                raise
            raise PeerPostOutcomeUnknown("no response") from error
        finally:
            conn.close()
        if status != 200:
            if text is None:
                raise PermissionError("Peer Door refused the request")
            raise PeerPostOutcomeUnknown(f"HTTP {status}")
        try:
            if len(raw) > MAX_RESPONSE:
                raise ValueError("Peer response exceeds pilot limit")
            return json.loads(raw)
        except ValueError:
            if text is None:
                raise
            raise PeerPostOutcomeUnknown("unreadable response") from None

    def read(self):
        data = self._request("/api/guest/session")
        if (data.get("host_instance_id") != self._host_id
                or data.get("meeting", {}).get("id") != self._room_id
                or data.get("speaker") != self._speaker):
            raise PermissionError("Unexpected peer, room or seat")
        return data

    def post(self, text):
        if not isinstance(text, str) or not 0 < len(text.strip()) <= 2000:
            raise ValueError("Contribution must be 1–2000 characters")
        # Verify the invited seat before a deliberate write. Refusals the
        # read-only snapshot can show are definite; once the POST is sent,
        # anything short of a verified 200 is an unknown outcome.
        meeting = self.read().get("meeting", {})
        if meeting.get("state") == "closed":
            raise PermissionError("This meeting is closed")
        if not meeting.get("convenor_started"):
            raise PermissionError("Waiting for convenor's opening agenda")
        result = self._request("/api/guest/post", text)
        if not isinstance(result, dict) or result.get("speaker") != self._speaker:
            raise PeerPostOutcomeUnknown("unexpected response")
        return result
