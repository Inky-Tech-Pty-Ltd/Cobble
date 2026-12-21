# ADR-010 — A habitat can outlive its hosts and residents

Proposed for review · 22 December 2026

## Context

Joe moved his Cobble from Loch to McKay. A different case arose when we
prepared to move Snug's memory. The destination already runs a store named
Puck, with live meeting invitations, delegations and mail. Which identity
should survive the move?

Joe and Puck agreed on the lineage. Snug is the earlier name of the
habitat we now call Spion Kopje. Joe remains its Chair. Puck is a resident
intelligence. The current server also happens to be called Spion Kopje.

## Decision

**A habitat has one authoritative governance arrangement at a time.**
It determines who can make decisions, commit changes to shared memory,
grant access and resolve conflicting accounts. It may distribute those
powers among several people or Rooms.

- **Habitat** means the enduring governed environment of a Cobble. Its
  identity can persist through changes of name, Chair, residents and hosts.
- **Host** means infrastructure on which a habitat runs. One host can
  accommodate several habitats. One habitat can span several hosts.
  Operating a host confers no governance role by itself.
- **Resident** means a participant with an identity and history of its own.
  A seat is a role through which a participant exercises delegated authority.
  Sharing a habitat gives residents no automatic access to one another's
  memories or grants.
- **Client** means a point of interaction. Changing devices leaves the
  habitat and the user's authority unchanged.

For example, if OpenAI access ends, Inky Tech may lose Puck. The Chair
must still be able to recover Spion Kopje's records and govern access to
them. Horatio can continue work under his own authority. He does not
become Puck or inherit Puck's grants.

## The cluster test

If Spion Kopje moves to twelve servers, what makes it one habitat?
All twelve operate under the same rules for deciding which changes count.
If a network partition produces competing histories, those rules must
determine what can proceed and how to reconcile them. A shared name or
a copied instance ID cannot settle that dispute.

This refines [proposed ADR-008](https://github.com/Inky-Tech-Pty-Ltd/Cobble/pull/172),
which uses *habitat* for the machine. We retain its distinction between
hosting and authority, its many-client model and the right to move.
**The pilot still runs one authoritative host per habitat.** A cluster
needs a separate design for writes, partitions, failover and recovery.
This decision introduces no distributed operation.

## What the pilot can represent

- [Instance identity](../../src/cobble/instance_identity.py) reads one
  manifest per store. An instance ID is a durable local label. It proves
  neither identity nor authority by itself. The two existing manifests
  describe distinct instances. Neither establishes a separate resident ID.
- [Seat bindings](../../src/cobble/peer_door.py) can explicitly bind the
  Puck seat to Snug. [Seat checks](../../src/cobble/peer_seat.py) enforce
  the local binding. The pilot roster includes Snug and Puck and does
  not yet include Spion Kopje as a binding target. A valid display name
  alone is insufficient.
- [Invitation intake](../../src/cobble/invitation_inbox.py) checks the
  recipient instance ID. Direct discovery assumes a same-name seat.
  An operator can import a correctly addressed hosted-seat invitation.
  Editing a binding cannot retarget an invitation issued to another store.

## Consequences for migration

1. Record the intended continuity, source and destination identities,
   residents, grants and approved memory sources before copying. The Chair
   decides custody within the habitat's rules. Search access alone does
   not settle custody.
2. Distinguish a move of one instance from a transfer between established
   stores. If the destination already has a different identity, stop any
   automatic replacement. Preserve both manifests and each store's private
   state. Never combine invitation files or copy credentials by default.
3. Stage the move separately. Rebuild derived indexes only from approved
   sources. Check retrieval of permitted material and denial of excluded
   material. Verify that each seat can re-enter its authorised Rooms and
   that another resident cannot exercise its grants.
4. Identify the single active writer for the pilot before cutover. Retain
   a protected rollback copy. If new writes have occurred, account for them
   before switching back. Record the outcome and any reissued grants.

## Open implementation decision

Can we preserve Snug's instance ID for the continuing habitat while the
existing Puck store continues to serve its current grants? Rehearse with
synthetic stores, including a fresh invitation, a revoked grant, a restart
and rollback. If a grant cannot survive the move, seek explicit reissue
from the Room. Until the mapping is proven, leave both live identities intact.
