# Reboot and dependency recovery — test checklist

Status: **draft, not yet run.** Operator: Joe (needs sudo on Loch and SpionKopje).
Run it at a quiet time, never during a meeting, and not on the same day as a
certificate swap. Each test should take a few minutes.

For every test, record: date, machine, what was done, what was seen, pass or fail.

## Baseline (before each test)

On Loch:

    systemctl is-enabled cobble-room cobble-door
    systemctl is-active  cobble-room cobble-door
    ss -ltnp | grep -E ':(8891|8892|9443)\b'

On SpionKopje:

    systemctl is-enabled puck-relay
    systemctl is-active  puck-relay
    ss -ltnp | grep -E ':8892\b'

Then one authorised meeting read by Puck. Expect all units `enabled` and `active`.

## Crash versus deliberate stop

`Restart=on-failure` restarts a unit only after an *abnormal* exit. Plain
`systemctl kill UNIT` sends SIGTERM, which a `Type=simple` Python service
normally treats as a clean stop, so systemd does **not** restart it. That
would test nothing. Tests 1–3 therefore kill the main process with SIGKILL,
which systemd counts as a failure. `systemctl restart` and `stop`/`start` are
deliberate operations, not crash recovery, and are not tests here.

Before and after each of tests 1–3, record the restart counter:

    systemctl show -p NRestarts -p ActiveState -p SubState UNIT

A crash recovery shows `NRestarts` incremented by one and the unit `active (running)` again.

Run tests 1–3 only in a maintenance window Joe has approved, with no meeting
in progress.

## Tests

Each test's result stays **unrun** until it is recorded here.

1. **Room process crashes.** On Loch:
   `sudo systemctl kill --kill-whom=main --signal=SIGKILL cobble-room`.
   Expect `cobble-room` back within about 5 s, with `NRestarts` incremented.
   **Dependency recovery is the open question.** `cobble-door` has
   `Requires=` and `After=cobble-room`, but that is not a promise that the
   door is restarted, or even keeps working, after the room recovers. Record:
   is `cobble-door` still active? Did its `NRestarts` change? Does a Puck read
   through the Door succeed **without** touching the door? If it doesn't,
   note it in the backlog; a candidate fix (`PartOf=cobble-room.service` on the
   door, which propagates restarts) is a proposal for review, not part of this test.
   Result: unrun.

2. **Door process crashes.** On Loch:
   `sudo systemctl kill --kill-whom=main --signal=SIGKILL cobble-door`.
   Expect it back within about 5 s with `NRestarts` incremented, and
   `cobble-room` untouched (its `NRestarts` unchanged; the operator console in
   Joe's browser keeps working throughout). Puck read succeeds. Result: unrun.

3. **Relay process crashes.** On SpionKopje:
   `sudo systemctl kill --kill-whom=main --signal=SIGKILL puck-relay`.
   Expect it back within about 5 s with `NRestarts` incremented. Puck read
   succeeds. Result: unrun.

4. **Loch reboots.** `sudo reboot` on Loch. After it is back:
   baseline passes with no manual step. Joe's SSH forward will
   have dropped; reconnect it. Record how long the relay on SpionKopje
   took to start working again, and whether it needed a restart. Result: unrun.

5. **SpionKopje reboots.** `sudo reboot` on SpionKopje. After it is
   back: baseline passes with no manual step. Result: unrun.

6. **Loch unreachable while SpionKopje boots.** Stop `cobble-door` on
   Loch (a deliberate stop, for setting up the condition), reboot SpionKopje,
   confirm `puck-relay` starts anyway (it should only need Loch when a request
   arrives), then start `cobble-door` again and confirm Puck read succeeds
   without touching SpionKopje. Result: unrun.

7. **Crash loop guard.** Not to be forced on the live pilot. Note instead
   what `journalctl -u UNIT` shows if a unit hits systemd's start limit, and
   how to clear it: `sudo systemctl reset-failed UNIT && sudo systemctl start UNIT`.

## What a pass means

All seven recorded, and tests 1–6 recover with **no manual step other
than Joe's own SSH forward**. Anything that needed a hand goes into the
packaging backlog in `deploy/pilot/README.md`.

## Out of scope

McKay sleep and Wi-Fi drops. Those affect only Joe's SSH forward to the
operator console, not the room or Puck's seat.
