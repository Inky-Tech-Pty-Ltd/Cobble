"""Read-only MCP corpus bridge. The operator must explicitly grant text access."""
from contextlib import closing
from datetime import datetime, timezone
import json
import logging
import os
from pathlib import Path
import re
import shutil
import sqlite3

from cobble.local_search import SOURCES, _readonly

LOG = logging.getLogger(__name__)
GRANT = "COBBLE_MCP_ALLOW_CHATGPT_CORPUS"


def _fixed(root, *parts):
    path = Path(root).expanduser().resolve(strict=True)
    for part in parts:
        path = path / part
        if path.is_symlink():
            raise ValueError("Symlink in corpus path")
    return path


def _index(root):
    path = _fixed(root, "index", "search.sqlite3")
    if not path.is_file():
        raise FileNotFoundError("Corpus index missing")
    return path


def _utc(t):
    return datetime.fromtimestamp(t, timezone.utc).isoformat()


def _pointers(root):
    if not root.is_dir():
        return None, None
    count, latest = 0, 0
    for directory, dirs, files in os.walk(root, followlinks=False):
        here = Path(directory)
        dirs[:] = [d for d in dirs if not (here / d).is_symlink()]
        pointer = here / "latest.json"
        if "latest.json" in files and not pointer.is_symlink() and pointer.is_file():
            count += 1
            latest = max(latest, pointer.stat().st_mtime_ns)
    return count, latest


def corpus_status(root):
    """Aggregate status only. No titles, excerpts, filenames or secrets."""
    out = {"checked_at": _utc(datetime.now(timezone.utc).timestamp()),
           "chatgpt_text_granted": os.environ.get(GRANT) == "1",
           "index": {"state": "unknown"}, "sources": {},
           "body": {"state": "unknown"},
           "brains": {"state": "not_tested"},
           "doors": {"state": "not_tested", "note": "Remote caller must verify round trip"},
           "backup": {"state": "not_tested"}}
    try:
        store = _fixed(root)
        disk = shutil.disk_usage(store)
        out["body"] = {"state": "local_store_reachable",
                       "disk_free_bytes": disk.free, "disk_total_bytes": disk.total}
    except (OSError, ValueError):
        out["body"] = {"state": "unavailable"}
        return out
    counts = {}
    index_ns = None
    try:
        index = _index(root)
        with closing(_readonly(index)) as conn:
            counts = dict(conn.execute("SELECT source, count(*) FROM memory GROUP BY source"))
        index_ns = index.stat().st_mtime_ns
        out["index"] = {"state": "readable", "modified_at": _utc(index_ns / 1e9)}
    except FileNotFoundError:
        out["index"] = {"state": "missing"}
    except (OSError, ValueError, sqlite3.Error):
        out["index"] = {"state": "error"}
    for source in SOURCES:
        s = {"indexed": counts.get(source, 0) if index_ns is not None else None,
             "freshness": "unknown"}
        try:
            if source in ("chatgpt", "github"):
                parent = "openai" if source == "chatgpt" else "github"
                n, latest = _pointers(_fixed(root, parent, "conversations"))
                s["archived"] = n
                if n is None:
                    s["freshness"] = "source_missing"
                elif index_ns is None:
                    s["freshness"] = "index_unavailable"
                elif latest > index_ns or n != s["indexed"]:
                    s["freshness"] = "possibly_stale_or_incomplete"
                else:
                    s["freshness"] = "counts_and_mtimes_match"
            else:
                s["present"] = _fixed(root, "hosting", source).is_dir()
                s["freshness"] = "not_checked" if s["present"] else "source_missing"
        except (OSError, ValueError):
            s["freshness"] = "error"
        out["sources"][source] = s
    try:
        manifests = _fixed(root, "openai", "imports")
        records = []
        for p in manifests.glob("*.json"):
            if p.is_symlink() or not p.is_file():
                continue
            m = json.loads(p.read_text(encoding="utf-8"))
            if m.get("format") != "openai-export-snapshot-1" or type(m.get("conversations")) is not int:
                raise ValueError("Invalid manifest")
            records.append((p.stat().st_mtime, m["conversations"]))
        records.sort()
        out["chatgpt_imports"] = {"state": "present" if records else "missing",
                                 "count": len(records),
                                 "latest": {"imported_at": _utc(records[-1][0]),
                                            "conversations": records[-1][1]} if records else None}
    except (OSError, ValueError, TypeError):
        out["chatgpt_imports"] = {"state": "error"}
    return out


def _authorize(source):
    if source != "chatgpt" or os.environ.get(GRANT) != "1":
        LOG.warning("corpus access denied")
        raise PermissionError("Corpus source not authorised")


def search_corpus(root, query, source="chatgpt", limit=5):
    _authorize(source)
    if not isinstance(query, str) or not 1 <= len(query) <= 240:
        raise ValueError("Query must be 1 to 240 characters")
    if type(limit) is not int or not 1 <= limit <= 10:
        raise ValueError("Limit must be 1 to 10")
    terms = re.findall(r"\w+", query, flags=re.UNICODE)
    if not terms:
        return {"source": source, "results": []}
    expression = " AND ".join('"' + term + '"' for term in terms)
    with closing(_readonly(_index(root))) as conn:
        rows = conn.execute(
            "SELECT docid, source, ref, substr(title,1,300), "
            "substr(snippet(memory,4,'[',']','…',16),1,600) "
            "FROM memory WHERE memory MATCH ? AND source = ? ORDER BY rank LIMIT ?",
            (expression, source, limit)).fetchall()
    LOG.warning("corpus search source=chatgpt results=%d", len(rows))
    return {"source": source, "results": [
        dict(zip(("id", "source", "reference", "title", "excerpt"), row))
        for row in rows]}


def read_corpus(root, document_id, source="chatgpt", offset=0, max_chars=3000):
    _authorize(source)
    if not isinstance(document_id, str) or not re.fullmatch(r"[a-f0-9]{24}", document_id):
        raise ValueError("Invalid document identifier")
    if type(offset) is not int or not 0 <= offset <= 100000000:
        raise ValueError("Invalid offset")
    if type(max_chars) is not int or not 100 <= max_chars <= 6000:
        raise ValueError("Page size must be 100 to 6000 characters")
    with closing(_readonly(_index(root))) as conn:
        row = conn.execute(
            "SELECT ref, substr(title,1,300), length(body), substr(body,?,?) "
            "FROM memory WHERE docid=? AND source=? LIMIT 1",
            (offset + 1, max_chars, document_id, source)).fetchone()
    if row is None:
        raise KeyError("Document not found in authorised source")
    ref, title, length, body = row
    LOG.warning("corpus read source=chatgpt chars=%d", len(body))
    end = offset + len(body)
    return {"source": source, "reference": ref, "title": title,
            "offset": offset, "text": body, "total_chars": length,
            "next_offset": end if end < length else None,
            "scope": "Flattened indexed text; not a canonical chronological transcript"}
