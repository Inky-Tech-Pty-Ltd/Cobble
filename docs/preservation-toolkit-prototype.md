# Preservation toolkit — reference prototype (4 December 2026)

**Status:** experimental; not an installer or production live-data backup.
The deployed two-machine prototype is tested in a quiescent environment.
The parameterised reference scripts in this branch are not yet deployment-tested.

## Purpose and authority

A habitat can make an encrypted recoverable archive available to another
habitat. Neither a central Inky Tech account nor a supplier intelligence is
required. An administrator controls the backup boundary and recovery authority.

- Producer: privileged local process, explicit administrator-selected archive
  scope, public age recipient, atomic publication of ciphertext.
- Reader: distinct locked-password OS account, read-only archive group,
  root-owned home and authorized_keys, forced command, no sudo or forwarding.
- Collector: separate unattended SSH key, pinned SSH server host identity,
  validates age decryption, archive structure, hostname and creation time.
- Delivery adapter: copy ciphertext to a selected directory; compare bytes.
  A directory copy is NOT evidence of cloud sync or independent recovery.
- Watchdog: independent per-habitat assessment, aggregate metadata only.
- Recovery: recovery key custody, isolated restore and application checks.

The current collector also holds the age recovery key, so the collector
machine **can decrypt**. Only the restricted SSH credential and reader
account are ciphertext-only. For independent third-party custody, separate
ciphertext collection from a trusted verifier with the recovery key; define
authentication, integrity and freshness evidence for that model. Age
encryption to a public recipient alone does not authenticate a producer.

## Reference scripts

Invoke scripts with bash (fetch.sh with sh), or install root-owned executable
copies for systemd/SSH. These are administrator-facing prototypes, not
commands exposed to a guest. All paths, groups and schedule settings are
local configuration, never secrets committed to Git.

- `scripts/preservation/produce.sh ARCHIVE_DIR AGE_RECIPIENT_FILE READER_GROUP RELATIVE_PATH ...`
  requires Linux, GNU tar, age, flock, apt-mark, sshd and ufw; it is currently
  Ubuntu-specific. Run only while all writers are positively quiesced. Select
  explicit paths from / (no leading slash), including entity data and the
  system/service configuration needed for recovery. Do not include the
  archive directory, plaintext staging, or private recovery keys. Do not
  pass guest-controlled paths or metadata. Review secret-bearing files
  before including them. The archive is not a disk image. A failed tar or
  encryption leaves the previously published archive intact.
- `scripts/preservation/fetch.sh ARCHIVE_DIR` accepts only the SSH original
  command `fetch-latest` and returns the fixed archive. Install as root with
  root-owned parent directories; a reader must have no write access.
- `scripts/preservation/collect.sh SSH_DEST SSH_KEY AGE_IDENTITY EXPECTED_HOST TIMEZONE EARLIEST_TIME LOCAL_DIR DELIVERY_DIR`
  requires GNU Linux tools and a preverified SSH host key. It checks the
  timestamp inside the archive against today's scheduled creation window,
  validates the encrypted tar, and will not overwrite a different same-day
  archive. A second attempt at the same archive is safe. The delivery
  directory must already exist; provider sync is a separate check.

## Installation pattern demonstrated

1. Generate a distinct SSH key on the collector (no passphrase for unattended
   operation; protect private file mode 0600). Do not reuse administrative SSH
   keys. Record fingerprint and revocation procedure. Transfer and verify
   only the public key. Keep the age private identity at the trusted recovery
   custodian; transfer only the public age recipient to the producer.
2. Create a dedicated system reader account with locked password, /bin/sh
   and no sudo. Its home and .ssh and authorized_keys are root owned,
   non-writable by the reader. The archive directory is root:reader-group
   0750; latest archive root:reader-group 0640. Verify effective sshd policy
   and host key. Use an authorized_keys entry of the form
   `restrict,command="/usr/local/sbin/preservation-fetch /var/lib/habitat-backups" ssh-ed25519 PUBLIC_KEY`
   with a fixed administrator-controlled path and real public key. Never
   use ssh-copy-id without adding the restrictions. Negative-test arbitrary
   commands and forwarding. Revoke by removing the corresponding entry.
