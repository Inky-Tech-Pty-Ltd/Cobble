# Renewing the Internet Door certificates (Loch ↔ SpionKopje)

Status: **used once, 8 Dec 2026** (see the swap log at the end). Corrected after that run.
Owner: Rosalind (packaging). Reviewer: Puck. Operator: Joe.

## Why this is urgent

The Internet Door pilot uses short-lived self-signed certificates
(`openssl req -x509 -days 7`, see `docs/internet-door-pilot.md`).

| Certificate | Lives on | Trusted (pinned) by | Variable |
|---|---|---|---|
| Loch host cert | Loch, `cobble-door.service` | SpionKopje, `puck-relay.service` | Loch `HOST_CERT`/`HOST_KEY`; SpionKopje `HOST_CERT` (its pinned copy) |
| Puck's guest cert | SpionKopje, `puck-relay.service` | Loch, `cobble-door.service` | SpionKopje `GUEST_CERT`/`GUEST_KEY`; Loch `PEER_CERT` (its pinned copy) |

File names are dated (`host-YYYYMMDD.pem`, and the pinned copies carry their
own names, e.g. `spionkopje-guest-YYYYMMDD.pem` on Loch). **Always read the
active paths from the env files**; never assume a file name. Current expiry:
see the latest entry in the swap log at the end. (Historical: the original
pilot certificates expired on 10 Dec and 14 Dec 2026.)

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

*As put to Joe before the 8 Dec swap; dates in this section are historical.*

1. **Renew both certificates in one swap?** Recommended. It means one
   interruption instead of two, and it takes the 14 Dec guest expiry off
   the list.
2. **Lifetime.** Recommended `-days 14`, which runs to about 23 Dec, past
   the CAITG meeting on 15 Dec and the university break on 18 Dec. Shorter is
   safer; longer means fewer swaps. Your call.
3. **When.** Pick a quiet moment, not during a meeting. Wednesday 9 Dec
   (morning, or after the 1pm Sankarshan call) leaves a day's margin.

Room invitations expire too, separately from certificates: each invitation
has its own `expires_utc`, per room and per seat (check the seat's
`meeting_list`). That is a separate Cobble operation, noted here so it isn't
forgotten.

## 0. Look before touching anything

Read the **active** paths from the env files, then inspect exactly those files.
The helper below parses each named line as a literal absolute path (it never
executes env-file text), captures every `openssl` result with its exit status,
refuses empty output, and prints `STOP:` on any failure. Nothing it prints is
secret: `openssl pkey -pubout` emits only the public half, which is compared
with the certificate's public key.

Paste this once into the shell on each machine. It only defines functions,
and it never runs `exit`, which would log you out:

    cobble_path() {   # cobble_path ENVFILE NAME -> literal absolute path, or nothing
      sudo sed -n "s#^$2=\(/[A-Za-z0-9._/-]*\)\$#\1#p" "$1" | head -n 1
    }
    cobble_cert() {   # cobble_cert RUNAS PEMFILE
      local out
      if out=$(sudo -u "$1" openssl x509 -in "$2" -noout -subject -startdate -enddate \
                 -fingerprint -sha256 -ext subjectAltName 2>&1) && [ -n "$out" ]; then
        printf '== %s\n%s\n' "$2" "$out"
      else
        echo "STOP: cannot inspect $2"; return 1
      fi
    }
    cobble_pair() {   # cobble_pair RUNAS CERTFILE KEYFILE
      local c k
      c=$(sudo -u "$1" openssl x509 -in "$2" -noout -pubkey 2>/dev/null) && [ -n "$c" ] \
        || { echo "STOP: cannot read public key of $2"; return 1; }
      k=$(sudo -u "$1" openssl pkey -in "$3" -pubout 2>/dev/null) && [ -n "$k" ] \
        || { echo "STOP: cannot derive public key from $3"; return 1; }
      [ "$c" = "$k" ] && echo "OK: $3 matches $2" || { echo "STOP: $3 does NOT match $2"; return 1; }
    }

On **Loch** (logged in as `cobbler`):

    sudo cat /etc/cobble/door.env          # paths only; if any key material, stop
    E=/etc/cobble/door.env
    HC=$(cobble_path $E HOST_CERT); HK=$(cobble_path $E HOST_KEY); PC=$(cobble_path $E PEER_CERT)
    [ -n "$HC" ] && [ -n "$HK" ] && [ -n "$PC" ] && echo "paths: $HC $HK $PC" || echo "STOP: a path is missing"
    cobble_cert cobbler "$HC"; cobble_cert cobbler "$PC"; cobble_pair cobbler "$HC" "$HK"

