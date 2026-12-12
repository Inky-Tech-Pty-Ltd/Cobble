"""Restricted meeting adapter: three operations for one configured seat.

This is the whole surface a connected intelligence gets: list its delegated
meetings, read one in bounded pages, and table a contribution. The seat is
fixed when the adapter starts and is never taken from a tool argument. There
is no corpus, filesystem, GitHub, operator or network-destination access.

Every operation re-checks the per-seat opt-in, the accepted invitation, the
local delegation and local expiry before anything reaches the host. The host
remains authoritative for revocation and for what the seat may see.
"""
from datetime import datetime, timezone
import json
import os

from cobble.invitation_inbox import InvitationInbox
from cobble.peer_seat import Seat

DEFAULT_LIMIT = 20
MAX_LIMIT = 50
FIELD_CHARS = 4000      # any one question, answer or order
PAGE_CHARS = 20000      # all turn text in one page
OUTPUT_CHARS = 4000     # room output summary


def _clip(value, limit):
    if value is None:
        return None
    if not isinstance(value, str):
        value = json.dumps(value, ensure_ascii=False)
    return value if len(value) <= limit else value[:limit] + " …[clipped]"


class SeatAdapter:
    def __init__(self, store, seat_name):
        """Fail at start-up on an unknown seat or the wrong habitat."""
        self.seat = Seat(store, seat_name)
        self.seat.require_habitat()
        self.store = store

    @property
    def name(self):
        return self.seat.name

    def _check(self, invitation_id):
        """Opt-in, accepted entry, this seat, local delegation, then expiry."""
        inbox = self.seat._authorised(invitation_id)
        entry = inbox._entry(invitation_id, state="accepted")
        expires = datetime.fromisoformat(entry["invitation"]["expires_utc"])
        if expires.tzinfo is None or expires <= datetime.now(timezone.utc):
            raise PermissionError("Invitation has expired")
        return entry

    def meeting_list(self):
        if os.environ.get(self.seat.opt_in) != "1":
            raise PermissionError(f"Remote {self.name} participation disabled locally")
        invitations = []
        for item in InvitationInbox(self.store).list():
            if item["state"] != "accepted":
                continue
            try:
                self._check(item["id"])
            except (PermissionError, ValueError):
                continue
            invitations.append({k: item[k] for k in ("id", "host_name", "title", "expires_utc")})
        return {"seat": self.name, "invitations": invitations}

    def meeting_read(self, invitation_id, after=None, limit=DEFAULT_LIMIT):
        if type(limit) is not int or not 1 <= limit <= MAX_LIMIT:
            raise ValueError(f"limit must be 1–{MAX_LIMIT}")
        if after is not None and not isinstance(after, str):
            raise ValueError("after must be a turn id")
        self._check(invitation_id)
        data = self.seat.read(invitation_id)
        turns = data.get("turns") or []

        def shape(turn):
            shaped = {k: turn.get(k) for k in ("turn_id", "created_utc", "status", "speaker",
                                              "provider", "authorised_voice")}
            shaped["question"] = _clip(turn.get("question"), FIELD_CHARS)
            shaped["answer"] = _clip(turn.get("answer"), FIELD_CHARS)
            return shaped, len(shaped["question"] or "") + len(shaped["answer"] or "")

        page, used = [], 0
        if after is None:
            # Newest page first: fill backwards from the newest turn, so text
            # pressure drops the oldest turns of the page, never the newest.
            for turn in reversed(turns[max(0, len(turns) - limit):]):
                shaped, size = shape(turn)
                if page and used + size > PAGE_CHARS:
                    break
                page.insert(0, shaped)
                used += size
            start = len(turns) - len(page)
        else:
            ids = [t.get("turn_id") for t in turns]
            if after not in ids:
                raise ValueError("Unknown cursor")
            start = ids.index(after) + 1
            for turn in turns[start:start + limit]:
                shaped, size = shape(turn)
                if page and used + size > PAGE_CHARS:
                    break
                page.append(shaped)
                used += size
        end = start + len(page)
        meeting = dict(data.get("meeting") or {})
        meeting["standing_orders"] = _clip(meeting.get("standing_orders"), FIELD_CHARS)
        return {
            "seat": self.name,
            "meeting": meeting,
            "turns": page,
            "earlier_available": start > 0,
            "first": page[0]["turn_id"] if page else None,
            "next": page[-1]["turn_id"] if page and end < len(turns) else None,
            "room_output": _clip(data.get("room_output"), OUTPUT_CHARS),
        }

    def meeting_post(self, invitation_id, text):
        """Table one deliberate contribution. Never retried here.

        An outcome that can't be confirmed is reported as unknown: the
        contribution may or may not have landed, so read the room before
        deciding whether to post again.
        """
        self._check(invitation_id)
        try:
            result = self.seat.post(invitation_id, text)
        except (RuntimeError, OSError, TimeoutError):
            return {"status": "unknown", "retry": False,
                    "detail": "Outcome unconfirmed. Read the meeting before posting again."}
        return {"status": "posted", "speaker": result.get("speaker"),
                "turn_id": result.get("turn_id")}
