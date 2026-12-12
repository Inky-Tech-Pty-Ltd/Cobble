# Pilot server backups — quiescence repair, 10 December 2026

## Scope

Capture the deployed creation scripts and service definitions reconstructed from the operator's terminal output and verified diffs. These are **pilot-specific reference files**, not a general installation package. No deployment is performed by this PR. No keys, credentials, archive contents, host addresses, or live configuration files are included.

The nightly timers fired but the conservative process checks refused backups after persistent meeting services were introduced. Spionkopje now includes the relay in the existing stop/restart list. Loch now stops the Door before the room, runs the existing quiescence check from inside the locked backup script, and restarts the room before the Door. Its unit no longer runs the check before the script. Loch's encrypted archive now includes /etc/cobble and the quiescence helper. Existing unrecognised processes still cause refusal, including interactive SSH sessions.

## Operational evidence (operator terminal, 10 December, Sydney time)

- Spionkopje: 14:09:54–14:10:04, 104 MiB archive, successful service exit; relay, tunnel and web active after backup. McKay retrieval verified archive structure, hostname, Puck identity, date and byte equality with the iCloud Drive copy.
- Loch: 14:28:00–14:28:11, 123 MiB archive, successful service exit; room and Door active after backup. Puck independently read an existing meeting through the Internet Door after restoration. McKay retrieval verified archive structure, hostname, date and byte equality with the iCloud Drive copy.
- Syntax checks passed on the edited live scripts. Repository copies are reconstructed, not independently byte-compared against the deployed files.
- Earlier iCloud rename permission failure on Spionkopje did not recur; root cause unknown. Copy into the sync directory does not establish cloud-side upload. No full restoration or unattended overnight test has yet passed after this repair.

## Applying on an existing pilot (operator-controlled)

Compare the reference files under scripts/deployment/backup with the installed root-owned scripts in /usr/local/sbin and units in /etc/systemd/system. Preserve originals and verify local paths, service dependencies, ownership and permissions before installing. Validate scripts with bash -n and run systemctl daemon-reload if changing a unit. Schedule a controlled one-shot run with systemd-run --on-active=60s and disconnect interactive SSH sessions. Confirm service exit, archive freshness, service recovery, and actual remote meeting access, then retrieve and verify on McKay. Do not stop a live meeting without coordination.

Existing timer definitions, restricted fetch scripts, McKay retrieval scripts and local configuration/recipient setup still need exact capture and review. Do not treat these files as a complete disaster recovery procedure. The existing encrypted archives contain sensitive material and require independent recovery-key custody and access authority; never commit them.

## Outstanding regression tests before merge

Use isolated fixtures/stubs (never real services or /home): initially active services stopped and restarted in the correct order; initially inactive services left inactive; unknown process causes refusal and recovery; archive/encryption failure preserves old archive and recovers services; failed restart yields nonzero status. Validate failure paths, cleanup and dependency ordering. Shell EXIT traps cannot guarantee restart after SIGKILL, machine crash or a failing cleanup command under set -e. The existing process check is not a lock against new logins or writes after the check. Resolve or explicitly document these limitations before treating the approach as production-ready.

Test a clean restoration and overnight unattended execution independently. Preserve scope and separate retention authority for each habitat. This is a record of the tested pilot repair, not a claim of production-grade backup consistency or recovery.

See also the existing shared backup watchdog documentation.
