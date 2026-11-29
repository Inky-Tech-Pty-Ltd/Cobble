#!/usr/bin/env bash
# Bogong-only, guest-door-only SSH forwarding to an already restricted McKay relay.
# This does NOT install SSH, open a firewall or make Cobble listen on the LAN.
set -Eeuo pipefail

usage() {
  echo "Usage: bash scripts/cobble_cross_machine_tunnel.sh SSH_CONFIG_ALIAS" >&2
  echo "Requires a separately reviewed restricted SSH relay account on McKay." >&2
}
if [[ $# -ne 1 || $1 == -* || ! $1 =~ ^[a-zA-Z0-9_.@-]+$ ]]; then
  usage
  exit 2
fi
if [[ "$(hostname -s | tr '[:upper:]' '[:lower:]')" != *bogong* ]]; then
  echo "Refusing to forward: this script is intended for Bogong." >&2
  exit 2
fi
if ! command -v ssh >/dev/null 2>&1; then
  echo "OpenSSH client is required." >&2
  exit 2
fi

# Bogong local 8767 = Rosalind guest, local 8877 = forwarded Snug guest.
# McKay local 8877 = Snug guest, local 8767 = forwarded Rosalind guest.
# Ports are deliberately crossed so the existing loopback-only invitation
# envelopes continue to name the correct local guest endpoint on each host.
exec ssh -N -T \
  -o ExitOnForwardFailure=yes \
  -o ControlMaster=no \
  -o ControlPath=none \
  -o StrictHostKeyChecking=yes \
  -o BatchMode=yes \
  -o IdentitiesOnly=yes \
  -o PasswordAuthentication=no \
  -o KbdInteractiveAuthentication=no \
  -o ForwardAgent=no \
  -o ForwardX11=no \
  -o PermitLocalCommand=no \
  -o ServerAliveInterval=20 \
  -o ServerAliveCountMax=3 \
  -L 127.0.0.1:8877:127.0.0.1:8877 \
  -R 127.0.0.1:8767:127.0.0.1:8767 \
  "$1"
