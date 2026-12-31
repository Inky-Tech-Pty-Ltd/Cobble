# Who inherits a Cobble?

**Status** — Proposed for review, 31 December 2026. Number pending.  
**Related** — [ADR-008, A host is a landlord, not an authority](008-a-host-is-a-landlord-not-an-authority.md)

## Decision proposed

When the owner of a personal Cobble dies, the Cobble passes to its rightful heir. Hosting it gives Inky Tech no claim to inherit it.

A habitat can outlive its chair. Its identity and history can continue through a change of chair, a move to another host, or both. Who inherits the habitat and who may next occupy the chair are separate questions. An institution, for example, may replace its chair without any change of ownership.

## Why this matters

Imagine two households sharing a host. The operator dies. A colleague takes over the servers and restores both households’ encrypted backups. Which household has the colleague inherited? Neither.

The same distinction applies if the operator also owned one of those habitats. The person who takes over the hosting business and the heir to the personal habitat may be different people.

## Consequences for recovery

- Keep infrastructure recovery and each habitat’s recovery separate. An operator should be able to preserve and return an encrypted archive without holding the means to read it. Check that host backups do not silently duplicate habitat contents or recovery secrets.
- Let the heir take the habitat to another provider, with its identity and history intact. Record the succession and any appointment of a new chair. Preserve the authorship of past acts.
- Review existing grants, private correspondence, delegated duties and external credentials separately. Succession alone must never let a successor speak as the deceased or silently acquire another party’s permissions.
- If succession is disputed or unknown, preserve the habitat under its existing retention arrangements and withhold new grants. Silence, an unpaid invoice or possession of a recovery key cannot settle a claim. Record who can resolve it and how that decision can be challenged.

This proposal describes how Cobble should respond to an established succession. It does not decide inheritance law, establish proof of death or select a key custody scheme. Separate encrypted archives alone cannot guarantee privacy from an administrator of a running host.

## A rehearsal before we claim support

Use two synthetic habitats on one host. Give one person infrastructure recovery duties and a different person succession to just one habitat. Restore the host, then move the inherited habitat to another provider. Verify continuity of identity and attribution, no new access to the other habitat, and no transfer of the deceased’s personal credentials. Repeat with conflicting claims and verify that neither claimant is admitted automatically.

## Open question

What minimum record would let a new host recognise a valid succession when the old host has disappeared, without making Inky Tech the permanent arbiter?
