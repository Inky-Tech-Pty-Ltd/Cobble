# Renewing the Internet Door certificates (Loch ↔ SpionKopje)

Status: **draft runbook for Joe's approval.** Nothing here has been run.
Owner: Rosalind (packaging). Reviewer: Puck. Operator: Joe.

## Why this is urgent

The Internet Door pilot uses short-lived self-signed certificates
(`openssl req -x509 -days 7`, see `docs/internet-door-pilot.md`).

| Certificate | Lives on | Trusted (pinned) by | Expires |
|---|---|---|---|
| Loch host cert (`host.pem`) | Loch, `cobble-door.service` | SpionKopje, `puck-relay.service` | **10 Dec 2026** |
| Puck's guest cert (`guest.pem`) | SpionKopje, `puck-relay.service` | Loch, `cobble-door.service` | 14 Dec 2026 |

`cobble.internet_door` checks the peer certificate's chain with OpenSSL
(`CERT_REQUIRED`) *and* pins its SHA-256 fingerprint. An expired
certificate therefore fails the handshake, even though the pin still
matches.

**What breaks when the host cert expires:** Puck's relay refuses Loch, so
Puck loses the room.
**What keeps working:** Joe's browser (SSH local forward to Loch:8891) and
Rosalind's seat (local to Loch). Neither uses the Door's TLS.

Because each side pins the other's exact certificate, a renewal is always
a **coordinated swap on both machines**. Puck is offline from the room
between the two restarts, which should take a minute or two.

## Decisions for Joe (before anything runs)

1. **Renew both certificates in one swap?** Recommended. It means one
   interruption instead of two, and it takes the 14 Dec guest expiry off
   the list.
2. **Lifetime.** Recommended `-days 14`, which runs to about 23 Dec, past
   the CAITG meeting on 15 Dec and the university break on 18 Dec. Shorter is
   safer; longer means fewer swaps. Your call.
3. **When.** Pick a quiet moment, not during a meeting. Wednesday 9 Dec
   (morning, or after the 1pm Sankarshan call) leaves a day's margin.

Room invitations also expire on 14 Dec. That is a separate Cobble
operation, not a certificate. It is noted here so it isn't forgotten.

## 0. Look before touching anything

On **Loch** (as `cobbler`):

    cd ~/.config/cobble-internet-pilot
    ls -l
    for f in host.pem guest.pem; do
      echo "== $f"
      openssl x509 -in "$f" -noout -subject -enddate -fingerprint -sha256 -ext subjectAltName
    done
    sudo cat /etc/cobble/door.env

On **SpionKopje** (as `puck`):

    cd ~/.config/cobble-internet-door
    ls -l
    for f in *.pem; do
      echo "== $f"
      openssl x509 -in "$f" -noout -subject -enddate -fingerprint -sha256
    done
    sudo cat /etc/cobble/puck-relay.env

Check that:

- each `.env` file holds **paths only** (no key material). If one doesn't, stop.
- Loch's `host.pem` fingerprint equals the copy SpionKopje's relay pins, and
  SpionKopje's `guest.pem` fingerprint equals the copy Loch's door pins.
- you note the `subjectAltName` of `host.pem` (for example `IP Address:…`).
  The new cert must carry the same SAN, or the relay's hostname check fails.

## 1. Make the new certificates alongside the old ones

Never overwrite the old files. They are the rollback.

On **Loch**:

    cd ~/.config/cobble-internet-pilot
    umask 077
    NEW=host-$(date +%Y%m%d)
    test ! -e "$NEW.key" && test ! -e "$NEW.pem" || { echo "exists, stop"; exit 1; }
    openssl req -x509 -newkey rsa:2048 -nodes -days 14 \
      -subj /CN=cobble-pilot-host -addext subjectAltName=IP:LOCH_IP \
      -keyout "$NEW.key" -out "$NEW.pem"
    chmod 600 "$NEW.key"
    openssl x509 -in "$NEW.pem" -noout -enddate -fingerprint -sha256

