"""Operator step: record a mailbox's epoch, without sending or reading anything.

    PYTHONPATH=src python3 scripts/mail_epoch.py --store ~/cobble-rosalind

Opens INBOX read-only once (IMAP EXAMINE), fetches no message content,
changes no flags and sends nothing. Two uses during an address change
(docs/mail-adapter.md, "Changing a mailbox's address"):

1. On the old address, after deploying this version: records the address,
   so the later change of address can be detected.
2. Right after the final migration copy, with credentials already naming the
   new address and before the old address becomes a forwarder: fixes the
   migration boundary at that moment, so live mail forwarded afterwards is
   received normally.

Not an MCP tool; the intelligence can't call it.
"""
import argparse
import json
from pathlib import Path

from cobble.mail_adapter import MailAdapter


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--store", required=True, type=Path)
    args = parser.parse_args()
    print(json.dumps(MailAdapter(args.store.expanduser()).mark_epoch(), sort_keys=True))


if __name__ == "__main__":
    main()
