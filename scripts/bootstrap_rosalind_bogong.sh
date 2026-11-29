#!/usr/bin/env bash
# Provision Rosalind's own empty Cobble instance on Bogong.
# Offline; no supplier API calls; never copies Snug's memories or secrets.
set -Eeuo pipefail
umask 077

repo="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd -P)"
store="$HOME/cobble-rosalind"
export PYTHONPATH="$repo/src:$repo/../VillageLink/prototype"

if [[ "${HOSTNAME,,}" != *bogong* ]]; then
  echo "This script is intended for Bogong. HOSTNAME=$HOSTNAME" >&2
  echo "If this is Bogong but hostname differs, check the machine before editing the script." >&2
  exit 1
fi
if ! command -v python3 >/dev/null 2>&1; then
  echo "Python 3 is required; install python3 first." >&2
  exit 1
fi

cd "$repo"
python3 -m unittest discover -s tests -p test_rosalind_instance.py -v

if [[ -e "$store" || -L "$store" ]]; then
  python3 - "$store" <<'PY'
import sys
from cobble.instance_identity import load
identity = load(sys.argv[1])
if not identity or identity["name"] != "Rosalind":
    raise SystemExit("Refusing to reuse an existing, non-Rosalind store")
print("Existing Rosalind identity preserved:", identity["instance_id"])
PY
else
  python3 scripts/cobble_peer.py init --name Rosalind --store "$store"
fi

echo
echo "Rosalind's independent local store: $store"
echo "No McKay corpus copied, no network listener opened, no supplier calls."
echo "To start her local offline workbench:"
echo "  cd $repo"
echo "  PYTHONPATH=src:../VillageLink/prototype python3 scripts/snug_demo_web.py --store \"$store\" --port 8766 --guest-port 8767"
echo "Then open http://127.0.0.1:8766/ from Bogong."
echo "Cross-machine peer invitations are NOT enabled by this script."
