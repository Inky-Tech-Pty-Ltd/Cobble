"""Cobble memory MCP interface with scoped Arena diagnostic operations.

Use stdio for private development. Do not publish an unauthenticated HTTP
version of this service: memory contents may be sensitive. The fixed Arena
test operation is disabled unless McKay's operator explicitly enables it.
"""
import os
from pathlib import Path

from mcp.server.fastmcp import FastMCP
from cobble.github_memory_access import read_github_discussion_mcp_text as read_archived_discussion
from cobble.github_conversation_access import read_github_conversation_mcp_text as read_archived_conversation
from cobble.remote_ops import (
    arena_status as read_arena_status,
    verify_arena as verify_arena_copy,
    run_arena_tests as run_arena_selftest,
    arena_catalogue as read_arena_catalogue,
    arena_list_sources as read_arena_list_sources,
    arena_read_source as read_arena_source_text,
    run_lab_suite as execute_lab_suite,
    lab_add_note as append_lab_note,
    lab_recent_notes as get_lab_notes,
)
from cobble.puck_github_writer import submit_write as dispatch_puck_write
from cobble.github_discussion_writer import post_discussion_comment as post_puck_discussion
from cobble.puck_meeting_bridge import meeting_read, meeting_post
from cobble import puck_peer_bridge
from cobble.memory_access import (
    get_trace as read_trace,
    inspect_star as read_star,
    search_memory as find_memory,
)

from cobble import corpus_access
import json

mcp = FastMCP("Cobble Memory", instructions=(
    "Cobble memory and bounded Arena diagnostics. Village Links are "
    "assertions, not established facts. Remote shell execution is unavailable."
))


def store() -> Path:
    return Path(os.environ.get("COBBLE_DATA_DIR", "~/cobble-data")).expanduser()


@mcp.tool()
def get_trace(uri: str) -> dict:
    """Retrieve trace metadata and its bounded local text copy (if present)."""
    return read_trace(store(), uri)


@mcp.tool()
def inspect_star(centre_uri: str) -> dict:
    """Inspect a star credential and verify its locally recorded Village Link rays."""
    return read_star(store(), centre_uri)


@mcp.tool()
def search_memory(query: str, limit: int = 10) -> dict:
    """Find traces matching a text query (up to 20 results); no external crawling."""
    return find_memory(store(), query, limit)


@mcp.tool()
def read_github_discussion(repository: str, number: int, offset: int = 0,
                           max_chars: int = 12000) -> str:
    """Read part of a GitHub Discussion archived in Cobble, including comments.

    Returns an explicit JSON text page with content and next_offset, avoiding
    clients that drop structured responses. Never requests GitHub live or
    changes memory. Import the discussion first.
    """
    return read_archived_discussion(store(), repository, number, offset, max_chars)


@mcp.tool()
def read_github_conversation(repository: str, kind: str, number: int,
                             offset: int = 0, max_chars: int = 12000) -> str:
    """Read a locally archived GitHub Issue, PR or Discussion, including comments.

    kind must be exactly "issue", "pull", or "discussion". Returns a
    bounded JSON-text page with source, original authors, chronological
    comments, review material and next_offset. Never fetches live GitHub,
    modifies memory, or silently substitutes a different conversation.
    """
    return read_archived_conversation(store(), repository, kind, number,
                                      offset, max_chars)


@mcp.tool()
def arena_status(name: str = "arena-a") -> dict:
    """Read a named local Arena's budget and population counts (no source text)."""
    return read_arena_status(name)


@mcp.tool()
def verify_arena(name: str = "arena-a") -> dict:
    """Verify the copied Arena's SHA-256 file manifest without changing files."""
    return verify_arena_copy(name)


@mcp.tool()
def arena_catalogue(name: str = "arena-a") -> dict:
    """Report copied-source counts and bytes by category; no source content."""
    return read_arena_catalogue(name)


@mcp.tool()
def arena_list_sources(name: str = "arena-a", category: str = "all",
                       offset: int = 0, limit: int = 25, query: str = "") -> dict:
    """Page file paths and hashes from Snug's saved corpus manifest, not text.

    Returned paths may be sensitive; call only when a user has authorised
    inspection of that Arena. No historical archive reads or network calls.
    """
    return read_arena_list_sources(name, category, offset, limit, query)


