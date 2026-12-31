# ADR-015 — Who inherits a Cobble?

**Status** — Accepted by Joe as Chair of JPR2, 31 December 2026.  
**Origin** — JPR2 from 2026-12-30, [Cobble #221](https://github.com/Inky-Tech-Pty-Ltd/Cobble/pull/221).  
**Related** — [ADR-008, A host is a landlord, not an authority](008-a-host-is-a-landlord-not-an-authority.md)

## Decision

When the owner of a personal Cobble dies, the Cobble passes to its rightful heir. Hosting it gives Inky Tech no claim to inherit it.

A habitat can outlive its chair. Its identity and history can continue through a change of chair, a move to another host, or both. Who inherits the habitat and who may next occupy the chair are separate questions. An institution, for example, may replace its chair without any change of ownership.

## Why this matters

Imagine two households sharing a host. The operator dies. A colleague takes over the servers and restores both households’ encrypted backups. Which household has the colleague inherited? Neither.

The same distinction applies if the operator also owned one of those habitats. The person who takes over the hosting business and the heir to the personal habitat may be different people.

## Four roles

| Role | Authority |
| --- | --- |
| Administrator | Preserve, restore and move the encrypted habitat without gaining reading rights. |
| Heir | Succeed to custody, decide where the habitat lives and appoint its chair under its governing arrangements. Sealed material stays sealed. |
| Chair | Speak for the habitat within its orders. A chair may continue after the owner dies if those orders permit it. |
| Reader | Read only the material open to that reader under the applicable disclosure terms. |

One person can hold several roles. Each requires its own authority. This decision concerns personal habitats. Succession to an organisation’s habitat follows its own governance and applicable law.

## What travels with the habitat

Only the owner may nominate or replace their heir. Record the owner’s wishes in advance, including the heir, administrator, continuing chair, seals and scheduled Forget instructions. Each nomination identifies the habitat, the authorising owner, the nominee, the date and the record it supersedes. Bind the nomination to the owner’s signature. Keep the habitat’s own identity key separate from personal credentials so it can continue without anyone impersonating the deceased.

A new host must be able to check the owner’s authority, the current nomination and evidence that succession has taken effect independently of Inky Tech. A signature alone cannot settle all three. Where evidence is missing or disputed, record the decision of the competent external authority. Cobble does not determine death or adjudicate inheritance.

Preserve attribution and the sender’s terms on letters to the deceased. Review grants and duties before resuming them. Never transfer the deceased’s personal credentials.

## Disputes and scheduled Forget

During a contested succession, preserve the habitat, seal reading, suspend existing guest access, and pause new grants, invitations and outward acts. Guests retain their own memories. The incumbent chair may maintain the habitat within its existing authority.

A dispute over **who inherits** leaves a valid scheduled Forget in force. Keep the material sealed during the grace period. A dispute over **whether the owner gave or revoked the instruction** pauses destruction of the affected material pending review. Honour binding preservation requirements for their scope and duration. A pause confers no reading rights. Record the resolution before resuming.

## Recovery after Forget

Keep separate encrypted archives and recovery authority for the host and each household. Check host backups for duplicated contents or recovery secrets. Archive separation alone cannot guarantee privacy from an administrator of a running host.

Maintain a small journal outside the archives. Record the affected digest, authority, instruction date, effective date, amendments, revocations, holds and outcomes. Protect the journal as private material. Replicate it to each available recovery location and alongside the nomination. Track offline copies that missed updates.

Restore into isolation. Before exposing content to readers, search or export, reconcile the archive with the current journal. The heir or administrator may supply a later journal independently. Verify its authority, continuity and currency, then apply outstanding instructions and release only permitted material. An old journal can be genuine. If currency cannot be established, keep uncertain material sealed and report what evidence is missing.

A Forget receipt records the digest, date and actual outcome, including any recoverable copies. A compliant restore can withhold a letter that someone with an old archive and its decryption key could still recover. Do not claim irreversible erasure in that case.

## Rehearsals with synthetic data

Run on a replacement host with Inky’s domains and GitHub unreachable.

1. Restore two households. A separate administrator recovers the host. The nominated heir moves one habitat with identity and attribution intact. A private letter stays sealed even from the heir. Neither gains access to the other household.
2. Present two genuine nominations, older first. Require proof of currency or defer succession. Check that an incumbent chair cannot substitute its own nominee.
3. Back up two letters on Monday. Schedule Forget for one on Tuesday, due Wednesday. Restore Monday’s offline copy on Thursday. Without current evidence both stay sealed. Present a newer but superseded journal and check that it cannot unlock them. Supply the verified current journal. Only the permitted letter becomes readable. Check the receipt against the remaining offline copy.
4. Repeat with a contested heir, a contested instruction and a binding hold. Only the latter two pause the affected Forget.

## Still to design

**Uncertainty falls toward sealing, never destruction.** What evidence suffices before an irreversible Forget? Rosalind proposed that storerooms witness a signed chain of journal entries. Even a majority might hold Tuesday’s journal and miss Wednesday’s revocation. The witness proposal remains open.

What independent evidence establishes currency when recovery copies disagree or the only surviving copy is old? How does a prior invitation find a moved habitat? These are design and rehearsal requirements, not implemented guarantees.
