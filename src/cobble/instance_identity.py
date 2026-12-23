"""Local instance identity for the explicitly provisioned Candidate 5 pilot.

An ID is a durable local label, not a public key or proof of identity.
A fresh store avoids inheriting any other entity's private memories.
"""
import json
import os
from pathlib import Path
import re
import secrets
import unicodedata

# The closed roster. Names join only by a reviewed code change (merge-authority
# rule 4), never through MCP, an invitation or configuration. Alma (Mistral,
# Tender to Loch) and Horatio (Qwen, Spion Kopje) joined on 20 Dec 2026 (#163).
PILOT_NAMES = ("Joe", "Puck", "Sankarshan", "Rosalind", "Snug", "Alma", "Horatio")
# Human guests admitted to a meeting Room through a guest invitation. CAITG
# (Sydney Uni Centre for AI, Trust and Governance) was first admitted on
# 15 Dec 2026; its meeting and invitation records must stay readable. CAITG
# is a meeting seat only: it is not in PILOT_NAMES, so it is not a peer seat
# or invitation-envelope host. (PILOT_NAMES does not limit habitat display
# names; see RESERVED_SEATS for operator names.)
HUMAN_GUEST_SEATS = ("Sankarshan", "CAITG")
MEETING_NAMES = PILOT_NAMES + ("CAITG",)
# Intelligences and established entities seated in pilot rooms. A habitat's
# operator may not take one of these names (compared case-insensitively).
# CAITG is reserved because it is a guest seat, not a habitat operator.
# Sankarshan is deliberately not reserved: he operates his own habitat
# (Kolkata) and is also a guest in others. If CAITG ever runs its own Cobble,
# move it out of this list in the same way.
# This only avoids the plainest collisions: confusable spellings in other
# scripts still pass, so presentation must distinguish roles and seats by
# more than their spelling.
RESERVED_SEATS = ("Puck", "Rosalind", "Snug", "Alma", "Horatio", "CAITG")
ID_PATTERN = re.compile(r"[0-9a-f]{32}\Z")
FILENAME = "cobble-instance.json"
MAX_NAME = 32


def display_name(name):
    """True for a plain display name: one to three words of letters.

    Letters may be followed by combining marks, so names in scripts such as
    Devanagari and Bengali are accepted. Apostrophes and hyphens may join
    letters inside a word ("O'Neil", "Jean-Paul"). A display name is a label
    shown to a room, never proof of identity or a grant of authority:
    authority comes from holding the habitat's own store and console, and
    identity from its instance ID.
    """
    if not isinstance(name, str) or not 0 < len(name) <= MAX_NAME:
        return False
    words = name.split(" ")
    if len(words) > 3:
        return False
    for word in words:
        if not word or not word[0].isalpha():
            return False
        if word[-1] in "'-":
            return False
        if not all(c.isalpha() or c in "'-" or unicodedata.category(c).startswith("M")
                   for c in word):
            return False
        if "''" in word or "--" in word or "'-" in word or "-'" in word:
            return False
    return True


def operator_allowed(name):
    """A habitat's operator: a display name that is not a reserved seat."""
    return (display_name(name)
            and name.casefold() not in {seat.casefold() for seat in RESERVED_SEATS})


def legacy_bridge_eligible(identity):
    """Deployments that may issue the legacy McKay Puck bridge invitation.

    Exactly the forms that could before operators were named: a legacy store
    with no identity, the original Joe pilot, and adopted Snug operated by
    Joe. A new habitat whose operator is called "Joe" is not one of them; the
    capability belongs to a deployment, never to a name.
    """
    if identity is None:
        return True
    if set(identity) == {"instance_id", "name"}:
        return identity["name"] == "Joe"
    return (set(identity) == {"instance_id", "name", "operator_name"}
            and identity["name"] == "Snug" and identity["operator_name"] == "Joe")


def room_speakers(operator_name):
    """Names that may speak in a room this habitat convenes."""
    return frozenset(MEETING_NAMES) | {operator_name}


def _root(store):
    path = Path(store).expanduser().absolute()
    if path.is_symlink() or path.resolve() != path:
        raise PermissionError("Instance store must not be redirected")
    if any((p / ".git").exists() for p in (path, *path.parents)):
        raise PermissionError("Instance store must stay outside Git")
    return path


def provision(store, name, operator_name=None):
    """Create a new private store, never relabel an existing one.

    Without an operator name this is the original pilot form: the habitat
    is one of the pilot names and is operated under that name. With one,
    the habitat may have any display name, and its operator, who convenes
    its rooms, is named separately. An operator need not be human; a
    habitat's own governance may require that, but the architecture does not. Neither name confers
    authority; the store and its instance ID do.
    """
    if name == "Snug":
        raise ValueError("Snug is an established entity; use adopt_snug on its legacy store")
    if operator_name is None:
        if name not in PILOT_NAMES:
            raise ValueError("Name a separate operator for a habitat outside the pilot")
    elif not display_name(name):
        raise ValueError("Habitat name must be one to three words of letters")
    elif not operator_allowed(operator_name):
        raise ValueError("Operator name must be one to three words of letters, "
                         "and not the name of an intelligence's seat")
    root = _root(store)
    root.mkdir(mode=0o700, parents=False, exist_ok=False)
    identity = {"instance_id": secrets.token_hex(16), "name": name}
    if operator_name is not None:
        identity["operator_name"] = operator_name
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
    operated = (isinstance(identity, dict)
                and set(identity) == {"instance_id", "name", "operator_name"}
                and identity.get("name") != "Snug"
                and display_name(identity.get("name"))
                and operator_allowed(identity.get("operator_name")))
    if (not (legacy_name or adopted_snug or operated)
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
