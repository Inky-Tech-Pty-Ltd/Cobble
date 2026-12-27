"""Email sense: archive one habitat's own mailbox into its private source store.

A sense, not a tool for the intelligence. An operator runs it as the habitat
user. It reuses the credentials the mail adapter already keeps in the habitat
(mail/credentials.json), so it adds no new secret anywhere.

- **Read-only.** Every folder is opened with EXAMINE (a read-only SELECT) and
  every message is fetched with BODY.PEEK[]. Nothing is marked read, moved,
  flagged or deleted, and nothing is sent.
- **Whole messages.** Each message is kept byte for byte as RFC 822, named
  by its SHA-256: messages/SHA256.eml. A message filed in two folders, or
  seen again after a UIDVALIDITY change, is stored once.
- **Resumable.** Each folder keeps a UID map per UIDVALIDITY. A rerun fetches
  only UIDs it hasn't recorded, and it records progress as it goes, so an
  interrupted run can simply be run again.
- **Completist by default, filtered by choice.** All selectable folders are
  read unless the operator names some. Messages above max_bytes are recorded
  as too large rather than silently ignored, and a later run with a higher
  limit fetches them.
- **Honest about gaps.** A letter the folder map records but whose file has
  gone is reported as missing, restored from the same UID when the server
  still has it (and its digest still matches), and otherwise counted as
  unresolved. A message whose size the server doesn't report is never
  fetched; it's counted and retried next run. "complete" is true only when
  no message named by any retained map, in any folder or UIDVALIDITY
  generation, is missing and no size is unknown. A dry run fetches nothing,
  so its "complete" is None: unverified. An old generation's UID is never
  used to fetch from a new generation. Letters deliberately left out as too
  large aren't missing: "complete" can be true while "held_back" is above
  zero. "held_back" counts every placeholder still unarchived in the current
  generation of each folder this run read, whatever the current limit;
  "held_back_eligible" is the part of it already within the current limit
  but not yet fetched (a dry run, or a fetch that vanished or had no size).
- **Quiet.** Results are counts only. No subject, address (not even the
  mailbox's own), body or folder name is printed or logged.

Retiring this importer loses nothing already stored: the archive is plain
files, and local_search rebuilds its index from them without it.
See docs/mail-ingestion.md.
"""
from datetime import datetime, timezone
from hashlib import sha256
import json
import os
import re
from pathlib import Path

from cobble.mail_adapter import (CREDENTIAL_KEYS, OPTIONAL_CREDENTIAL_KEYS, ImapMailbox,
                                 _check_private_dir, _read_private, parse_fetch_meta)
from cobble.mail_policy import normalise_address

DEFAULT_MAX_BYTES = 50 * 1024 * 1024
SAVE_EVERY = 25                 # record progress after this many new messages
FORMAT = "mail-folder-map-1"
SHA_NAME = re.compile(r"[0-9a-f]{64}\.eml\Z")
_LIST = re.compile(rb'\((?P<flags>[^)]*)\) (?P<delim>"(?:[^"\\]|\\.)*"|NIL) (?P<name>.+)\Z')
_UNSELECTABLE = {b"\\noselect", b"\\nonexistent"}


# --------------------------------------------------------------------------
# Credentials: the adapter's own file, with the adapter's own checks.
# --------------------------------------------------------------------------

def load_credentials(habitat):
    """Read <habitat>/mail/credentials.json with the mail adapter's safety checks."""
    root = Path(habitat).expanduser().absolute() / "mail"
    _check_private_dir(root)
    try:
        creds = json.loads(_read_private(root / "credentials.json"))
    except json.JSONDecodeError:
        raise ValueError("credentials.json is not valid JSON") from None
    if not isinstance(creds, dict):
        raise ValueError("credentials.json must be an object")
    if CREDENTIAL_KEYS - set(creds) or set(creds) - CREDENTIAL_KEYS - OPTIONAL_CREDENTIAL_KEYS:
        raise ValueError("credentials.json has missing or unknown keys")
    if normalise_address(creds["address"]) is None:
        raise ValueError("credentials.json has no usable address")
    return creds


# --------------------------------------------------------------------------
# IMAP: the adapter's connection, plus read-only folder access.
# --------------------------------------------------------------------------

