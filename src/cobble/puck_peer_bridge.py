"""Explicit local delegation of an accepted peer invitation to Puck.

Compatibility aliases for ``Seat(store, "Puck")``; see ``cobble.peer_seat``.
No token or destination is accepted from MCP. The host remains authoritative.
"""
from cobble.peer_seat import Seat


def _seat(store):
    return Seat(store, "Puck")


def delegate(store, key):
    """Local operator only; never expose this function through MCP."""
    _seat(store).delegate(key)


def withdraw(store, key):
    _seat(store).withdraw(key)


def read(store, key):
    return _seat(store).read(key)


def post(store, key, text):
    return _seat(store).post(key, text)
