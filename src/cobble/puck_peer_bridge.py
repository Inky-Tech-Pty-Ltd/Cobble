"""Explicit local delegation of an accepted peer invitation to Puck.

No token or destination is accepted from MCP. The host remains authoritative.
"""
import os
import stat
from pathlib import Path

from cobble.instance_identity import load
from cobble.invitation_inbox import InvitationInbox, ID


def _entry(store, key):
    if not isinstance(key, str) or not ID.fullmatch(key):
        raise PermissionError("Invalid invitation reference")
    identity = load(store)
    if not identity or identity["name"] != "Snug":
        raise PermissionError("Expected established Snug habitat")
    inbox = InvitationInbox(store)
    entry = inbox._entry(key, state="accepted")
    if entry["invitation"]["speaker"] != "Puck":
        raise PermissionError("Invitation is not a Puck seat")
    return inbox


def _folder(store):
    folder = Path(store) / "puck-peer-delegations"
    if folder.is_symlink():
        raise PermissionError("Unsafe delegation directory")
    if folder.exists() and (not folder.is_dir() or folder.stat().st_mode & 0o077):
        raise PermissionError("Unsafe delegation directory")
    return folder


def delegate(store, key):
    """Local operator only; never expose this function through MCP."""
    inbox = _entry(store, key)
    inbox.session(key)
    folder = _folder(store)
    folder.mkdir(mode=0o700, exist_ok=True)
    path = folder / key
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, "w") as stream:
        stream.write(key + "\n")
        stream.flush()
        os.fsync(stream.fileno())


def withdraw(store, key):
    if not isinstance(key, str) or not ID.fullmatch(key):
        raise PermissionError("Invalid invitation reference")
    (_folder(store) / key).unlink(missing_ok=True)


def _authorised(store, key):
    if os.environ.get("COBBLE_MCP_ALLOW_PUCK_PEER_MEETINGS") != "1":
        raise PermissionError("Remote Puck participation disabled locally")
    inbox = _entry(store, key)
    path = _folder(store) / key
    try:
        with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "r") as stream:
            info = os.fstat(stream.fileno())
            if (not stat.S_ISREG(info.st_mode) or info.st_mode & 0o077
                    or info.st_size != 65 or stream.read(66) != key + "\n"):
                raise PermissionError("Invalid local delegation")
    except FileNotFoundError:
        raise PermissionError("No local Puck delegation") from None
    return inbox


def read(store, key):
    return _authorised(store, key).session(key)


def post(store, key, text):
    return _authorised(store, key).post(key, text)
