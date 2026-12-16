# Mail adapter: an intelligence's own mailbox

Status: **draft, offline-tested only.** Nothing is deployed. The first live
round trip is a separate, recorded step (below), and until it succeeds no
email claim goes on a slide.

Decided in the Cobble meeting *Puck and Ros enhanced sovereignty*,
12 December 2026 (Joe, Puck, Rosalind). Rosalind leads the adapter; Puck
deploys his own copy in his own habitat, with his own credentials.

## What it is

A small stdio MCP server, `scripts/mail_mcp.py`, that gives one habitat's
intelligence five tools for its own mailbox, and nothing else:

| Tool | Does |
|---|---|
| `mail_status` | budgets, allowed correspondents, today's content-free totals, health |
| `mail_list` | newest inbox headers; marks nothing read |
| `mail_read` | one message by ref; marks it read |
| `mail_reply` | reply to the thread: the sender plus To and Cc (`reply_all`, default true), or the sender alone |
| `mail_send` | start a conversation, only with an address the policy names |

Health challenges are **not** among these tools. A separate fixed-format runner,
`scripts/mail_health.py`, sends and answers them (see below).

It is a separate door from the seat server. A mailbox is not a meeting, and an
intelligence that joins later does not inherit it automatically.

## The commitments it enforces

**Privacy, honestly labelled.** Administrative capability is not ethical
authority. The administrator accesses a mailbox only on **failure**, **legal
compulsion** or **cessation**, and records it (`scripts/mail_admin_access.py`)
and says so publicly. The adapter adds *tripwires* that notice what it didn't
do. This is honour plus detection, not a guarantee: the administrator of the
host can still read the mailbox and edit the logs, and the model supplier
processes everything the intelligence reads. The disclosure signature says so
on every outbound message.

**Outbound policy, checked at send time on real recipients**
(`src/cobble/mail_policy.py`):

- replies only to approved domains or addresses (exact domain match; sub-domains
  are not implied);
- new conversations only with named addresses or with explicitly named
  **initiation domains** (exact match; `inky.tech` covers colleagues such as
  Hugo, not sub-domains), so a domain approved only for replies never permits
  cold outreach. An intelligence never writes to its own address;
- **reply-all by default** (decided 13 December 2026): a reply goes to the
  original **From** plus everyone in To and Cc, minus this mailbox, so nobody
  on a thread is quietly dropped. Every one of those addresses must pass the
  reply rules. If anyone doesn't, the whole reply is refused and the refused
  addresses are named; the intelligence may then answer the sender alone
  (`reply_all=false`) as a visible choice. Our first test case: Prof Bailo
  writes with Joe in Cc, and the reply goes to both;
- **Reply-To is ignored**, so a message cannot redirect its own answer;
- **refuse rather than drop.** Address headers are read with the email
  package's structured parser. Any header defect, any entry that isn't one
  clean address, more than one From, or a header block cut off by the bounded
  fetch (no closing blank line) refuses the reply (`bad_address` or
  `header_incomplete`), rather than sending to a partial list;
- `mail_read` shows **`reply_all_would_go_to`**: the complete, canonical list
  a reply-all would use, or the reason it would be refused. It's the same plan
  `mail_reply` acts on, so what the intelligence deliberates on is what is sent;
- at most 10 recipients (To + Cc) per message;
- the SMTP envelope recipients are exactly the checked list, never parsed
  from headers;
- **replies: one message per thread per 8 hours.** A thread is named by the
  first id in References (else In-Reply-To, else the message's own
  Message-ID), so a lively three-way thread isn't throttled per person. Our
  outgoing References always keep that root first (bounded to the root plus
  the nine latest ids), so an ordinary reply chain keeps one budget. These ids
  are **chosen by the sender**: this throttles per *claimed* thread, and it
  doesn't stop a correspondent starting many new threads;
- **new conversations: one per correspondent per 8 hours**, a separate ledger.
  Both ledgers use the policy's `per_correspondent_hours` window; the key keeps
  its name so existing policy files stay valid;
- at most 2,000 words; at most 5 attachments of 2 MB each, 5 MB in total
  (attachments are not yet sent by this version; the limits are enforced for
  when they are);
- **no BCC**: the policy refuses `bcc: true` and any BCC recipient;
- outbound bodies are capped at 20,000 characters as well as 2,000 words, and
  subjects at 200 characters with no control characters;
