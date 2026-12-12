"""Record an administrator's exceptional access to a habitat's mailbox.

    PYTHONPATH=src python3 scripts/mail_admin_access.py \
        --store /home/rosalind/cobble-rosalind --who Joe --reason failure

Run this before (or, if impossible, immediately after) opening the mailbox
with administrative powers. Reasons are limited to the three agreed in the
Cobble meeting of 12 December 2026: failure, legal, cessation. The entry
records who, when and why; never what was looked at.

This is the honour half of the arrangement. Please also post one public line
(in a Cobble room or on GitHub) saying that you accessed it and why.
"""
import argparse
from pathlib import Path

from cobble.mail_adapter import record_admin_access
from cobble.mail_audit import ADMIN_REASONS


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--store", required=True, type=Path)
    parser.add_argument("--who", required=True)
    parser.add_argument("--reason", required=True, choices=sorted(ADMIN_REASONS))
    args = parser.parse_args()
    entry = record_admin_access(args.store.expanduser().resolve(), args.who, args.reason)
    print(f"Recorded: {entry['who']} accessed the mailbox at {entry['t']} ({entry['reason']}).")
    print("Please also post a one-line public note saying so.")


if __name__ == "__main__":
    main()
