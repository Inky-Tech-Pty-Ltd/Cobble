# Internet Door — paired transport pilot

Status: experimental, opt-in, not deployed. Related #100.
This increment adds a narrow transport, not an identity federation or a public
workbench. It does not change the existing guest protocol or its room authority.

## Boundaries

- Existing operator listener remains on loopback; never forward its port.
- Existing guest listener remains on loopback, with its own port.
- Gateway listens separately, requires a TLS client certificate and pins the
  exact approved certificate. Relay connects outbound using TLS, verifies the
  server hostname/IP and certificate chain and pins the exact server certificate.
- Relay listens only on 127.0.0.1. It makes an explicit fixed mapping from a
  local logical guest port to one peer's gateway. No discovery, redirects,
  arbitrary proxy paths or automatic retry.
- Only guest identity, invitation, room session and room post API routes cross
  the gateway. Room read/write still requires a valid room bearer, with expiry
  and revocation enforced by the existing host Door. Admission into the local
  inbox still requires operator acceptance.
- Pairing is a manual out-of-band decision, not proof of the human's identity
  or authorization to every room. The local machine's OS user is trusted.
  Certificate replacement/revocation requires reconfiguration/restart. A
  leaked room bearer remains sensitive within the paired transport.
- Private keys and invitation bearers never belong in Git, chat, terminal
  screenshots, shell arguments or logs. Keep credential files outside the
  repository in a mode-700 directory, keys mode 600. Exchange only verified
  public certificates separately from the channel being authenticated.

## Offline test first

From a clean candidate checkout, with the sibling VillageLink checkout:

    PYTHONPATH=src:../VillageLink/prototype python3 -m unittest discover -s tests -p test_internet_door.py -v

The tests generate temporary certificates with OpenSSL, run real TLS locally
and exercise a real Cobble guest server, a distinct local invitation inbox,
explicit acceptance, read/post/revoke, wrong bearer, missing/wrong client
certificate, and forbidden operator routes. No billable intelligence calls.

## Deployment shape (requires explicit operator approval)

On each side generate a distinct short-lived certificate and private key, with
an appropriate subjectAltName for its reachable host name/IP if it will be a
gateway. Verify certificate SHA256 fingerprints out of band before trusting.
Do not share private keys. The prototype supports a single paired certificate
per gateway/relay process, not automated key issuance or rotation.

Example gateway (run on the reachable peer; substitute verified private file
paths, guest port and bind address). Start on loopback for local verification:

    PYTHONPATH=src python3 -m cobble.internet_door gateway \
      --listen 127.0.0.1 --port 9443 --target-port 8767 \
      --cert /private/host.pem --key /private/host.key \
      --peer-cert /private/guest.pem

