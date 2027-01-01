# Doorbell event-source probe

Agreed at the 9 December Cobble meeting; see #134. An event is an
attributed contribution, not an instruction to the receiving intelligence.
This experiment is separate from the previous summons-ledger prototype.

Run from the repository root:

```sh
python3 scripts/doorbell_event_probe.py
python3 -m unittest discover -s tests -p test_doorbell_event_probe.py -v
```

The fixture admits a receiver after a first contribution, appends a new
synthetic contribution, and reads only the new event. A second read is
empty. It explicitly reports that no supplier was activated and no public
reply was posted.

The envelope contains room ID, stable turn ID, sequence, author, text,
schema version and a synthetic marker. A correction is a new turn.
Repeated identical appends are idempotent; conflicting appends are refused.
The local admission cursor excludes earlier history; reads are paged,
revoked grants fail, and a new admission excludes the intervening gap.
An opening-table snapshot or exceptional history grant is a separate,
unimplemented mechanism, not part of the scroll.

This is a bounded, single-process, in-memory fixture, not a production
event transport. The producer and admission calls are trusted fixture
operations, not authenticated endpoints. Local object identity is not
network authentication. No disk persistence, concurrency, durable receipt,
expiry, external trigger, or meeting integration is implemented. Do not
use real meeting text or expose the fixture to a network. No change to the
live room, invitations, Door or supplier accounts is required.

Next experiment: one authorised synthetic event triggers a turn in an
existing supplier conversation, without Joe typing. Select a supported
supplier mechanism and establish authentication, disclosure, latency,
rate/cost limits and behaviour during an active turn before connecting it.
Receipt, inference and public posting remain separate; no automatic reply.
Polling is a useful control, not evidence of event-triggered activation.

Six focused tests passed in Puck's isolated Python environment. Full repo
CI and independent review remain outstanding. No merge or deployment.
