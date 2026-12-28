"""Import a Claude data export's conversations and projects into the private source store."""
import argparse
import json
from pathlib import Path

from cobble.anthropic_export import import_export


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path,
                        help="The export directory (with conversations-N.zip, projects-N.zip) "
                             "or one of those ZIPs")
    parser.add_argument("--store", type=Path, default=Path.home() / "cobble-data",
                        help="Private source store, default: ~/cobble-data")
    parser.add_argument("--dry-run", action="store_true",
                        help="Validate and count without writing anything")
    args = parser.parse_args()
    # Counts only: never titles, names or message text.
    print(json.dumps(import_export(args.source, args.store, dry_run=args.dry_run),
                     sort_keys=True))


if __name__ == "__main__":
    main()
