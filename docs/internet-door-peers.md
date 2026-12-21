# Named peers on one Internet Door

A gateway can replace its single `--peer-cert FILE` argument with
`--peer-set /etc/cobble/peers.conf`. Relays continue to pin one host
with `--peer-cert`. Existing single-peer deployments need no change.

Use one unique local label and one public PEM certificate path per line.
Relative paths resolve beside the list. For example:

```text
Puck peers/puck.pem
Ros peers/ros.pem
```

Verify fingerprints independently. Keep the list and certificates under
operator control, readable by the gateway. Use non-sensitive labels
(ASCII letter first, then letters, digits, dot, underscore or hyphen,
64 characters maximum). Blank lines are ignored. No comments or keys.

At startup the gateway builds TLS trust and records exact certificate
fingerprints. Each new connection must match the same label and fingerprint
in both the startup and current lists. Replace the file atomically.

- Remove a line to deny the next connection. In-flight requests can finish.
- New or changed pairs require restart. Restoring an original pair before
  restart restores access. Restart after removal to retire the old snapshot.
- A missing, empty or invalid list or unreadable certificate blocks everyone.
  Correct the configuration before restarting.

Named mode logs peer label, recognised route and status for each handled
connection. A dash means unknown or unavailable. The label identifies a
transport credential only. It is never forwarded as a Room identity.
Room tokens remain bearer credentials usable through any admitted peer.
Removing a certificate does not revoke a Room token. Revoke a compromised
grant at the issuing Room too.
