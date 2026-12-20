"""One seat's MCP tools over HTTP, behind a bearer token (#162).

    # issue or rotate the token (shown once; only its hash is kept)
    PYTHONPATH=src python3 scripts/seat_http_mcp.py token  --seat Alma --store ~/cobble-alma
    # revoke it: new requests are refused from then on (admitted ones finish)
    PYTHONPATH=src python3 scripts/seat_http_mcp.py revoke --seat Alma --store ~/cobble-alma
    # serve on 127.0.0.1 only; TLS and the public name are terminated in front
    COBBLE_MCP_ALLOW_ALMA_PEER_MEETINGS=1 PYTHONPATH=src python3 scripts/seat_http_mcp.py serve \
        --seat Alma --store ~/cobble-alma --port 8895 --public-host loch.inky.tech

Exposes exactly the same three tools as scripts/seat_mcp.py (meeting_list,
meeting_read, meeting_post) for one seat, fixed on this command line. The
per-seat opt-in still applies. Run token, revoke and serve as the same
unprivileged user that owns the store (on Loch: `sudo -u alma ...`); the gate
refuses a token folder or file owned by anyone else. To stop it: stop the
service, revoke the token, or close the port. See docs/packaging/seat-http-door.md.
"""
import argparse
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from seat_mcp import build  # noqa: E402

from cobble.http_door import BearerGate, DEFAULT_RATE, issue_token, revoke_token  # noqa: E402
from cobble.seat_adapter import SeatAdapter  # noqa: E402

PATH = "/mcp"

# Loopback only; the client address comes from Caddy's X-Forwarded-For, trusted
# only from 127.0.0.1. No access log: the gate's audit replaces it, and records
# the path without the query. Connection-level bounds sit under the gate's own.
SERVER_OPTIONS = dict(host="127.0.0.1", proxy_headers=True, forwarded_allow_ips="127.0.0.1",
                      server_header=False, date_header=False, access_log=False,
                      limit_concurrency=32, timeout_keep_alive=5,
                      timeout_graceful_shutdown=10, h11_max_incomplete_event_size=16 * 1024)


def make_app(store, seat, public_host, rate=DEFAULT_RATE):
    """The gated ASGI app. The adapter checks the seat and habitat at start-up."""
    from mcp.server.transport_security import TransportSecuritySettings
    adapter = SeatAdapter(store, seat)
    server = build(adapter)
    options = dict(
        streamable_http_path=PATH, stateless_http=True, json_response=True,
        transport_security=TransportSecuritySettings(
            enable_dns_rebinding_protection=True,
            allowed_hosts=[public_host, f"{public_host}:443", "127.0.0.1", "127.0.0.1:*"],
            allowed_origins=[]))
    try:
        inner = server.streamable_http_app(host="127.0.0.1", **options)  # MCP SDK 2.x
    except TypeError:
        for key, value in options.items():  # MCP SDK 1.x keeps these in settings
            setattr(server.settings, key, value)
        inner = server.streamable_http_app()
    return BearerGate(inner, store, adapter.name, rate=rate)


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("action", choices=["token", "revoke", "serve"])
    parser.add_argument("--seat", required=True)
    parser.add_argument("--store", required=True, type=Path)
    parser.add_argument("--port", type=int, default=8895)
    parser.add_argument("--public-host")
    parser.add_argument("--rate", type=int, default=DEFAULT_RATE, help="requests per minute")
    args = parser.parse_args()
    store = args.store.expanduser().resolve()
    if args.action == "token":
        SeatAdapter(store, args.seat)  # refuse to issue for a seat this store can't hold
        print(issue_token(store, args.seat))
        print("Shown once. Paste it into the connector now; only its hash is kept.", file=sys.stderr)
    elif args.action == "revoke":
        existed = revoke_token(store, args.seat)
        print(f"{'Revoked' if existed else 'No token was issued'}. New requests for {args.seat} "
              "are refused; any already admitted finish within 30 seconds.", file=sys.stderr)
    else:
        if not args.public_host:
            parser.error("serve needs --public-host")
        import uvicorn
        uvicorn.run(make_app(store, args.seat, args.public_host, args.rate),
                    **SERVER_OPTIONS, port=args.port)


if __name__ == "__main__":
    main()
