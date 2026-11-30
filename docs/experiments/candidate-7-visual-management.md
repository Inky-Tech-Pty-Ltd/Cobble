# Candidate 7 — visual management and meeting filing

**Review candidate only.** No change to `main`, the Cobble stores, live provider configuration, meeting permissions or remote Doors.

## Navigation and visual language

- **Left:** Villages, Cobble Markets, Intelligences, Meetings, Senses, Membrane, Furniture, My meetings and Memories. Villages offers the agreed proposed types; no deployed Village is implied. Cobble Markets puts **Offers** above **Wishlist** while retaining the earlier three private editable noticeboard outlines.
- **Right:** a collapsible participation rail. The convenor sits at the top; observed human contributors stack downward; AI cards stack upward from the bottom, retaining supplier precedence reordering, costs and floor selection. Each group scrolls independently.
- **Dangerous editor weight:** the instance Membrane carries an active left border when viewing its own Doors or Windows; only the selected meeting's Door edge carries it when viewing that meeting's Doors. Merely existing does not confer permanent edit weight. Opening the Standing Orders editor gives its dialog the border. Room-voice publication and speaking-floor weight are separate semantics and remain unchanged.
- **My meetings → Memories:** drag a meeting row onto Memories to file it in a locally persistent browser navigation shelf. Open it from Memories or restore it to My meetings. The original meeting ID, append-only contributions, Doors and costs are untouched.

## Deliberate limitations

- Filing uses the browser's localStorage, **not** the server's memory graph. It does not replicate to another browser/device; clearing browser data removes the filing preference, not the meeting.
- Villages are **proposed menu categories**, not functioning remote communities. Cobble Markets is the same existing local noticeboard, relabelled and regrouped; mock paid admission remains in separate Candidate 6.
- Human seats are inferred from recorded human-speaker turns; they are not an admission registry.
- No additional external calls, supplier routing rules, permissions or storage APIs were added.

## Validation

- Inline JavaScript syntax and static structural checks were performed before the branch was opened for review.
- Run `python3 -m unittest tests.test_candidate_7_visual_management tests.test_cobble_workbench` in the repository, then verify in a local browser on a disposable/test instance.
- Visually inspect the right rail, varying window heights, the edited Membrane/meeting Door weight, and drag-to-file/reopen/restore. Supplier calls remain behind their existing exact-context approval.
