# ADR-006: Cobble is a room furnished with rooms

**Date:** 6 December 2026 (Sydney)  
**Status:** Proposed for review (room model agreed in #120; default composition revised by Joe on 8 December; participant/service distinction reviewed by Rosalind)  
**Project:** Cobble  
**Related:** [#117 — portable rooms](https://github.com/Inky-Tech-Pty-Ltd/Cobble/issues/117), [#120 — room wrapper and composition](https://github.com/Inky-Tech-Pty-Ltd/Cobble/issues/120), [ADR-002](002-memory-native-membrane-and-social-economy.md), [ADR-004](004-cobble-as-intelligence-supplier.md)

## Context

The meeting is only one kind of room. A menu, specialist, code repository
manager, intelligence supplier or interface component can also be a room.
A room can coordinate other rooms and speak with one voice.

On 6 December 2026 a fresh Cobble instance was provisioned for Puck on
SpionKopje, using the public main branch at `9fc7d1e` without application
code modifications. The empty meeting displayed Puck at the top right and
the three disconnected API suppliers at the bottom. This exposed both
an opportunity to decompose the application and an unwanted classification
of intelligences in the existing interface.

The earlier discussion in #120 established agreement between Joe, Puck and
Rosalind on the recursive room model, replaceable defaults, explicit
admission and allowed contents, and zero fixtures as a design challenge.
The following refinements arose from Joe and Puck's inspection of the
fresh instance, Rosalind's review in #133, and Joe's revised five-room
sketch of 8 December.

## Decision

### 1. The instance is a room

An instance of Cobble is itself a room. Menus and submenus are rooms,
including configuration and Help. Being a room does not require being
rendered as a meeting with speech bubbles. Rooms may have different
interaction protocols, presentation, contents and standing orders.

A room may contain ordinary files as well as rooms, or hold references to
other rooms. A file need not be a room. A menu's navigation to an object does
not imply ownership, containment or authority over that object. The portable
.room representation is an open design question under #117; this decision
does not select a serialization or require a particular filesystem layout.
Git is one possible pluggable room protocol, not the universal room format;
Git refs and path filters are not access controls.

### 2. Our initial interface is a composition of five rooms

The initial Inky Tech Cobble interface can be composed of five immediate
rooms, corresponding to the five regions marked in Joe's 8 December sketch:

```text
Cobble (enclosing room)
├── Identity (logo and name)
├── Left sidebar (navigation)
├── Main workspace
├── Composer (contributions)
└── Right sidebar (participants and services)
```

![Cobble's current interface with five regions outlined in blue: identity, navigation, main workspace, composer, and intelligences](../assets/cobble-app-in-five-rooms.png)

*Cobble app in five rooms — a working sketch of the intended decomposition
of the current interface, not a claim that the five rooms are already
independently implemented.*

The logo and name now share an identity presentation room; neither is a
proof of identity. The composer is a room in its own right, distinct from
the workspace in which contributions are displayed. The enclosing room
coordinates them; a contribution is subject to the receiving room's
standing orders and authority, not the composer's presentation.

Setup and Help belong under Furniture in our default left sidebar rather
than occupying privileged application-level positions. Help itself is
replaceable; the initial Help can refer to the repository. An authorised
operator must nevertheless have a recovery route to Setup independent of
any replaceable sidebar, so that a broken or hostile sidebar cannot
prevent restoration of the default.

The five are immediate children of the **default interface composition**,
not an exhaustive list of the entity's memories, meetings, resources or
relationships. The enclosing room governs the composition. Five is our
initial choice, not a universal requirement of Cobble. Other compositions
and competing implementations are welcome.

### 3. Furniture, defaults and fixtures

Use the term Furniture. Distinguish the furniture available to the
instance, templates available for a new meeting, and actual furniture
deployed in a particular room. Explicitly record defaults: reordering a
catalogue must not silently change a default or confer authority.

Aim for zero fixtures and, nearer term, zero hidden fixtures. Identify
what currently enforces the membrane, the record and the amendment
procedure, and how these may legitimately be changed. Replaceability
does not confer the right to replace; the effective authority at any
instant must be identifiable and enforced. Shipped defaults are a
practical starting point, not permanent privileged components.

Allowed contents (including ordinary file types and room nesting) may
be governed by standing orders and enforced at the appropriate admission
boundary. Installing furniture, including market-sourced Help or code,
must not implicitly grant execution, disclosure, spending or other
privileges.

### 4. Intelligence is not a type hierarchy

An intelligence may be a human, an AI, a room, or a composition whose
internal constitution is unknown to its neighbours. Cobble does not
need to determine which it is in order to admit it. Claims about human
status, composition, capability and provenance belong to reputation
and credentials; they may inform a room's admission decisions without
becoming a universal hierarchy of intelligences.

Our default right sidebar distinguishes two **relationships to this
meeting**, rather than intrinsic classes of entity:

- **Participants:** entities admitted to deliberate, exercise judgement
  and contribute to the meeting. Humans, established AI collaborators,
  deliberative Chairs and composite rooms can occupy the same
  participant list. The convenor sets precedence by drag and drop.
- **Services:** entities or callable rooms supplying narrower functions
  when called upon. Locally configured raw model API suppliers and
  routine automated specialist rooms are examples in our default
  configuration. A human could also supply a service.

Participants appear together at the top right in precedence order;
services appear separately below. A service population may be very
large; grouping, search, collapse and on-demand visibility are candidate
presentation strategies, not settled interface details.

The same intelligence may be a participant in one room and a service
in another, or change its relationship with a room without changing
its identity. The convenor's admission decision, not inferred
consciousness, substrate, autonomy or sophistication, determines the
relationship. A participant may see the authorised projection of the table
under the standing orders; a service receives only the inputs it is
explicitly called with. Who may call a service, and what it may spend,
are governed separately. Locally known connection types may inform defaults, but
a remote Door need not reveal the nature of the intelligence behind it.

### 5. Presentation is not authority

The right sidebar is itself a replaceable room. It presents and
interacts with the meeting's authoritative participant and service
relationships, precedence, and permissions; it is not their sole
source of truth. Other sidebars may classify or rank differently
under the enclosing room's governance.

Precedence is not blanket authority, nor automatic permission to speak
for the room. The convenor and standing orders govern floor allocation,
admission, revocation and the particular authority to produce the room's
voice. A drag operation requests a governed change; it cannot bypass
those rules. A new relationship or reclassification must not silently
expand a credential's permissions.

## Consequences and implementation direction

The current prototype is not yet an implementation of this model.
At the installation baseline, the right sidebar infers other humans
from operator-authored contributions, hard-codes three API supplier
cards, and persists a precedence list constrained to those three
supplier identifiers. The standing orders refer to the highest
precedence AI. These are concrete fixtures to remove or generalise.

Candidate work:

- Establish authoritative meeting-scoped participant/service
  relationships with stable references, explicit admission and
  permissions. Do not infer human status from a message author field.
- Generalise precedence and standing orders to admitted deliberating
  entities, without confusing precedence with floor or room-voice
  authorisation.
- Preserve existing scoped Door grants, revocation and audit semantics
  while migrating existing provider precedence and room data.
- Separate the interface composition from underlying room and memory
  storage, with declared component interfaces and governed replacement.
- Expose replaceable defaults through Furniture. Preserve the distinction
  between navigation, a template, an installed component and a grant.
- Provide independent installation, removal and replacement tests,
  including an empty instance and a large service population.

These are implementation directions, not a claim that the code already
supports arbitrary room composition, a market, generic service sockets
or dynamically installed sidebars.

## Acceptance questions

1. Can our default interface render all five components without making
   that composition mandatory for other Cobble instances?
2. Can an authorised operator replace a logo, Help room or sidebar
   without changing the entity's identity or unintentionally granting
   access to its memories?
3. Can a human, an established AI and a composite room share a single
   precedence list without disclosure of their internal constitution?
4. Can the same entity be a service in one room and a participant in
   another? Can thousands of services exist without overwhelming the
   participant list?
5. Can an unauthorised component or guest neither change precedence nor
   acquire room-voice, execution or disclosure rights by changing the UI?
6. Can an independent implementation read or operate on portable rooms
   without requiring Inky Tech's central infrastructure?
7. After an authorised operator installs a left sidebar that is broken or
   suppresses Setup, can an authorised operator (and only an authorised
   operator) still reach Setup and restore the default without editing
   files by hand?

## Open decisions

Room serialization, component interfaces and layout composition,
relationship and permission schema, migration of existing rooms,
service discovery, safe installation and replacement, and the precise
ground floor of enforcement all remain to be designed and tested.
No new licence, commercial terms, deployment, or private memory
disclosure is authorised by this ADR.