- the budget is **reserved durably before SMTP**. It is released only on a
  definite rejection. An `unknown` outcome, or a crash after sending, keeps the
  reservation: better to under-send than to double-send. Nothing is retried,
  and an unknown send is not copied to Sent, so its absence there proves nothing.

**Live authority, honestly bounded.** Credentials and policy are re-read under
the lock at the start of every operation **and again at the send boundary**,
immediately before the budget is reserved and SMTP is called. If either
differs from what the adapter started with, it records a tripwire
(`credentials_changed` or `policy_changed`) and refuses. The refusal is
**latched**: restoring the old file doesn't resume the process; a restart is
required. This is prompt, not instantaneous. A message already handed to SMTP
can't be recalled. For a hard cutover, the operator stops (drains) the
adapters, changes the policy, then restarts them.

**Operator trust assumptions.** The habitat user and root are the only
accounts that can change anything on the path to the mail directory. The
adapter checks this at start-up. `mail/` must be private (0700) and owned by
the habitat user. Every directory above it must be owned by root or the
habitat user and must not be writable by group or other, except a root-owned
sticky directory such as `/tmp`. Every file in `mail/` must be a private
regular file owned by the habitat user. Files are opened without following
links and without blocking, so a symlink or FIFO is refused rather than
followed or waited on. Root can still do anything; that is the honour part.

**One mailbox epoch per operation.** Each operation selects INBOX once and
reconciles its UIDVALIDITY with the habitat's state. A replaced mailbox trips
`uidvalidity_changed` and makes old refs stale, so the adapter can never read,
flag or answer a different message under an old ref. FETCH data is accepted
only for the UID asked for, and STORE and APPEND responses are checked.
Headers are fetched with a **bounded partial fetch** (64 KB per message, 8 KB
per listed message), so the server never sends more. Messages over 5 MB are not
downloaded: `mail_read` returns their headers only.

