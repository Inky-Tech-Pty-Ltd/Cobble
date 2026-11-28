"""Local owner-edited Town square noticeboard, not a publication service."""
import hashlib
import json
import os
from pathlib import Path
import tempfile
import threading

BRANCHES = ("Wishlist of rooms", "Wishlist intelligence connectors", "Offering")
GROUPS = {
    "Furniture": ["Calendar", "Microphone", "Speaker", "Camera", "Whiteboard", "Spotlight"],
    "Senses": ["Browser", "Search engine", "Vision", "Hearing", "..."],
    "Actions": ["Coding", "Robotics"],
    "Ingestion": ["Email", "Social media", "Databases", "Chat histories", "Meetings",
                  "Natural languages", "Programming languages", "Translation"],
    "Immune system": ["Door development", "Identify foreign body", "Vomit, sneeze, cough",
                      "Destroy foreign body"],
    "Room types": ["Classroom", "Auditorium", "Marketplace", "Parliament", "Private office",
                   "Meditation cell"],
}
CONNECTORS = ["Human", "Claude", "ChatGPT", "Kimi K", "Mistral", "Solar", "Elephant",
              "Orca", "Corvid", "Dog"]


def initial(owner):
    # The original wishlist is Joe's expressed demand, not Puck's or a global inventory.
    return {
        BRANCHES[0]: "\n".join(line for category, items in GROUPS.items()
                               for line in [category, *("  " + x for x in items)]) if owner == "Joe" else "",
        BRANCHES[1]: "\n".join(CONNECTORS) if owner == "Joe" else "",
        BRANCHES[2]: "Cobble prototype" if owner == "Joe" else "",
    }


def validate(outlines):
    if not isinstance(outlines, dict) or set(outlines) != set(BRANCHES):
        raise ValueError("Expected three Town square branches")
    clean = {}
    for branch in BRANCHES:
        value = outlines[branch]
        if not isinstance(value, str) or len(value) > 4000:
            raise ValueError("Each branch must be text of at most 4000 characters")
        lines = []
        previous = -1
        for raw in value.splitlines():
            if not raw.strip():
                continue
            if any(ord(c) < 32 or ord(c) == 127 for c in raw):
                raise ValueError("Use ordinary text and spaces, not tabs or control characters")
            label = raw.strip()
            indent = len(raw) - len(raw.lstrip(" "))
            if indent % 2 or indent > 8 or indent // 2 > previous + 1:
                raise ValueError("Indent subitems by two spaces per level; do not skip levels")
            if len(label) > 100 or len(lines) >= 100:
                raise ValueError("At most 100 items per branch, each at most 100 characters")
            previous = indent // 2
            lines.append(" " * indent + label)
        clean[branch] = "\n".join(lines)
    if len(json.dumps(clean, ensure_ascii=False).encode("utf-8")) > 6000:
        raise ValueError("Town square exceeds the pilot size limit")
    return clean


def snapshot(outlines):
    payload = json.dumps(outlines, sort_keys=True, ensure_ascii=False).encode("utf-8")
    return {"outlines": outlines, "revision": hashlib.sha256(payload).hexdigest()}


class TownSquare:
    def __init__(self, store, owner):
        self.root = Path(store).expanduser().resolve()
        self.path = self.root / "town-square.json"
        self.owner = owner
        self.lock = threading.RLock()

    def read(self):
        with self.lock:
            if self.path.is_symlink():
                raise PermissionError("Unsafe Town square file")
            if not self.path.exists():
                return snapshot(initial(self.owner))
            if not self.path.is_file() or self.path.stat().st_size > 8192:
                raise ValueError("Invalid Town square file")
            return snapshot(validate(json.loads(self.path.read_text(encoding="utf-8"))))

    def save(self, outlines, revision):
        with self.lock:
            if self.read()["revision"] != revision:
                raise ValueError("Town square changed; reload before saving")
            cleaned = validate(outlines)
            fd, temp = tempfile.mkstemp(prefix=".town-square-", dir=self.root)
            try:
                with os.fdopen(fd, "w", encoding="utf-8") as stream:
                    os.fchmod(stream.fileno(), 0o600)
                    json.dump(cleaned, stream, ensure_ascii=False)
                    stream.flush()
                    os.fsync(stream.fileno())
                os.replace(temp, self.path)
                directory = os.open(self.root, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
                try:
                    os.fsync(directory)
                finally:
                    os.close(directory)
            finally:
                Path(temp).unlink(missing_ok=True)
            return snapshot(cleaned)
