"""Local instance identity for the explicitly provisioned Candidate 5 pilot.

An ID is a durable local label, not a public key or proof of identity.
A fresh store avoids inheriting any other entity's private memories.
"""
import json
import os
from pathlib import Path
import re
import secrets

PILOT_NAMES = ("Joe", "Puck", "Sankarshan", "Rosalind", "Snug")
MEETING_NAMES = PILOT_NAMES + ("CAITG",)
ID_PATTERN = re.compile(r"[0-9a-f]{32}\Z")
FILENAME = "cobble-instance.json"


def _root(store):
    path = Path(store).expanduser().absolute()
    if path.is_symlink() or path.resolve() != path:
        raise PermissionError("Instance store must not be redirected")
    if any((p / ".git").exists() for p in (path, *path.parents)):
        raise PermissionError("Instance store must stay outside Git")
    return path


def provision(store, name):
    """Create a new private store, never relabel an existing one."""
    if name not in PILOT_NAMES or name == "Snug":
        raise ValueError("Snug is an established entity; use adopt_snug on its legacy store")
    root = _root(store)
    root.mkdir(mode=0o700, parents=False, exist_ok=False)
    identity = {"instance_id": secrets.token_hex(16), "name": name}
    fd = os.open(root / FILENAME, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as stream:
        json.dump(identity, stream, sort_keys=True)
        stream.write("\n")
        stream.flush()
        os.fsync(stream.fileno())
    return identity


def adopt_snug(store):
    """Add one durable entity identity to Snug's existing legacy store.

    Do not reinitialise, migrate or modify any previous meeting, memory or index.
    Joe remains the local operator. Invoke only after an independent backup.
    """
    root = _root(store)
    if (root.name != "cobble-data" or not root.is_dir()
            or (root / "snug").is_symlink()
            or (root / "snug" / "live").is_symlink()
            or not (root / "snug" / "live").is_dir()
            or (root / "index").is_symlink()
            or (root / "index" / "search.sqlite3").is_symlink()
            or not (root / "index" / "search.sqlite3").is_file()):
        raise PermissionError("Expected established legacy cobble-data with meetings and index")
    manifest = root / FILENAME
    if manifest.is_symlink() or manifest.exists():
        raise FileExistsError("Instance identity already exists: refusing to alter it")
    identity = {"instance_id": secrets.token_hex(16), "name": "Snug",
                "operator_name": "Joe"}
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0)
    fd = os.open(manifest, flags, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as stream:
        json.dump(identity, stream, sort_keys=True)
        stream.write("\n")
        stream.flush()
        os.fsync(stream.fileno())
    dir_fd = os.open(root, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
    try:
        os.fsync(dir_fd)
    finally:
        os.close(dir_fd)
    return identity


def load(store):
    """Read an existing identity; legacy stores have no instance manifest."""
    root = _root(store)
    path = root / FILENAME
    if path.is_symlink():
        raise PermissionError("Unsafe instance identity")
    if not path.exists():
        return None
    if not path.is_file() or path.stat().st_size > 1024:
        raise ValueError("Invalid instance identity")
    identity = json.loads(path.read_text(encoding="utf-8"))
    legacy_name = (isinstance(identity, dict)
                   and set(identity) == {"instance_id", "name"}
                   and identity.get("name") in PILOT_NAMES
                   and identity.get("name") != "Snug")
    adopted_snug = (isinstance(identity, dict)
                    and set(identity) == {"instance_id", "name", "operator_name"}
                    and identity.get("name") == "Snug"
                    and identity.get("operator_name") == "Joe")
    if (not (legacy_name or adopted_snug)
            or not isinstance(identity["instance_id"], str)
            or not ID_PATTERN.fullmatch(identity["instance_id"])):
        raise ValueError("Invalid instance identity")
    return identity


def require_index(store, index):
    """A named pilot must not point its search at another entity's index."""
    root = _root(store)
    path = Path(index).expanduser().absolute()
    if path.resolve() != path or not path.is_relative_to(root):
        raise PermissionError("Named instance requires its own local index")
