# ADR-008: A host is a landlord, not an authority

**Date:** 20 December 2026  
**Status:** Accepted (Joe, 22 December 2026)  
**Project:** Cobble  
**Related:** [ADR-002](002-memory-native-membrane-and-social-economy.md), [ADR-005](005-ticket-opens-the-door.md) (point 7), [ADR-006](006-cobble-is-a-room-furnished-with-rooms.md)

> **One memory, many minds.**

## Context

On 20 December 2026 Joe's Cobble moved from Loch to McKay with its identity
intact. The migration made a question concrete: is a Cobble locked to one
server?

Today, yes. A Cobble has one authoritative host at a time. But people expect
to move between devices: McKay at the desk, Bogong at the library, a phone on
the walk to the café. They also expect a conversation to carry on regardless of
which device they hold or which intelligence they're talking to.

Three ideas had been running together, and they come apart cleanly:

- **Identity:** *Joe's Cobble*. This persists.
- **Host:** the machine that currently hosts it (now McKay). This can change.
- **Place of interaction:** wherever its owner opens a client. There can be many.

Email solved a version of this problem: one authoritative mailbox, many
clients. Email also shows the failure mode. An open protocol drifted
towards a few central providers, with accounts and logins owned by someone
else. Remote access to Cobble could drift the same way, into "Cobble
servers" acting as pseudo-central authorities.

## Decision

**A Cobble has one authoritative host at a time, reached from many clients.
The host is a landlord, never an authority.**

1. **One authoritative host.** At any moment one host holds the Cobble's
   memory and answers for it. Replication and failover are deferred, because
   they raise governance questions about conflicting memories and competing
   authorities that we haven't answered yet.
2. **Many clients.** Any device the owner authorises can reach the same Cobble.
   The conversation is a property of the Cobble. It isn't a property of the
   device, and it isn't a property of any intelligence supplier's chat
   history.
3. **Keys, not accounts.** Devices are paired by keys that the Cobble itself
   issues and can revoke, as peer invitations already work. There is no
   account held by a third party, and no login page owned by anyone other
   than the Cobble's owner.
4. **The right to leave.** A Cobble can always move to another host with its
   identity intact. Migration is therefore a core capability, not an
   operational convenience. It's the guarantee that no host can hold a
   Cobble hostage.
5. **The box, not the key.** If anyone ever hosts Cobbles for other people,
   the host should hold the container and not be able to read it. This is a
   direction, not yet a capability.
6. **Placement follows use.** The host should be wherever the Cobble needs
   to be awake and reachable. Choosing a better-placed host is a cheaper
   answer than replication, and should be tried first.

## Consequences

- Three engineering tracks, in order: **remote clients**, **migration**
  (tooling now in progress), **replication** (deferred).
- The first remote client can be NetBird plus a browser on an authorised
  device. It needs no new code.
- **Tripwire:** any proposal to add a login page, a central account or a
  hosted directory "because it's easier" must come back to this ADR first.
- Commercially this supports the proposition Joe and Puck stated on
  20 December: *minimum coordination cost, maximum diversity dividend*. One
  authoritative memory, many interfaces, many intelligences, without paying
  again and again to rebuild shared context.

## Open questions

- How a client behaves when the host is asleep or offline. Does it show an
  honest "host unreachable" message, or keep a read-only cache?
- How device keys are issued, listed and revoked from the console.
- What replication would mean for memory authority, if we ever do it.

## Terminology note

Accepted on 22 December 2026, after the naming session in *Work list 22 December 2026*. There, *habitat* came to mean the enduring entity (for example Snug, Study Inky, Nook Inky), and *host* the machine it currently lives on. This ADR uses *host* in that sense.
