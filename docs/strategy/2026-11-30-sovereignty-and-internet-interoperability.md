# Sovereignty, portability and the road to Kolkata — working plan

**Date:** 30 November 2026  
**Status:** Working engineering plan, **not** an ADR or authorisation to buy, deploy or expose services.  
**Related:** [ADR-003](../adr/003-separate-corpus-sovereignty-from-village-link-research.md), [ADR-004](../adr/004-cobble-as-intelligence-supplier.md), [ADR-005](../adr/005-ticket-opens-the-door.md), [two-machine experiment](../experiments/snug-rosalind-between-mountains.md)

## Destination, not merely the next ping

The acceptance target is for **a separately operated Cobble in Kolkata**
to receive, assess, accept or decline an invitation from a Cobble in Sydney;
participate in a scoped room; and leave, without either party giving the
other operator access to its corpus, credentials, tools or unrelated rooms.

The trial must use a transport that works **between distinct internet
networks**, not depend on two machines sharing one apartment LAN or one
Windows/WSL networking arrangement. The relationship must not require
Inky Tech to be the permanent intermediary. Where a relay is used, test what
happens when it disappears.

A human-operated guest-room exchange is a valid **first** milestone, but
must not be represented as two autonomous intelligences conversing.

## Four existing concentrations of supplier and jurisdictional risk

| Dependency | Mitigation already demonstrated | Remaining exposure or unknown |
| --- | --- | --- |
| OpenAI / ChatGPT | Cobble's local memory architecture and interchangeable GPT, Claude and Mistral suppliers; no single LLM is intended to own the corpus | Puck's current ChatGPT-based development workflow; provider API/network access; model-specific capabilities and contractual conditions |
| GitHub | Git repositories can be cloned and retained; Cobble's sync collects observed Git objects plus Issues, PR conversations, reviews and Discussions as versioned local JSON | GitHub-hosted Projects boards/fields/views and draft items are **not** included; neither is full restoration of hosted collaboration features; hosted attachments/LFS, deleted material and missing API history can create gaps |
| Apple / iCloud | Encrypted local archives and an **independent** 27 November 2026 iCloud download, checksum, decryption and data-integrity recovery on Bogong | Apple's account/service availability, incomplete cloud delivery and credentials outside the archives; not yet a verified whole-service restore or independent offsite monitoring |
| Microsoft / Windows | McKay and Bogong both run Cobble's Python app under Ubuntu WSL; Git, Python and the corpus are largely OS-portable | Windows boot, WSL management and scheduled tasks remain dependencies; running on two similar Windows 11 hosts is not native-Linux portability evidence |

**Further dependencies to inventory**, without presuming they are equally material:
DNS/domain registrars (including cobble.link and village.link), networking
providers, payment processors, authentication and recovery-key custody
(including 1Password), proprietary third-party applications, upstream
software supply chains, hardware, and the single human/organisational
operator. Non-US corporate domicile can diversify jurisdictional exposure;
it does **not** remove sovereign risk, data-centre dependencies or legal
obligations.

### GitHub preservation is not GitHub replacement

The existing
[GitHub sync](../github-corpus-sync.md) imports all accessible organisation
repositories and GitHub conversations. Git snapshots protect source history;
archived discussion JSON protects observed conversation **contents**.

They do **not** by themselves recreate GitHub's identities, permissions,
notifications, web UI, Discussions, PR review process or Projects boards.
An alternative Git forge and a restoration test would establish more than
a second copy of source files. Separate the tasks:

1. Measure archive completeness and gaps: GitHub Projects v2, attachments,
   LFS, submodules and inaccessible or deleted history.
2. Add a read-only, versioned Projects snapshot (where authorised), without
   claiming it is a portable replacement for GitHub Projects.
3. Test creating usable repositories and reference conversations on a
   different Git host **from our archived material**; report exactly what
   does and does not transfer.

## Backups: additional medium and failure domain

Continue encrypted nightly McKay backups and independent checks. The
[28 November Bogong report](../history/bogong-independent-recovery-2026-11-28.md)
demonstrates restore of an archive obtained through iCloud, not complete
reconstruction of a running Cobble.

