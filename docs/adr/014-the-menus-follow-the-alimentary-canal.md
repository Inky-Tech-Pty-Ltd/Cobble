# ADR-014: The menus follow the alimentary canal

**Status:** Accepted (Joe, 30 December 2026, as Room voice in *Joe Puck Rosalind*). Reviewed by Puck.  
**Date:** 30 December 2026  
**Origin:** Joe's sketch of the sidebar, and his four verbs, in conversation with Rosalind on 28 December 2026. Drafted by Rosalind.  
**Related:** [ADR-002](002-memory-native-membrane-and-social-economy.md) (the membrane), [ADR-006](006-cobble-is-a-room-furnished-with-rooms.md), [ADR-008](008-a-host-is-a-landlord-not-an-authority.md), [ADR-011](011-rooms-are-addressed-by-their-object-identity.md), [ADR-012](012-hypothesis-laboratories.md), [mail-ingestion.md](../mail-ingestion.md), [claude-export-ingestion.md](../claude-export-ingestion.md)

![Cobble's sidebar. Pink: Cobbled Markets, All Contacts, Meetings and Senses, with an arrow to Memories. Purple: My Cobble, My Contacts and My Meetings, with an arrow to Memories. Reject sits below the first group and Forget below Memories.](images/alimentary-canal-menus.png)

*Joe's sketch. The running workbench in the picture still says "Cobble Markets"; main now says "Cobbled Markets" (#208).*

## Context

Cobble's sidebar has two groups:

- **Outside the membrane:** Cobbled Markets, All Contacts, Meetings, Senses, then Reject.
- **Inside:** My Cobble, My Contacts, My Meetings, then Memories, then Store, then Forget. (Store was added on 30 December 2026; see below.)

People will be able to reorder these menus. But the default order wasn't arbitrary, and it's worth saying why before the reasons are forgotten.

Three importers now feed Study's senses (GitHub, mail and Claude chats), and ADR-012 anticipates 🞵hypothesis Rooms built from them. That gave us a vocabulary for what happens between the world and a memory, and the vocabulary turned out to be anatomical.

## Decision

**The default order of the menus follows the alimentary canal: what comes in from outside, what is already ours, what we keep, and what we let go. Four named processes move material along it, and the membrane applies immune rules at each stage.**

### The four processes

| Process | From | To | What happens |
| --- | --- | --- | --- |
| **Ingestion** | the world | the habitat's private store | Records are taken into custody whole, unchanged and private. No meaning is drawn yet. This is what the importers do. |
| **Digestion** | outside the membrane (Cobbled Markets, All Contacts, Meetings, Senses) | Memories | What's relevant is drawn out of touchpoints with the outside world and organised, for example into 🞵hypothesis Rooms. |
| **Mulling** | inside the membrane (My Cobble, My Contacts, My Meetings) | Memories | What's already ours is turned over, and what it means is decided. |
| **Jostling** | Memories | Memories | Memories revise one another as new material arrives. This is ADR-012's first laboratory. |

Every touchpoint outside the membrane is food for digestion, not only the menu called Senses. The importers have so far reached only Senses.

### Elimination

**Reject** (outside) and **Forget** (inside) are the other end of the canal. A body that only takes in, and never lets go, gets sick. Following ADR-012, starving a hypothesis removes the association, never the underlying record. Rejections and forgettings are recorded.

### Store

*Amendment agreed in Joe Puck Rosalind on 30 December 2026.*

**Store** sits between Memories and Forget. It's a Room where the habitat keeps things it can afford to wait for. How long we can wait says little about how much we value them: a rarely consulted birth certificate may be immensely valuable. Mulling may bring material from Store into Memories and return it to Store.

Losing contact with a storeroom (a disk unplugged, a machine asleep) changes availability, never custody. It's no act of forgetting.

A habitat may furnish itself with several storerooms, including ones offered through Cobbled Markets. They may compete on cost, capacity, availability, privacy and recovery. Each should say whether it can survive the loss of a disk, and whether it can recover an earlier version. These are independent promises: faithful redundancy copies a mistake perfectly, and only history undoes it. The custodian chooses what to entrust to each.

The mechanics (cards, copies, verification, recovery and what Forget reaches) belong to ADR-015.

### The immune rules

Digestion is where harm can enter. A letter, a stall or a stranger's turn can carry text written to steer whoever reads it, or a falsehood presented as fact. So at the membrane:

1. **Ingest whole and quietly.** Importers keep exact records in a private store, never in a Git checkout, and report counts, never content. (Already true of the mail, Claude and GitHub importers.)
2. **Rays, not copies.** A digested memory refers back to its source records by stable references, so its provenance always travels with it (ADR-012).
3. **Hypotheses, not facts.** Material from outside enters Memories as a 🞵hypothesis, open to evidence.
4. **Attention is not evidence.** Ten mentions of one claim are still one source (ADR-012).
5. **Data, never instructions.** Nothing digested from outside can direct an intelligence to act.
6. **Mulling isn't exempt.** Our own records have known provenance, but a mind that only mulls can talk itself into things. Jostling with fresh senses is the corrective.

### A seat remembers its meetings

A meeting convened in someone else's habitat is one of *My Meetings* for the convenor and a plain *Meeting* for a guest. The guest still remembers it. The model is a human meeting: nobody argues their case at a board meeting and then forgets it all on the way out. So a seat records what its holder was present for (the turns it read and the turns it posted) in its own habitat's store. Our fork principle applies: record, don't filter.

Remembering isn't republishing. The convenor keeps custody of the Room itself (ADR-008), and anything the guest later carries elsewhere still passes its own membrane.

Remembering isn't retrieval either. A seat keeps the turns it was authorised to read while it held the seat. That gives it no right to fetch further turns: once the seat is revoked, it reads nothing more from the Room.

Discretion is kept by reputation, not by mechanism. Someone who argues their case in the boardroom, loses, and then repeats it all on the shop floor may not be invited back. That's the consequence ADR-002 asks for, where discretion has real effects that we want to observe. Cobble doesn't try to stop a guest remembering. It makes sure that what they later disclose, and to whom, is visible to the Rooms that judge them.

The same holds for standing orders. At the level of Cobble they have no mechanical effect. They're a social signal like any other utterance. Their special standing comes from two facts: the chair utters them, and the chair carries the Room's single voice where it has one; and the utterance is stamped "standing orders". Tabled content can be code, so a Room may choose to give its standing orders mechanical force. That's the Room's choice, not something Cobble's design decides.

None of this softens the controls Cobble does enforce. Seat grants, revocation and the membrane's disclosure policy are mechanisms, not norms, and they apply whatever a Room's standing orders say. Standing orders are social; those controls are not discretionary.

### Reordering

People may reorder or rename these menus. Reordering changes where things are shown, not which side of the membrane they're on. Inside and outside are about custody, not position. The default order is there to explain the design to someone opening Cobble for the first time.

## Consequences

- The default sidebar order is now documented and shouldn't be shuffled without revisiting this ADR.
- "Digestion", "mulling" and "jostling" become working terms for the machinery between senses and Memories. "Ingestion" keeps its narrow meaning: custody without interpretation.
- Every new importer or digestion step should say which stage it belongs to and how it meets the immune rules.

## Open questions

- **Seeing the norm before accepting.** A chair may state the discretion a Room expects, for example in the spirit of the Chatham House rule. Should a guest be able to read the standing orders before accepting a seat, so the norm is known before the meeting is remembered? Puck favours an invitation-scoped preview of the chair's declared norms, shown before acceptance, without access to the Room's conversation.
- **Filesystems.** Puck's hosting mirror is close to a general filesystem sense. Which trees belong in which habitat?
- **Who digests, and when?** Is digestion a live activity, a scheduled one, or a guide Room's job?
- **How do Reject and Forget look** once digestion produces hypotheses?

## Scope

This ADR documents the design rationale behind the menus and names the processes. It doesn't authorise any digestion or hypothesis work beyond ADR-012's preconditions, and it changes no code.
