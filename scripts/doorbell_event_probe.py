"""Isolated, in-memory Doorbell event source; synthetic fixtures only.

No network, live room access, supplier call, or posting capability.
"""
from dataclasses import dataclass, asdict
import json


@dataclass(frozen=True)
class Contribution:
    room_id: str
    turn_id: str
    sequence: int
    author: str
    text: str
    schema: str = "cobble.doorbell.contribution.v1"
    synthetic: bool = True


@dataclass(frozen=True, eq=False)
class Admission:
    room_id: str
    recipient: str
    after: int


@dataclass(frozen=True)
class Page:
    events: tuple
    next_cursor: int
    more: bool


class EventSource:
    """One synthetic room. Admissions are local object capabilities, not wire auth."""

    def __init__(self, room_id, *, capacity=128):
        if not isinstance(room_id, str) or not room_id.startswith("synthetic-"):
            raise ValueError("synthetic room required")
        if type(capacity) is not int or not 1 <= capacity <= 128:
            raise ValueError("invalid capacity")
        self.room_id = room_id
        self.capacity = capacity
        self._events = []
        self._by_turn = {}
        self._admissions = set()

    def admit(self, recipient):
        if not isinstance(recipient, str) or not 0 < len(recipient) <= 128:
            raise ValueError("invalid recipient")
        grant = Admission(self.room_id, recipient, len(self._events))
        self._admissions.add(grant)
        return grant

    def revoke(self, grant):
        self._admissions.discard(grant)

    def append(self, turn_id, author, text):
        """Only the fixture producer calls this; no caller-supplied cursor."""
        for value, bound in ((turn_id, 128), (author, 128), (text, 2000)):
            if not isinstance(value, str) or not 0 < len(value) <= bound:
                raise ValueError("invalid contribution field")
        prior = self._by_turn.get(turn_id)
        if prior is not None:
            if (author, text) != (prior.author, prior.text):
                raise ValueError("turn is immutable; append a new correction")
            return prior
        if len(self._events) >= self.capacity:
            raise OverflowError("fixture full; no silent history eviction")
        event = Contribution(self.room_id, turn_id, len(self._events) + 1, author, text)
        self._events.append(event)
        self._by_turn[turn_id] = event
        return event

    def read(self, grant, after, *, limit=20):
        if not isinstance(grant, Admission) or grant not in self._admissions:
            raise PermissionError("no active admission")
        if type(after) is not int or not grant.after <= after <= len(self._events):
            raise ValueError("cursor outside authorised stream")
        if type(limit) is not int or not 1 <= limit <= 20:
            raise ValueError("invalid page limit")
        events = tuple(self._events[after:after + limit])
        cursor = after + len(events)
        return Page(events, cursor, cursor < len(self._events))


class MockReceiver:
    """Receipt only; records attributed data, never executes or posts it."""

    def __init__(self, grant):
        self.grant = grant
        self.cursor = grant.after
        self.received = []

    def receive(self, source, *, limit=20):
        page = source.read(self.grant, self.cursor, limit=limit)
        # This in-process fixture has no crash durability or external side effects.
        records = [asdict(event) for event in page.events]
        self.received.extend(records)
        self.cursor = page.next_cursor
        return records


def demo():
    source = EventSource("synthetic-doorbell")
    source.append("before", "Fixture", "Before admission; not delivered.")
    receiver = MockReceiver(source.admit("Rosalind fixture"))
    source.append("turn-1", "Joe fixture", "The blue pebble is on the table.")
    print(json.dumps(receiver.receive(source), indent=2))
    print(json.dumps({"cursor": receiver.cursor, "next_read": receiver.receive(source),
                      "supplier_activated": False, "public_reply": False}))


if __name__ == "__main__":
    demo()
