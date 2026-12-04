# Shared Cobble backup watchdog

Increment towards a future CobbleWatchdog.room, without requiring a room format.
The same observer evaluates every configured backup target. It does not create,
copy, delete, decrypt, hash, or restore archives.

## Run it

Windows PowerShell 5.1 (Windows Cloud Files provider), with a readable local
backup directory and destination directory. Copy
`scripts/backup-watchdog-targets.example.json` to a local, operator-owned
`backup-watchdog-targets.json`; edit both example entries or supply your own.
Do not commit live configuration, credentials, machine-specific paths or data.
Run the fixture checks first:

```powershell
powershell.exe -NoProfile -File .\scripts\cobble_backup_watchdog.ps1 -SelfTest
powershell.exe -NoProfile -File .\scripts\cobble_backup_watchdog.ps1 -Config C:\path\to\backup-watchdog-targets.json -StatusDirectory C:\path\to\test-report -NoBalloon
```

The observer writes latest.json and history.jsonl to StatusDirectory. Use
a separate status directory during preflight. The observer never sends email.
Exit 0 means OK or PENDING; 2 means WARNING. Always read the report's states.

## Policy

- Identical states and assessment function for every target: OK, PENDING,
  WARNING. A pending/missing/unconfirmed cloud copy within the configured
  grace window is PENDING, not a successful delivery. Overdue delivery,
  missing required local archives, failed required success evidence, empty
  archives, inaccessible directories and size mismatches are WARNING.
- Dates are expected daily from first_expected_date, bounded by local_days
  and cloud_days. Set first_expected_date to the actual start of continuous
  protection, and retention windows to the actual retention policy. A missing
  expected day in cloud retention is not silently skipped just because the
  local archive was pruned. Before the configured nominal hour, the latest
  expected date is yesterday. Run after the backup/retrieval completion window.
- The two evidence adapters are success_log (SUCCESS: in dated logs) and
  scheduled_task (latest Windows scheduled retrieval result). The latter
  does not establish historical task success; report records explicitly mark
  that evidence as unavailable. A retrieval success does not prove generation
  integrity. Historical cloud-only archives have no local length comparison.
- Provider adapter: Windows Cloud Files metadata, reused from the original
  watcher. It is not independent evidence of off-machine recovery. Other
  platforms/providers and signed remote evidence are future adapters, not
  implemented in this increment. No claim of equivalent evidence where the
  two sources differ.

## Existing combined Windows heartbeat

The old wrapper can continue invoking the installed
check_mckay_backup.ps1 with -NoBalloon, and the existing Python sender with
--send and --report. Install the new observer under that installed watchdog
filename and put the local configuration beside it; install the matching
updated sender together. The old wrapper, schedules, backup generators,
retrieval task, SMTP config and password files are unchanged.

Before installing, compare the installed scripts against the tracked versions:
the deployed Loch-specific additions may differ from the Git baseline. Review
any unrelated local changes and preserve them. Record backups of both
installed scripts and the local configuration. Confirm actual retention and
first protected date for each target. Run the new observer against a separate
report directory; inspect target states and historical evidence. Run the
updated sender's --self-test (no network). Only then switch both installed
scripts and trigger the existing scheduled heartbeat once. Check the task
result, heartbeat-last.json, latest.json and the actual inbox. Restore both
old scripts together if the new chain fails; the old sender does not
understand the new schema. No changes to credentials are required.

The sender continues the existing local corpus and tunnel readiness checks,
and renders named backup targets from the new schema. The new observer does
not issue Windows balloons; persistent reports, warning exit and email remain.
No live deployment or independent restoration is established by CI.

## Tests

The shared observer's SelfTest runs two named targets through one function
using tiny temporary fixtures, including matching healthy and pending states,
overdue delivery, missing local files, mismatched sizes, cloud-only retained
archives, historical gaps and a real native Windows metadata call on a plain
file. The sender's offline test covers both report formats, mixed states,
stale and malformed/contradictory reports, and process failure. No real
archive or network operation is involved.
