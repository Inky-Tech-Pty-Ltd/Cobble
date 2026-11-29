# ADR-005: Sell the opening of the Door, not what is on the table

**Date:** 30 November 2026  
**Status:** Accepted (product direction; implementation, price and legal terms pending)  
**Project:** Cobble  
**Working product name:** Cobble Prototype  
**Related:** [ADR-003](003-separate-corpus-sovereignty-from-village-link-research.md), [ADR-004](004-cobble-as-intelligence-supplier.md)

> **Sovereignty: How do we make every customer unnecessary to us, and ourselves unnecessary to them?**

## Context

Cobble is intended to create a population of sovereign, independently governed
entities, rooms, Chairs, suppliers and memories. A room has a table and a Door.
Its convenor controls admission under its own standing orders and membrane.

Software can be distributed through licences, one-off sales, subscriptions or
hosted services, each with different commitments and dependencies. For this
specific Cobble Prototype offer, Inky Tech intends a bounded admission
transaction rather than an ongoing service or software-licence sale.

The intended Cobble Prototype transaction is different. Someone may pay a
small amount because entering a particular room through its Door is the
**easiest and, ideally, most trusted** way to encounter what is on its table.
The ticket need not convey exclusive access to that information. Similar or
identical material may also be accessible elsewhere, including without charge.

## Decision

**Sell admission: the ticket opens the Door. We are not selling what is on
the table.**

In particular:

1. **Ticket, not software licence.** The transaction is a ticket for access to
   a specified room or admission event, on the disclosed conditions. It is
   *not* represented as a sale of the table's contents, intellectual property,
   source code, a software copy or an ongoing software licence. What the
   ticket admits its holder to, when it may be used, and when admission ends
   must be stated plainly. Those details remain to be designed.
2. **Convenience and trust as the offer.** A person pays for a convenient,
   well-presented route through a Door with disclosed provenance and
   conditions. The price does not depend on exclusivity over the table's
   information. Equivalent material may be available elsewhere without
   charge; whether any particular item is freely available or reusable
   must be stated accurately rather than assumed.
3. **No sale of the table.** A ticket does not itself assign ownership,
   grant copying or redistribution rights, warrant third-party material, or
   convert information into Inky Tech property. Any permission required to
   use, copy, modify or redistribute a particular item comes from its
   applicable licence, rights holder or other legal basis, **not from the
   ticket price**. Information may be observed, copied or reproduced where
   its actual rights and the room's disclosed rules permit.
4. **No implied continuing support.** Paying for admission does not purchase
   ongoing technical support, future updates, access to the founder,
   maintenance, hosting after the agreed admission period, or a promise
   that Inky Tech will remain in business. Describe the actual admission
   promise and any limitations before payment.
5. **Independent suppliers are permitted by design.** The technical
   architecture should allow other parties to convene rooms, open Doors
   and offer support, installation, security, hosting, Chairs, specialist
   rooms and integrations. Those parties may choose their own terms,
   subject to applicable law and rights. Inky Tech does not undertake to
   provide those services itself.
6. **Reputation as a commercial consideration.** The offer aims to make
   admission convenient and trustworthy. Describe provenance, admission
   reliability and table contents accurately, including non-exclusive
   availability where known.
7. **Sovereignty after admission.** Customers should not need continuing
   access to an Inky Tech Door in order to exercise independent rights over
   their own memories, instance, work or legitimately acquired material.
   The architecture must not turn a once-off ticket into a concealed
   dependency on a central account, server or proprietary permission.
8. **Mandatory obligations still apply.** Calling the transaction a
   *ticket* rather than a *licence* does not by itself determine its legal
   classification or remove Australian Consumer Law obligations, privacy
   duties, payment/refund rules, intellectual-property restrictions or
   promises actually made. Commercial terms require separate legal review.

The proposed **$10** is the illustrative price of opening a Door, **not a
price for the information on the table**. The amount, currency, ticket scope
and final product presentation remain open decisions. *Cobble Prototype*
remains the working product name.

## Alternatives considered

- **Sell Cobble as a software artefact or licence:** rejected as the model
  for this transaction. Access to the room is what is being sold. Rights
  attaching to particular software and content, if any, are separate.
- **Charge for exclusive access to information:** not selected. This offer
  is priced for admission convenience and provenance, and does not depend
  on exclusive rights to the information.
- **Sell ongoing subscription/support:** rejected as the default company
  obligation. Support can be a competitive service supplied by others.
- **Make all Doors free:** possible, but not the chosen pricing model for
  this offer. Other Door operators can use different price structures.

## Consequences

- Present the offer as **"Pay to open this Door"**, not "Buy this software",
  "Purchase the contents" or "Buy a licence".
- Show the room/admission scope, price, limitations, provenance and any
  material-specific rights before the purchase; don't imply a permanent
  entitlement to a room or future service without expressly promising one.
- Design admission as a bounded transaction. It should not require an
  enduring Inky Tech customer account or permanent central authority where
  a more independent mechanism is practical.
- Publishing or copying a room's table is governed by its actual rights and
  rules, not by the admission fee. The ecosystem may offer the same
  information elsewhere, including free of charge.
- Enable third parties to offer Doors and support without Inky Tech's
  continuing involvement or permission, to the extent permitted by the
  published technical interfaces and applicable content rights.
- Avoid staffing or building infrastructure simply to support a permanently
  dependent customer base. Do not treat that aspiration as permission to
  abandon mandatory commitments or represent unfinished capabilities as
  working.
- Relevant measures include admission completion, clarity of terms,
  independence from the original operator, portability and third-party
  interoperability. These do not require growth in staff or recurring revenue.

## Open decisions and review

Before accepting payment, separately determine: the specific Door or room
covered; admission duration and conditions; ticket delivery and revocation;
refund and consumer disclosures; handling of payment information; the precise
status and provenance of table contents; any rights and licences applicable
to those contents; accessibility; and whether the company may charge for
other separately described services.

This ADR records **product and architectural direction**, not an immediate
public launch, licence change, payment integration, disclosure of private
memory or deployment of a network-accessible Door.

## Sovereignty acceptance test — both directions

1. **Every customer unnecessary to us:** Once the specified Door has been
   opened as promised, can the customer leave without generating an
   undisclosed future labour or revenue requirement for Inky Tech?
2. **Ourselves unnecessary to every customer:** Once admitted, can the
   participant exercise their own legitimate rights, retain their own
   memories, and find equivalent information and competing services without
   dependence on Inky Tech remaining available?
3. **No exclusivity required:** Can another operator offer equivalent
   information, including without charge where permitted, without breaking
   the ticket model's basic commercial assumptions?

These are **product acceptance criteria**, not claims about what evolution
favours or how intellectual-property law ought to be organised. Existing
rights and obligations must be assessed on their own terms. Any broader
political programme belongs outside this ADR.
