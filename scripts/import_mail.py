"""Archive this habitat's own mailbox into its private source store (read-only)."""
import argparse
import json
from pathlib import Path

from cobble.mail_import import DEFAULT_MAX_BYTES, import_mailbox, load_credentials


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--habitat", type=Path, required=True,
                        help="Habitat store holding mail/credentials.json, "
                             "e.g. ~/cobble-rosalind")
    parser.add_argument("--store", type=Path, default=Path.home() / "cobble-data",
                        help="Private source store, default: ~/cobble-data")
    parser.add_argument("--folder", action="append", dest="folders",
                        help="Import only this folder (repeatable). Default: all selectable folders")
    parser.add_argument("--max-bytes", type=int, default=DEFAULT_MAX_BYTES,
                        help="Record larger messages as too large instead of fetching them")
    parser.add_argument("--dry-run", action="store_true",
                        help="Count new messages without fetching or writing anything")
    args = parser.parse_args()
    if args.max_bytes < 1:
        parser.error("--max-bytes must be positive")

    creds = load_credentials(args.habitat)
    summary = import_mailbox(creds, args.store, folders=args.folders,
                             max_bytes=args.max_bytes, dry_run=args.dry_run)
    # Counts only: never subjects, addresses, bodies or folder names.
    print(json.dumps(summary, sort_keys=True))


if __name__ == "__main__":
    main()
