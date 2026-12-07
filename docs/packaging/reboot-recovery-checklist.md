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

## Tests

1. **Room process dies.** On Loch, `sudo systemctl kill cobble-room`.
   Expect `cobble-room` back within about 5 s. Check whether `cobble-door` was
   stopped and restarted with it, and record which. Puck read succeeds afterwards.

2. **Door process dies.** On Loch, `sudo systemctl kill cobble-door`.
   Expect it back within about 5 s, with `cobble-room` untouched (the operator
   console in Joe's browser keeps working throughout).

3. **Relay process dies.** On SpionKopje, `sudo systemctl kill puck-relay`.
   Expect it back within about 5 s. Puck read succeeds.

4. **Loch reboots.** `sudo reboot` on Loch. After it is back:
   baseline passes with no manual step. Joe's SSH forward from McKay will
   have dropped; reconnect it. Record how long the relay on SpionKopje
   took to start working again, and whether it needed a restart.

5. **SpionKopje reboots.** `sudo reboot` on SpionKopje. After it is
   back: baseline passes with no manual step.

6. **Loch unreachable while SpionKopje boots.** Stop `cobble-door` on
   Loch, reboot SpionKopje, confirm `puck-relay` starts anyway (it should
   only need Loch when a request arrives), then start `cobble-door` again and
   confirm Puck read succeeds without touching SpionKopje.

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