def parse_list_line(line):
    """One LIST response line -> (name, selectable), or None if unparseable."""
    if not isinstance(line, bytes):
        return None                       # literal-form names are not supported
    match = _LIST.match(line.strip())
    if not match:
        return None
    flags = {f.lower() for f in match.group("flags").split()}
    raw = match.group("name")
    if raw.startswith(b'"') and raw.endswith(b'"') and len(raw) >= 2:
        raw = re.sub(rb'\\(.)', rb'\1', raw[1:-1])
    try:
        name = raw.decode("ascii")        # IMAP folder names are modified UTF-7
    except UnicodeDecodeError:
        return None
    return name, not (flags & _UNSELECTABLE)


def _quoted(name):
    return '"' + name.replace("\\", "\\\\").replace('"', '\\"') + '"'


class ArchiveMailbox(ImapMailbox):
    """Read-only access to every folder. No STORE, APPEND, COPY or EXPUNGE."""

    def folders(self):
        names = []
        for line in self._call(self.conn.list) or []:
            parsed = parse_list_line(line)
            if parsed and parsed[1]:
                names.append(parsed[0])
        return sorted(set(names))

    def examine(self, folder):
        """Open a folder read-only and return its UIDVALIDITY."""
        self._call(self.conn.select, _quoted(folder), True)
        try:
            _, data = self.conn.response("UIDVALIDITY")
            self.validity = int(data[0])
        except (TypeError, ValueError, IndexError):
            raise RuntimeError("IMAP server gave no UIDVALIDITY") from None
        return self.validity

    def uids(self):
        data = self._call(self.conn.uid, "SEARCH", None, "ALL")
        return sorted(int(u) for u in (data[0] or b"").split())

    def sizes(self, uids):
        if not uids:
            return {}
        out = {}
        for start in range(0, len(uids), 500):
            chunk = ",".join(str(u) for u in uids[start:start + 500])
            for item in self._call(self.conn.uid, "FETCH", chunk, "(UID RFC822.SIZE)") or []:
                head = item[0] if isinstance(item, tuple) else item
                if isinstance(head, bytes):
                    uid, _, size = parse_fetch_meta(head)
                    if uid is not None and size is not None:
                        out[uid] = size
        return out

    # fetch(uid) is inherited: BODY.PEEK[], and only the requested UID's data.


# --------------------------------------------------------------------------
# The private store.
# --------------------------------------------------------------------------

def _encoded(value):
    return (json.dumps(value, ensure_ascii=False, sort_keys=True,
                       separators=(",", ":")) + "\n").encode("utf-8")


def _private_dir(path):
    path.mkdir(parents=True, exist_ok=True, mode=0o700)
    if path.is_symlink() or not path.is_dir():
        raise ValueError(f"{path.name} must be a real directory")
    return path


def _atomic_write(path, content):
    _private_dir(path.parent)
    tmp = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW, 0o600)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(tmp, path)
    except BaseException:
        tmp.unlink(missing_ok=True)
        raise


def account_slug(address):
    slug = normalise_address(address)
    if slug is None or not re.fullmatch(r"[a-z0-9._%+@-]{3,254}", slug):
        raise ValueError("Mailbox address is not usable as a store name")
    return slug


def folder_id(folder):
    return sha256(folder.encode("utf-8")).hexdigest()[:16]


def _refuse_git(store):
    if any((p / ".git").exists() for p in (store, *store.parents)):
        raise ValueError("Refusing to store private mail inside a Git checkout")


def _load_map(path, folder, validity):
    if path.is_symlink():
        raise ValueError("Folder map must not be a symlink")
    if not path.exists():
        return {"format": FORMAT, "folder": folder, "uidvalidity": validity, "uids": {}}
    data = json.loads(path.read_text(encoding="utf-8"))
    if (data.get("format") != FORMAT or data.get("folder") != folder
            or data.get("uidvalidity") != validity or not isinstance(data.get("uids"), dict)):
        raise ValueError("Folder map does not match its folder")
    return data


def _store_message(messages, raw):
    digest = sha256(raw).hexdigest()
    path = messages / (digest + ".eml")
    if path.is_symlink():
        raise ValueError("Stored message must not be a symlink")
    if path.exists():
        if path.read_bytes() != raw:
            raise ValueError("Stored message digest collision or corruption")
        return digest, False
    _atomic_write(path, raw)
    return digest, True


# --------------------------------------------------------------------------
# The import.
# --------------------------------------------------------------------------

