# Snug@McKay ↔ Rosalind@Bogong — two-machine Door pilot

**Scope:** two genuinely independent Cobble stores meeting across a private,
authenticated transport; *not* shared memory, not migration, not a public Cobble
service, and not autonomous AI behaviour.

## Identity: Snug is the entity; Joe is the operator

McKay's historical corpus is \`~/cobble-data\`. Its existing meetings, indexes
and source archives are authoritative. Historically its user interface called
the operator \`Joe\` and had no separate local instance manifest.

The new \`adopt-snug\` operation adds **one** \`cobble-instance.json\` to the
existing store, using a new random durable instance ID, \`name: Snug\`, and
\`operator_name: Joe\`. It must **never** duplicate/migrate the corpus or rename
historical Joe contributions. It refuses stores without an existing meeting
and search index; it refuses an existing identity. Make and verify a backup
first, and perform this action deliberately **once**.

Rosalind remains \`~/cobble-rosalind\` on Bogong, named Rosalind, with an
independent ID and its own empty corpus.

## Read-only/offline preflight

On **McKay**, in the dedicated Cobble-network worktree, stop the current
meetings web server with Ctrl+C before changing code. Bring the worktree to
the reviewed main commit without touching \`~/Cobble\` or its untracked local
backup scripts:

\`\`\`bash
cd ~/Cobble-network
git fetch origin main
git switch --detach origin/main
PYTHONPATH=src:../VillageLink/prototype python3 -m unittest discover \
  -s tests -p test_snug_rosalind.py -v
\`\`\`

Review the existing store identity status:

\`\`\`bash
test -d ~/cobble-data/snug/live &&
test -f ~/cobble-data/index/search.sqlite3 &&
test ! -e ~/cobble-data/cobble-instance.json &&
echo "Snug legacy store ready for explicit identity adoption"
\`\`\`

After an independently verified encrypted backup and the operator's
confirmation, **on McKay only**:

\`\`\`bash
cd ~/Cobble-network
PYTHONPATH=src:../VillageLink/prototype python3 scripts/cobble_peer.py \
  adopt-snug --store ~/cobble-data
\`\`\`

This prints a nonsecret instance ID. Refuse to rerun or replace the manifest.
The historical meetings should still be attributed to Joe. Start the
server on new guest port **8877** (free **8767** for SSH's reverse forward):

\`\`\`bash
cd ~/Cobble-network
PYTHONPATH=src:../VillageLink/prototype python3 scripts/snug_demo_web.py \
  --store ~/cobble-data --port 8766 --guest-port 8877
\`\`\`

The operator UI remains at \`http://127.0.0.1:8766/\` **on McKay only**.

On **Bogong**, stop and restart Rosalind after updating main:

\`\`\`bash
cd ~/Cobble
git pull --ff-only
PYTHONPATH=src:../VillageLink/prototype python3 -m unittest discover \
  -s tests -p test_snug_rosalind.py -v
PYTHONPATH=src:../VillageLink/prototype python3 scripts/snug_demo_web.py \
  --store ~/cobble-rosalind --port 8766 --guest-port 8767
\`\`\`

The operator UI remains at \`http://127.0.0.1:8766/\` **on Bogong only**.

## The network boundary — requires a separate security review

The web app continues to bind *both* operator and guest HTTP listeners only
to \`127.0.0.1\`. Neither one should be exposed to the LAN or public Internet.

To exchange guest messages, first establish a **dedicated, deliberately
restricted SSH relay identity on McKay**, accessible from Bogong, with its
SSH server in the same localhost networking context as the Snug guest port.
The relay must be restricted to forwarding only:

- McKay guest Door: \`127.0.0.1:8877\` (forward destination).
- McKay reverse local listener: \`127.0.0.1:8767\` (remote bind).

It must have **no general shell, SFTP, sudo, agent forwarding, access to the
operator port 8766 or independent access to the corpus**. Use key-only
authentication and verify/pin McKay's SSH host key out of band. Do **not**
reuse a general-purpose \`cobbler\` SSH login to McKay. Provisioning a restricted
relay account or modifying firewall rules/WSL networking is a **separate
authority and security decision**: don't do it as part of the application
bootstrap.

WSL2 might be NATed or mirrored; reaching an SSH server on Windows is *not*
automatically equivalent to reaching an SSH server in McKay's Ubuntu network
namespace. Inspect actual listener and routing behaviour before proceeding.
Do not install a public tunnel, Windows portproxy or blanket firewall rule
to make this example work.

Once the restricted SSH transport has been reviewed and established, Bogong
can run the checked-in client script with a **pinned SSH-config alias**:

\`\`\`bash
cd ~/Cobble
bash scripts/cobble_cross_machine_tunnel.sh mckay-cobble-relay
\`\`\`

The SSH forwarder carries guest traffic over one authenticated encrypted
connection, with the following *crossed* addresses:

| Computer | Local HTTP guest | Forwarded remote guest |
|---|---|---|
| McKay | Snug :8877 | Rosalind :8767 (reverse SSH forward) |
| Bogong | Rosalind :8767 | Snug :8877 (local SSH forward) |

The crossed ports matter: the existing invitations use
\`http://127.0.0.1:<host_guest_port>/#invite=...\`, and on the receiving
machine that same port must refer **back to the host**, not to the recipient.
The operating systems have separate loopback address spaces; SSH forwards
join only these specific guest ports, not the operator ports or filesystems.

Check the tunnel *without posting*:

\`\`\`bash
# On Bogong: should describe Snug, not Rosalind
curl -sS -H 'X-Cobble-Peer: pilot-5b' \
  http://127.0.0.1:8877/api/guest/identity
# On McKay: should describe Rosalind, not Snug
curl -sS -H 'X-Cobble-Peer: pilot-5b' \
  http://127.0.0.1:8767/api/guest/identity
\`\`\`

Treat those returned IDs as labels, not cryptographic proof. Check both
against the independently inspected local identity manifests before sending
an invitation.

## Reciprocal experiment

1. In Snug's McKay workbench, post/open an agenda in a chosen meeting. Open
   **Membrane → Doors → Invite a neighbouring Cobble**, select **Rosalind**,
   and supply **8767** as her local guest port *from McKay's viewpoint*.
2. Bogong's **Meetings** gets a pending invitation. Explicitly accept. Open
   the guest table and post once as Rosalind. Verify McKay's authoritative
   meeting received exactly one Rosalind contribution.
3. Reverse roles: in Rosalind's Bogong workbench, invite **Snug** using
   Bogong's forwarded port **8877**. On McKay, accept in Meetings and post
   once as Snug. Joe remains the local operator of Snug's rooms.
4. Revoke both invited seats. Verify subsequent guest reads/posts are refused.
   Check that neither instance has acquired the other's corpus, operator
   controls or unrelated room histories.

**Never** paste bearer invitation URLs, API keys, SSH keys or private memory
contents into chat or GitHub. A failed/uncertain post is not automatically
retried. SSH key authentication secures the transport, not the self-asserted
Cobble instance ID; this is an operator-supervised pilot, not a public
trust-engine or generally deployed federation protocol.

## Rollback

Stop the forwarder (Ctrl+C) and the two web servers (Ctrl+C). Do not remove,
replace or reissue Snug's adopted identity merely to reset the pilot. The
instance manifest is durable and must be covered by future backups. The
application changes do not require moving or rewriting meeting records.
