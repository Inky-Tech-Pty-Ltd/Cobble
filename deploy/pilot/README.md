# Internet Door pilot — service templates

Status: **templates, not an installer.** Nothing here is installed,
enabled or started by this branch.

Puck installed three systemd services by hand on 8 Dec 2026 so the pilot
room survives terminal sessions. These files capture that arrangement so
it can be reviewed, repeated and eventually packaged. The door and relay units'
`ExecStart` lines were checked against the live machines on 8 Dec.
**`cobble-room.service` is an unverified example**, reconstructed from Puck's
written handover; nobody has compared it with the live unit, and the
restricted seats can't. Treat it as illustration until an operator has run
`systemctl cat cobble-room` and reconciled it. Before anyone relies on them, diff each one against the live unit:

    systemctl cat cobble-room cobble-door      # Loch
    systemctl cat puck-relay                   # SpionKopje
    sudo cat /etc/cobble/*.env                 # paths only, no secrets expected

and correct whichever side is wrong.

## The three services

| Unit | Machine | Runs as | Listens | Talks to |
|---|---|---|---|---|
| `cobble-room` | Loch | `cobbler` | 127.0.0.1:8891 (operator), 127.0.0.1:8892 (guest) | its store |
| `cobble-door` | Loch | `cobbler` | Loch:9443 (mTLS, pinned, source-IP firewalled) | 127.0.0.1:8892 |
| `puck-relay` | SpionKopje | `puck` | 127.0.0.1:8892 | Loch:9443 |

McKay runs no service. The convenor's browser reaches the operator
console through an SSH local forward to Loch:8891. That port is never
exposed.

`cobble-door` has `Requires=` and `After=cobble-room`: a deliberate stop of the
room stops the door, and the door starts after the room. That is **not** a
promise that the door is restarted, or keeps working, after systemd recovers a
crashed room. Test 1 of the reboot checklist exists to find out.

## Files

- `cobble-room.service`, `cobble-door.service`, `puck-relay.service` are the unit
  templates. Replace `@CHECKOUT@` (and `@USER@` for the relay).
- `room.env.example`, `door.env.example`, `puck-relay.env.example` go to
  `/etc/cobble/*.env`. They hold **paths and ports only**. Key material and room
  bearers never go in these files, in Git, in chat or in logs.

## Day-to-day

    systemctl status UNIT
    journalctl -u UNIT -n 50 --no-pager
    ss -ltnp | grep -E ':(8891|8892|9443)\b'

The real health check is an authorised meeting read through a seat. A
listening socket isn't enough on its own.

## Known gaps (packaging backlog)

1. **Certificates expire by design.** Renewal is a coordinated swap on both
   machines; see `docs/packaging/loch-certificate-renewal.md`. Renewed on
   8 Dec; both now expire **21 Dec 23:44 UTC**. A renewal command would
   replace the copy-and-paste steps.
2. **Reboot and dependency recovery are untested.** See
   `docs/packaging/reboot-recovery-checklist.md`.
3. **Paths and names are pilot-specific** (`cobbler`, `puck`,
   `cobble-internet-pilot-data`, `Cobble-kolkata-1`). A portable install
   needs these as parameters, plus a refusal to reuse an existing store.
4. **Safe shutdown and revocation** (withdraw delegations, revoke
   invitations, stop the door, remove the firewall rule) is a manual
   sequence that should become one documented command.
5. **Hardening** stays light because the store and keys live in home
   directories (`ProtectHome` would break them). Moving state to
   `/var/lib/cobble` and keys to `/etc/cobble/private` would allow the stricter
   profile used by `deploy/puck-dispatch.service`.
6. **Room invitations** expire independently of certificates, each with its
   own per-room, per-seat `expires_utc`. Renewing them is a Cobble operation.

Only after these comes the portable installer for "rung 1" onboarding (a
human guest joining from a browser).
