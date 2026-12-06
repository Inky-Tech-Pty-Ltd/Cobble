# Daily Cobble health heartbeat — proposed extension

Follow-on to #108 and #107. Preserve the independent Windows heartbeat task,
the 01:00 backup, Windows watchdog, and existing SMTP credentials/recipient.
Change only the heartbeat trigger from 09:00 to 07:00 Sydney local time.
A missing heartbeat is still not detectable by McKay if McKay fails.

The sender appends aggregate local corpus status, disk capacity, and a bounded
localhost tunnel readiness and control-plane probes to the existing email. The
control-plane check reports `ok` only when its status is `ok` and its
consecutive-failure count is zero; malformed or incomplete responses remain
unknown. An unconfirmed control plane produces a warning even if readiness is
green. An `ok` reflects the endpoint's self-report, not independent proof of
control-plane connectivity or a remote round trip. A failed local probe
or stale/missing corpus becomes a WARNING; untested paths are explicitly named.
No private text, paid calls, automatic restart, remote probe, or credential
changes. The fixed child process uses the current ~/Cobble checkout and a
minimal environment. If its check fails the sender still attempts a warning
email. The old email subject format is retained for inbox filters.

Deployment: first review and merge, then copy only the reviewed sender to
~/.local/bin/send_mckay_backup_heartbeat.py, keeping a rollback copy and running
--self-test. Existing Windows wrapper and credential config are unchanged.
One manually invoked heartbeat must reach the current recipient. Inspect the
scheduled task after changing its single daily trigger; verify next scheduled
arrival. The 24-hour cloud sync grace remains unchanged: a same-day pending
copy is not necessarily a warning at 07:00.

Later: independent observers (e.g. Rosalind and Sankarshan, with consent)
expect authenticated, metadata-only heartbeat signals, notice absence
independently, and can check actual remote round trips. No automatic disclosure
or new recipients yet. Supplier health and verified recovery remain distinct.
