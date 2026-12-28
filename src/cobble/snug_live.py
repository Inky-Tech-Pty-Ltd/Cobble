"""Durable, local, single-operator multi-supplier boardroom session.

The accepted human turn and an immutable attempt record are fsynced *before*
the provider call. No automatic retries. Missing outcomes after a crash are
represented as uncertain, never silently discarded or resubmitted.
"""
from dataclasses import asdict
from decimal import Decimal, InvalidOperation
from datetime import datetime, timezone
import hashlib
import base64
import json
import os
from pathlib import Path
import re
import secrets
import tempfile
import threading
import time

from cobble.claude_adapter import (
    ProviderReply, ClaudeAdapter,
    check_preflight as check_claude, prepare_message as make_claude,
)
from cobble.mistral_adapter import (
    MistralAdapter, check_preflight as check_mistral,
    prepare_message as make_mistral,
)
from cobble.openai_adapter import (
    OpenAIAdapter, check_preflight as check_openai,
    prepare_message as make_openai,
)
from cobble.snug_exchange import ExchangeRequest, request_context_digest
from cobble.instance_identity import PILOT_NAMES, operator_allowed, room_speakers

TURN_ID = re.compile(r"[0-9]{20}-[0-9a-f]{12}\Z")
ROOM_ID = re.compile(r"[0-9a-f]{16}\Z")
TTL_SECONDS = 300
MAX_PENDING = 16
MAX_QUESTION = 2500
MAX_PRIOR = 4
OUTPUT_TOKENS = 2048
PROVIDERS = ("openai", "claude", "mistral")
PREFLIGHTS = {"openai": check_openai, "claude": check_claude, "mistral": check_mistral}
BUILD_PAYLOAD = {"openai": make_openai, "claude": make_claude, "mistral": make_mistral}
ACCOUNTING = {
    "openai": ("openai-api", "mock-openai-api"),
    "claude": ("anthropic-api", "mock-claude-api"),
    "mistral": ("mistral-api", "mock-mistral-api"),
}
KEY_ENV = {"openai": "OPENAI_API_KEY",
           "claude": "ANTHROPIC_API_KEY",
           "mistral": "MISTRAL_API_KEY"}
ADAPTER_TYPES = {"openai": OpenAIAdapter, "claude": ClaudeAdapter,
                 "mistral": MistralAdapter}


class OutcomeUnknown(RuntimeError):
    """A request may have been processed by the provider; do not retry."""
    def __init__(self, turn_id):
        super().__init__("Outcome unknown. Inspect the retained turn; do not retry automatically.")
        self.turn_id = turn_id


MAX_ATTACHMENT_BYTES = 10 * 1024 * 1024


def attachment_manifest(files):
    """Validate before writing. Names are display data, never filesystem paths."""
    if not isinstance(files, list) or not 1 <= len(files) <= 8:
        raise ValueError("Attach one to eight files")
    manifest = []
    total = 0
    for file in files:
        if not isinstance(file, dict) or set(file) != {"name", "data"}:
            raise ValueError("Invalid attachment")
        name, data = file["name"], file["data"]
        if (not isinstance(name, str) or not name.strip() or name in (".", "..")
                or len(name) > 255 or re.search(r"[/\\\x00-\x1f\x7f]", name)
                or not isinstance(data, str)):
            raise ValueError("Invalid attachment name or data")
        raw = base64.b64decode(data, validate=True)
        total += len(raw)
        if total > MAX_ATTACHMENT_BYTES:
            raise ValueError("Attachments exceed 10 MiB")
        manifest.append({"name": name, "size": len(raw),
                         "sha256": hashlib.sha256(raw).hexdigest()})
    return manifest


