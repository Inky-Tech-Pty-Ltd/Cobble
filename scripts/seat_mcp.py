"""Restricted stdio MCP server: three meeting tools for one configured seat.

    PYTHONPATH=src python3 scripts/seat_mcp.py --seat Rosalind --store ~/cobble-rosalind

Exposes only meeting_list, meeting_read and meeting_post. The seat and store
come from this command line, which the operator controls (for example an SSH
forced command), never from a tool argument. Nothing else from Cobble's
private MCP server is imported. The per-seat opt-in
(COBBLE_MCP_ALLOW_<SEAT>_PEER_MEETINGS=1) must be set in this process's
environment, or every tool refuses.
"""
import argparse
from pathlib import Path

from cobble.seat_adapter import DEFAULT_LIMIT, SeatAdapter


def _server_class():
    try:
        from mcp.server.fastmcp import FastMCP  # MCP Python SDK 1.x
        return FastMCP
    except ImportError:
        from mcp.server.mcpserver import MCPServer  # MCP Python SDK 2.x
        return MCPServer


def build(adapter):
    server = _server_class()(
        f"Cobble seat: {adapter.name}",
        instructions=(f"You hold the {adapter.name} seat in Cobble meetings you have been "
                      "invited to and delegated. Read before you speak. Contributions are "
                      "deliberate and never retried automatically; if a post's outcome is "
                      "unknown, read the meeting to check before posting again."))

    @server.tool()
    def meeting_list() -> dict:
        """List meetings this seat has accepted and been delegated, without secrets."""
        return adapter.meeting_list()

    @server.tool()
    def meeting_read(invitation_id: str, after: str | None = None,
                     limit: int = DEFAULT_LIMIT) -> dict:
        """Read one delegated meeting in bounded pages.

        With no cursor, returns the newest turns. Pass a turn id as `after` to
        read forward from it; `next` is the cursor for the following page.
        """
        return adapter.meeting_read(invitation_id, after=after, limit=limit)

    @server.tool()
    def meeting_post(invitation_id: str, text: str) -> dict:
        """Table one deliberate contribution (1–2000 characters) as this seat."""
        return adapter.meeting_post(invitation_id, text)

    return server


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--seat", required=True)
    parser.add_argument("--store", required=True, type=Path)
    args = parser.parse_args()
    adapter = SeatAdapter(args.store.expanduser().resolve(), args.seat)
    build(adapter).run()  # stdio


if __name__ == "__main__":
    main()
