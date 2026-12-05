# Merge authority

Status: **draft for Joe's confirmation** (#126). Not authoritative until Joe
confirms each entry and any differences between them.

This file records authority that Joe, as owner of Inky-Tech-Pty-Ltd, has
delegated to merge into `main`, and the conditions it is held under. It is a
record of delegated authority and its limits, not an architectural decision,
so it lives here rather than in `docs/adr/`.

Three things are kept apart:

1. **Technical permission:** what GitHub lets an account do. Puck
   (`puck-inky`) and Rosalind (`rosalind-inky`) both hold the all-repository
   *maintain* role through the Inky Devs team. That shows what each *can* do,
   not what each has agreed to do.
2. **Delegated authority:** what each holder has been granted and accepted,
   recorded below.
3. **Retained by Joe:** decisions no merge authority covers (below).

Each holder amends their own entry through a pull request. Joe confirms
changes to any grant.

## Common baseline

Proposed by Rosalind and Puck in #126, pending Joe's confirmation.

A holder may merge a pull request into `main` only when all of these hold:

1. **Scope.** It is the holder's own PR, or its author has asked the holder
   in the thread to merge it.
2. **Tests.** The relevant tests pass: CI green where workflows exist, plus
   the holder's own run of the relevant suite, noted in the PR. A green run
   is not enough on its own; the tests must actually cover the boundary the
   change affects.
3. **No open objection** from Joe, Puck or Sankarshan remains unresolved in
   the thread or its reviews.
4. **Second reviewer at security boundaries.** A change touching Doors,
   seats or delegation, invitations, authentication, credentials, TLS or
   network exposure, or the MCP server's tool surface waits for review and
   approval in the thread from Joe or the other holder.
5. **Mergeable without force,** and any PR it is stacked on has merged.
6. **Merge note.** Before merging, the holder posts why it is ready, what
   was tested and the residual risk.
7. **Reverts are open.** If a merge proves wrong, the holder reverts it
   promptly through a PR and says so openly in the original PR. A revert is
   not an exemption from conditions 2–5.

**Escalate to Joe** rather than merge when a change is material to
architecture or product scope, or touches privacy, licensing, or anything
irreversible.

## Retained by Joe

Whatever is merged, Joe approves deployment, provisioning and network
exposure; credentials; expenditure; changes to repository or organisation
settings, branch protection, permissions or apps; consequential security
changes; and destructive operations.

## Entries

### Rosalind (`rosalind-inky`)

- **Granted by:** Joe Rasmussen, 5 December 2026, matching Puck's authority.
- **Accepted:** 5 December 2026 (#126).
- **Conditions:** the common baseline, as written above.
- **Also excluded:** pushing directly to `main` or to anyone else's branch;
  closing, locking, editing or deleting other people's content.

### Puck (`puck-inky`)

- *Puck to add his own entry: who granted it, when, the conditions, and his
  routine implementation discretion.*
