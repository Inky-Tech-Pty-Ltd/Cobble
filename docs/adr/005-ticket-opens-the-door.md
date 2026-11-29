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

The usual software business treats code, content, a licence or ongoing service
as the product. Customers are then encouraged to depend on the vendor for
continued access, permission, maintenance or support. That dependency is at
odds with Cobble's purpose and can cause the vendor's organisation to grow
merely to sustain its obligations to existing customers.

The intended Cobble Prototype transaction is different. Someone may pay a
small amount because entering a particular room through its Door is the
**easiest and, ideally, most trusted** way to encounter what is on its table.
That does not mean the information has been made scarce, is exclusively owned
by the Door operator, or could not be obtained elsewhere for free.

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
2. **Convenience and trust, not scarcity.** A person pays for the easy,
   well-presented and reputationally credible route through a Door. The
   commercial model does not require exclusive possession of the information
   on the table. The intention is that substantially the same information
   can be obtained elsewhere without paying Inky Tech; do not impose
   artificial scarcity to make the ticket seem valuable. If particular
   material cannot be obtained or used freely, disclose that limitation.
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
5. **A market in Doors and services.** Inky Tech need not be the unique or
   enduring gatekeeper. Other parties may convene rooms, open Doors, offer
   the same or improved information at no charge, or sell independent
   support, installation, security, hosting, Chairs, specialist rooms and
   integrations. Inky Tech does not undertake to be their support supplier.
6. **Reputation matters.** People may prefer Inky Tech's Door because it is
   trustworthy, intelligible, convenient or well curated. Trust must be
   earned with accurate disclosure, credible provenance, reliable
   admission and honest representation of what is on the table—not a claim
   that the information is unavailable anywhere else.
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
- **Paywall otherwise freely available information:** rejected. Scarcity of
  information is not the source of the ticket's value.
- **Sell ongoing subscription/support:** rejected as the default company
  obligation. Support can be a competitive service supplied by others.
- **Make all Doors free:** legitimate for other participants and rooms, but
  not required by sovereignty. A small admission charge can pay for
  convenience, curation and reputation without enclosing the commons.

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
- Success can be measured by a flourishing population of independent
  instances, rooms and suppliers, rather than headcount, capital raised,
  recurring revenue or exclusive possession of information.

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
3. **No enclosing the table:** Could another honest operator offer the same
   information freely, subject to its actual rights, without defeating
   Cobble's business model?

If not, the Door has begun to turn into a monopoly over the table. That is
the dependency this decision is intended to prevent.