class LiveChatService:
    def __init__(self, store, *, adapter=None, adapters=None, meeting_id="default",
                 operator_name="Joe"):
        if operator_name not in PILOT_NAMES and not operator_allowed(operator_name):
            raise ValueError("Unknown local operator")
        self.operator_name = operator_name
        self.store = Path(store).expanduser().resolve()
        if any((p / ".git").exists() for p in (self.store, *self.store.parents)):
            raise ValueError("Private conversations must stay outside Git")
        if meeting_id != "default" and (not isinstance(meeting_id, str) or
                                        not ROOM_ID.fullmatch(meeting_id)):
            raise ValueError("Invalid meeting ID")
        self.meeting_id = meeting_id
        base = self.store / "snug" / "live"
        self.root = base / "default" if meeting_id == "default" else base / "rooms" / meeting_id
        # No redirected storage: keep the immutable private ledger on McKay.
        for directory in (self.store / "snug", base, self.root.parent, self.root):
            if directory.is_symlink():
                raise PermissionError("Private live storage must not use symlinks")
        self._lock = threading.Lock()
        self._pending = {}
        self._inflight = False
        if adapter is not None and adapters is not None:
            raise ValueError("Use adapter or adapters, not both")
        self._adapters = dict(adapters) if adapters is not None else {
            "openai": adapter if adapter is not None else OpenAIAdapter(
                allow_network=True, output_tokens=OUTPUT_TOKENS)
        }
        if any(
            p not in PROVIDERS or getattr(a, "name", None) != p
            for p, a in self._adapters.items()
        ):
            raise ValueError("Unexpected live supplier identity")

    def _path(self, kind, turn_id):
        if kind not in ("turns", "attempts", "outcomes", "attachments") or not TURN_ID.fullmatch(turn_id):
            raise ValueError("Invalid live event path")
        folder = self.root / kind
        if folder.is_symlink():
            raise PermissionError("Live event directory must not be a symlink")
        return folder / (turn_id + ".json")

    def _write(self, kind, turn_id, value):
        target = self._path(kind, turn_id)
        folder = target.parent
        for directory in (self.store / "snug", self.store / "snug" / "live",
                          self.root.parent, self.root, folder):
            if directory.is_symlink():
                raise PermissionError("Private live storage must not use symlinks")
            directory.mkdir(mode=0o700, parents=True, exist_ok=True)
            directory.chmod(0o700)
        if target.exists() or target.is_symlink():
            raise FileExistsError("Live event record already exists or is unsafe")
        raw = (json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2) + "\n").encode()
        fd, temp = tempfile.mkstemp(prefix=".pending-", dir=folder)
        try:
            with os.fdopen(fd, "wb") as stream:
                os.fchmod(stream.fileno(), 0o600)
                stream.write(raw)
                stream.flush()
                os.fsync(stream.fileno())
            os.link(temp, target)  # Publish completely written record, never overwrite.
            folder_fd = os.open(folder, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
            try:
                os.fsync(folder_fd)
            finally:
                os.close(folder_fd)
        finally:
            Path(temp).unlink(missing_ok=True)

    def _read(self, kind, turn_id):
        path = self._path(kind, turn_id)
        if path.is_symlink() or not path.is_file():
            return None
        result = json.loads(path.read_text(encoding="utf-8"))
        if result.get("turn_id") != turn_id:
            raise ValueError("Live event identity mismatch")
        return result

    def _turns(self):
        folder = self.root / "turns"
        if folder.is_symlink():
            raise PermissionError("Unsafe live history directory")
        if not folder.exists():
            return []
        turns = []
        for p in sorted(folder.glob("*.json")):
            if not TURN_ID.fullmatch(p.stem) or p.is_symlink():
                raise ValueError("Unsafe live event in session")
            start = self._read("turns", p.stem)
            attempt = self._read("attempts", p.stem)
            outcome = self._read("outcomes", p.stem)
            status = ("posted" if start.get("kind") == "operator_message" else
                      outcome["status"] if outcome else
                      "outcome_unknown" if attempt else "saved_not_sent")
            turns.append({
                **({"attachments": start["attachments"]} if "attachments" in start else {}),
                "turn_id": p.stem,
                "created_utc": start["created_utc"],
                "provider": start["provider"],
                "speaker": start.get("speaker", "Joe"),
                "question": start["question"],
                "context_sha256": start["context_sha256"],
                "context": start["context"],
                # Retained exact outgoing API payload, for paired supplier audit.
                # Only loopback operator session endpoint exposes this private field.
                "payload": start.get("payload", {}),
                "status": status,
                "answer": outcome.get("answer") if outcome else None,
                "usage": outcome.get("usage") if outcome else None,
                "model": outcome.get("model") if outcome else None,
                "provider_request_id": outcome.get("provider_request_id") if outcome else None,
            })
        return turns

    def recorded_estimated_cost_usd(self):
        """Sum all retained, completed provider estimates for this room.

        Read only immutable outcomes, not the browser's last 100 displayed
        turns or the sensitive outgoing request payloads. Unknown outcomes
        have no verified accounting estimate and are not silently guessed.
        """
        with self._lock:
            folder = self.root / "outcomes"
            if folder.is_symlink():
                raise PermissionError("Unsafe live outcome directory")
            if not folder.exists():
                return "0"
            total = Decimal("0")
            for path in folder.glob("*.json"):
                if path.is_symlink() or not TURN_ID.fullmatch(path.stem):
                    raise ValueError("Unsafe outcome record in session")
                outcome = self._read("outcomes", path.stem)
                if outcome is None:
                    raise ValueError("Unreadable outcome record")
                if outcome.get("status") != "completed":
                    continue
                usage = outcome.get("usage")
                if not isinstance(usage, dict):
                    raise ValueError("Completed supplier call lacks accounting")
                raw = usage.get("estimated_provider_cost_usd")
                if raw is None:
                    # Older completed records may not have a priced estimate.
                    continue
                try:
                    amount = Decimal(str(raw))
                except InvalidOperation as exc:
                    raise ValueError("Invalid recorded supplier cost") from exc
                if not amount.is_finite() or amount < 0:
                    raise ValueError("Invalid recorded supplier cost")
                total += amount
            return format(total, "f")

    def complete_history(self):
        """Internal operator ledger snapshot; never expose directly as room output."""
        with self._lock:
            return self._turns()

    def invalidate_previews(self):
        with self._lock:
            self._pending.clear()

    def session(self, *, before=None):
        with self._lock:
            history = self._turns()
            end = len(history)
            if before is not None:
                end = next((i for i, t in enumerate(history) if t["turn_id"] == before), None)
                if end is None:
                    raise ValueError("Unknown history cursor")
            agenda = next((t["turn_id"] for t in history
                           if t["provider"] == "operator" and t["status"] == "posted"
                           and t["speaker"] == self.operator_name), None)
            return {"turns": history[max(0, end - 100):end],
                    "agenda_id": agenda, "has_earlier": end > 100,
                    "live_provider": "openai" if "openai" in self._adapters else None,
                    "live_providers": [p for p in PROVIDERS if p in self._adapters],
                    "inflight": self._inflight}

    def _history(self, turns):
        return tuple({
            "event_id": turn["turn_id"],
            "provider": turn["provider"],
            "participant": "operator",
            "speaker": turn["speaker"],
            "question": turn["question"],
            "answer": turn["answer"] or "",
        } for turn in turns if turn["status"] in ("completed", "posted"))[-MAX_PRIOR:]

    def attachment(self, turn_id, index):
        if not isinstance(turn_id, str) or type(index) is not int or index < 0:
            raise ValueError("Invalid attachment selector")
        turn = self._read("turns", turn_id)
        manifest = (turn or {}).get("attachments", [])
        if index >= len(manifest):
            raise ValueError("Attachment unavailable")
        bundle = self._read("attachments", turn_id)
        if not bundle or attachment_manifest(bundle["files"]) != manifest:
            raise ValueError("Attachment integrity check failed")
        return bundle["files"][index]

    def post_operator(self, *, text, speaker=None, files=None):
        """Record one operator utterance locally; no supplier call or attempt.

        This has the same durable, append-only event format as paid turns.
        Posts are included in later explicitly reviewed supplier context.
        """
        if not isinstance(text, str) or not 0 < len(text.strip()) <= MAX_QUESTION:
            raise ValueError("Post must contain 1–2500 characters")
        if speaker is None:
            speaker = self.operator_name
        if speaker not in room_speakers(self.operator_name):
            raise PermissionError("Unrecognised meeting contributor")
        with self._lock:
            if self._inflight:
                raise PermissionError("A supplier request is underway; post afterward")
            turn_id = (datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S%f")
                       + "-" + secrets.token_hex(6))
            record = {
                "turn_id": turn_id,
                "created_utc": datetime.now(timezone.utc).isoformat(),
                "kind": "operator_message",
                "speaker": speaker,
                "provider": "operator",
                "question": text.strip(),
                "context_sha256": _digest({"operator_message": text.strip(), "speaker": speaker}),
                "context": {},
                "payload": {},
            }
            if files is not None:
                record["attachments"] = attachment_manifest(files)
                self._write("attachments", turn_id, {"turn_id": turn_id, "files": files})
            try:
                self._write("turns", turn_id, record)
            except Exception:
                # A directory fsync error can follow successful publication.
                if files is not None and not self._path("turns", turn_id).exists():
                    self._path("attachments", turn_id).unlink(missing_ok=True)
                raise
            return {"turn": self._turns_by_id(turn_id)}

    def preview(self, *, question, provider="openai", room_standing_orders="",
                room_output=None):
        if not isinstance(question, str) or not 0 < len(question.strip()) <= MAX_QUESTION:
            raise ValueError("Question must contain 1–2500 characters")
        if not isinstance(provider, str) or provider not in self._adapters:
            raise PermissionError("Supplier unavailable in this local session")
        if (not isinstance(room_standing_orders, str) or
                len(room_standing_orders) > 8000):
            raise ValueError("Invalid meeting standing orders")
        if room_output is not None:
            if (not isinstance(room_output, dict) or
                    not isinstance(room_output.get("agenda"), str) or
                    not isinstance(room_output.get("contributions"), list) or
                    ("standing_orders" in room_output and not isinstance(room_output["standing_orders"], str))):
                raise ValueError("Invalid authorised room output")
            for contribution in room_output["contributions"]:
                if (not isinstance(contribution, dict)
                        or not isinstance(contribution.get("text"), str)
                        or not isinstance(contribution.get("provider"), str)
                        or not isinstance(contribution.get("turn_id"), str)):
                    raise ValueError("Invalid authorised contribution")
            # The room's entire current authorised position is tabled context.
            # Never silently trim a convenor-approved contribution.
            voice = list(room_output["contributions"])
        else:
            voice = []
        with self._lock:
            turns = self._turns()
            history = self._history(turns)
            originally_available = sum(t["status"] in ("completed", "posted")
                                       for t in turns)
            # Keep a conversation viable after long answers: discard the
            # oldest prior exchanges until the exact payload passes preflight.
            # The review shows precisely which exchanges survived.
            while True:
                current_voice = None if room_output is None else {
                    "agenda": room_output["agenda"],
                    "contributions": list(voice),
                }
                if current_voice is not None and "standing_orders" in room_output:
                    current_voice["standing_orders"] = room_output["standing_orders"]
                request = ExchangeRequest(
                    participant="operator", question=question,
                    selected_memories=(), previous_exchanges=history,
                    room_standing_orders=room_standing_orders,
                    room_output=current_voice)
                payload = BUILD_PAYLOAD[provider](
                    request, output_tokens=OUTPUT_TOKENS)
                try:
                    budget = PREFLIGHTS[provider](payload)
                    break
                except ValueError as error:
                    if "exceeds local" not in str(error):
                        raise
                    if history:
                        history = history[1:]
                    else:
                        # A smaller conversational window is tolerable; a partial
                        # authorised position masquerading as complete is not.
                        raise ValueError(
                            "The room's complete authorised output exceeds the local "
                            "request budget. No supplier call made."
                        ) from error
            token = secrets.token_urlsafe(32)
            now = time.monotonic()
            self._pending = {
                k: v for k, v in self._pending.items() if now - v[0] <= TTL_SECONDS
            }
            if len(self._pending) >= MAX_PENDING:
                raise PermissionError("Too many unconsumed previews")
            latest_id = turns[-1]["turn_id"] if turns else None
            self._pending[token] = (now, request, payload, latest_id, provider)
            return {
                "approval_token": token,
                "provider": provider, "question": question,
                "selected_memories": [],
                "room_standing_orders": room_standing_orders,
                "room_authorised_output": current_voice,
                "previous_exchanges": list(history),
                "older_exchanges_omitted": originally_available - len(history),
                "context_sha256": request_context_digest(request),
                "outbound_payload_sha256": _digest(payload),
                "preflight": budget,
                "network_calls_if_approved": 1,
            }

    def send(self, *, approval_token):
        if not isinstance(approval_token, str) or len(approval_token) > 128:
            raise PermissionError("Exact one-time approval token required")
        with self._lock:
            entry = self._pending.pop(approval_token, None)
            if entry is None:
                raise PermissionError("Approval absent or already consumed")
            issued, request, payload, previous_last, provider = entry
            if time.monotonic() - issued > TTL_SECONDS:
                raise PermissionError("Review expired; preview again")
            if self._inflight:
                raise PermissionError("Another live request is underway")
            turns = self._turns()
            latest = turns[-1]["turn_id"] if turns else None
            if latest != previous_last:
                raise PermissionError("Conversation changed after review; preview again")
            # Refuse a missing key BEFORE saving any outbound attempt.
            # Injected adapter is permitted only in offline unit tests.
            adapter = self._adapters[provider]
            if isinstance(adapter, ADAPTER_TYPES[provider]) and not (
                adapter.key or os.environ.get(KEY_ENV[provider])
            ):
                raise PermissionError("Requested supplier credential is not configured locally")
            self._inflight = True

        turn_id = datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S%f") + "-" + secrets.token_hex(6)
        accepted = False
        try:
            self._write("turns", turn_id, {
                "turn_id": turn_id, "created_utc": datetime.now(timezone.utc).isoformat(),
                "provider": provider, "speaker": self.operator_name, "question": request.question,
                "context_sha256": request_context_digest(request),
                "context": asdict(request), "payload": payload,
                "outbound_payload_sha256": _digest(payload),
            })
            accepted = True
            self._write("attempts", turn_id, {
                "turn_id": turn_id, "provider": provider,
                "recorded_utc": datetime.now(timezone.utc).isoformat(),
                "outbound_payload_sha256": _digest(payload),
                "kind": "network_attempt_may_have_occurred",
            })
            reply = adapter.answer(request)
            if (not isinstance(reply, ProviderReply)
                or reply.usage.get("kind") not in ACCOUNTING[provider]
                or not isinstance(reply.text, str) or not reply.text.strip()
                or len(reply.text) > 12000):
                raise ValueError("Unaccounted or invalid supplier reply")
            self._write("outcomes", turn_id, {
                "turn_id": turn_id, "status": "completed",
                "recorded_utc": datetime.now(timezone.utc).isoformat(),
                "answer": reply.text, "usage": reply.usage,
                "model": reply.model, "provider_request_id": reply.request_id,
            })
            return {"turn": self._turns_by_id(turn_id)}
        except Exception:
            if accepted:
                try:
                    self._write("outcomes", turn_id, {
                        "turn_id": turn_id, "status": "outcome_unknown",
                        "recorded_utc": datetime.now(timezone.utc).isoformat(),
                        "reason": "Call did not yield a verified retained completion; no auto retry",
                    })
                except FileExistsError:
                    pass  # A complete outcome may already exist.
                except OSError:
                    pass  # The accepted turn and attempt remain on disk.
                raise OutcomeUnknown(turn_id) from None
            raise
        finally:
            with self._lock:
                self._inflight = False

    def _turns_by_id(self, turn_id):
        # No lock here; called during completion before releasing _inflight.
        return next(t for t in self._turns() if t["turn_id"] == turn_id)


def _digest(payload):
    return hashlib.sha256(json.dumps(
        payload, sort_keys=True, ensure_ascii=False,
        separators=(",", ":")).encode()).hexdigest()