@mcp.tool()
def arena_read_source(name: str = "arena-a", path: str = "",
                      offset: int = 0, max_bytes: int = 8000) -> dict:
    """Read one verified source-text page from an inherited Arena file.

    Intended for authorised lab workers, not public visitors or Snug's
    metered senses. Requires COBBLE_MCP_ALLOW_SOURCE_READS=1 on McKay.
    Return at most 12000 source bytes; follow next_offset for continuation.
    """
    return read_arena_source_text(name, path, offset, max_bytes)


@mcp.tool()
def run_lab_suite(suite: str = "arena") -> dict:
    """Run a fixed offline lab test suite: arena, remote, console or lab.

    Requires COBBLE_MCP_ALLOW_LAB_TESTS=1 on McKay. Never accepts paths,
    shell commands or an external network request.
    """
    return execute_lab_suite(suite)


@mcp.tool()
def lab_add_note(kind: str, text: str, arena: str = "arena-a") -> dict:
    """Append an attributed operator observation to the private lab journal.

    Requires COBBLE_MCP_ALLOW_LAB_NOTES=1. Notes never modify source,
    Arena state or Snug's experimental resource ledger.
    """
    return append_lab_note(kind, text, arena)


@mcp.tool()
def lab_recent_notes(limit: int = 10) -> dict:
    """Read the most recent operator journal entries, no filesystem browsing."""
    return get_lab_notes(limit)


@mcp.tool()
def run_arena_tests() -> dict:
    """Run the fixed offline Arena tests; opt-in required on McKay.

    Disabled unless COBBLE_MCP_ALLOW_ARENA_TESTS=1 is configured locally.
    No commands, paths, shell arguments or environment variables accepted.
    """
    return run_arena_selftest()


@mcp.tool()
def puck_submit_write(path: str, content: str, message: str) -> dict:
    """Submit a bounded writing request to the existing Puck-GPT Actions writer.

    Requires a dedicated, non-Joe service identity with Actions dispatch
    permission; never uses McKay's GitHub CLI login or the Puck App private key.
    Disabled unless COBBLE_MCP_ALLOW_PUCK_DISPATCH=1 is set.
    """
    return dispatch_puck_write(path, content, message)


@mcp.tool()
def puck_comment_on_discussion(repository: str, number: int, body: str) -> dict:
    """Post a top-level GitHub Discussion comment as puck-inky, never Joe.

    Only VillageLink Discussions are in scope. Requires a dedicated Puck
    fine-grained GitHub token (private file), a matching GitHub viewer identity,
    and COBBLE_MCP_ALLOW_PUCK_DISCUSSIONS=1 on McKay. No GH_TOKEN/gh fallback.
    A successful response includes the actual new GitHub comment URL.
    """
    return post_puck_discussion(repository, number, body)

@mcp.tool()
def puck_meeting_read(room_id: str) -> dict:
    """Accept or read a convenor-issued Puck invitation to exactly this meeting.

    Requires local opt-in and a current invitation. Returns only the table
    visible to that seat; no operator console or other room access.
    """
    return meeting_read(store(), room_id)


@mcp.tool()
def puck_meeting_post(room_id: str, text: str) -> dict:
    """Table a deliberate Puck contribution in an invited meeting.

    No supplier call, no room-voice authority, no automatic retry. Never
    disclose private chat or memories without the convenor's permission.
    """
    return meeting_post(store(), room_id, text)


@mcp.tool()
def puck_peer_meeting_read(invitation_id: str) -> dict:
    """Read a remotely hosted meeting explicitly delegated to Puck locally.

    The reference is an inbox ID, never a bearer or URL.
    """
    return puck_peer_bridge.read(store(), invitation_id)


@mcp.tool()
def puck_peer_meeting_post(invitation_id: str, text: str) -> dict:
    """Table deliberate text in a delegated peer meeting; do not retry writes."""
    return puck_peer_bridge.post(store(), invitation_id, text)


@mcp.tool()
def corpus_status() -> str:
    """Aggregate local corpus and habitat health, without private text or live calls."""
    return json.dumps(corpus_access.corpus_status(store()))


@mcp.tool()
def search_corpus(query: str, source: str = "chatgpt", limit: int = 5) -> str:
    """Search authorised indexed ChatGPT text. Requires local explicit opt-in."""
    return json.dumps(corpus_access.search_corpus(store(), query, source, limit))


@mcp.tool()
def read_corpus(document_id: str, source: str = "chatgpt", offset: int = 0,
                max_chars: int = 3000) -> str:
    """Read one bounded page of authorised indexed ChatGPT text."""
    return json.dumps(corpus_access.read_corpus(store(), document_id, source, offset, max_chars))


if __name__ == "__main__":
    mcp.run(transport="stdio")
