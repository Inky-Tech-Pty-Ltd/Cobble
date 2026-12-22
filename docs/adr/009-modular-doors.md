# ADR-009: Doors as modular, composable institutions of admission

**Date:** 21 December 2026 (Sydney)  
**Status:** Accepted (Joe, 22 December 2026)  
**Project:** Cobble  
**Related:** [ADR-005 — admission to the Prototype](005-ticket-opens-the-door.md), [ADR-006 — a room furnished with rooms](006-cobble-is-a-room-furnished-with-rooms.md), [ADR-008 — a host is a landlord, not an authority](008-a-host-is-a-landlord-not-an-authority.md)

## Context

Consider a Room with the Cobble Prototype on the table. A developer might
approach through a Door that checks project membership. A customer might
approach through a Door that checks a ticket under the terms of ADR-005.
Both come to the same table. The people responsible for developer access
should be able to change their criteria without rewriting the terms of
customer admission.

One Door could apply both sets of rules. Separate Doors also let the
convenor entrust those decisions to different Chairs, replace one process
independently, or adopt a Door developed elsewhere.

The immediate case runs the other way. Puck and Rosalind may approach
Joe's Room under the same admission rules. They should be able to share
a Door while retaining separate credentials and independently revocable
grants.

## Decision

**A Door is a Room entrusted with an admission decision. A Room may
be approached through more than one Door.**

- Each Door operates within the authority delegated to it. It can have
  its own Chair, standing orders, memory and participating intelligences.
  A simple Door may decide by a deterministic rule.
- Furniture holds Door templates. The Membrane holds the Doors actually
  deployed. A Cobble may deploy different types of Door or configure
  several instances of the same template independently.
- One Door may recognise multiple independently authenticated entrants.
  Sharing a Door does not require sharing credentials.
- Transport carries a request to a Door. The choice of network, listener
  or transport supplier does not determine admission policy. Multiple
  Doors may share a transport.
- The receiving Room governs what an admitted participant may see, say
  or do. A Door cannot confer authority beyond its delegation.

### Doors admit; Rooms authorise.

| Layer | Question | Who can withdraw it? |
| --- | --- | --- |
| Transport | Which peer connected? | The Door operator can remove a certificate. |
| Admission | Under which grant was the entrant admitted? | The issuing Room can revoke an invitation or token. |
| Authority | What may the entrant do here? | The Room can change permissions under its standing orders. |

Each can be withdrawn independently. The Room issues and verifies its own
Room credentials. A Door cannot mint them. A transport peer name alone
proves neither a seat nor the identity of the person using it.

Doors should share a minimal audit format recording the admission decision,
peer, route, outcome and a non-secret grant reference where available.
Never record bearer tokens. A transport log alone cannot attest to the
Room's decision.

## Consequences

The receiving Room must be able to distinguish the authority exercised
on each admission. A developer who presents a customer ticket acquires
only the access that Room allows through the Customer Door. Any developer
privileges require a separately valid grant. A restriction intended to
apply through every Door belongs in the receiving Room's rules.

Preserve the scope, expiry, revocation and audit history of grants when
replacing a Door or moving its transport. Revoking Puck's credential at
a shared Door must leave Rosalind's credential usable. A Room-wide
exclusion must hold whichever Door an entrant approaches.

## Implementation boundary

The [Internet Door](../../src/cobble/internet_door.py) gateway now admits
multiple named peers ([#174](https://github.com/Inky-Tech-Pty-Ltd/Cobble/pull/174),
21 December). Each peer has its own certificate. Withdrawing one refuses its
next connection without affecting the others, adding a peer requires a
deliberate restart, and the audit records peer names, never tokens. On
22 December Puck (from Spion Kopje) and Rosalind (from Loch) both entered
Joe's Room on McKay through that one gateway.

That proves *several independently authenticated entrants through one Door*.
It does not yet prove *several independently governed Doors into one Room*,
which remains a design requirement to test, nor binding Room tokens to
particular peers ([#175](https://github.com/Inky-Tech-Pty-Ltd/Cobble/issues/175)).

## Open questions

How can the Room recognise the same principal arriving through different
Doors with different credentials? Until that link exists, blocking a single
credential cannot guarantee a Room-wide exclusion.

May one Door serve several destination Rooms? Leave this open until a
concrete case establishes how each Room delegates and withdraws authority.