def import_mailbox(creds, store, *, folders=None, max_bytes=DEFAULT_MAX_BYTES,
                   dry_run=False, mailbox_factory=None, clock=None):
    """Archive new messages from every (or each named) folder. Returns counts only."""
    store = Path(store).expanduser().resolve()
    _refuse_git(store)
    account = account_slug(creds["address"])
    root = store / "mail" / account
    messages = root / "messages"
    mailbox_factory = mailbox_factory or (lambda: ArchiveMailbox(creds))
    clock = clock or (lambda: datetime.now(timezone.utc))
    started = clock().strftime("%Y-%m-%dT%H:%M:%SZ")

    totals = {"folders": 0, "messages_seen": 0, "new": 0, "stored": 0, "duplicates": 0,
              "too_large": 0, "held_back": 0, "held_back_eligible": 0, "size_unknown": 0, "vanished": 0,
              "missing": 0, "restored": 0, "missing_unresolved": 0}
    per_folder = []
    with mailbox_factory() as box:
        available = box.folders()
        chosen = available if folders is None else list(folders)
        missing_folders = sorted(set(chosen) - set(available))
        if missing_folders:
            raise ValueError(f"{len(missing_folders)} named folder(s) not on the server")
        for folder in chosen:
            validity = box.examine(folder)
            map_path = root / "folders" / folder_id(folder) / f"uidvalidity-{validity}.json"
            fmap = _load_map(map_path, folder, validity)
            known = fmap["uids"]
            uids = box.uids()
            on_server = set(uids)
            pending = [u for u in uids
                       if str(u) not in known
                       or (isinstance(known[str(u)], dict)
                           and known[str(u)].get("too_large", 0) <= max_bytes)]
            # The bookkeeper is not the archive: a mapped letter whose file has
            # gone is missing, and is restored from the same UID if still there.
            lost = sorted(int(u) for u, d in known.items()
                          if isinstance(d, str) and not (messages / (d + ".eml")).is_file())
            repair = [u for u in lost if u in on_server]
            counts = {"folder_id": folder_id(folder), "uidvalidity": validity,
                      "messages": len(uids), "new": len(pending), "stored": 0,
                      "duplicates": 0, "too_large": 0, "size_unknown": 0, "vanished": 0,
                      "missing": len(lost), "restored": 0,
                      "missing_unresolved": len(lost) - len(repair)}
            totals["folders"] += 1
            totals["messages_seen"] += len(uids)
            totals["new"] += len(pending)
            totals["missing"] += len(lost)
            if dry_run or not (pending or repair):
                totals["missing_unresolved"] += counts["missing_unresolved"]
                counts["held_back"], counts["held_back_eligible"] = _held_back(known, max_bytes)
                totals["held_back"] += counts["held_back"]
                totals["held_back_eligible"] += counts["held_back_eligible"]
                per_folder.append(counts)
                continue
            sizes = box.sizes(sorted(set(pending) | set(repair)))
            since_save = 0
            for uid in repair:
                expected = known[str(uid)]
                size = sizes.get(uid)
                raw = box.fetch(uid) if size is not None and size <= max_bytes else None
                if raw is not None and sha256(raw).hexdigest() == expected:
                    _store_message(_private_dir(messages), raw)
                    counts["restored"] += 1
                else:                   # gone, changed, or not safely fetchable now
                    counts["missing_unresolved"] += 1
            for uid in pending:
                size = sizes.get(uid)
                if size is None:        # never fetch a body whose size is unknown
                    counts["size_unknown"] += 1
                    continue
                if size > max_bytes:
                    known[str(uid)] = {"too_large": size}
                    counts["too_large"] += 1
                else:
                    raw = box.fetch(uid)
                    if raw is None:                 # expunged between SEARCH and FETCH
                        counts["vanished"] += 1
                        continue
                    digest, created = _store_message(_private_dir(messages), raw)
                    known[str(uid)] = digest
                    counts["stored" if created else "duplicates"] += 1
                since_save += 1
                if since_save >= SAVE_EVERY:
                    _atomic_write(map_path, _encoded(fmap))
                    since_save = 0
            _atomic_write(map_path, _encoded(fmap))
            counts["held_back"], counts["held_back_eligible"] = _held_back(known, max_bytes)
            for key in ("stored", "duplicates", "too_large", "held_back", "held_back_eligible",
                        "size_unknown", "vanished", "restored", "missing_unresolved"):
                totals[key] += counts[key]
            per_folder.append(counts)

    # The whole-store verdict reads every retained map, every folder and every
    # UIDVALIDITY generation, after repairs. A dry run fetched nothing, so it
    # can't vouch for anything: its verdict is None (unverified).
    store_missing = _store_missing(root, messages)
    totals["store_missing"] = store_missing
    complete = (None if dry_run else
                store_missing == 0 and totals["size_unknown"] == 0)
    # Counts only. Not even this mailbox's own address: the store path holds it.
    summary = {"dry_run": dry_run, "started": started, **totals, "complete": complete}
    if not dry_run:
        manifest = {"format": "mail-import-run-1", **summary,
                    "max_bytes": max_bytes, "folders_detail": per_folder,
                    "finished": clock().strftime("%Y-%m-%dT%H:%M:%SZ")}
        _atomic_write(root / "imports" / (started.replace(":", "") + ".json"),
                      _encoded(manifest))
    return summary


