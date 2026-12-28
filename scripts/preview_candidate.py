"""Run a trusted candidate on a disposable local copy of Snug meetings (Linux/WSL)."""
import argparse
from contextlib import contextmanager
import json
import os
from pathlib import Path
import stat
import tempfile
from unittest.mock import patch

import snug_demo_web as web
from cobble.local_search import build
from cobble.meeting_rooms import ROOM_ID, MeetingCatalog
from cobble.snug_live import TURN_ID

FIELDS = {
    None: ("id title created_utc standing_orders state precedence room_voice redacted "
           "agenda_visible orders_visible"),
    "turns": "turn_id kind created_utc provider speaker question context_sha256",
    "attempts": "turn_id",
    "outcomes": "turn_id status answer model usage",
}


def selected(live):
    """Enumerate only meeting metadata and the three ledger record types."""
    def children(folder):
        if folder.is_symlink():
            raise ValueError("Refusing redirected meeting directory")
        return sorted(folder.iterdir()) if folder.exists() else []

    rooms = [live / "default"]
    rooms.extend(p for p in children(live / "rooms") if ROOM_ID.fullmatch(p.name))
    for room in rooms:
        if room.is_symlink():
            raise ValueError("Refusing redirected room")
        meta = room / "room.json"
        if meta.is_symlink() or meta.exists():
            yield meta, None
        for kind in ("turns", "attempts", "outcomes"):
            for path in children(room / kind):
                if path.suffix == ".json" and TURN_ID.fullmatch(path.stem):
                    yield path, kind


def read_record(root, relative):
    # Reopen each component without following links, even if renamed during capture.
    fd = os.open(root, os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        for component in relative.parts[:-1]:
            child = os.open(component, os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=fd)
            os.close(fd)
            fd = child
        with os.fdopen(os.open(relative.name, os.O_RDONLY | os.O_NOFOLLOW |
                               os.O_NONBLOCK, dir_fd=fd), "rb") as stream:
            info = os.fstat(stream.fileno())
            if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
                raise ValueError("Expected a private regular meeting file")
            return json.load(stream)
    finally:
        os.close(fd)


def capture(source, target):
    live = source / "snug" / "live"
    if (source / "snug").is_symlink() or live.is_symlink() or not live.is_dir():
        raise ValueError("Expected a local store containing snug/live")
    records = list(selected(live))
    if not records:
        raise ValueError("No meeting data found. Check --source.")
    for path, kind in records:
        relative = path.relative_to(source)
        record = read_record(source, relative)
        if kind and record.get("turn_id") != path.stem:
            raise ValueError("Mismatched meeting turn")
        record = {k: record[k] for k in FIELDS[kind].split() if k in record}
        if kind == "turns":
            record["context"] = {}
        dest = target / relative
        dest.parent.mkdir(parents=True, exist_ok=True)
        with dest.open("x", encoding="utf-8") as out:
            json.dump(record, out)
    if records != list(selected(live)):
        raise RuntimeError("Meeting files changed during capture. Please retry.")
    MeetingCatalog(target).list()


@contextmanager
def preview(source, port):
    source = source.expanduser().absolute()
    if source.resolve(strict=True) != source:
        raise ValueError("Use the physical source path without links or ..")
    with tempfile.TemporaryDirectory(prefix="cobble-preview-", dir="/tmp") as tmp:
        store = Path(tmp)
        capture(source, store)
        index = store / "index/search.sqlite3"
        build(store, index)
        page = store / "preview.html"
        html = web.HTML.read_text(encoding="utf-8")
        html = html.replace("<body>", "<body data-preview-pave>", 1)
        page.write_text(html.replace("Cobble · ", "PREVIEW · Cobble · ").replace(
            "</style>", ".header{box-shadow:inset 0 3px #d97706}</style>", 1),
            encoding="utf-8")
        with patch.object(web, "HTML", page), web.create_server(store, index, port) as server:
            print(f"Private preview http://127.0.0.1:{server.server_port}  "
                  f"Ctrl+C discards edits. Temporary data: {store}", flush=True)
            yield server


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", required=True, type=Path, help="Operator store (read only)")
    parser.add_argument("--port", type=int, default=8898)
    args = parser.parse_args()
    os.umask(0o077)
    try:
        with preview(args.source, args.port) as server:
            server.serve_forever()
    except KeyboardInterrupt:
        pass