Example relay (on the guest machine; target-host must match server certificate
SAN; local port must match the host's advertised guest URL and be free):

    PYTHONPATH=src python3 -m cobble.internet_door relay \
      --port 8767 --target-host HOST_IP_OR_DNS --target-port 9443 \
      --cert /private/guest.pem --key /private/guest.key \
      --peer-cert /private/host.pem

Once separately approved, bind the gateway to the chosen reachable address,
restrict firewall to the intended remote source where feasible, keep all
operator and raw guest listeners private. Verify missing/wrong client cert
and blocked operator path from the remote machine, then the positive flow.
Never expose the operator port or raw guest port.

The peer invitation protocol uses logical loopback URLs, so the reciprocal
relay must map the host's advertised guest port to the correct peer gateway.
If both hosts have a reachable gateway, reciprocal relay mappings allow the
existing peer invitation delivery flow to operate unchanged.

For the first asymmetric pilot (VPS reachable; McKay behind NAT), an operator
can deliberately transfer the host-issued peer invitation envelope over an
already authenticated private channel and import into the local
InvitationInbox, preserving the pending/accept decision. Do not paste tokens
in ChatGPT. A convenient safe import UI and NAT-friendly delivery are still
outstanding. Guest read/post traffic in this experiment must traverse the
actual paired TLS transport, not SSH. Distinguish one-way invitation delivery
with bidirectional meeting participation from reciprocal internet invitations.

## Limits and next acceptance

No public deployment until local tests and operator review. The bounded
worker pool, body/response limits and socket timeouts are pilot safeguards,
not production DoS protection. A stalled or failed post can have reached
the host; inspect before any manual retry. No automatic retry. Remote
certificate admission is not per-room identity proof; the separate room
bearer remains required. Certificate expiry and rotation are manual.
The existing pilot names are still fixed; #113 handles onboarding separately.

Record real-network tests, independent operator acceptance, negative
cross-room/expiry cases, direct invite delivery, replacement/recovery and
costs before closing #100. No changes to existing instance identities or
stores, no memory copying, no paid supplier calls, no firewall changes or
deployment are part of this code increment.

## What a seat's turn proves

This describes what the controlled Internet Door path guarantees, not every
way a turn could enter a store (#123, finding 2).

What the host itself checks, in `MeetingDoor.require`, is the **bearer**: its
digest must match an invitation that is unrevoked and unexpired (and, where
configured, first arrival), for that invitation's seat and room, while the
meeting is open. The host keeps **no record of the guest's acceptance or
delegation**. Those are local gates on the guest's side, applied by its two
routes (below) before a request leaves. The paired, pinned TLS evidence lives
at the **gateway** (`cobble-door`), not in the host's turn record. On the host
machine the raw loopback guest service (127.0.0.1, guest port) is also
reachable by local processes without passing through TLS.

So the controlled TLS path, when an operator observes it, establishes **a
paired transport and a valid, scoped bearer**. It does not establish that the
guest accepted the invitation, who or what wrote the words (human or model,
and which one), or any stored attestation. The speaker on the resulting turn
(for example `Puck`) is the guest habitat's **assertion** within that bearer's
scope.

So a `Puck` turn made this way shows that someone holding the bearer for
Puck's seat in that room posted while it was valid; via the gateway, that was
the paired habitat. It does not show which intelligence or which route wrote
the words. The guest has two routes, and the host
records both identically (speaker = seat, provider `operator`):

- the guest operator's console (`/api/peer/post`), which needs only an
  accepted invitation and is deliberate, not a bypass; and
- the delegated MCP route, which also needs a local delegation and the
  local opt-in.

A demonstration posted from the console is therefore not evidence of Puck's
own participation. Note also that the stored turn does not itself record the
transport evidence (the pinned certificate or the invitation used); for a
particular event, that evidence is only what the operator observed at the
time.

`tests/test_seat_post_routes.py` exercises both routes over real TLS,
including revocation, expiry, a closed meeting and room scope, and pins the
fact that the host cannot tell them apart. That test records a present
limit; it is not a commitment to keep the routes indistinguishable. A guest
route journal and a non-secret invitation reference on the host's turn
record are candidate instruments for honest habitats, deferred because both
change a store format.

## Exact first two-host rehearsal (operator-supervised)

Use the dedicated new store `~/cobble-internet-pilot-data` on each
machine. The current identity implementation accepts a fixed pilot name
list; use **Joe** (host fixture) and **Puck** (guest fixture) solely as
synthetic role labels. Neither is the established entity or a claim of
autonomous Puck participation. Never use Snug's real store, the VPS smoke
store, or Rosalind's established store. No migration or changes to the
existing workbench/tunnel. A fresh setup must refuse an existing pilot
store rather than silently overwrite it.

From the candidate worktree on each host:

    cd ~/Cobble-internet-1
    export PYTHONPATH=src:../VillageLink/prototype
    umask 077

On the VPS, initialise the host fixture and start its dedicated workbench
in a separate terminal:

    python3 scripts/internet_door_pilot.py init host
    python3 scripts/snug_demo_web.py --store ~/cobble-internet-pilot-data --port 8891 --guest-port 8892

On the client, initialise the guest fixture and retain its displayed
non-secret instance ID:

    python3 scripts/internet_door_pilot.py init guest

Pair short-lived certificates. On **each** host, create a fresh private
directory (refuse an existing directory; do not overwrite old keys):

    mkdir -m 700 ~/.config/cobble-internet-pilot

On the VPS (replace HOST_IP with its verified public IPv4 address):

    openssl req -x509 -newkey rsa:2048 -nodes -days 7 \
      -subj /CN=cobble-pilot-host -addext subjectAltName=IP:HOST_IP \
      -keyout ~/.config/cobble-internet-pilot/host.key \
      -out ~/.config/cobble-internet-pilot/host.pem

On the client:

    openssl req -x509 -newkey rsa:2048 -nodes -days 7 \
      -subj /CN=cobble-pilot-guest \
      -keyout ~/.config/cobble-internet-pilot/guest.key \
      -out ~/.config/cobble-internet-pilot/guest.pem

Both directories and private keys remain private (mode 700/600). Copy
**only** host.pem and guest.pem across the already verified SSH
administrative connection using scp, no agent forwarding or host-key
verification bypass. Compare SHA-256 certificate fingerprints at origin and
destination using:

    openssl x509 -in CERTIFICATE.pem -noout -fingerprint -sha256

Generate the invitation on the VPS, in another terminal, using the client
fixture ID (not an existing instance ID):

    python3 scripts/internet_door_pilot.py offer GUEST_FIXTURE_ID

This writes a private envelope (mode 600) in the host pilot store.
Transfer that one file by verified SSH/SCP to the guest pilot store
(ensure destination absent; chmod 600). Do not show its contents or use a
clipboard/chat. SSH is **only** the bootstrap/admin transport, never the
actual meeting transport. On the client:

    python3 scripts/internet_door_pilot.py import

Pending import does not accept or fetch the meeting. Only one local
process should operate this client pilot store; do not run a second
workbench against it concurrently.

Start the gateway locally first and verify listeners/credentials:

    PYTHONPATH=src python3 -m cobble.internet_door gateway \
      --listen 127.0.0.1 --port 9443 --target-port 8892 \
      --cert ~/.config/cobble-internet-pilot/host.pem \
      --key ~/.config/cobble-internet-pilot/host.key \
      --peer-cert ~/.config/cobble-internet-pilot/guest.pem

**Stop for review before exposure.** To conduct the real internet test,
separately approve the specific port 9443, source IP restriction and
short-lived synthetic test. Verify the client's actual egress IPv4 and
choose the narrow firewall allow rule for that address only, not a broad
rule. Restart the gateway on the VPS public interface, not the operator
or raw guest listener. Record the exact firewall rule and removal command
before adding it. No automatic startup or permanent service yet.

On the client, using the same verified HOST_IP:

    PYTHONPATH=src python3 -m cobble.internet_door relay \
      --port 8892 --target-host HOST_IP --target-port 9443 \
      --cert ~/.config/cobble-internet-pilot/guest.pem \
      --key ~/.config/cobble-internet-pilot/guest.key \
      --peer-cert ~/.config/cobble-internet-pilot/host.pem

Run independent negative checks (unpaired TLS client, operator route,
missing/wrong room token) before accepting. From a separate local client
terminal in the candidate worktree:

    python3 scripts/internet_door_pilot.py accept
    python3 scripts/internet_door_pilot.py read
    python3 scripts/internet_door_pilot.py post "Synthetic hello over the internet"
    python3 scripts/internet_door_pilot.py read

Host operator verifies guest attribution, then revokes using:

    python3 scripts/internet_door_pilot.py revoke

Client read and post must now refuse; verify no additional contribution
was recorded. Stop gateway and relay and remove the exact temporary
firewall rule. Verify only SSH remains open, and leave the synthetic
stores for review. Do not automatically delete evidence or reuse a
revoked invitation. Remove temporary private invitation copies and retire
pilot keys by explicit operator decision. Record that this is a
human-operated, asymmetric transport pilot, not automatic reciprocal
invitation delivery or general public availability.
