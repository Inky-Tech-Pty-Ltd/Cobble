# Claude export sense

**Status:** draft. Offline-tested with synthetic exports, and checked for
format compatibility against a real export in a scratch store (counts only).
Proposed by Rosalind on 27 December 2026 as item 5 on the agenda accepted in
*Joe Puck Rosalind* (room `47ad43b3ebc07dca`).

## What it is

`scripts/import_claude_export.py` reads a Claude data export (Settings >
Privacy > Export data) and keeps one immutable, digest-named version of each
**conversation** and **project** in the private source store. It's the twin of
`scripts/import_openai_export.py`, and local search gains a sixth source,
`claude`.

## What it promises

- **The export stays the source of truth.** The ZIPs are kept as they are, in
  Study at `~/cobble-data/anthropic/exports/DATE/`. The importer only reads
  `conversations-N.zip` and `projects-N.zip`. The other ZIPs (memories,
  reflections, frames, light metadata and so on) stay archived, raw and
  complete, until someone decides how to use them.
- **History is kept.** Records go to `anthropic/conversations/ID/versions/SHA256.json`
  and `anthropic/projects/ID/versions/SHA256.json`, each with a `latest.json`
  pointer. A later export adds revisions. A record missing from a later
  export is never deleted, and an older export imported late never rolls a
  pointer back. Re-importing the same ZIPs does nothing.
- **Everything is validated before anything is written.** IDs must be
  plain UUID-like names, duplicates are refused, and the store must not be
  inside a Git checkout.
- **Quiet.** Output is counts only: no titles, names or message text.

## What search sees

Conversations are indexed by **what was said**: each message's text blocks,
labelled `human:` or `assistant:`, under the conversation's name. Thinking,
tool calls and results, images, documents, injected prompt blocks and the
export's model-written summaries are kept in the archived record but **not**
indexed. Projects are indexed by name, description, instructions and the
text of their documents.

## Running it on Loch (Study)

As **cobbler on Loch** (`ssh loch`); `sudo` asks for cobbler's password on Loch.

1. **Bring the senses worktree up to date:**

        sudo -u rosalind -H bash -c 'cd ~/cobble-senses && git fetch -q origin && git checkout -q --detach origin/main'

2. **Dry run** (validates and counts; writes nothing):

        sudo -u rosalind -H bash -c 'cd ~/cobble-senses && PYTHONPATH=src python3 scripts/import_claude_export.py ~/cobble-data/anthropic/exports/2026-12-24 --dry-run'

3. **Import, then rebuild search:**

        sudo -u rosalind -H bash -c 'cd ~/cobble-senses && PYTHONPATH=src python3 scripts/import_claude_export.py ~/cobble-data/anthropic/exports/2026-12-24 && PYTHONPATH=src python3 scripts/search_cobble.py build'

## Not yet

- Memories, reflections and frames as their own senses.
- Attachments and files referenced by conversations.
- Conversation branches as navigable alternatives (they're preserved through
  `parent_message_uuid`, but search reads messages in export order).
