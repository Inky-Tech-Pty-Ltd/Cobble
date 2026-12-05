"""Deliberate local Cobble-to-Cobble participation over the existing guest Door.

No remote HTTP, ambient proxy, automatic posting, retries or supplier calls.
An invitation is a bearer capability, not proof of the holder's identity.
"""
import http.client
import json
from urllib.parse import urlsplit, parse_qs

from cobble.instance_identity import ID_PATTERN, load


# Operator-controlled: the established habitat that may hold each hosted seat.
# Changed only in code, never through MCP or an invitation.
# Operator-controlled: which established habitat may take which seat.
# A habitat may take its own seat (Rosalind in Rosalind's habitat), or host
# another named seat (Puck in Snug, the legacy name of Puck in the Wild).
SEAT_HABITATS = {"Puck": "Snug", "Rosalind": "Rosalind"}


def permitted_seat(identity, speaker):
    """A habitat may take its own seat, or a seat it hosts, without relabelling its identity."""
    name = identity.get("name")
    return (isinstance(speaker, str) and isinstance(name, str)
            and (speaker == name or SEAT_HABITATS.get(speaker) == name))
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
                or not permitted_seat(local, invitation.get("speaker"))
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
