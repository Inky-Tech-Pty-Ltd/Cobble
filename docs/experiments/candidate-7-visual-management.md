# Candidate 7 — visual management and meeting filing

**Review candidate only.** No change to `main`, the Cobble stores, live provider configuration, meeting permissions or remote Doors.

## Navigation and visual language

- **Left:** Villages, Cobbled markets, Intelligences, Meetings, Senses, Membrane, Furniture, My meetings and Memories. Open folder glyphs now signify **expanded content**, not the currently selected page. Expandable levels share the same folder grammar instead of chevrons; Membrane uses a Door glyph. Villages are proposed types only. The Cobbled markets menu puts **Offers** above **Wishlist** and shows saved Offering entries directly under Offers, without changing the three locally persisted outline records.
- **Right:** a collapsible participation rail. The convenor sits at the top; observed human contributors stack downward; AI cards stack upward from the bottom, retaining supplier precedence reordering, costs and floor selection. Each group scrolls independently.
- **Membrane and Furniture:** Membrane is now a direct **Door** to its current instance Doors. **Furniture → Windows → Current windows** shows the existing instance Window inventory, while **Templates** opens the separate reusable-window designs. No deployment or permission changes. The Membrane gains editing weight only for its Doors; a meeting gains it only while editing that meeting's Doors. Standing Orders retains edit weight only while open; speech and publication semantics remain separate.
- **My meetings → Memories:** drag a meeting row onto Memories to file it in a locally persistent browser navigation shelf. Open it from Memories or restore it to My meetings. The original meeting ID, append-only contributions, Doors and costs are untouched.

## Deliberate limitations

- Filing uses the browser's localStorage, **not** the server's memory graph. It does not replicate to another browser/device; clearing browser data removes the filing preference, not the meeting.
- Villages are **proposed menu categories**, not functioning remote communities. The Cobbled markets screen is the same existing local noticeboard, relabelled and regrouped; mock paid admission remains in separate Candidate 6.
- Human seats are inferred from recorded human-speaker turns; they are not an admission registry.
- No additional external calls, supplier routing rules, permissions or storage APIs were added.

## Validation

- Inline JavaScript syntax and static structural checks were performed before the branch was opened for review.
- Run `python3 -m unittest tests.test_candidate_7_visual_management tests.test_cobble_workbench` in the repository, then verify in a local browser on a disposable/test instance.
- Visually inspect the right rail, varying window heights, the edited Membrane/meeting Door weight, and drag-to-file/reopen/restore. Supplier calls remain behind their existing exact-context approval.

- **Navigation selection:** current meeting is marked by a tiny neutral dot and faint row tint, distinct from Door editing weight. Other meeting titles keep the same alignment. Menu headings use sentence case (e.g. *Cobbled markets*, *My meetings*).