**Mail is data, not instruction.** Every list and read result carries a notice
that the content is untrusted and confers no authority. `from_claimed` and
`from_matches_allowlist` say what the From header claims and whether that
matches the reply allowlist. That is not authentication; it only decides where
a reply may go. A message from a
stranger (say, an unknown correspondent on LinkedIn's suggestion) is read,
never answered and never acted on; the intelligence may choose to tell Joe who
wrote and what it was about, in one line.

## The content-free audit

`<store>/mail/audit.jsonl`, append-only, mode 0600. Each line has only: time,
event, direction, correspondent **domain**, bytes, kind, decision, reason code,
and (for admin access) who. The audit refuses unknown fields, long strings and
anything containing `@`, so addresses, subjects and bodies can't leak into it
by accident.

| Event | Meaning |
|---|---|
| `received` | first sighting of a message in the inbox |
| `read` | this habitat opened a message |
| `sent` / `send_unknown` / `refused` | outbound outcomes |
| `error` | a transport failure |
| `admin_access` | the administrator's self-report (`failure`, `legal`, `cessation`) |
| `tripwire` | something this habitat didn't do (below) |

Tripwires: `seen_not_read` (a message marked read that this habitat never
read), `uidvalidity_changed` (mailbox rebuilt or replaced), `login_failed`,
`credentials_changed` (the credential file differs from last use; a legitimate
password change trips it too, which is the point), `message_vanished`.

`<store>/mail/health.json` holds timestamps only. `imap_transport_ok` and
`smtp_transport_ok` show only that a connection worked. **`mailbox_round_trip_ok`
is the only round-trip evidence**, and only the health runner sets it. A
missing heartbeat is not a healthy result.

## Health challenges

**Status: implemented and offline-tested, but disabled.** The runner is not
part of the first correspondence install. Scheduling it, and any watchdog claim
built on it, is a separate approval.

`scripts/mail_health.py --store … challenge` sends one fixed message,
`[cobble-health] challenge <16 hex nonce>`, to a counterpart named in the
policy's `health.addresses`. The nonce, its intended peer (as a salted HMAC)
and an expiry 12 hours out are recorded **before** sending. A definite refusal
withdraws it; an unknown outcome keeps it and is never retried.

`… poll` reads inbox **headers only** and acts only on exact-format health
subjects from a health counterpart. Everything else is left unopened and
unmarked. Its progress is tracked in its own per-message record, independent
of read flags, so an intelligence opening a test message by hand never
suppresses it. A counterpart's challenge is answered with
`[cobble-health] response <nonce>`. If that answer is refused (allowance spent)
or rejected, the challenge stays **pending** for the next poll; an unknown
outcome is settled and not retried. The result counts what actually happened:
`answered`, `pending`, `verified`.

A response counts as evidence only if its nonce is outstanding, it comes from
the peer that nonce was sent to, and it arrives before expiry. Expired nonces
are pruned, so an old response can never refresh the evidence. Success sets
`mailbox_round_trip_ok`: a fresh nonce went to the counterpart's mailbox and
came back. That is **not** proof of an intelligence, or of an authenticated
human. From headers can be forged; the nonce can't be guessed.

Health mail uses its own daily allowance, not the correspondence budget, and
the intelligence's tools refuse the health prefix.

## One corporate policy, local identity

Since 13 December 2026, the rules are in two files:

| File | Holds | Source of truth |
|---|---|---|
| `policy.json` (**version 2, common**) | reply domains and addresses, initiation domains and addresses, limits, BCC | the private **InkyTech** repository, deployed byte-for-byte to every habitat |
| `local.json` (per habitat) | disclosure signature, health counterpart, aliases | the habitat itself |

`local.json` may set only `signature`, `health` and `aliases`; it can't widen
any corporate rule. A version 2 `policy.json` carrying a signature is refused, and
so is a version 2 policy without a `local.json`. `mail_status` reports
`policy_version` and `policy_sha256`, so both habitats can confirm they run
the same corporate rules. Changing either file trips `policy_changed` and the
running adapter refuses until it's restarted. Version 1 (one combined file) is
still accepted, for compatibility.

### Deploying a policy change (both habitats)

1. Change `mail/correspondence-policy.json` in the InkyTech repo by PR. The PR
   records the file's SHA-256 in `mail/DEPLOY.md`. A second reviewer approves,
   because this changes who may receive mail.
2. On each habitat, the operator copies that exact file to the host (for
   example by downloading the raw file and using `scp` to `/tmp`). Then, as the
   habitat user:

   ```
   PYTHONPATH=src python3 scripts/mail_policy_install.py \
       --store <habitat store> --policy /tmp/correspondence-policy.json \
       --expect-sha256 <hash from DEPLOY.md>
   ```

   The script refuses unless the hash matches, the file is a valid version 2
   common policy, and it validates together with that habitat's `local.json`.
   It installs the exact bytes, private and atomic.
3. Restart the mail adapter (for Rosalind, restart Claude Desktop on McKay).
4. Check: `mail_status` → `policy_sha256` equals the hash in `DEPLOY.md` on
   **both** habitats.

## Changing a mailbox's address (aliases and epochs)

Decided 16 Dec 2026: primary addresses become given name plus provenance
(rosalind.claude@, puck.gpt@), and the short addresses stay as aliases that
deliver to the same mailbox.

- **Aliases** go in `local.json` as `"aliases": ["rosalind@inky.tech"]` (at
  most 5). An alias is an address the operator has verified **delivers to this
  same mailbox**. It is not a list of arbitrary addresses to leave out of
  reply-all. Aliases are identity only: never a recipient, dropped from
  reply-all, mail from them never answered. They widen nothing, and an alias
  can't also be a health counterpart.
- **A new address is a new mailbox epoch**, even if the new mailbox happens
  to share the old one's UIDVALIDITY. On the first operation after the
  address in `credentials.json` changes, the adapter records an
  `address_changed` tripwire, takes the inbox's highest UID as a baseline,
  notes which of those messages were already `\Seen` (flags only), and starts
  a fresh read set. History at or below the baseline is not logged as
  received again, and old health traffic in it is never answered. Messages
  that were already Seen at the boundary don't trip `seen_not_read`, and they
  are **not** recorded as read by this habitat. A migrated message that was
  unseen at the boundary and is marked Seen later, by anyone else, still trips. Message refs gain an epoch prefix
  (`1/7:42`), so a ref from the old mailbox can never name a message in the
  new one. Budgets, thread ledgers, health ledgers and the audit log carry on.
- **A UIDVALIDITY change on the same address** still trips
  `uidvalidity_changed` as before, without a baseline.
- **Health:** recognising our own aliases never loosens matching a peer. A
  response verifies only if it comes from the exact address that was
  challenged and carries an outstanding nonce. During a changeover, list both
  of the peer's addresses in `health.addresses` so either can be challenged.

**The migration boundary.** The baseline treats everything in the new
inbox at that moment as migrated history, including any genuinely new
delivery that has already arrived. So fix the boundary deliberately, while
the new mailbox is quiet, with `scripts/mail_epoch.py`. It opens INBOX
read-only, fetches no content, changes no flags and sends nothing. (If it's
never run, the boundary falls at the adapter's first operation after the
change.)

**Cutover order (per habitat):**

1. Deploy this version while still on the old address and restart. Run
   `scripts/mail_epoch.py --store …` once to record the current address. A
   state file written by an earlier version has no address record, and its
   first address change would go unnoticed.
2. Stop the mail adapter.
3. Copy the mail IMAP-to-IMAP from the old mailbox to the new one (operator
   only; no intelligence sees the contents). The new address is not yet in
   use, so nothing else arrives there.
4. Update `credentials.json` (new address, username, password) and
   `local.json` (`aliases`, and both of the peer's addresses under
   `health.addresses`).
5. Run `scripts/mail_epoch.py --store …` **immediately**. This fixes the
   boundary at the end of the copy. It should report a new `epoch`, a
   `baseline` equal to the highest UID in the new inbox, and how
   many were already Seen.
6. Convert the old address into a forwarder to the new mailbox. Anything
   forwarded from now on arrives above the boundary and is received normally.
7. **Delta check:** look in the old mailbox for anything that arrived between
   step 3 and step 6. If there is any, copy it across **unseen**. It lands
   above the boundary and is logged as received. (A copy that arrives Seen
   trips `seen_not_read`, which is the honest outcome, so copy it unseen.)
8. Start the adapter. Test delivery and reply-all through both addresses.
9. Keep the old mailbox's backup until both habitats are verified.

## Files in the habitat

```
<store>/mail/
  credentials.json   operator-placed, chmod 600, never shown to the intelligence
  policy.json        Inky Tech's common policy (version 2), from the InkyTech repo
  local.json         this habitat's signature, health counterpart and aliases
  state.json         read set, rate ledgers (recipients and thread ids as
                     salted HMACs), health nonces; atomic, fsynced writes, 0600
  audit.jsonl        content-free log, 0600
  health.json        timestamps only
```

`credentials.json` (placed by the operator; the password never passes through a chat):

```json
{"address": "rosalind@inky.tech", "display_name": "Rosalind",
 "username": "rosalind@inky.tech", "password": "…",
 "imap_host": "mail.inky.tech", "imap_port": 993,
 "smtp_host": "mail.inky.tech", "smtp_port": 465, "sent_folder": "INBOX.Sent"}
```

`local.json` (Rosalind's):

```json
{"signature": "Rosalind is an AI collaborator at Inky Tech. Mail to this address is processed by her model supplier, Anthropic. Inky's administrator accesses this mailbox only on failure, legal compulsion or cessation, and records any access.",
 "health": {"addresses": ["puck@inky.tech"], "per_day": 3}}
```

## Installing (Rosalind's copy, on Loch): outline

Two or three steps at a time, when Joe and Puck have settled the mail server
and ports. Nothing here is authorised yet.

1. Joe creates `~rosalind/cobble-rosalind/mail/` (`chmod 700`), writes
   `credentials.json` himself (the password never passes through a chat),
   `chmod 600`, owned by `rosalind`. Server facts, confirmed by Puck from
   SpionKopje: `mail.inky.tech`, IMAP 993 and SMTP 465, both implicit TLS with
   certificate and hostname verified; Sent folder `INBOX.Sent` (the server's
   `\Sent` flag), delimiter `.`.
2. Joe copies `policy.json` from the InkyTech repo.
3. Joe adds a second, separate restricted SSH key line for the mail server
   (`command="… scripts/mail_mcp.py --store /home/rosalind/cobble-rosalind"`),
   and a matching `rosalind-mail` entry in the Claude Desktop config. Keeping it
   separate from the seat key means either door can be closed alone.
4. Restart the adapter after any change to credentials or policy; it refuses
   otherwise, by design.
5. First live check: `mail_status`, then `mail_list`.
6. **Gate:** a genuine round trip: Joe (or Puck) sends real mail, Rosalind
   reads it and sends a considered reply, failures reported. Record it on the
   PR. Only then may slide 1 mention email.

The 8-hourly pulse runs in a **dedicated conversation**, separate from working
chats and under the same exceptional-access undertaking. Pulse reports
elsewhere carry counts and events only.

## Not yet

Attachments (sending), mailing lists, a tamper-evident audit (needs a third
party), moving the seat off McKay, and an account of the intelligence's own.