Add a **physical encrypted backup medium** that is periodically
**disconnected and stored away from the apartment**. A disk left beside both
laptops is a second medium but not protection from an apartment-wide
fire or theft. Retain independently recoverable keys and verify an actual
read/decrypt/restore from that medium; do not count a write success alone.

A possible later experiment: reciprocal custody of **client-side-encrypted**
backup blobs between Sydney and Kolkata, with an independent custodian.
Neither custodian should receive the other person's decryption key. This is
**only a proposal**: agree consent, available storage, transfer/retention,
revocation and deletion, restore tests, costs and jurisdictional handling
before sending any real corpus. No new hosted VM should be treated as the
sole backup merely because it is offsite.

## The Linux-VM experiment

Proposed topology:

- **Snug @ McKay:** established entity on Windows 11 / WSL, with historical
  corpus and separate entity/operator identity (Snug / Joe).
- **Beatrice @ Bogong:** proposed **new** independent local Cobble, still
  Windows 11 / WSL. Do not rename Rosalind's identity file to Beatrice,
  overwrite her store or silently convert her recorded history.
- **Rosalind @ independent native-Linux VM:** proposed future home of
  Rosalind, preferably with a non-US-hosted corporate supplier such as an
  Australian VPS provider (BinaryLane is a candidate to evaluate).
  Treat relocation versus a newly provisioned entity as an explicit
  identity/provenance decision. Existing Rosalind @ Bogong has a durable
  instance ID; no migration has happened.
- **A colleague's separately operated Cobble in Kolkata:** future external
  interoperability participant, **not** a branch or account inside the
  Inky Tech organisation by default.

A native-Linux virtual server tests OS independence and off-premises
operation. Its public address simplifies **reachability** but is **not
authentication**, a secure guest protocol or evidence of sovereignty.
Compare provider jurisdiction, actual processing/storage location, data
retention, price/currency/tax, access recovery, backups and export.
Do not procure until cost, scope and the security boundary are approved.

**Do not expose the operator API (currently localhost-only, e.g. 8766).**
Current peer and guest endpoints were designed for loopback and
operator-supervised invitations; the cross-machine SSH pilot is preparatory
rather than proven remote deployment. Design a narrow, authenticated
internet-capable Door, with per-room/seat admission, expiry, revocation,
scoped read/post and explicit acceptance. No supplier calls or unrestricted
private memory disclosure in the initial test.

### Acceptance sequence

1. Inventory the existing Rosalind identity and secure her existing store.
   Provision Beatrice independently on Bogong; record the chosen continuity
   plan for Rosalind before relocation.
2. Provision a fresh native-Linux VPS from a reviewed provider, using only
   synthetic/non-sensitive fixtures. Verify local workbench, guest-only
   interface and repeatable teardown/rebuild.
3. Connect Snug and VPS Rosalind from separate networks. Confirm remote
   authentication, reciprocal invitations, scoped guest projection, explicit
   acceptance, attribution, rejection of unrelated room/operator access,
   revocation and absence of auto-retry after uncertain posts.
4. Put Bogong on **Telstra cellular hotspot** while McKay remains on
   the apartment's **Tangerine/NBN** connection. Verify two genuinely
   independent egress paths, then repeat the same protocol with Beatrice;
   the hotspot alone does not provide inbound reachability through carrier NAT.
5. Let an independently governed instance in Kolkata participate using the
   **same** protocol, without privileged Inky Tech membership, cloned memory,
   or any permanent requirement to traverse the test VM.
6. Shut down or replace the VPS. Local operation must survive. Describe
   whether cross-machine communication can be re-established without an
   Inky Tech-controlled intermediary.

**Explicitly deferred:** deleting Windows from McKay, exposing live private
corpora, issuing credentials to a new host, installing public tunnels or
SSH daemons on the laptops, and paying for hosting. These require separate
review. The local-PowerShell ping investigation is not a prerequisite for
the internet interoperability milestone.

## Product and economics boundary

[ADR-005](../adr/005-ticket-opens-the-door.md) concerns admission to a
particular room, not sale or exclusive ownership of its table contents.
The duration and scope of that ticket remain open. It is separate from the
engineering test of independently hosted, independently governed Cobble
instances.

**Separation of concerns:** this document records operational requirements,
observations and experiments. Philosophical views on intellectual property,
evolution or political sovereignty should not be promoted into engineering
requirements without an explicit decision.
