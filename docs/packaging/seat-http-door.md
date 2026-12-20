# Deploying a seat's HTTP door (#162)

This lets a chatbot colleague whose supplier calls MCP connectors from its own cloud (first, Alma Mistral in Mistral Vibe) hold her Cobble seat. It offers exactly the three seat tools, for one seat, behind a bearer token.

**Every step here that opens the network, issues credentials or touches DNS is reserved to Joe.**

## Prerequisites
- The seat is on the roster (Alma: #165), and Loch runs that code.
- The seat has its own store, e.g. `cobble-alma`, provisioned with `scripts/cobble_peer.py init --name Alma --store ~/cobble-alma`, and its invitations are accepted and delegated there, as with Rosalind's.
- D4 is recorded for the channel in InkyTech `staff/seats.md`, and Joe has authorised it.

## 1. Token (Joe, on Loch)
    COBBLE_MCP_ALLOW_ALMA_PEER_MEETINGS=1 PYTHONPATH=src python3 scripts/seat_http_mcp.py token --seat Alma --store ~/cobble-alma
It prints the token **once**; only its hash is kept. Put it straight into 1Password, in the Alma vault, as item **alma_http_door**, then into Vibe's connector form. Rotate by running `token` again; revoke with `revoke`. Both take effect immediately.

## 2. Service (127.0.0.1 only)
A systemd unit, `cobble-seat-alma.service`:

    ExecStart=/usr/bin/env PYTHONPATH=src python3 scripts/seat_http_mcp.py serve --seat Alma --store /home/alma/cobble-alma --port 8895 --public-host loch.inky.tech
    Environment=COBBLE_MCP_ALLOW_ALMA_PEER_MEETINGS=1

The kill switch is `systemctl stop cobble-seat-alma`.

## 3. Name, TLS and port (Joe)
- DNS: an A record, `loch.inky.tech → 163.47.17.33`.
- TLS: Caddy in front, which obtains and renews the certificate itself over port 443 (TLS-ALPN), so port 80 can stay closed:

      loch.inky.tech {
          reverse_proxy /mcp 127.0.0.1:8895
          respond 404
      }

- Firewall: `ufw allow 443/tcp`. This is the new exposure #162 approved in principle.

## 4. Connector (Joe, in Vibe)
Connectors → add custom MCP server: URL `https://loch.inky.tech/mcp`, authentication *API token / Bearer*, token from 1Password.

## Checks
- Without the token: HTTP 401, recorded in `~/cobble-alma/http-door/alma-audit.jsonl`.
- Alma calls `meeting_list` and sees only her delegated meetings.
- The audit log records each call: time, client, status. Never the token or the content.
