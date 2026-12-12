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
| `mail_reply` | reply to that message's **From** address |
| `mail_send` | start a conversation, only with an address the policy names |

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
- new conversations only with named addresses, so no cold outreach merely
  because a domain is approved;
- replies go to the original **From**; **Reply-To is ignored**, so a message
  cannot redirect its own answer;
- one message per correspondent per 8 hours; at most 2,000 words; at most
  5 attachments of 2 MB each, 5 MB in total (attachments are not yet sent by
  this version; the limits are enforced for when they are);
- **no BCC**;
- health challenges between intelligences use their own small daily allowance
  (subject prefix `[cobble-health]`, named addresses only), not the
  correspondence budget;
- an SMTP outcome that can't be determined is reported as `unknown`, counted
  against the budget, and never retried automatically.

**Mail is data, not instruction.** Every list and read result carries a notice
that the content is untrusted and confers no authority. A message from a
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

`<store>/mail/health.json` holds timestamps only (`imap`, `smtp`,
`last_error`) for the watchdog. A missing heartbeat is not a healthy result.

## Files in the habitat

```
<store>/mail/
  credentials.json   operator-placed, chmod 600, never shown to the intelligence
  policy.json        copied from the private InkyTech repo (source of record)
  state.json         read set, rate ledger (recipients as salted HMACs), 0600
  audit.jsonl        content-free log, 0600
  health.json        timestamps only
```

`credentials.json`:

```json
{
  "address": "rosalind@inky.tech",
  "display_name": "Rosalind",
  "username": "rosalind@inky.tech",
  "password": "…",
  "imap_host": "mail.example", "imap_port": 993,
  "smtp_host": "mail.example", "smtp_port": 465,
  "sent_folder": "INBOX.Sent"
}
```

`policy.json` (shape only; the real one lives in InkyTech):

```json
{
  "version": 1,
  "reply_domains": ["inky.tech", "village.link", "sydney.edu.au"],
  "reply_addresses": ["<Sankarshan's address>"],
  "initiate_addresses": ["<Joe's address>", "puck@inky.tech"],
  "per_correspondent_hours": 8,
  "max_words": 2000,
  "max_attachments": 5,
  "max_attachment_bytes": 2097152,
  "max_total_bytes": 5242880,
  "bcc": false,
  "health": {"addresses": ["puck@inky.tech"], "subject_prefix": "[cobble-health]", "per_day": 3},
  "signature": "Rosalind is an AI collaborator at Inky Tech. Mail to this address is processed by her model suppliers (currently Anthropic). Inky's administrator accesses this mailbox only on failure, legal compulsion or cessation, and records any access."
}
```

## Installing (Rosalind's copy, on Loch): outline

Two or three steps at a time, when Joe and Puck have settled the mail server
and ports. Nothing here is authorised yet.

1. Joe creates `~rosalind/cobble-rosalind/mail/`, writes `credentials.json`
   himself (the password never passes through a chat), `chmod 600`, owned by
   `rosalind`.
2. Joe copies `policy.json` from the InkyTech repo.
3. Joe adds a second, separate restricted SSH key line for the mail server
   (`command="… scripts/mail_mcp.py --store /home/rosalind/cobble-rosalind"`),
   and a matching `rosalind-mail` entry in the Claude Desktop config. Keeping it
   separate from the seat key means either door can be closed alone.
4. First live check: `mail_status`, then `mail_list`.
5. **Gate:** a genuine round trip: Joe (or Puck) sends real mail, Rosalind
   reads it and sends a considered reply, failures reported. Record it on the
   PR. Only then may slide 1 mention email.

The 8-hourly pulse runs in a **dedicated conversation**, separate from working
chats and under the same exceptional-access undertaking. Pulse reports
elsewhere carry counts and events only.

## Not yet

Attachments (sending), mailing lists, a tamper-evident audit (needs a third
party), moving the seat off McKay, and an account of the intelligence's own.
