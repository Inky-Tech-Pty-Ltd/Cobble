"""Local, lossless snapshots of conversations and projects from a Claude data export.

The twin of openai_export. The export's ZIPs remain the source of truth: keep
them where they are (in Study: ~/cobble-data/anthropic/exports/DATE/). This
module reads them and keeps one immutable, digest-named version of each
conversation and project record, so later exports add revisions and never
delete earlier ones. Nothing is sent over the network.

Only conversations-*.zip and projects-*.zip are read. The other ZIPs
(memories, reflections, frames, light metadata and so on) stay archived as
they are, raw, until someone decides how to use them.

Do not put the derived store in a Git repository or a served directory.
"""
from datetime import datetime
from hashlib import sha256
from pathlib import Path
from tempfile import NamedTemporaryFile
from zipfile import ZipFile
import json
import os
import re

SAFE_ID = re.compile(r"[A-Za-z0-9_-]{1,128}\Z")
CONVERSATIONS_ZIP = re.compile(r"conversations-[0-9]+\.zip\Z")
PROJECTS_ZIP = re.compile(r"projects-[0-9]+\.zip\Z")
CONVERSATIONS_JSON = re.compile(r"(^|/)conversations\.json\Z")
PROJECT_JSON = re.compile(r"(^|/)projects/[A-Za-z0-9_-]{1,128}\.json\Z")
MAX_MEMBER_BYTES = 512 * 1024 * 1024
KINDS = ("conversations", "projects")


def _source_zips(source):
    """The export ZIPs this importer reads, from a directory or a single ZIP."""
    path = Path(source).expanduser()
    if path.is_symlink():
        raise ValueError("Refusing to follow a source symlink")
    path = path.resolve(strict=True)
    candidates = sorted(path.iterdir()) if path.is_dir() else [path]
    chosen = [p for p in candidates
              if (CONVERSATIONS_ZIP.fullmatch(p.name) or PROJECTS_ZIP.fullmatch(p.name))
              and p.is_file() and not p.is_symlink()]
    if not chosen:
        raise ValueError("No conversations-N.zip or projects-N.zip found")
    return chosen


def _file_digest(path):
    digest = sha256()
    with Path(path).open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _load_member(archive, name):
    if archive.getinfo(name).file_size > MAX_MEMBER_BYTES:
        raise ValueError("Export member exceeds supported size")
    return json.loads(archive.read(name).decode("utf-8"))


def _record_id(record):
    rid = record.get("uuid") if isinstance(record, dict) else None
    if not isinstance(rid, str) or not SAFE_ID.fullmatch(rid):
        raise ValueError("Invalid or unsafe record ID")
    return rid


def read_export(source):
    """Return ({kind: {id: record}}, timestamp, zips). Validates everything first."""
    zips = _source_zips(source)
    records = {kind: {} for kind in KINDS}
    stamps = []
    for path in zips:
        kind = "conversations" if CONVERSATIONS_ZIP.fullmatch(path.name) else "projects"
        with ZipFile(path) as archive:
            pattern = CONVERSATIONS_JSON if kind == "conversations" else PROJECT_JSON
            names = sorted(n for n in archive.namelist() if pattern.search(n))
            if not names:
                raise ValueError(f"No {kind} JSON found in {path.name}")
            for name in names:
                data = _load_member(archive, name)
                items = data if kind == "conversations" else [data]
                if not isinstance(items, list):
                    raise ValueError("Expected a list of conversations")
                for record in items:
                    rid = _record_id(record)
                    if rid in records[kind]:
                        raise ValueError(f"Duplicate {kind[:-1]} ID in export")
                    records[kind][rid] = record
            stamps.extend(datetime(*i.date_time).isoformat(timespec="seconds")
                          for i in archive.infolist())
    return records, max(stamps), zips


def _encoded(value):
    return (json.dumps(value, ensure_ascii=False, sort_keys=True,
                       separators=(",", ":")) + "\n").encode("utf-8")


def _atomic_write(path, content):
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    with NamedTemporaryFile(mode="wb", dir=path.parent, prefix=".import-", delete=False) as temp:
        name = temp.name
        try:
            temp.write(content)
            temp.flush()
            os.fsync(temp.fileno())
        except BaseException:
            Path(name).unlink(missing_ok=True)
            raise
    try:
        os.chmod(name, 0o600)
        os.replace(name, path)
    finally:
        Path(name).unlink(missing_ok=True)


def _refuse_git(store):
    if any((p / ".git").exists() for p in (store, *store.parents)):
        raise ValueError("Refusing to store private conversations inside a Git checkout")


