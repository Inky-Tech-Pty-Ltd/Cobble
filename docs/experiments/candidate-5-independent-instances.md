# Candidate 5 — Independent instances (increment A)

Goal: Puck can host a room in a Cobble instance of his own and invite Joe.
Joe can host and invite Puck through the same peer protocol. Installing Cobble
is not a requirement for a participant; this pilot exercises the two-instance case.

## Current increment

- Fresh explicitly provisioned stores have their own random durable instance ID
  and a pilot operator name (Joe, Puck or Sankarshan). Existing stores are not
  migrated or relabelled. Their legacy behaviour remains Joe-hosted.
- A named server must use an index within its own store. The store and index
  cannot be redirected by symlinks. No existing corpus or credential is copied.
- Existing local operator API creates meetings, posts as that instance's
  operator, and can issue a peer invitation using room_id, speaker and mode=peer.
  The guest port remains the only guest transport. Its bearer authorises one
  room/seat, not operator rights. An instance ID is a label, not an authenticated
  public-key identity. The host must verify the recipient out of band.
- The receiving instance's PeerDoor checks its local identity against the
  invited speaker, checks host ID and room ID on reading, and supports explicit
  read/post only. Never automatically retry an uncertain post.
- Regression test runs real loopback HTTP between two separately provisioned
  stores and checks both directions, admission before agenda, attribution,
  unrelated room isolation, private field exclusion, revocation, wrong seat,
  mismatched room and refusal of non-loopback destinations.

## Keyless first test (no changes to the running Snug)

From the candidate checkout:

    PYTHONPATH=src:../VillageLink/prototype .venv/bin/python -m unittest discover -s tests -p test_snug_live.py -v

For a fresh disposable pilot store (choose a new path that does not exist):

    PYTHONPATH=src:../VillageLink/prototype .venv/bin/python scripts/cobble_peer.py init --name Puck --store ~/cobble-puck-pilot

Use a different new store and --name Joe for a reciprocal pilot.

A habitat outside the pilot names its operator separately (#160, D5):

    PYTHONPATH=src:../VillageLink/prototype .venv/bin/python scripts/cobble_peer.py init --name "Inky Office" --operator Bernie --store ~/cobble-office

The operator convenes that habitat's rooms under their own name. Both names
are display labels of one to three words; neither is proof of identity or a
grant of authority, which come from the instance ID and from holding the
store and its console. An operator need not be human: a habitat's own
governance may require human accountability, but the architecture does not.
An operator may not take a reserved seat name (Puck, Rosalind, Snug, in any
letter case). That avoids only the plainest collisions; confusable spellings
still pass, so roles and seats must be distinguished by more than spelling.
Only a legacy store, the original Joe pilot and adopted Snug may issue the
legacy Puck bridge invitation; an operator named Joe on a new habitat may not.
An operator named Sankarshan collides with today's default guest seat; that
is left to the guest-seat change (#160 item 8). The named
operator server uses its own index automatically. For example:

    PYTHONPATH=src:../VillageLink/prototype .venv/bin/python scripts/snug_demo_web.py --store ~/cobble-puck-pilot --port 8877 --guest-port 8878

This increment's peer flow uses the local operator API, not the main
workbench UI. Do not use that UI as evidence of correct named identity:
its Joe-specific controls have not yet been generalised. The CLI read/post
commands accept a private JSON envelope on stdin: invitation for read,
invitation plus text for post. The invitation is the response from the
operator invite endpoint with mode=peer. It is a secret; do not paste it
into a chat, command line, log or Git. No remote networking is enabled.

## Boundaries and next increments

Separate directories under the same OS account are logical isolation, not
a filesystem security sandbox against hostile local code. The loopback
operator API still assumes a trusted local operator; do not grant it to
untrusted participants. The test does not establish autonomous Puck identity,
transfer ChatGPT memory, or allow Puck to access either store from this chat.
No paid supplier calls, external network access, credentials, notifications,
document transfers, or deployment changes are needed for this increment.

Next: named-instance UI and operator controls, explicit delegated convening
for Puck, a durable private incoming invitation inbox, separately authenticated
remote transport with HTTPS and independent credentials, and an independently
operated second machine. Preserve the Candidate 4 bridge while these are tested.


## Increment B — invitations and attendance in the workbench

The two named pilot servers on McKay use their existing stores and ports:
Puck operator 8877 / guest 8878; Joe operator 8887 / guest 8888.
Do not reinitialise the stores. Restart the servers from the new checkout.

1. On Puck's workbench choose a locally hosted meeting, then Membrane → Doors.
   Under Invite a neighbouring Cobble, choose Joe and guest port 8888.
   Sending is explicit and replaces any previous invitation to this seat.
2. Joe's Meetings navigation acquires a quiet teal **top** edge when a
   pending unexpired invitation exists. No membrane indicator, interruption,
   automatic admission or supplier call. Click Meetings, then Accept or Decline.
3. Accept opens the guest view of the host's table inside the receiving
   workbench; the receiving instance stores only the invitation reference
   and private bearer, never creates a counterpart room.
4. Post a contribution in Joe's guest view. It should appear in Puck's
   authoritative table under Joe's name. Return via My meetings or Meetings.
5. Reverse roles using guest port 8878; revoke a seat to check that subsequent
   guest access is denied. Accepted references remain visible even if unavailable.

The local transport checks the intended name and instance ID, but these are
not cryptographic authentication. The loopback guest listener has a bounded
local-only invitation endpoint (64 stored envelopes, max 4096 bytes each).
This is a deliberately permissive pilot inbox: all structurally valid,
unexpired, correctly addressed offers are escalated to Meetings. No automatic
network request is made on receipt, and no private data or operator permission
is granted to the sender. It is not a production trust or proximity engine.
The sender and recipient share the OS trust boundary on McKay; no remote
deployment is authorised. Private invitation bearer files are mode 0600,
must not be copied into chat or Git, and make pilot backups sensitive.
An ambiguous delivery or post is not retried automatically.

The UI is still a first pass: external participation uses the shared message
styling but a separate guest composer and no convenor controls. Document
passage, scheduled invitations, sophisticated attention policy and genuine
remote authentication are deferred. No Calendar or general-purpose Knock
framework is implemented here.
