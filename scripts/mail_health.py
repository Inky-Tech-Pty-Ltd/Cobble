"""Fixed-format mail health runner: challenge and answer, no intelligence involved.

    PYTHONPATH=src python3 scripts/mail_health.py --store ~/cobble-rosalind challenge
    PYTHONPATH=src python3 scripts/mail_health.py --store ~/cobble-rosalind poll

Status: offline-tested but DISABLED. It is not part of the first
correspondence install; scheduling it is a separate approval.

`challenge` sends one fixed message, "[cobble-health] challenge <nonce>", to
the health counterpart named in the policy, recording the nonce, peer and a
12-hour expiry first. `poll` reads inbox headers only, answers counterpart
challenges with "[cobble-health] response <nonce>" (refused answers stay
pending), and records a mailbox round trip when a fresh, unexpired response
comes from the challenged peer. Nothing else in the mailbox is opened or marked.

This is the only route for health mail: the intelligence's MCP tools refuse
the health prefix. It uses the health allowance, not the correspondence
budget. A watchdog would alarm when mail/health.json's mailbox_round_trip_ok
goes stale; a missing heartbeat is not a healthy result. That evidence is a
mailbox round trip, not proof of an intelligence or an authenticated human. The schedule (for
example a systemd timer) is a separate, approved deployment step.
"""
import argparse
import json
from pathlib import Path

from cobble.mail_adapter import MailAdapter


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--store", required=True, type=Path)
    parser.add_argument("action", choices=("challenge", "poll"))
    args = parser.parse_args()
    adapter = MailAdapter(args.store.expanduser().resolve())
    result = adapter.health_challenge() if args.action == "challenge" else adapter.health_poll()
    result.pop("nonce", None)  # nonces stay in the habitat
    print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    main()