def _held_back(known, max_bytes):
    """Placeholders this folder map still holds: (all, within the current limit).

    "too_large" counts only letters first found oversized in this run; a rerun
    at the same limit doesn't revisit them. "held_back" counts every oversized
    placeholder still unarchived in this map, whichever run found it and
    whatever the current limit, so a raised-limit dry run or a failed fetch
    can't make it read 0. "held_back_eligible" is the part of it the current
    limit would now admit but that isn't archived yet. Scope: this map only,
    the folder's current UIDVALIDITY generation, not the whole retained store.
    """
    held = [d["too_large"] for d in known.values()
            if isinstance(d, dict) and "too_large" in d]
    return len(held), sum(size <= max_bytes for size in held)


def _store_missing(root, messages):
    """Distinct digests named by any retained folder map whose file is absent."""
    expected = set()
    folders = root / "folders"
    if folders.is_symlink():
        raise ValueError("Folder maps must not be a symlink")
    if folders.is_dir():
        for path in sorted(folders.glob("*/uidvalidity-*.json")):
            if path.is_symlink():
                raise ValueError("Folder map must not be a symlink")
            data = json.loads(path.read_text(encoding="utf-8"))
            if data.get("format") != FORMAT or not isinstance(data.get("uids"), dict):
                raise ValueError("Unrecognised folder map")
            expected.update(d for d in data["uids"].values() if isinstance(d, str))
    return sum(not (messages / (d + ".eml")).is_file() for d in expected)


def stored_messages(store):
    """Yield (account, digest, path) for every archived message. No network."""
    root = Path(store).expanduser().resolve() / "mail"
    if root.is_symlink():
        raise ValueError("Mail store must not be a symlink")
    if not root.is_dir():
        return
    for account in sorted(p for p in root.iterdir() if p.is_dir() and not p.is_symlink()):
        messages = account / "messages"
        if not messages.is_dir() or messages.is_symlink():
            continue
        for path in sorted(messages.iterdir()):
            if SHA_NAME.fullmatch(path.name) and path.is_file() and not path.is_symlink():
                yield account.name, path.name[:-4], path


MAX_INDEX_CHARS = 200_000


def message_text(raw):
    """(title, body) for search: key headers plus the plain text, or HTML stripped.

    Mail is untrusted data. This only extracts text for an operator's local
    index; nothing here follows links, loads images or opens attachments.
    """
    from email import policy as email_policy
    from email.parser import BytesParser
    import html as html_lib

    try:
        msg = BytesParser(policy=email_policy.default).parsebytes(raw)
    except Exception:
        return "", ""
    def header(name):
        try:
            return str(msg.get(name, "") or "")
        except Exception:
            return ""
    subject = re.sub(r"\s+", " ", header("Subject")).strip()
    lines = [f"{k}: {header(k)}" for k in ("From", "To", "Cc", "Date") if header(k)]
    body = ""
    try:
        part = msg.get_body(preferencelist=("plain", "html"))
        if part is not None:
            body = part.get_content()
            if part.get_content_subtype() == "html":
                body = re.sub(r"(?is)<(script|style)\b.*?</\1>", " ", body)
                body = html_lib.unescape(re.sub(r"<[^>]+>", " ", body))
    except Exception:
        body = ""
    if not isinstance(body, str):
        body = ""
    text = "\n".join(lines + ([subject] if subject else []) + ["", body.strip()])
    return subject or "(no subject)", text[:MAX_INDEX_CHARS]
