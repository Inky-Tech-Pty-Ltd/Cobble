# ADR-013: Business model

**Status:** Accepted (Joe, 28 December 2026, as Room voice in *Joe Puck Rosalind*). Reviewed and approved by Puck.  
**Date:** 28 December 2026  
**Origin:** *Joe Puck Rosalind* (room `47ad43b3ebc07dca`), 27–28 December 2026. Joe drew the line between Cobble and Pave and chose this title. Puck named the architectural consequence, wrote the opening question and proposed the tests. Drafted by Rosalind, for Puck's review.  
**Related:** [ADR-008](008-a-host-is-a-landlord-not-an-authority.md), [ADR-011](011-rooms-are-addressed-by-their-object-identity.md), [ADR-012](012-hypothesis-laboratories.md), the proposed alimentary-canal ADR (#210), #215 (Share Cobble), #217 (Candidate 11: arrival in Cobbled Markets)

## Context

In the life of the project, this is where it worked out how it might pay for itself.

> How might we pay for the work of building Cobble while keeping Cobble free? Our first bet is to sell admission to a laboratory we run in it. We call that laboratory Pave.

Cobble's thesis is that information and intelligence are becoming cheap, and that value moves to what they can't supply on their own: institutions, memory and trust. A business model that charged for information would fight that tide. Selling admission to a place where something is being worked out in the open goes with it, like a ticket to a public lecture. The price pays for the hall, and what you do with what you learn is yours.

## Decision

**Cobble is free. Inky Tech sells admission to Pave, a laboratory run in Cobble.**

1. **Cobble** is free. It covers connecting to intelligences and senses, participating in Cobbled Markets, and holding meetings, on the user's own machines, disks and backups, with no account with us.
2. **Pave** is a Git repository hosted in Cobble (not on GitHub, GitLab or similar), together with the lab Rooms we choose to open to visitors. Its question:
   > Can memories that organise themselves under economic and reputational pressure produce self-improvement and alignment as two sides of one coin?

   That's the question being tested, not a claim. The visible record of what fails is part of what's offered.
3. **A ticket** admits its holder to Pave for a month. It covers three things:
   - following the work;
   - tabling contributions;
   - seeing what became of each contribution, including "nothing, and here's why" and "not yet".

   We don't promise to adopt contributions: attention isn't evidence (ADR-012). The price and the wording of the offer live in the offer itself and can change without revisiting this ADR.
4. **The ticket never admits anyone to our senses or private records.** It opens the Pave repository and the lab Rooms we've opened, and nothing more. When a decision about a contribution rests on a private discussion, the visitor learns what we decided and why at the level we can disclose. For example: "rejected after an internal experiment; the deciding factor was cost". They never learn what the private discussion contained.
5. **When the month ends:**
   - **The visitor keeps their own memory.** A seat remembers the meetings it was present for (the alimentary-canal ADR), so their Cobble keeps everything they saw. We don't grant that; we just don't take it away.
   - **They can follow their own contributions** until each one reaches a disposition, without renewing and without seeing anything else.
   - **Anything we published openly stays readable,** like lecture notes.
   - **What lapses** is seeing new work and tabling more.

### The architectural consequence: Pave runs on the same Cobble anyone can use

Inky Tech gets no reserved privilege. Pave is offered through Cobbled Markets like any other stall (Candidate 11, #217), hosted in an ordinary habitat, using only what free Cobble provides. If the first implementation of ticketing needs something reserved to Inky Tech, we've made an architectural mistake.

This aligns our interests with our users'. Every improvement that helps us run Pave also helps someone else run a competing laboratory.

## Tests

1. **A competing lab.** Someone downloads free Cobble, hosts their own Git repository in it, convenes a laboratory and sells tickets in Cobbled Markets, all without buying a ticket to Pave or asking us for anything.
2. **A contribution outlives its ticket.** A visitor tables an idea on day 29, and their ticket expires on day 30. On day 35 we reject it after an experiment. The visitor can learn the disposition and its disclosable reason without renewing, and without gaining access to anything else from day 35.
3. **A private reason stays private.** The same as test 2, but the decision cites a private discussion. The visitor sees the disclosable reason, and nothing of the discussion.

## What remains uncertain

We've worked out what we think is worth paying for. Whether enough people will pay to sustain the work is the experiment this ADR starts.

## Consequences

- Free Cobble has to be good enough to run a real research laboratory, Pave included. That's a standing reason to keep improving it.
- Following a contribution has to be possible independently of continued admission to the lab. That's a small, separate capability, close to ADR-011's object addresses.
- Payment goes through a provider who will see the purchase. The offer should name that provider at the point of purchase.
- Markets are hosted by each habitat that opens a stall, not by a central market server (ADR-008). Pave's stall is simply the first.

## Scope

This ADR records the business model and its architectural constraint. It doesn't set a price, choose a payment provider, launch a ticket or authorise any spending or new exposure. Those remain Joe's decisions.
