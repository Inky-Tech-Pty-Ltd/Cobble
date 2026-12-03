"""Operator-supervised synthetic internet pilot; never use an established store.

Only the invitation file is moved by the operator's trusted administrative
channel. The actual guest room reads/posts use the separate TLS relay.
"""
import argparse
import http.client
import json
import os
from pathlib import Path

from cobble.instance_identity import ID_PATTERN, load, provision
from cobble.invitation_inbox import InvitationInbox
from cobble.local_search import build

STORE_NAME = "cobble-internet-pilot-data"
HOST_PORT = 8891
GUEST_PORT = 8892
FILE_NAME = "pilot-invitation.json"
MAX_RESPONSE = 2 * 1024 * 1024


def store_path():
    return Path.home() / STORE_NAME


def identity(store, name):
    info = load(store)
    if not info or info["name"] != name or "operator_name" in info:
        raise PermissionError("Expected the dedicated synthetic pilot store")
    return info


def operator(path, data=None):
    conn = http.client.HTTPConnection("127.0.0.1", HOST_PORT, timeout=5)
    try:
        conn.request("GET" if data is None else "POST", path,
                     json.dumps(data) if data is not None else None,
                     {"Content-Type": "application/json", "X-Snug-Client": "demo-local",
                      "Origin": f"http://127.0.0.1:{HOST_PORT}"})
        response = conn.getresponse()
        raw = response.read(MAX_RESPONSE + 1)
        if response.status != 200 or len(raw) > MAX_RESPONSE:
            raise PermissionError("Pilot operator request refused or unavailable")
        return json.loads(raw)
    finally:
        conn.close()


def check_host(store):
    info = identity(store, "Joe")
    health = operator("/api/health")
    if health.get("instance") != info or health.get("live_suppliers") is not False:
        raise PermissionError("Expected the offline synthetic host, not an established app")
    return info


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    init = sub.add_parser("init")
    init.add_argument("role", choices=("host", "guest"))
    offer = sub.add_parser("offer")
    offer.add_argument("recipient_id")
    for command in ("import", "accept", "read", "revoke"):
        sub.add_parser(command)
    post = sub.add_parser("post")
    post.add_argument("text", help="Synthetic text only; never supply a secret")
    args = parser.parse_args()
    store = store_path()
    if args.action == "init":
        info = provision(store, "Joe" if args.role == "host" else "Puck")
        build(store, store / "index/search.sqlite3")
        print("Synthetic fixture identity (not the established person/entity):", info["instance_id"])
    elif args.action == "offer":
        check_host(store)
        if not ID_PATTERN.fullmatch(args.recipient_id):
            raise ValueError("Expected the synthetic recipient instance ID")
        # Reserve a private output before issuing a capability; never clobber.
        file = store / FILE_NAME
        fd = os.open(file, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            operator("/api/live/post", {"room_id": "default",
                     "text": "Synthetic agenda: prove the independent internet Door."})
            issued = operator("/api/live/rooms/invite",
                              {"room_id": "default", "speaker": "Puck", "mode": "peer"})
            invite = {k: issued[k] for k in ("room_id", "speaker", "host_instance_id",
                                             "guest_url", "expires_utc")}
            if not invite["guest_url"].startswith(f"http://127.0.0.1:{GUEST_PORT}/#invite="):
                raise PermissionError("Unexpected logical guest port")
            json.dump({"recipient_id": args.recipient_id, "host_name": "Joe",
                       "title": "Synthetic internet meeting", "invitation": invite}, stream)
            stream.flush()
            os.fsync(stream.fileno())
        print("Private invitation saved; transfer the file, not its contents.")
    elif args.action == "revoke":
        check_host(store)
        result = operator("/api/live/rooms/revoke", {"room_id": "default", "speaker": "Puck"})
        print("Revocation:", result.get("revoked_count"))
    else:
        identity(store, "Puck")
        inbox = InvitationInbox(store)
        if args.action == "import":
            file = store / FILE_NAME
            if file.is_symlink() or not file.is_file() or file.stat().st_size > 4096:
                raise PermissionError("Invalid private invitation file")
            if file.stat().st_mode & 0o077:
                raise PermissionError("Invitation file must be private (chmod 600)")
            inbox.receive(json.loads(file.read_text(encoding="utf-8")))
            print("Invitation received, not yet accepted.")
            return
        entries = inbox.list()
        if len(entries) != 1:
            raise PermissionError("Expected exactly one pilot invitation")
        key = entries[0]["id"]
        if args.action == "accept":
            print("Decision:", inbox.decide(key, True)["state"])
        elif args.action == "read":
            snapshot = inbox.session(key)
            print("Room:", snapshot["meeting"]["title"], "Seat:", snapshot["speaker"])
            # Synthetic pilot content only; never print invitations or bearer.
            for turn in snapshot["turns"]:
                print(turn["speaker"] + ":", turn["question"])
                if turn.get("answer"):
                    print(turn["answer"])
        elif args.action == "post":
            result = inbox.post(key, args.text)
            print("Contribution recorded:", result["turn_id"])


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, http.client.HTTPException, RuntimeError, KeyError):
        raise SystemExit("Pilot operation refused or unavailable. Do not automatically retry writes.") from None