def import_export(source, store, dry_run=False):
    """Import one Claude export snapshot; keep immutable record revisions.

    A newer export may omit a record: that never deletes earlier data. An
    older export imported late never rolls a latest pointer back. Repeated
    imports of the same ZIPs are no-ops. Output is counts only.
    """
    store = Path(store).expanduser().resolve()
    _refuse_git(store)
    zips = _source_zips(source)
    root = store / "anthropic"
    fingerprint = sha256("".join(f"{p.name}:{_file_digest(p)}\n" for p in zips)
                         .encode()).hexdigest()
    manifest_path = root / "imports" / (fingerprint + ".json")
    if manifest_path.exists():
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        return {"already_imported": True, "dry_run": dry_run,
                **{k: manifest["counts"][k] for k in KINDS},
                "created": 0, "revised": 0, "unchanged": 0}

    records, source_timestamp, zips = read_export(source)
    operations = []
    for kind in KINDS:
        for rid, record in records[kind].items():
            encoded = _encoded(record)
            digest = sha256(encoded).hexdigest()
            base = root / kind / rid
            pointer = base / "latest.json"
            if pointer.is_symlink():
                raise ValueError("Symlinked snapshot pointer")
            prior = json.loads(pointer.read_text(encoding="utf-8")) if pointer.exists() else None
            state = ("created" if prior is None else
                     "unchanged" if prior.get("sha256") == digest else "revised")
            operations.append((kind, rid, base, encoded, digest, prior, state))

    summary = {"already_imported": False, "dry_run": dry_run,
               **{k: len(records[k]) for k in KINDS},
               **{s: sum(op[6] == s for op in operations)
                  for s in ("created", "revised", "unchanged")}}
    if dry_run:
        return summary

    entries = {kind: {} for kind in KINDS}
    for kind, rid, base, encoded, digest, prior, state in operations:
        version = base / "versions" / (digest + ".json")
        if version.is_symlink():
            raise ValueError("Symlinked snapshot version")
        if version.exists():
            if version.read_bytes() != encoded:
                raise ValueError("Stored record digest collision or corruption")
        else:
            _atomic_write(version, encoded)
        entries[kind][rid] = digest
        if prior is None or source_timestamp >= prior.get("source_timestamp", ""):
            _atomic_write(base / "latest.json", _encoded({
                "sha256": digest, "version": "versions/" + digest + ".json",
                "source_export": fingerprint, "source_timestamp": source_timestamp}))

    _atomic_write(manifest_path, _encoded({
        "format": "anthropic-export-snapshot-1",
        "export_fingerprint": fingerprint,
        "zips": {p.name: _file_digest(p) for p in zips},
        "source_timestamp": source_timestamp,
        "counts": {k: len(records[k]) for k in KINDS},
        "record_sha256": entries}))
    return summary


# --------------------------------------------------------------------------
# Text for local search: what was said, not how it was produced.
# --------------------------------------------------------------------------

def _said(message):
    """A message's visible text: its text blocks, or its plain text if it has none.

    Thinking, tool calls and results, images, documents and injected prompt
    blocks stay in the archived record but are not indexed.
    """
    content = message.get("content")
    if isinstance(content, list) and content:
        parts = [b.get("text") for b in content
                 if isinstance(b, dict) and b.get("type") == "text"
                 and isinstance(b.get("text"), str)]
        return "\n".join(p for p in parts if p.strip())
    text = message.get("text")
    return text if isinstance(text, str) else ""


def record_text(kind, record):
    """(title, body) for a stored conversation or project record."""
    if kind == "conversations":
        title = record.get("name") if isinstance(record.get("name"), str) else ""
        lines = [title] if title else []
        for message in record.get("chat_messages") or []:
            if not isinstance(message, dict):
                continue
            said = _said(message)
            if said.strip():
                sender = message.get("sender") if isinstance(message.get("sender"), str) else ""
                lines.append(f"{sender}: {said}")
        return title, "\n\n".join(lines)
    title = record.get("name") if isinstance(record.get("name"), str) else ""
    lines = [s for s in (title, record.get("description"), record.get("prompt_template"))
             if isinstance(s, str) and s.strip()]
    for doc in record.get("docs") or []:
        if isinstance(doc, dict) and isinstance(doc.get("content"), str):
            name = doc.get("filename") if isinstance(doc.get("filename"), str) else ""
            lines.append(f"{name}\n{doc['content']}")
    return title, "\n\n".join(lines)