On **SpionKopje** (logged in as `cobbler`; the files belong to `puck`):

    sudo cat /etc/cobble/puck-relay.env    # paths only; if any key material, stop
    E=/etc/cobble/puck-relay.env
    GC=$(cobble_path $E GUEST_CERT); GK=$(cobble_path $E GUEST_KEY); HC=$(cobble_path $E HOST_CERT)
    [ -n "$GC" ] && [ -n "$GK" ] && [ -n "$HC" ] && echo "paths: $GC $GK $HC" || echo "STOP: a path is missing"
    cobble_cert puck "$GC"; cobble_cert puck "$HC"; cobble_pair puck "$GC" "$GK"

Check that:

- each env file holds **paths only**, and no `STOP:` line appeared. Any `STOP:` means stop here.
- each key matches its certificate (the `OK:` line printed on each machine).
- Loch's `HOST_CERT` fingerprint equals SpionKopje's pinned `HOST_CERT`, and
  SpionKopje's `GUEST_CERT` fingerprint equals Loch's pinned `PEER_CERT`.
- the dates are what the swap log says, and none has already expired.
- you note the `subjectAltName` of Loch's `HOST_CERT` (for example `IP Address:…`).
  The new cert must carry the same SAN, or the relay's hostname check fails.

## 1. Make the new certificates alongside the old ones

Never overwrite the old files. They are the rollback.

On **Loch**:

    cd ~/.config/cobble-internet-pilot
    umask 077
    NEW=host-YYYYMMDD    # use the Sydney date, not $(date): the servers run on UTC
    test ! -e "$NEW.key" && test ! -e "$NEW.pem" && \
    openssl req -x509 -newkey rsa:2048 -nodes -days 14 \
      -subj /CN=cobble-pilot-host -addext subjectAltName=IP:LOCH_IP \
      -keyout "$NEW.key" -out "$NEW.pem"
    chmod 600 "$NEW.key"
    openssl x509 -in "$NEW.pem" -noout -enddate -fingerprint -sha256

Replace `LOCH_IP` with the exact SAN from step 0. Keep the original CN
(`cobble-pilot-host`, `cobble-spionkopje-puck`). The guest directory is
owned by `puck`, so on SpionKopje run the guest commands as
`sudo -u puck bash -c '…'` from the `cobbler` login.

Don't use `exit` in these one-liners: in an interactive shell it logs you out.

If renewing the guest cert too, on **SpionKopje**:

    cd ~/.config/cobble-internet-door
    umask 077
    NEW=guest-YYYYMMDD
    test ! -e "$NEW.key" && test ! -e "$NEW.pem" && \
    openssl req -x509 -newkey rsa:2048 -nodes -days 14 \
      -subj /CN=cobble-spionkopje-puck \
      -keyout "$NEW.key" -out "$NEW.pem"
    chmod 600 "$NEW.key"
    openssl x509 -in "$NEW.pem" -noout -enddate -fingerprint -sha256

## 2. Exchange the public certificates only

Copy **only the `.pem` files**. They are public, so a clipboard copy is
fine. Never print a `.key` file.

The paste pattern that works (8 Dec):

1. On the source machine, `cat` the new `.pem` and copy from `-----BEGIN` to
   `-----END CERTIFICATE-----`.
