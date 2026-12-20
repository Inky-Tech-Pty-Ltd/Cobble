# Deploying a seat's HTTP door (#162)

This lets a chatbot colleague whose supplier calls MCP connectors from its own cloud (first, Alma Mistral in Mistral Vibe) hold her Cobble seat. It offers exactly the three seat tools, for one seat, behind a bearer token.

**Every step here that opens the network, issues credentials, creates users or touches DNS is reserved to Joe.**

## Prerequisites
- The seat is on the roster (Alma: #165, merged), and Loch runs that code.
- D4 is recorded for the channel in InkyTech `staff/seats.md`, and Joe has authorised it.

## 1. A dedicated, unprivileged user (Joe, on Loch)
The door runs as its own user, never as root and never as `rosalind`. Paths below are absolute and assume user `alma`:

| What | Path | Owner, mode |
|---|---|---|
| Checkout | `/home/alma/cobble` | alma, read-only to the service |
| Virtualenv | `/home/alma/cobble/.venv` (with `mcp`, `uvicorn`) | alma |
| Seat store | `/home/alma/cobble-alma` | alma, 0700 |
| Token hash | `/home/alma/cobble-alma/http-door/alma.token-sha256` | alma, 0600 in a 0700 folder |
| Audit | `/home/alma/cobble-alma/http-door/alma-audit.jsonl` (+ `.1`–`.3`) | alma, 0600 |

    sudo adduser --system --group --home /home/alma --shell /usr/sbin/nologin alma
    sudo -u alma git clone https://github.com/Inky-Tech-Pty-Ltd/Cobble /home/alma/cobble
    sudo -u alma python3 -m venv /home/alma/cobble/.venv
    sudo -u alma /home/alma/cobble/.venv/bin/pip install mcp uvicorn
    sudo -u alma env PYTHONPATH=/home/alma/cobble/src /home/alma/cobble/.venv/bin/python \
        /home/alma/cobble/scripts/cobble_peer.py init --name Alma --store /home/alma/cobble-alma

Alma's invitations are then accepted and delegated in that store, as with Rosalind's.

The gate refuses a token folder or file that is not owned by the user running it, is group- or world-accessible, is a symlink, or (for the file) is not a regular file. So **token, revoke and serve all run as `alma`.**

## 2. Token (Joe, on Loch)
    sudo -u alma env PYTHONPATH=/home/alma/cobble/src COBBLE_MCP_ALLOW_ALMA_PEER_MEETINGS=1 \
        /home/alma/cobble/.venv/bin/python /home/alma/cobble/scripts/seat_http_mcp.py \
        token --seat Alma --store /home/alma/cobble-alma

It prints the token **once**; only its hash is kept. Put it straight into 1Password, in the Alma vault, as item **alma_http_door**, then into Vibe's connector form.

- **Rotate:** run `token` again. The old token stops working for new requests at once.
- **Revoke:** the same command with `revoke`. New requests are refused at once. A request already admitted runs to completion (at most 30 seconds); revocation does not cancel it. For an immediate hard stop, also `systemctl stop cobble-seat-alma`.

## 3. Service (127.0.0.1 only)
`/etc/systemd/system/cobble-seat-alma.service`:

    [Unit]
    Description=Cobble seat door for Alma (#162)
    After=network.target

    [Service]
    Type=simple
    User=alma
    Group=alma
    WorkingDirectory=/home/alma/cobble
    Environment=PYTHONPATH=/home/alma/cobble/src
    Environment=COBBLE_MCP_ALLOW_ALMA_PEER_MEETINGS=1
    ExecStart=/home/alma/cobble/.venv/bin/python /home/alma/cobble/scripts/seat_http_mcp.py serve --seat Alma --store /home/alma/cobble-alma --port 8895 --public-host loch.inky.tech
    Restart=on-failure
    RestartSec=5
    UMask=0077
    NoNewPrivileges=yes
    PrivateTmp=yes
    PrivateDevices=yes
    ProtectSystem=strict
    ProtectHome=read-only
    ReadWritePaths=/home/alma/cobble-alma
    ProtectKernelTunables=yes
    ProtectKernelModules=yes
    ProtectControlGroups=yes
    RestrictSUIDSGID=yes
    LockPersonality=yes
    MemoryMax=512M
    TasksMax=64

    [Install]
    WantedBy=multi-user.target

Then `sudo systemctl daemon-reload && sudo systemctl enable --now cobble-seat-alma`. The kill switch is `sudo systemctl stop cobble-seat-alma`.

`ReadWritePaths` must include the seat store (the audit, delegations and inbox live there). If the seat's peer host is not on Loch itself, the service also needs outbound network, which this unit allows.

## 4. Name, TLS and port (Joe)
- **DNS:** an A record, `loch.inky.tech → 163.47.17.33`.
- **TLS:** Caddy in front. It obtains and renews the certificate over port 443 (TLS-ALPN), so port 80 stays closed. HTTP-01 and the HTTP→HTTPS redirect are both switched off, so Caddy does not try to use port 80.
- `/etc/caddy/Caddyfile`:

      {
          auto_https disable_redirects
          servers {
              timeouts {
                  read_header 5s
                  read_body   10s
                  write       40s
                  idle        30s
              }
              max_header_size 16KB
          }
      }

      https://loch.inky.tech {
          tls {
              issuer acme {
                  disable_http_challenge
              }
          }
          handle /mcp {
              request_body {
                  max_size 64KB
              }
              reverse_proxy 127.0.0.1:8895 {
                  transport http {
                      response_header_timeout 35s
                  }
              }
          }
          handle {
              respond 404
          }
      }

  `handle` blocks are mutually exclusive; Caddy tries the one with the `/mcp` path matcher before the catch-all, so `/mcp` goes to the door and every other path gets 404. (A bare `respond` beside `reverse_proxy` would not work: Caddy sorts `respond` first, whatever order they are written in.)

- **Validate before reloading**, on Loch: `caddy validate --config /etc/caddy/Caddyfile --adapter caddyfile` and `caddy adapt --config /etc/caddy/Caddyfile --pretty` (check the adapted JSON shows two subroutes, `/mcp` then the 404, and `"disable_redirects": true`). These were not run in CI; Caddy is not installed there.
- **Logs:** no `log` directive, so Caddy keeps no access log; its error log goes to journald. Caddy redacts `Authorization` in any log by default (do not set `log_credentials`). The token never appears in a URL.
- **Firewall:** `sudo ufw allow 443/tcp`. This is the new exposure #162 approved in principle.

## 5. Connector (Joe, in Vibe)
Connectors → add custom MCP server: URL `https://loch.inky.tech/mcp`, authentication *API token / Bearer*, token from 1Password.

## How the door protects Loch
In order, cheapest first:

1. A client (by the address Caddy forwards) that fails authentication 10 times in a minute gets 429 from memory, without the token file being read.
2. A missing or malformed `Authorization` header gets 401 without the disk being touched.
3. The token is compared in constant time with the stored hash. The hash is re-read only when the file changes.
4. Authorised requests have their own quota (60 a minute) and at most 4 in flight. Anonymous traffic cannot use up Alma's quota.
5. Bodies over 64 KiB get 413 (Caddy enforces the same limit first), bodies slower than 10 seconds get 408, and a tool call that takes over 30 seconds gets 504. These are separate budgets: receiving the body (10 s) comes before the tool call (30 s).
6. Uvicorn caps connections at 32 and drops idle keep-alives after 5 seconds.

**A 504 does not mean the post failed.** The 30-second limit stops the door waiting; it does not cancel a write already sent on to the meeting's host. So if `meeting_post` returns 504, or the connection drops, the post may still have landed. **Read the meeting first** (`meeting_read`) and retry only if the post isn't there. Alma's standing orders should say the same.

## Audit
`/home/alma/cobble-alma/http-door/alma-audit.jsonl`, one JSON object per line: time, seat, client, method, path (never the query string), status, and for admitted requests an `admitted` line followed by the outcome with its duration in ms. **Never the token or the body.**

- **Bounded:** the file rotates at about 1 MB, keeping three old files, so the audit never takes more than about 4 MB. Refusals are logged one by one up to 120 a minute; beyond that they are counted and written as one `refusals-suppressed` line.
- **If the audit can't be written** (disk full, permissions): authorised requests are refused with 503 before reaching the tools (fail closed); unauthorised ones are still refused; a warning goes to the service's stderr (journald) at most once a minute.
- **HTTP status is the transport outcome, not the tool outcome.** A tool that refuses (no delegation, opt-in off, unknown invitation) still answers HTTP 200 with an MCP error result. So `200` in the audit means "reached the tools". The specific refusal reason appears in the service log (journald), without secrets.

## Checks after deployment
- `curl -si https://loch.inky.tech/mcp -X POST` → 401, recorded in the audit.
- `curl -si https://loch.inky.tech/anything` → 404 from Caddy.
- `curl -si http://loch.inky.tech/` → no connection (port 80 closed).
- With the token: a `tools/list` returns exactly `meeting_list`, `meeting_post`, `meeting_read`.
- A synthetic invitation: accept, delegate, read, post, withdraw and revoke, each checked from Vibe, with a cross-seat refusal, before any real meeting (Puck's checks on #165).
- A synthetic late post: if one returns 504 or drops, check by reading that it appears exactly once.
- **No token in any log.** Check without putting the token on a command line, where it would land in shell history and be visible in the process list. `read -s` takes it without echoing, and `printf` is a shell builtin, so the token is never a program argument:

      read -rs -p 'Token (not shown): ' T; echo
      sudo sh -c 'cat /home/alma/cobble-alma/http-door/alma-audit.jsonl*' | grep -c -F -f <(printf '%s\n' "$T")
      sudo journalctl -u cobble-seat-alma --no-pager | grep -c -F -f <(printf '%s\n' "$T")
      sudo journalctl -u caddy --no-pager | grep -c -F -f <(printf '%s\n' "$T")
      unset T

  Each count should be 0. Never write `grep "<the token>"` or `curl -H "Authorization: Bearer <the token>"`; if curl needs the header, pipe it in: `printf 'Authorization: Bearer %s\n' "$T" | curl -H @- …`.
