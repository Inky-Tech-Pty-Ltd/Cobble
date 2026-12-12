"""Local operator controls for Kolkata 1A. Never print invitation secrets."""
import argparse
import json
import os
import stat
from pathlib import Path

from cobble.invitation_inbox import InvitationInbox
from cobble.peer_seat import Seat


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--store", type=Path, default=Path.home() / "cobble-data")
    parser.add_argument("--seat", default="Puck",
                        help="seat to delegate to or withdraw from (default: Puck)")
    sub = parser.add_subparsers(dest="action", required=True)
    imp = sub.add_parser("import")
    imp.add_argument("file", type=Path)
    sub.add_parser("list")
    for action in ("accept", "delegate", "withdraw"):
        cmd = sub.add_parser(action)
        cmd.add_argument("id")
    args = parser.parse_args()
    inbox = InvitationInbox(args.store)
    if args.action == "import":
        with os.fdopen(os.open(args.file, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "r") as stream:
            info = os.fstat(stream.fileno())
            if not stat.S_ISREG(info.st_mode) or info.st_mode & 0o077 or info.st_size > 4096:
                raise PermissionError("Expected a private regular invitation file")
            inbox.receive(json.load(stream))
        print("Received; not accepted.")
    elif args.action == "list":
        print(json.dumps(inbox.list(), indent=2))
    elif args.action == "accept":
        print(inbox.decide(args.id, True))
    elif args.action == "delegate":
        seat = Seat(args.store, args.seat)
        seat.require_habitat()
        seat.delegate(args.id)
        print(f"Delegated to {seat.name}.")
    else:
        Seat(args.store, args.seat).withdraw(args.id)
        print("Local delegation withdrawn.")


if __name__ == "__main__":
    main()
