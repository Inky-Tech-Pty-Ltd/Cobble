# ADR-005: Sell Cobble Prototype as a sovereign artefact, not a supported service

**Date:** 30 November 2026  
**Status:** Accepted (product direction; commercial terms and name remain subject to validation)  
**Project:** Cobble  
**Related:** [ADR-003](003-separate-corpus-sovereignty-from-village-link-research.md), [ADR-004](004-cobble-as-intelligence-supplier.md)

> **Sovereignty: How do we make every customer unnecessary to us, and ourselves unnecessary to them?**

This is the governing question for the product, the company and the ecology.

## Context

Cobble's purpose is to make memory and the intelligence that works with it
sovereign to the entity that uses them. An entity should be able to retain its
corpus, change intelligence suppliers, participate in other rooms, and reproduce
or modify rooms without relying on Inky Tech as a permanent intermediary.

The conventional software business model can defeat this purpose. A vendor
may sell an inexpensive entry point while making customers dependent on its
hosting, updates, support organisation or continuing existence. Growing that
organisation creates pressure to earn recurring revenue to sustain it, whether
or not doing so benefits the customers or the ecology.

Cobble instead envisages a population of independently governed instances,
rooms, Chairs, tools and suppliers. Their users may develop, maintain, support,
trade, copy or replace them. Inky Tech need not own, operate or employ this
ecology.

The working product name is **Cobble Prototype**. The name is deliberate:
the purchased artefact is an inspectable, usable embodiment of an evolving
idea, not a promise that a vendor will eventually deliver a finished system.

## Decision

**Offer Cobble Prototype as a one-off purchase of a usable artefact, without
promising ongoing support or a continuing service from Inky Tech. Design the
artefact so that the purchaser can remain sovereign if Inky Tech stops
participating.**

Both halves of the sovereignty question matter: customers must not become
obligations that require Inky Tech to grow merely to sustain them; and
customers must not depend on Inky Tech's continued operation, permission or
attention to use what they have bought. Neither half licenses misleading
claims, avoids mandatory legal duties or cancels rights expressly sold.

In particular:

1. **An artefact, not a service relationship.** The purchaser receives the
   capability, materials and rights expressly described at the time of sale.
   Purchase does not itself create an entitlement to personal assistance,
   customisation, future versions, feature development, hosted operation or
   ongoing access to the founder or Inky Tech staff.
2. **Explicitly no support promise.** State prominently, *before* purchase,
   that Inky Tech does not undertake to provide ongoing technical support.
   Do not imply a response-time commitment, maintenance programme, upgrade
   path or guaranteed future availability where none exists. A purchaser
   may elect to seek help elsewhere or operate without help.
3. **Sovereignty must be technically real.** Core memory and records are held
   under the owner's control; meaningful export, backup, restore and
   supplier-replacement paths must be possible. Ordinary use should not
   depend on a continuing Inky Tech account, proprietary hosted control
   plane or vendor permission. The limits of that independence must be
   disclosed accurately, including optional third-party intelligence
   services and their separate fees and terms.
4. **Markets for support, not a support monopoly.** Independent parties may
   provide installation, training, maintenance, security assessment, hosting,
   specialist rooms, Chairs and integrations, for positive, zero or negative
   prices where appropriate. Inky Tech is not obliged to be a supplier in
   those markets. Avoid artificial architectural barriers that reserve such
   activities to Inky Tech.
5. **Reputation remains consequential.** The absence of a support undertaking
   is not indifference to quality. Publish accurate limitations, provenance,
   compatibility and evidence of what works. Inky Tech and other suppliers
   remain answerable in reputation for what they choose to offer and do.
6. **No immunity from obligations.** Describing an artefact as a prototype,
   or saying that support is not included, does not override applicable
   consumer guarantees, mandatory remedies, privacy/security obligations,
   intellectual-property rights or representations actually made. Sale
   terms, licensing and legal notices require separate review.
7. **The ecology may outgrow its originator.** A successful outcome need not
   be a large Inky Tech staff or recurring-revenue organisation. The
   architecture should permit the founder and company to withdraw without
   disabling purchased instances or extinguishing the independent market
   around them.

The suggested **ten-dollar** admission price is an illustration of the
intended low-friction, one-off transaction, **not** a ratified price,
currency, commercial model for all editions, or sales forecast. Likewise,
*Cobble Prototype* is the **working product name**, not yet a final legal,
brand or packaging decision. This ADR does **not** automatically grant
unrestricted redistribution or establish an open-source licence; the actual
rights supplied with the artefact must be specified before sale.

## Alternatives considered

- **Conventional SaaS subscription:** simplifies hosted maintenance and
  recurring income, but makes the vendor's continuing operation a dependency
  and risks subordinating sovereignty to retention economics.
- **A supported perpetual licence:** offers a familiar sale, but can create
  a large, indefinite labour obligation that the founder does not want to
  supply.
- **A free prototype with optional donations:** may aid diffusion, but is
  not required by self-sovereignty; a modest purchase price can still be
  compatible with an independent ecosystem.
- **An entirely unsupported release without disclosure or engineering for
  independence:** rejected. Absence of support is credible only if purchasers
  can understand the limits and retain meaningful control of what they buy.

## Consequences

- Product language must distinguish **what the purchaser gets today** from
  demonstrations, research directions and speculative future capabilities.
- Distribution, packaging, licensing, local installation, backup/restore,
  upgrade and interoperability mechanisms should be evaluated against
  independence from Inky Tech. These are design criteria, not claims that
  every mechanism is already implemented.
- Documentation should enable self-service use without implying a personal
  support channel. Third parties must be able to build their own assistance
  and replacement offerings, subject to clearly published rights.
- Security and disclosure quality remain important even if Inky Tech does not
  promise updates. Known limitations should be represented honestly rather
  than hidden under the word *prototype*.
- Avoid building obligatory company-operated infrastructure, staff or
  recurring customer obligations merely to conform to standard startup
  practice. The project may still purchase services or employ people where
  a concrete need justifies doing so.
- Economic success may be measured by the independent population of Cobble
  instances, rooms and related suppliers, not merely company headcount,
  capital raised or recurring revenue.

## Open decisions and review

Before an actual sale, separately settle the product licence and permissible
copying/modification/redistribution; minimum deliverable and platform
requirements; purchase and payment mechanism; jurisdiction-specific consumer
disclosures and remedies; third-party costs; trademark/brand presentation;
and whether any **optional, separately contracted** support is ever offered
by Inky Tech.

The absence of a default support promise and the design goal of surviving
the vendor's disappearance are accepted directions now. This ADR authorises
**no immediate pricing change, public release, licence change or new hosted
service**.

**Acceptance test — both directions:**

1. **Customers unnecessary to Inky Tech:** If a purchaser makes no further
   contact, pays nothing more and asks for no attention, can Inky Tech still
   fulfil the sale as represented, without an unadvertised ongoing duty or a
   business model predicated on extracting more revenue from that purchaser?
2. **Inky Tech unnecessary to customers:** If Inky Tech ceases operation, can
   the purchaser still use, preserve, inspect, move and develop their purchased
   Cobble within its published capabilities, and can independent suppliers
   assist without requiring Inky Tech's permission?

If either test fails, identify the dependency rather than advertising
sovereignty as already achieved.