3. Install the producer with root ownership and permissions 0750. Schedule
   with a systemd oneshot service and timer, under an explicit time zone.
   The deployed prototype uses an ExecStartPre process check to refuse
   backup when the application account has active processes (even SSH).
   This is a conservative temporary safeguard, NOT an exclusion lock or
   a snapshot; race conditions and other writers remain possible.
   Do not schedule on active habitats until coordinated quiescence exists.
4. Schedule collection after production. The demonstrated Windows/WSL
   arrangement uses a limited interactive user task, so the Windows user
   must remain logged in. Example rhythm in one common configured time zone:
   01:00 production, 03:00 collection, 07:00 watchdog/email.
5. Independently assess each habitat. A same-day successful collector task
   and today's local/delivery archive with matching lengths and positive
   Windows cloud-provider sync status are required for the remote habitat OK.
   The collector already verified archive decryption, embedded freshness and
   byte equality. The existing local watchdog is retained. Missing, stale,
   failed or malformed evidence must warn rather than inherit another OK.
   Provider metadata does not prove off-machine recovery. Separate backup
   health from corpus and supplier health in future status schemas.
6. One heartbeat subject gives separate statuses, e.g.
   `Cobble heartbeat: Habitat A OK | Habitat B WARNING`. Keep the existing
   authenticated mail sender, no credentials or corpus content in reports.
   A missing heartbeat cannot be detected by its own failed sender.

## Deployment evidence (4 December 2026, Sydney)

Two distinct habitats: McKay (Windows/WSL collector) and Loch (Ubuntu producer).
Manual archive production completed (~64 MiB); root:reader-group 0640.
Restricted key authenticated without a prompt; arbitrary command refused;
fetch before production refused; fetch after production succeeded. Producer
and collected archive SHA-256 matched; full decryption and tar listing
passed; local and iCloud Drive copies were byte-identical. A Windows task
manual invocation returned 0 and the Windows cloud provider reported synced.
A single real email arrived with McKay WARNING (GitHub index freshness) and
Loch OK. The index was independently rebuilt and counts/mtimes now agree
(PR #115 addresses recurring ingestion/index refresh). Five mock email
cases passed: both OK, either warning, both warning, and missing remote
report. The original sender self-test also passed. Earlier manual archives
were extracted and repository object checks passed; no whole habitat
application restore or independent download verification of the new archive.
No private paths, addresses, keys, hashes or credentials required in this
repository. The first scheduled overnight cycle is still unverified.

## Required before product release

- Coordinate every writer with a backup lock or application-consistent
  snapshot; test live SQLite, journals and identity recovery. Avoid starting
  a duplicate live identity during recovery.
- Ship reviewed installer, explicit config/schema, platform and storage
  adapters, scheduler and revocation/rotation/uninstall tools.
- Preserve the actual dual watchdog and sender logic in a portable N-habitat
  implementation with tests for stale reports, malformed evidence,
  provider states, task failure and absent heartbeat. The current deployed
  local patches are not automatically installed by these reference scripts.
- Introduce safe retention, disk-space limits, retries and versioning for
  different same-day successful archives; never silently delete backups.
- Test interrupted transfers, wrong key/host/time, invalid archive, same-day
  rerun, forced command and permissions, failed producer preserving prior
  archive, independent restore and a third separately configured habitat.
- Independently download ciphertext from off-machine storage, decrypt in
  an isolated environment, check databases and application recovery, and
  document recovery key loss/rotation and restoration of OS accounts.
- Distinguish data custody from recovery authority. A third-party storage
  custodian should not be given the recovery key simply to provide storage.

The prototype is evidence for the design, not permission to deploy it
unattended on a live habitat. No central service is required.