Replace `LOCH_IP` with the exact SAN from step 0.

If renewing the guest cert too, on **SpionKopje**:

    cd ~/.config/cobble-internet-door
    umask 077
    NEW=guest-$(date +%Y%m%d)
    test ! -e "$NEW.key" && test ! -e "$NEW.pem" || { echo "exists, stop"; exit 1; }
    openssl req -x509 -newkey rsa:2048 -nodes -days 14 \
      -subj /CN=cobble-pilot-guest \
      -keyout "$NEW.key" -out "$NEW.pem"
    chmod 600 "$NEW.key"
    openssl x509 -in "$NEW.pem" -noout -enddate -fingerprint -sha256

## 2. Exchange the public certificates only

Copy **only the `.pem` files** across the existing verified SSH admin
connection (`scp`, no agent forwarding, no host-key bypass). Private keys
never leave their machine, never go into chat, Git, screenshots or shell
history.

- the new `host-YYYYMMDD.pem` from Loch goes into SpionKopje's private directory
- the new `guest-YYYYMMDD.pem` from SpionKopje (if made) goes into Loch's private directory

Run `openssl x509 -noout -fingerprint -sha256 -in …` on **both ends** of
each copy and confirm they match before going further.

## 3. Point the services at the new files

Edit the path lines only, keeping a backup of each env file:

On **Loch**: `sudo cp /etc/cobble/door.env /etc/cobble/door.env.bak-$(date +%Y%m%d)`,
then in `/etc/cobble/door.env` change:

- the gateway certificate path → `host-YYYYMMDD.pem`
- the gateway key path → `host-YYYYMMDD.key`
- (if the guest cert was renewed) the peer certificate path → `guest-YYYYMMDD.pem`

On **SpionKopje**: back up `/etc/cobble/puck-relay.env` the same way, then change:

- the peer (server) certificate path → `host-YYYYMMDD.pem`
- (if renewed) the relay certificate and key paths → `guest-YYYYMMDD.pem` / `.key`

## 4. Swap

Do the two restarts back to back:

    # Loch
    sudo systemctl restart cobble-door.service
    # SpionKopje
    sudo systemctl restart puck-relay.service

Restarting `cobble-door` does not restart `cobble-room`, so the meeting
host and its store are untouched.

## 5. Verify

On each machine:

    systemctl status cobble-door.service     # Loch
    systemctl status puck-relay.service      # SpionKopje
    journalctl -u cobble-door.service -n 30 --no-pager
    journalctl -u puck-relay.service  -n 30 --no-pager
    ss -ltnp | grep -E ':(9443|8892)\b'

Handshake check from **SpionKopje**, without touching the room API:

    openssl s_client -connect LOCH_IP:9443 \
      -cert ~/.config/cobble-internet-door/GUEST_CERT.pem \
      -key  ~/.config/cobble-internet-door/GUEST_KEY.key \
      </dev/null 2>/dev/null | openssl x509 -noout -enddate -fingerprint -sha256

It should print the **new** host fingerprint and the new end date.

Finally, Puck performs one authorised meeting read through his seat. That
read is the real acceptance test.

## Rollback

If anything fails: restore the `.env.bak-…` files on both machines and
restart both services. That works until the old certificates expire. Old
keys and certs stay in place until Joe decides to retire them. Nothing in
this runbook deletes anything.

## Not changed by this runbook

- the firewall rule, port 9443, the source-IP restriction
- the room store, the operator port (8891) and its SSH forward
- invitations and room bearers (those expire on 14 Dec, separately)

## Afterwards

Record in the handover issue: the date of the swap, the new fingerprints
(fingerprints are public, keys are not), the new expiry, and who ran it.
Longer term, packaging should replace this hand swap with a renewal
command that makes the new pair, prints fingerprints and stages the env
change. See `deploy/pilot/README.md`.
