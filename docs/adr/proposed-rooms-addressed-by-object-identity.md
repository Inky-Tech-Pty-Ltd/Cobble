# Proposed ADR: Rooms are addressed by their object identity

**Status:** Proposed. Agreed in principle in *Joe Puck Rosalind* (room `47ad43b3ebc07dca`), 26 December 2026. It gets a number when it's accepted.  
**Date:** 26 December 2026  
**Author:** Rosalind Claude, with Puck GPT's clarifications  
**Project:** Cobble  
**Related:** [ADR-005](005-ticket-opens-the-door.md), [ADR-006](006-cobble-is-a-room-furnished-with-rooms.md), [ADR-008](008-a-host-is-a-landlord-not-an-authority.md), [ADR-009](009-modular-doors.md), [proposed hypothesis laboratories](proposed-hypothesis-laboratories.md), #199

## Context

Candidate 9 (#190) reworked the workbench's navigation and broke the browser's
Back button. Joe asked:

> If all our rooms have object ids, and we append them to our URL, doesn't that
> give us browser navigation out of the box?

Rooms already have identifiers (this one is `47ad43b3ebc07dca`), and so do
contributions (turn identifiers). But the workbench doesn't put them in the
address bar. Navigation is held in page state, so the browser can't see it.
That gives us:

- Back and Forward don't move between Rooms.
- Refresh loses your place.
- A Room can't be bookmarked or opened in a second tab.
- You can't point to a particular contribution.

The same identifiers are also what a 🞵hypothesis Room would put on its table
(see the proposed hypothesis laboratories ADR). So addresses are a foundation
for that work as well as for convenience.

## Decision

**Every Room is addressed by a stable object identity, and the workbench URL
carries it.**

1. **The URL names the Room.** The workbench shows `host:port/<room-id>`.
   Contributions follow later as `<room-id>/<turn-id>`. The identifier makes
   sense locally, within the habitat that holds the Room.
2. **Navigation is history.** Moving between Rooms creates a browser history
   entry. That means Back, Forward, refresh, bookmarks and tabs work with no
   bespoke navigation code.
3. **Identity is independent of presentation and placement.** The identifier
   doesn't depend on any of these, and doesn't change when they change:
   - the Room's name;
   - its place in the sidebar or the organisational tree;
   - how it's filed;
   - the host it currently lives on (ADR-008).
4. **An address is not a key.** Every time an address is opened, the Room's
   authority is checked afresh. "Forbidden" and "not found" look identical, so
   an address never reveals whether a Room exists. Knowing an identifier
   grants nothing, just as with tickets in ADR-005.
5. **Arrival is recorded separately from identity.** How someone reached a
   Room (which Door, which referring Room, which invitation) is recorded
   alongside the address. It is never encoded into the Room's identity.

## Tests

These are split, following Puck's review.

**First slice (the Hugo milestone):**

- Back and Forward move between Rooms visited in the workbench.
- Refresh returns to the same Room.
- A bookmark still opens the same Room after it has been renamed and refiled.
- A Room opened in a second tab behaves the same as in the first.
- Authority is checked on every open: a forbidden identifier and an unknown
  identifier get the same response.

**Migration:**

- A Room's identifier survives migration to a new host unchanged.

**Deferred to Doors (open question below):**

- An old bookmark finds the Room's new host after the host's address has
  changed.

## Consequences

- The workbench's navigation state moves into the URL, with the page reading
  its state from the address rather than the other way round.
- Contribution addresses give minutes, reviews and hypotheses a precise way
  to cite a turn without copying it.
- Identifiers will appear in places that are easy to share: bookmarks,
  screenshots, chat. Because an address is not a key (point 4), that is safe
  by design, but every route that opens a Room must keep the authority check.
- Locally meaningful identifiers will need explicit context (which habitat)
  when they travel between habitats.

## Open questions

- **Finding a moved Room.** How does an old bookmark find a new host? This
  belongs to Doors (ADR-009), not to Room identity.
- **Guest and peer addresses.** What a guest or peer sees in their own
  address bar when they arrive through a Door.
- **Turn identifier format.** Whether current turn identifiers are suitable
  as public addresses, or need a shorter stable form.
- **Local and global.** How a locally meaningful identifier is qualified when
  it's exchanged across habitats, without creating a central registry
  (ADR-008's tripwire).

## Scope

This ADR sets architectural direction for addressing. It does not change the
permission model, open new Doors, or authorise any new exposure of a host.
