# Email sense: archiving a habitat's own mailbox

**Status:** draft, offline-tested only. Proposed by Rosalind on 27 December 2026
as the first ingestion walk agreed in *Joe Puck Rosalind* (room
`47ad43b3ebc07dca`). Nothing has been run against a real mailbox yet.

## What it is

`scripts/import_mail.py` copies one habitat's **own** mailbox into that
habitat's private source store, so the mail becomes a sense: searchable
alongside ChatGPT, GitHub and hosting material. It is the mail twin of
`scripts/import_openai_export.py`.

It is a sense, not a tool. The intelligence doesn't call it. An operator runs
it as the habitat user, and it is separate from the mail adapter's five tools
(`docs/mail-adapter.md`).

## What it promises

- **No new secret.** It reads the credentials the mail adapter already keeps
  in the habitat (`<habitat>/mail/credentials.json`), with the adapter's own
  private-file checks.
- **Read-only on the server.** Every folder is opened with `EXAMINE` and every
  message fetched with `BODY.PEEK[]`. Nothing is marked read, moved, flagged,
  deleted or sent. Because no `\Seen` flag changes, the adapter's tripwires
  see nothing new.
- **Whole messages, stored once.** Each message is kept byte for byte as
  `messages/SHA256.eml`. A message in two folders (a reply in Sent and a copy
  in INBOX, say) is stored once.
- **Resumable.** Each folder has a UID map per `UIDVALIDITY`. A rerun fetches
  only what it hasn't recorded, and progress is saved every 25 messages, so an
  interrupted run is simply run again. If the server rebuilds a folder (a new
  `UIDVALIDITY`), the folder is re-read but identical messages aren't stored
  twice.
- **Completist by default, filtered by choice.** All selectable folders are
  read unless `--folder` names some. Messages over `--max-bytes` (default
  50 MB) are recorded as too large, not silently ignored. A later run with a
  higher limit fetches them.
- **Honest about gaps** (from Puck's review). Losing a letter while keeping
  the bookkeeper is noticed: a mapped message whose file is missing is
  restored from the same UID and `UIDVALIDITY` if the server still has it and
  its digest still matches, and is otherwise counted as `missing_unresolved`.
  A message whose size the server doesn't report is never fetched; it is
  counted as `size_unknown` and retried next run.
- **A whole-store verdict, carefully scoped.** `missing` covers the folder
  maps this run read. `store_missing` covers every retained map, in every
  folder and every `UIDVALIDITY` generation, after repairs. `complete` is true
  only when `store_missing` is 0 and nothing has an unknown size. A dry run
  fetches nothing, so its `complete` is `null`: unverified. An old
  generation's UID is never used to fetch from a new generation, so a loss
  survives a rollover unless the new generation genuinely brings the same
  message back.
- **Read `complete` beside `held_back`** (Puck's operator note on #205). A
  letter deliberately left out as too large isn't missing, so `complete` can
  be true while some letters are still held back. `too_large` counts only the
  letters first found oversized in this run, and a rerun at the same limit
  reports 0. `held_back` counts every oversized placeholder still unarchived,
  whichever run found it and whatever the current `--max-bytes`; it falls only
  when a letter is actually archived. `held_back_eligible` is the part the
  current limit would now admit but that isn't archived yet: a dry run with a
  raised limit, or a fetch that vanished or had no size, leaves it above 0.
  Scope: the current UIDVALIDITY generation of each folder this run read, not
  the whole retained store (`store_missing` is the whole-store count).
- **Quiet.** Output and run records hold counts only: no subjects, addresses
  (not even the mailbox's own), bodies or folder names.

## Storage

Under `~/cobble-data/mail/ADDRESS/` (for example
`mail/rosalind.claude@inky.tech/`), directories 0700, files 0600:

| Path | Holds |
| --- | --- |
| `messages/SHA256.eml` | the raw message, immutable |
| `folders/FOLDER-ID/uidvalidity-N.json` | the folder name and its UID → digest map (FOLDER-ID is the first 16 hex digits of the name's SHA-256) |
| `imports/TIMESTAMP.json` | one run's counts, per folder by FOLDER-ID |

The store must not be inside a Git checkout; the importer refuses one.

## Search

`scripts/search_cobble.py build` now indexes a fifth source, `mail`: From,
To, Cc, Date, Subject and the plain-text body (or the HTML body with tags,
scripts and styles stripped). Attachments are archived inside the `.eml` but
not indexed. Hosting mirrors' `mail/` directories remain excluded; only the
habitat's own archive under `~/cobble-data/mail/` is indexed.

## Retiring it

The guide test from the room's minutes of 26 December 2026: if this importer
is retired, the custodian keeps everything already stored. The archive is
plain `.eml` files, readable by any mail program, and `search_cobble.py build`
rebuilds the index from `messages/` alone, without the importer's bookkeeping.
A test removes the folder maps and run records and checks exactly that.

## Running it on Loch (Rosalind's mailbox)

Run as **cobbler on Loch** (`ssh loch`). `sudo` asks for cobbler's password
on Loch. Nothing here needs a new key.

1. **A senses checkout, once.** Rosalind's `~/Cobble` stays on the seat
   branch, untouched; senses run from their own worktree on main:

        sudo -u rosalind -H bash -c 'cd ~/Cobble && git fetch -q origin && git worktree add --detach ~/cobble-senses origin/main'

2. **Dry run.** Counts what's there; fetches and writes nothing:

        sudo -u rosalind -H bash -c 'cd ~/cobble-senses && PYTHONPATH=src python3 scripts/import_mail.py --habitat ~/cobble-rosalind --dry-run'

3. **Import, then rebuild search:**

        sudo -u rosalind -H bash -c 'cd ~/cobble-senses && PYTHONPATH=src python3 scripts/import_mail.py --habitat ~/cobble-rosalind && PYTHONPATH=src python3 scripts/search_cobble.py build'

To update the senses checkout later:
`sudo -u rosalind -H bash -c 'cd ~/cobble-senses && git fetch -q origin && git checkout -q --detach origin/main'`.

## Not yet

- A schedule (a systemd timer, or a step in the GitHub sync's runner).
- Attachments as separately navigable, content-addressed objects.
- Other habitats' mailboxes. Each habitat archives only its own, with its own
  credentials, by the same rule as the adapter.