2. On the destination, run `cat > ~/NAME.pem` and press Enter. The cursor
   sits on a blank line **with no prompt**. Paste, press Enter, then Ctrl-D.
   (If you paste at an ordinary prompt instead, bash tries to run each line.
   That's harmless but noisy.)
3. **Always normalise the pasted file with openssl** before using it:

       openssl x509 -in ~/NAME.pem -out ~/NAME.clean.pem && mv ~/NAME.clean.pem ~/NAME.pem

   A paste can add a leading blank line. openssl tolerates it, but
   Python's `ssl.PEM_cert_to_DER_cert` (used for pinning) refuses it, and
   the service then crash-loops on start. This bit us on 8 Dec.
4. Move it into place with the right owner, e.g. on SpionKopje:
   `sudo install -o puck -g puck -m 0600 ~/NAME.pem /home/puck/.config/cobble-internet-door/NAME.pem`.

Run `openssl x509 -noout -fingerprint -sha256 -in …` on **both ends** of
each copy and confirm they match before going further.

## 3. Point the services at the new files

Back up each env file, then change only the certificate lines. Live variable
names as of 8 Dec:

On **Loch**, `/etc/cobble/door.env`: `HOST_CERT`, `HOST_KEY`, `PEER_CERT`.

    sudo test ! -e /etc/cobble/door.env.bak-YYYYMMDD && sudo cp -p /etc/cobble/door.env /etc/cobble/door.env.bak-YYYYMMDD && \
    sudo sed -i \
      -e 's#^HOST_CERT=.*#HOST_CERT=/home/cobbler/.config/cobble-internet-pilot/host-YYYYMMDD.pem#' \
      -e 's#^HOST_KEY=.*#HOST_KEY=/home/cobbler/.config/cobble-internet-pilot/host-YYYYMMDD.key#' \
      -e 's#^PEER_CERT=.*#PEER_CERT=/home/cobbler/.config/cobble-internet-pilot/spionkopje-guest-YYYYMMDD.pem#' \
      /etc/cobble/door.env && sudo cat /etc/cobble/door.env

On **SpionKopje**, `/etc/cobble/puck-relay.env`: `GUEST_CERT`, `GUEST_KEY`, `HOST_CERT`.

    sudo test ! -e /etc/cobble/puck-relay.env.bak-YYYYMMDD && sudo cp -p /etc/cobble/puck-relay.env /etc/cobble/puck-relay.env.bak-YYYYMMDD && \
    sudo sed -i \
      -e 's#^GUEST_CERT=.*#GUEST_CERT=/home/puck/.config/cobble-internet-door/guest-YYYYMMDD.pem#' \
      -e 's#^GUEST_KEY=.*#GUEST_KEY=/home/puck/.config/cobble-internet-door/guest-YYYYMMDD.key#' \
      -e 's#^HOST_CERT=.*#HOST_CERT=/home/puck/.config/cobble-internet-door/host-YYYYMMDD.pem#' \
      /etc/cobble/puck-relay.env && sudo cat /etc/cobble/puck-relay.env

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

Handshake **observation** from **SpionKopje**, without touching the room API.
This only shows which certificate Loch presents. It does not, by itself,
verify trust or identity. With the helper functions from step 0 defined:

    E=/etc/cobble/puck-relay.env
    GC=$(cobble_path $E GUEST_CERT); GK=$(cobble_path $E GUEST_KEY); HC=$(cobble_path $E HOST_CERT)
    if pem=$(sudo -u puck openssl s_client -connect LOCH_IP:9443 -cert "$GC" -key "$GK" \
               </dev/null 2>/dev/null | openssl x509 2>/dev/null) && [ -n "$pem" ]; then
      printf '%s\n' "$pem" | openssl x509 -noout -enddate -fingerprint -sha256
    else
      echo "STOP: no certificate observed"
    fi

It should print the **new** host fingerprint and the new end date.

A **verified** variant makes OpenSSL check the presented certificate against
the pinned copy and the SAN. With `-verify_return_error`, `s_client` itself
exits non-zero on any verification failure, and the check uses that exit
status, not just a grepped line:

    if out=$(sudo -u puck openssl s_client -connect LOCH_IP:9443 -cert "$GC" -key "$GK" \
               -CAfile "$HC" -verify_ip LOCH_IP -verify_return_error </dev/null 2>&1); then
      printf '%s\n' "$out" | grep -E 'Verify return code'
    else
      echo "STOP: verification failed"; printf '%s\n' "$out" | tail -n 5
    fi

Expect `Verify return code: 0 (ok)`. Even this is a transport check, not acceptance.

**Acceptance gate:** Puck performs one authorised meeting read through his
seat. Nothing above substitutes for that read.

## Rollback

If anything fails: restore the `.env.bak-…` files on both machines and
restart both services. That works until the old certificates expire. Old
keys and certs stay in place until Joe decides to retire them. Nothing in
this runbook deletes anything.

## Not changed by this runbook

- the firewall rule, port 9443, the source-IP restriction
- the room store, the operator port (8891) and its SSH forward
- invitations and room bearers (each has its own per-room, per-seat expiry)

## Afterwards

Record in the handover issue: the date of the swap, the new fingerprints
(fingerprints are public, keys are not), the new expiry, and who ran it.
Longer term, packaging should replace this hand swap with a renewal
command that makes the new pair, prints fingerprints and stages the env
change. See `deploy/pilot/README.md`.

## Swap log

**8 Dec 2026, about 11:00 Sydney (00:01 UTC).** Operator: Joe, guided by Rosalind.
Both certificates renewed, `-days 14`, valid until **21 Dec 2026 23:44 UTC** (about 10:44am, 22 Dec, Sydney).

| | Old fingerprint | New fingerprint |
|---|---|---|
| Loch host | `EC:D9:23:49…72:B8:5A:CB` | `F5:A3:11:6F:11:24:E0:5F:8F:09:FB:59:AC:E9:A8:EA:D1:83:D8:09:20:92:6E:F2:31:D2:3B:C8:AB:EE:65:59` |
| Puck guest | `54:F1:64:0C…B1:C6:21:AA` | `7A:4F:6E:74:4E:99:50:EA:35:5A:D7:10:81:36:CF:17:3A:6E:D0:F7:3D:68:0C:8B:4D:1A:ED:9F:33:17:B3:78` |

Incident: `cobble-door` crash-looped for about two minutes after restart. The
pasted `spionkopje-guest-20261208.pem` on Loch began with a blank line,
which Python's PEM loader rejects. It was fixed by rewriting the file with
`openssl x509 -in … -out …` and restarting. The step 2 normalisation above
now prevents this. Old files and `*.env.bak-20261208` are still in place.
The next swap is due before 21 Dec.
