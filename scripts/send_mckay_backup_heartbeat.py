#!/usr/bin/env python3
"""Daily Cobble backup heartbeat over an existing authenticated SMTP account.

No external calls unless --send or --test-mail is explicitly selected.
Credentials are provisioned interactively to a mode-0600 local file
outside Git and outside the five-directory encrypted backup set.
"""
import argparse
from datetime import date, datetime, timezone
import fcntl
from email.message import EmailMessage
import getpass
import http.client
import json
import os
from pathlib import Path
import re
import smtplib
import ssl
import stat
import subprocess
import sys
import tempfile


DEFAULT_CONFIG = Path.home() / ".config" / "cobble" / "backup-heartbeat.json"
DEFAULT_ACKS = DEFAULT_CONFIG.with_name("backup-acknowledgements.json")
EMAIL_RE = re.compile(r"^[^\s@<>]+@[^\s@<>]+\.[^\s@<>]+$")
TARGET_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9 _.-]{0,63}")
MISSING_RE = re.compile(r"Cloud delivery unconfirmed \(missing\): (\d{4}-\d{2}-\d{2})")


def historical_missing(report, today):
    """Only exact, overdue historical missing cloud copies can be acknowledged.

    Require a fresh consistent raw shared report and corroborating archive record.
    Never acknowledge the newest expected archive, pending copies, local failures,
    size mismatches, unavailable observation, or other types of warning.
    """
    if (report.get("schema") != "cobble.backup-watchdog.v1"
            or not isinstance(report.get("checked_at_local"), str)
            or report["checked_at_local"][:10] != today):
        raise ValueError("Not a fresh shared report")
    targets = report.get("targets")
    if not isinstance(targets, list) or not 1 <= len(targets) <= 32:
        raise ValueError("Invalid targets")
    eligible, observations, raw_alerts, states = set(), {}, [], []
    names = set()
    for target in targets:
        name, state = target["name"], target["status"]
        if not isinstance(name, str) or not TARGET_RE.fullmatch(name) or name.casefold() in names:
            raise ValueError("Invalid target name")
        names.add(name.casefold())
        alerts, pending, archives = target["alerts"], target["pending"], target["archives"]
        if not all(isinstance(items, list) for items in (alerts, pending, archives)) or not all(
                isinstance(item, str) for item in alerts + pending):
            raise ValueError("Invalid target evidence")
        expected = "WARNING" if alerts else "PENDING" if pending else "OK"
        if state != expected or (state != "WARNING" and not archives):
            raise ValueError("Contradictory target status")
        states.append(state)
        raw_alerts.extend(f"{name}: {alert}" for alert in alerts)
        dates = {}
        for item in archives:
            day = item["date"]
            if date.fromisoformat(day).isoformat() != day or day > today or day in dates:
                raise ValueError("Invalid archive date")
            dates[day] = item["cloud_state"]
        # Do not treat an unavailable directory or failed inspection as a
        # trustworthy observation of absence, or retire earlier acknowledgements.
        if not dates or any("unavailable" in a or "inspection failed" in a.lower() for a in alerts):
            continue
        observations[name] = dates
        latest = max(dates)
        for alert in alerts:
            match = MISSING_RE.fullmatch(alert)
            if match:
                day = match.group(1)
                if dates.get(day) != "missing":
                    raise ValueError("Missing-copy warning contradicts archive")
                if day < latest and day < today:
                    eligible.add((name, day))
    aggregate = "WARNING" if "WARNING" in states else "PENDING" if "PENDING" in states else "OK"
    if report.get("status") != aggregate or report.get("alerts") != raw_alerts:
        raise ValueError("Contradictory overall report")
    return eligible, observations


def read_acknowledgements(path):
    """Private append-history ledger; fail closed on malformed or unsafe data."""
    if not path.exists() and not path.is_symlink():
        return [], set()
    record = json.loads(_read_private(path))
    if not isinstance(record, dict) or set(record) != {"version", "events"} or record["version"] != 1:
        raise ValueError("Invalid acknowledgement ledger")
    events = record["events"]
    if not isinstance(events, list):
        raise ValueError("Invalid acknowledgement events")
    active = set()
    for event in events:
        if not isinstance(event, dict) or set(event) != {"action", "target", "date", "finding", "at_utc", "reason"}:
            raise ValueError("Invalid acknowledgement event")
        name, day, action = event["target"], event["date"], event["action"]
        if (not isinstance(name, str) or not TARGET_RE.fullmatch(name)
                or date.fromisoformat(day).isoformat() != day or event["finding"] != "cloud-missing"
                or datetime.fromisoformat(event["at_utc"]).tzinfo is None
                or not isinstance(event["reason"], str) or len(event["reason"]) > 500):
            raise ValueError("Invalid acknowledgement metadata")
        key = name, day
        if action == "acknowledge" and key not in active:
            active.add(key)
        elif action in ("revoke", "retire") and key in active:
            active.remove(key)
        else:
            raise ValueError("Invalid acknowledgement transition")
    return events, active


def ack_event(action, key, reason):
    return {"action": action, "target": key[0], "date": key[1], "finding": "cloud-missing",
            "at_utc": datetime.now(timezone.utc).isoformat(), "reason": reason}


def write_acknowledgements(path, events):
    # Atomic replacement preserves all prior events, with no partial ledger.
    fd, temp = tempfile.mkstemp(prefix=".backup-acknowledgements-", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            os.fchmod(stream.fileno(), 0o600)
            json.dump({"version": 1, "events": events}, stream, indent=2)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temp, path)
    finally:
        Path(temp).unlink(missing_ok=True)


def manage_acknowledgements(path, report=None, today=None, action=None, key=None, reason=""):
    """Serialize local operator changes and auto-retirement on trusted observations."""
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    if (path.parent.is_symlink() or path.parent.stat().st_mode & 0o077
            or path.parent.stat().st_uid != os.geteuid()):
        raise PermissionError("Unsafe acknowledgement directory")
    lock = os.open(path.with_suffix(".lock"), os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
    try:
        if (not stat.S_ISREG(os.fstat(lock).st_mode) or os.fstat(lock).st_mode & 0o077
                or os.fstat(lock).st_uid != os.geteuid()):
            raise PermissionError("Unsafe acknowledgement lock")
        fcntl.flock(lock, fcntl.LOCK_EX)
        events, active = read_acknowledgements(path)
        changed = False
        eligible, observations = historical_missing(report, today) if report is not None else (set(), {})
        for old in sorted(active - eligible):
            dates = observations.get(old[0], {})
            if dates and (old[1] in dates or old[1] < min(dates)):
                # Recovery, changed failure type or retention expiry. A later
                # recurrence needs a fresh explicit operator acknowledgement.
                events.append(ack_event("retire", old, "Finding no longer observed as historical missing cloud copy"))
                active.remove(old)
                changed = True
        if action == "acknowledge":
            if key not in eligible or key in active or not reason.strip() or len(reason) > 500:
                raise ValueError("Acknowledgement requires an unacknowledged eligible finding and reason")
            events.append(ack_event(action, key, reason))
            active.add(key)
            changed = True
        elif action == "revoke":
            if key not in active or len(reason) > 500:
                raise ValueError("No active acknowledgement")
            events.append(ack_event(action, key, reason))
            active.remove(key)
            changed = True
        if changed:
            write_acknowledgements(path, events)
        return eligible, active, events
    finally:
        os.close(lock)


def control_plane_health():
    """Observe only the local tunnel control plane, not remote reachability."""
    conn = http.client.HTTPConnection("127.0.0.1", 8080, timeout=3)
    try:
        conn.request("GET", "/health/control-plane")
        response = conn.getresponse()
        if response.status != 200:
            return "unavailable"
        raw = response.read(16385)
        if len(raw) > 16384:
            return "unknown"
        data = json.loads(raw)
        if not isinstance(data, dict) or not isinstance(data.get("status"), str):
            return "unknown"
        if data["status"] != "ok":
            return "not_ok"
        details = data.get("details")
        if not isinstance(details, dict):
            return "unknown"
        failures = details.get("consecutive_failures")
        if type(failures) is not int or failures < 0:
            return "unknown"
        if failures:
            return "not_ok"
        return "ok"
    except (ValueError, UnicodeError):
        return "unknown"
    except (OSError, http.client.HTTPException):
        return "unavailable"
    finally:
        conn.close()


def _require_email(value):
    if not isinstance(value, str) or not EMAIL_RE.fullmatch(value):
        raise ValueError("Invalid email address")
    return value


def _require_recipients(value):
    """Legacy single address or an explicit list of bare mailbox addresses."""
    values = [value] if isinstance(value, str) else value
    if not isinstance(values, list) or not 1 <= len(values) <= 16:
        raise ValueError("Expected one to sixteen recipients")
    addresses = []
    for address in values:
        _require_email(address)
        if not re.fullmatch(r"[A-Za-z0-9.!#$%&'*+/=?^_`{|}~-]+@[A-Za-z0-9.-]+", address):
            raise ValueError("Recipients must be bare mailbox addresses")
        addresses.append(address)
    if len({a.casefold() for a in addresses}) != len(addresses):
        raise ValueError("Duplicate recipient")
    return addresses


def _write_private(path, value):
    path = Path(path)
    if path.exists() or path.is_symlink():
        raise FileExistsError("Credential configuration already exists; do not overwrite")
    parent = path.parent
    parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    # The directory contains email credentials; reduce accidental exposure.
    parent.chmod(0o700)
    fd, temp = tempfile.mkstemp(prefix=".backup-heartbeat-", dir=parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            os.fchmod(f.fileno(), 0o600)
            f.write(value)
            f.flush()
            os.fsync(f.fileno())
        os.link(temp, path)  # Do not overwrite an existing secret.
    finally:
        Path(temp).unlink(missing_ok=True)


def configure(args):
    if args.config.exists() or args.config.is_symlink():
        raise FileExistsError("Existing heartbeat configuration; refusing to overwrite")
    username = _require_email(args.username)
    sender = _require_email(args.sender)
    recipient = _require_recipients(args.recipient)
    if not args.smtp_host or not re.fullmatch(r"[a-zA-Z0-9.-]+", args.smtp_host):
        raise ValueError("Invalid SMTP hostname")
    if not 1 <= args.smtp_port <= 65535:
        raise ValueError("Invalid SMTP port")
    password = getpass.getpass("SMTP password (hidden; paste from 1Password): ")
    if not password:
        raise ValueError("Empty SMTP password")
    secret_path = args.config.with_suffix(".password")
    _write_private(secret_path, password)
    # Restrict this file even though its contents are not secret.
    _write_private(args.config, json.dumps({
        "smtp_host": args.smtp_host,
        "smtp_port": args.smtp_port,
        "username": username,
        "sender": sender,
        "recipient": recipient,
        "password_file": str(secret_path),
    }, indent=2) + "\n")
    print("Configured: credentials stored privately on McKay; no email sent")


def _read_private(path):
    path = Path(path)
    if path.is_symlink():
        raise PermissionError("Heartbeat credentials must not be symlinks")
    metadata = path.stat()
    if not stat.S_ISREG(metadata.st_mode) or metadata.st_mode & 0o077:
        raise PermissionError("Heartbeat credential file must be regular and mode 0600")
    return path.read_text(encoding="utf-8")


def _load_config_metadata(path):
    cfg = json.loads(_read_private(path))
    if not isinstance(cfg, dict) or set(cfg) != {
        "smtp_host", "smtp_port", "username", "sender", "recipient", "password_file"
    }:
        raise ValueError("Unexpected heartbeat configuration")
    for k in ("username", "sender"):
        _require_email(cfg[k])
    cfg["recipient"] = _require_recipients(cfg["recipient"])
    if not isinstance(cfg["smtp_host"], str) or not re.fullmatch(r"[a-zA-Z0-9.-]+", cfg["smtp_host"]):
        raise ValueError("Invalid SMTP hostname")
    if not isinstance(cfg["smtp_port"], int) or not 1 <= cfg["smtp_port"] <= 65535:
        raise ValueError("Invalid SMTP port")
    secret = Path(cfg["password_file"])
    if not secret.is_absolute() or secret.parent != path.parent:
        raise ValueError("Password file must be next to the private configuration")
    return cfg


def load_config(path):
    cfg = _load_config_metadata(path)
    cfg["password"] = _read_private(Path(cfg["password_file"]))
    return cfg


def set_recipients(path, recipients):
    """Replace only the recipient list; no password read, mail or network call."""
    recipients = _require_recipients(recipients)
    cfg = _load_config_metadata(path)
    cfg["recipient"] = recipients
    fd, temp = tempfile.mkstemp(prefix=".heartbeat-recipients-", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            os.fchmod(stream.fileno(), 0o600)
            json.dump(cfg, stream, indent=2)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temp, path)
    finally:
        Path(temp).unlink(missing_ok=True)
    print("Configured heartbeat recipients: " + ", ".join(recipients))


def collect_local_health():
    """Run a bounded read-only check, never forwarding SMTP/provider secrets."""
    home = Path.home()
    checkout = home / "Cobble"
    result = {"corpus": None, "local_tunnel": "unavailable"}
    try:
        proc = subprocess.run(
            ["/usr/bin/python3", "-c",
             "import json; from pathlib import Path; "
             "from cobble.corpus_access import corpus_status; "
             "print(json.dumps(corpus_status(Path.home() / 'cobble-data')))"],
            cwd=checkout, env={"HOME": str(home), "PATH": "/usr/bin:/bin",
                               "PYTHONPATH": str(checkout / "src")},
            capture_output=True, text=True, timeout=20, check=True,
        )
        if len(proc.stdout) <= 20000:
            data = json.loads(proc.stdout)
            if isinstance(data, dict):
                result["corpus"] = data
    except (OSError, ValueError, subprocess.SubprocessError):
        pass
    conn = http.client.HTTPConnection("127.0.0.1", 8080, timeout=3)
    try:
        conn.request("GET", "/readyz")
        response = conn.getresponse()
        if response.status == 200 and response.read(32).strip() == b"ready":
            result["local_tunnel"] = "ready"
        else:
            result["local_tunnel"] = "not_ready"
    except (OSError, http.client.HTTPException):
        pass
    finally:
        conn.close()
    result["control_plane"] = control_plane_health()
    return result


def local_health_summary(check):
    """Render only allowlisted states and aggregate numbers, no private text."""
    lines = ["", "Cobble local health (McKay):"]
    alerts = []
    if check.get("local_tunnel") == "ready":
        lines.append("Local MCP tunnel readiness: ready (not a remote round trip)")
    else:
        alerts.append("Local MCP tunnel readiness failed")
        lines.append("Local MCP tunnel readiness: not confirmed")
    control = check.get("control_plane")
    if control == "ok":
        lines.append("Local tunnel control plane reports ok (not a remote round trip)")
    else:
        label = control if control in ("not_ok", "unavailable", "unknown") else "unknown"
        alerts.append("Local tunnel control plane not confirmed")
        lines.append(f"Local tunnel control plane: {label}")
    try:
        corpus = check["corpus"]
        if corpus["body"]["state"] != "local_store_reachable":
            alerts.append("Local corpus store not reachable")
        else:
            free = corpus["body"]["disk_free_bytes"]
            total = corpus["body"]["disk_total_bytes"]
            if type(free) is not int or type(total) is not int or not 0 <= free <= total or total <= 0:
                raise ValueError("Invalid capacity")
            lines.append(f"Storage free: {free / total:.1%}")
        if corpus["index"]["state"] != "readable":
            alerts.append("Local search index not readable")
        for source in ("chatgpt", "github", "inkytech", "villagelink"):
            info = corpus["sources"][source]
            count = info.get("indexed")
            count_text = str(count) if type(count) is int and count >= 0 else "unknown"
            fresh = info.get("freshness")
            if fresh == "counts_and_mtimes_match":
                label = "counts and modification times match (not digest verified)"
            elif fresh == "not_checked":
                label = "freshness not checked"
            else:
                label = "missing, stale, incomplete or unknown"
                alerts.append(f"{source} corpus freshness not confirmed")
            lines.append(f"{source}: {count_text} indexed; {label}")
        if corpus["chatgpt_imports"]["state"] != "present":
            alerts.append("ChatGPT import manifests not confirmed")
    except (KeyError, TypeError, ValueError, AttributeError):
        alerts.append("Local corpus health unavailable or malformed")
    lines += [
        "Remote MCP round trip, supplier brains, authorised room paths:",
        "not tested by this local report.",
        "Independent off-machine restore: not tested by this daily report.",
    ]
    return lines, alerts


def shared_report_summary(report, today, forced_warning=None, local_health=None,
                          acknowledged=frozenset(), acknowledgement_error=False):
    """Render the generic observer schema without inventing recovery assurance."""
    warnings = []
    labels = []
    lines = ["Cobble nightly backup heartbeat", f"Date: {today}"]
    states = []
    action_states = []
    if acknowledgement_error:
        warnings.append("Acknowledgement ledger unavailable or invalid; no findings suppressed")
    checked = report.get("checked_at_local")
    if not isinstance(checked, str) or checked[:10] != today:
        warnings.append("Watchdog report is missing or stale for today's check")
    targets = report.get("targets")
    if not isinstance(targets, list) or not 1 <= len(targets) <= 32:
        warnings.append("No valid watchdog target reports")
        targets = []
    names = set()

    def messages(values):
        if not isinstance(values, list) or any(not isinstance(x, str) for x in values):
            raise ValueError("Invalid watchdog messages")
        return [x.replace("\r", " ").replace("\n", " ")[:150] for x in values]

    for target in targets:
        if not isinstance(target, dict):
            raise ValueError("Invalid watchdog target")
        name, state = target.get("name"), target.get("status")
        if (not isinstance(name, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9 _.-]{0,63}", name)
                or name.casefold() in names or state not in ("OK", "PENDING", "WARNING")):
            raise ValueError("Invalid watchdog target identity or state")
        names.add(name.casefold())
        alerts = messages(target.get("alerts"))
        pending = messages(target.get("pending"))
        archives = target.get("archives")
        if not isinstance(archives, list) or any(not isinstance(a, dict) for a in archives):
            raise ValueError("Invalid watchdog archive records")
        if ((state == "OK" and (alerts or pending)) or
                (state == "PENDING" and (alerts or not pending)) or
                (state == "WARNING" and not alerts) or
                (state != "WARNING" and not archives)):
            warnings.append(f"{name}: watchdog status contradicts its evidence")
            state = "WARNING"
        states.append(state)
        managed, unmanaged = [], []
        for alert in alerts:
            match = MISSING_RE.fullmatch(alert)
            if match and (name, match.group(1)) in acknowledged and not acknowledgement_error:
                managed.append(alert)
            else:
                unmanaged.append(alert)
        # Never override a contradictory raw state or a target inspection error.
        action_state = ("WARNING" if unmanaged or (state == "WARNING" and not managed)
                        else "PENDING" if pending else "OK")
        action_states.append(action_state)
        label = action_state + ("*" if managed else "")
        labels.append(f"{name} {label}")
        lines += ["", f"{name}: {label}", f"Raw backup condition: {state}",
                  f"Archive records inspected: {len(archives)}"]
        for alert in unmanaged[:40]:
            lines.append(f"WARNING: {alert}")
        for alert in managed[:40]:
            lines.append(f"ACKNOWLEDGED (unresolved): {alert}")
        if len(unmanaged) > 40 or len(managed) > 40:
            lines.append("Additional findings retained in the local raw report.")
        for item in pending[:40]:
            lines.append(f"PENDING: {item}")
        if any(a.get("success_evidence") == "historical-not-available" for a in archives):
            lines.append("Historical task success evidence is unavailable; file presence is not proof of generation success.")
        if any(a.get("cloud_length_matches") is None for a in archives):
            lines.append("Some archive lengths could not be compared with a local copy.")
    aggregate = ("WARNING" if "WARNING" in states or not states else
                 "PENDING" if "PENDING" in states else "OK")
    top_alerts = messages(report.get("alerts"))
    if report.get("status") != aggregate or (aggregate != "WARNING" and top_alerts):
        warnings.append("Overall watchdog status contradicts the target reports")
    if not targets:
        warnings.extend(top_alerts)
    if forced_warning:
        warnings.append("Watchdog process error or unexpected exit")
    health_lines = []
    if local_health is not None:
        health_lines, health_alerts = local_health_summary(local_health)
        warnings.extend(health_alerts)
    health = ("WARNING" if warnings or "WARNING" in action_states or not action_states else
              "PENDING" if "PENDING" in action_states else "OK")
    if warnings:
        lines += ["", "Additional warnings:", *(f"- {a}" for a in warnings)]
    lines += health_lines
    if any(label.endswith("*") for label in labels):
        lines += ["", "* Historical missing cloud copies acknowledged by operator; not recovered or verified.",
                  "Raw watchdog findings and history remain unchanged."]
    lines += ["", "Windows sync-provider state is NOT independent verification of off-machine retrieval,",
              "decryption or restoration.", "Missing a daily heartbeat is itself a reason to investigate.",
              "This message contains no corpus contents or credentials."]
    # Preserve the existing inbox-filter prefix; list the target states explicitly.
    title = " | ".join(labels[:8]) or "WARNING"
    if warnings and labels:
        title = "WARNING | " + title
    subject = f"Cobble backup: {title} | {today}"
    return health, subject, "\n".join(lines) + "\n"


def report_summary(report_path, today, forced_warning=None, local_health=None,
                   acknowledged=frozenset(), acknowledgement_error=False, report_data=None):
    """Never include private corpus contents or SMTP credentials in email."""
    alerts = []
    state = "UNKNOWN"
    checked = "not available"
    total = 0
    try:
        report = (report_data if report_data is not None else
                  json.loads(Path(report_path).read_text(encoding="utf-8-sig")))
        if not isinstance(report, dict):
            raise ValueError("Unexpected report format")
        if report.get("schema") == "cobble.backup-watchdog.v1":
            return shared_report_summary(report, today, forced_warning, local_health,
                                         acknowledged, acknowledgement_error)
        if "schema" in report:
            raise ValueError("Unsupported watchdog report schema")
        state = report.get("status", "UNKNOWN")
        checked = report.get("checked_at_local", "not available")
        if not isinstance(checked, str) or checked[:10] != today:
            alerts.append("Watchdog report is missing or stale for today's check")
        original = report.get("alerts", [])
        if not isinstance(original, list) or any(not isinstance(a, str) for a in original):
            raise ValueError("Invalid watchdog alerts")
        # Keep email compact and prevent unexpected long/private contents.
        alerts.extend(a[:150] for a in original[:40])
        archives = report.get("archives", [])
        if not isinstance(archives, list):
            raise ValueError("Invalid archive list")
        total = len(archives)
        if state != "OK_LOCAL_AND_PROVIDER_SYNC":
            if not alerts:
                alerts.append("Watchdog reported non-healthy status")
        if state == "OK_LOCAL_AND_PROVIDER_SYNC" and original:
            alerts.append("Watchdog status contradicts its alert list")
    except (OSError, ValueError, TypeError, UnicodeError):
        alerts.append("Watchdog report missing, unreadable or malformed")
    if forced_warning:
        alerts.append("Watchdog process error or unexpected exit")
    if acknowledgement_error:
        alerts.append("Acknowledgement ledger unavailable or invalid; no findings suppressed")
    health_lines = []
    if local_health is not None:
        health_lines, health_alerts = local_health_summary(local_health)
        alerts.extend(health_alerts)
    health = "WARNING" if alerts else "OK"
    subject = f"Cobble backup: {health} | {today}"
    lines = [
        "Cobble nightly backup heartbeat",
        f"Date: {today}",
        f"Health: {health}",
        "Health reflects only checks performed; see untested paths below.",
        f"Windows watchdog status: {state}",
        f"Watchdog checked: {checked}",
        f"Archive records inspected: {total}",
        "",
        "Windows sync-provider status is NOT independent verification",
        "that a backup can be downloaded or decrypted off McKay.",
    ]
    if alerts:
        lines += ["", "Warnings:", *(f"- {a}" for a in alerts)]
    else:
        lines += ["", "No warnings from the checks performed."]
    lines += health_lines
    lines += [
        "",
        "Missing a daily heartbeat is itself a reason to investigate.",
        "This message contains no corpus contents or credentials.",
    ]
    return health, subject, "\n".join(lines) + "\n"


def send_mail(config, subject, body):
    recipients = _require_recipients(config["recipient"])
    message = EmailMessage()
    message["From"] = config["sender"]
    message["To"] = ", ".join(recipients)
    message["Subject"] = subject
    message.set_content(body)
    with smtplib.SMTP_SSL(
        config["smtp_host"], config["smtp_port"],
        context=ssl.create_default_context(), timeout=25,
    ) as server:
        server.login(config["username"], config["password"])
        refused = server.send_message(message, to_addrs=recipients)
        if refused:
            raise RuntimeError("SMTP recipient refused")
    # Accepted for delivery by SMTP is not proof of arrival in the inbox.
    print(f"Heartbeat accepted by SMTP server for {len(recipients)} recipient(s); inbox delivery unverified")


def self_test():
    import tempfile
    with tempfile.TemporaryDirectory() as d:
        report = Path(d) / "latest.json"
        today = "2026-11-27"
        report.write_text(json.dumps({
            "status": "OK_LOCAL_AND_PROVIDER_SYNC",
            "checked_at_local": today + "T09:00:00+11:00",
            "alerts": [], "archives": [{}, {}],
        }), encoding="utf-8")
        assert report_summary(report, today)[0] == "OK"
        report.write_text(json.dumps({
            "status": "WARNING",
            "checked_at_local": today + "T09:00:00+11:00",
            "alerts": ["Cloud delivery unconfirmed"], "archives": [],
        }), encoding="utf-8")
        assert report_summary(report, today)[0] == "WARNING"
        assert report_summary(report, "2026-11-28")[0] == "WARNING"
        assert report_summary(report, today, forced_warning=True)[0] == "WARNING"
        report.write_text(json.dumps({
            "status": "OK_LOCAL_AND_PROVIDER_SYNC",
            "checked_at_local": today + "T07:00:00+11:00",
            "alerts": [], "archives": [],
        }), encoding="utf-8")
        sources = {name: {"indexed": 1, "freshness": "counts_and_mtimes_match"}
                   for name in ("chatgpt", "github")}
        sources.update({name: {"indexed": 2, "freshness": "not_checked"}
                        for name in ("inkytech", "villagelink")})
        fixture = {"local_tunnel": "ready", "control_plane": "ok", "corpus": {
            "body": {"state": "local_store_reachable",
                     "disk_free_bytes": 75, "disk_total_bytes": 100},
            "index": {"state": "readable"},
            "sources": sources, "chatgpt_imports": {"state": "present"},
            "private_text": "NOT FOR EMAIL"}}
        health, _, body = report_summary(report, today, local_health=fixture)
        assert health == "OK"
        assert "not a remote round trip" in body and "not tested" in body
        assert "NOT FOR EMAIL" not in body
        fixture["corpus"]["sources"]["chatgpt"]["freshness"] = "possibly_stale_or_incomplete"
        assert report_summary(report, today, local_health=fixture)[0] == "WARNING"
        assert report_summary(report, today, local_health={
            "local_tunnel": "unavailable", "corpus": None})[0] == "WARNING"
        # The generic watchdog supports any named target, not just these two.
        def target(name, state):
            return {"name": name, "status": state,
                    "alerts": ["Missing local backup"] if state == "WARNING" else [],
                    "pending": ["Cloud delivery unconfirmed"] if state == "PENDING" else [],
                    "archives": [{"cloud_length_matches": True}]}
        generic = {"schema": "cobble.backup-watchdog.v1", "status": "PENDING",
                   "checked_at_local": today + "T07:00:00+11:00", "alerts": [],
                   "targets": [target("Alpha", "PENDING"), target("Beta", "PENDING")]}
        report.write_text(json.dumps(generic), encoding="utf-8")
        health, subject, body = report_summary(report, today)
        assert health == "PENDING" and "Alpha PENDING | Beta PENDING" in subject
        assert "PENDING: Cloud delivery unconfirmed" in body
        assert report_summary(report, "2026-11-28")[0] == "WARNING"
        assert report_summary(report, today, forced_warning=True)[0] == "WARNING"
        generic["targets"][0] = target("Alpha", "WARNING")
        generic["status"] = "WARNING"
        generic["alerts"] = ["Alpha: Missing local backup"]
        report.write_text(json.dumps(generic), encoding="utf-8")
        assert report_summary(report, today)[0] == "WARNING"
        generic["targets"] = [target("Alpha", "OK"), target("Beta", "OK")]
        generic["status"], generic["alerts"] = "OK", []
        report.write_text(json.dumps(generic), encoding="utf-8")
        assert report_summary(report, today)[0] == "OK"
        generic["targets"][1]["pending"] = ["unexpected pending"]
        report.write_text(json.dumps(generic), encoding="utf-8")
        assert report_summary(report, today)[0] == "WARNING"
        generic["targets"] = []
        report.write_text(json.dumps(generic), encoding="utf-8")
        assert report_summary(report, today)[0] == "WARNING"
        report.unlink()
        assert report_summary(report, today)[0] == "WARNING"
        acknowledgement_self_test(Path(d), today)
        recipients_self_test(Path(d))
    print("BACKUP EMAIL SELF-TEST PASS: healthy, warning, stale, forced error, missing, historical acknowledgements, recipients")


def recipients_self_test(folder):
    from unittest.mock import patch

    path = folder / "recipients.json"
    secret = path.with_suffix(".password")
    original = {"smtp_host": "example.test", "smtp_port": 465,
                "username": "sender@example.test", "sender": "sender@example.test",
                "recipient": "operator@example.test", "password_file": str(secret)}
    _write_private(path, json.dumps(original))
    # Configuration change must not require or touch a password file.
    assert _load_config_metadata(path)["recipient"] == [original["recipient"]]
    recipients = [original["recipient"], "chair1@example.test", "chair2@example.test"]
    set_recipients(path, recipients)
    updated = json.loads(path.read_text())
    assert updated == {**original, "recipient": recipients} and not secret.exists()
    assert path.stat().st_mode & 0o077 == 0
    for invalid in ([], ["operator@example.test", "OPERATOR@example.test"],
                    ["operator@example.test,other@example.test"], ["a\nb@example.test"]):
        try:
            set_recipients(path, invalid)
        except ValueError:
            assert json.loads(path.read_text()) == updated
        else:
            raise AssertionError("Invalid recipients accepted")
    _write_private(secret, "synthetic-password")
    config = load_config(path)
    with patch.object(smtplib, "SMTP_SSL") as smtp:
        server = smtp.return_value.__enter__.return_value
        server.send_message.return_value = {}
        send_mail(config, "Test", "Synthetic body")
        message = server.send_message.call_args.args[0]
        assert [a.addr_spec for a in message["To"].addresses] == recipients
        assert server.send_message.call_args.kwargs["to_addrs"] == recipients
        server.send_message.return_value = {recipients[-1]: (550, b"Refused")}
        try:
            send_mail(config, "Test", "Synthetic body")
        except RuntimeError:
            pass
        else:
            raise AssertionError("Partial delivery reported as success")
    assert secret.read_text() == "synthetic-password"


def acknowledgement_self_test(folder, today):
    old = "2026-11-12"
    path = folder / "acknowledgements.json"
    key = ("McKay", old)

    def target(name, missing=(), pending=(), other=()):
        alerts = [f"Cloud delivery unconfirmed (missing): {day}" for day in missing] + list(other)
        return {"name": name, "status": "WARNING" if alerts else "PENDING" if pending else "OK",
                "alerts": alerts, "pending": list(pending), "archives": [
                    {"date": day, "cloud_state": "missing" if day in missing else "synced"}
                    for day in (today, "2026-11-26", old)]}

    def report(*targets):
        states = [t["status"] for t in targets]
        return {"schema": "cobble.backup-watchdog.v1", "checked_at_local": today + "T07:00:00+11:00",
                "status": "WARNING" if "WARNING" in states else "PENDING" if "PENDING" in states else "OK",
                "targets": list(targets), "alerts": [f"{t['name']}: {a}" for t in targets for a in t["alerts"]]}

    initial = report(target("McKay", [old]), target("Loch"))
    assert manage_acknowledgements(path, initial, today)[:2] == ({key}, set())
    eligible, active, events = manage_acknowledgements(path, initial, today, "acknowledge", key, "Known gap")
    assert eligible == active == {key} and len(events) == 1
    assert path.stat().st_mode & 0o077 == 0
    health, title, body = shared_report_summary(initial, today, acknowledged=active)
    assert health == "OK" and "McKay OK*" in title and "ACKNOWLEDGED (unresolved)" in body
    assert "Raw backup condition: WARNING" in body and initial["status"] == "WARNING"
    assert "Known gap" not in body  # local notes never emailed
    assert shared_report_summary(initial, today, forced_warning=True, acknowledged=active)[0] == "WARNING"
    for changed in (
            report(target("McKay", [old, "2026-11-26"]), target("Loch")),
            report(target("McKay", [old]), target("Loch", [old])),
            report(target("McKay", [old], other=[f"Cloud copy has different length: {old}"])),
            report(target("McKay", [old, today])),
    ):
        e, a, _ = manage_acknowledgements(path, changed, today)
        assert shared_report_summary(changed, today, acknowledged=e & a)[0] == "WARNING"
        assert ("McKay", today) not in e
    pending = report(target("McKay", [old], pending=["Current delivery pending"]))
    assert shared_report_summary(pending, today, acknowledged=active)[0] == "PENDING"
    unobservable = report(target("McKay", [old], other=["Cloud backup directory unavailable"]))
    e, a, _ = manage_acknowledgements(path, unobservable, today)
    assert not e and a == {key}
    for bad in ({**initial, "checked_at_local": "2026-11-26"}, {**initial, "alerts": []}):
        try:
            manage_acknowledgements(path, bad, today)
        except ValueError:
            pass
        else:
            raise AssertionError("Unsafe report accepted")
    assert shared_report_summary(initial, today, acknowledged=active, acknowledgement_error=True)[0] == "WARNING"
    # Recovery, recurrence, explicit reversal, ageing out, corrupt ledger.
    recovered = report(target("McKay"))
    _, a, history = manage_acknowledgements(path, recovered, today)
    assert not a and history[-1]["action"] == "retire"
    e, a, _ = manage_acknowledgements(path, initial, today)
    assert e == {key} and not a
    manage_acknowledgements(path, initial, today, "acknowledge", key, "Again reviewed")
    _, a, history = manage_acknowledgements(path, action="revoke", key=key)
    assert not a and history[-1]["action"] == "revoke"
    manage_acknowledgements(path, initial, today, "acknowledge", key, "Known gap")
    aged = target("McKay")
    aged["archives"] = aged["archives"][:2]
    _, a, history = manage_acknowledgements(path, report(aged), today)
    assert not a and history[-1]["action"] == "retire"
    assert [x["action"] for x in history] == ["acknowledge", "retire", "acknowledge", "revoke", "acknowledge", "retire"]
    path.write_text("malformed", encoding="utf-8")
    try:
        manage_acknowledgements(path, initial, today)
    except ValueError:
        pass
    else:
        raise AssertionError("Malformed ledger accepted")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--setup", action="store_true")
    mode.add_argument("--self-test", action="store_true")
    mode.add_argument("--test-mail", action="store_true")
    mode.add_argument("--send", action="store_true")
    mode.add_argument("--set-recipients", action="store_true", help="Replace the configured recipient list without touching credentials")
    mode.add_argument("--ack-review", action="store_true", help="Review current eligible findings and local history")
    mode.add_argument("--acknowledge", action="store_true", help="Acknowledge one dated historical missing cloud copy")
    mode.add_argument("--revoke-acknowledgement", action="store_true", help="Restore alerting for one acknowledged finding")
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    parser.add_argument("--acknowledgements", type=Path, default=DEFAULT_ACKS)
    parser.add_argument("--target")
    parser.add_argument("--date")
    parser.add_argument("--reason", default="")
    parser.add_argument("--smtp-host")
    parser.add_argument("--smtp-port", type=int, default=465)
    parser.add_argument("--username")
    parser.add_argument("--sender")
    parser.add_argument("--recipient", action="append", help="Bare email address; repeat for multiple recipients")
    parser.add_argument("--report", type=Path)
    parser.add_argument("--watchdog-error", action="store_true")
    args = parser.parse_args()
    if args.self_test:
        self_test()
        return
    if args.set_recipients:
        if not args.recipient:
            parser.error("--set-recipients requires at least one --recipient")
        set_recipients(args.config, args.recipient)
        return
    today = datetime.now().astimezone().date().isoformat()
    if args.ack_review or args.acknowledge or args.revoke_acknowledgement:
        if not args.revoke_acknowledgement and args.report is None:
            parser.error("--ack-review and --acknowledge require today's --report")
        if (args.acknowledge or args.revoke_acknowledgement) and not (args.target and args.date):
            parser.error("An acknowledgement change requires --target and --date")
        if args.acknowledge and not args.reason.strip():
            parser.error("--acknowledge requires --reason")
        report = (json.loads(args.report.read_text(encoding="utf-8-sig"))
                  if args.report is not None else None)
        action = "acknowledge" if args.acknowledge else "revoke" if args.revoke_acknowledgement else None
        eligible, active, events = manage_acknowledgements(
            args.acknowledgements, report, today, action, (args.target, args.date), args.reason)
        view = {"eligible_unacknowledged": sorted(eligible - active),
                "active_acknowledgements": sorted(active), "history": events}
        if report is not None:
            state, subject, _ = shared_report_summary(report, today, acknowledged=eligible & active)
            view.update(raw_status=report["status"], backup_alert_status=state,
                        backup_alert_subject=subject, scope="Backup findings only; other local health checks still apply to email")
        print(json.dumps(view, indent=2))
        return
    if args.setup:
        if not all((args.smtp_host, args.username, args.sender, args.recipient)):
            parser.error("--setup requires --smtp-host, --username, --sender and --recipient")
        configure(args)
        return
    cfg = load_config(args.config)
    if args.test_mail:
        subject = "Cobble backup: TEST heartbeat"
        body = "This is a one-off email delivery test. No backup archives were accessed.\n"
    else:
        if args.report is None:
            parser.error("--send requires --report")
        acknowledged, ack_error, report = set(), False, None
        if not args.watchdog_error:
            try:
                report = json.loads(args.report.read_text(encoding="utf-8-sig"))
                if isinstance(report, dict) and report.get("schema") == "cobble.backup-watchdog.v1":
                    eligible, active, _ = manage_acknowledgements(args.acknowledgements, report, today)
                    acknowledged = eligible & active
            except (OSError, ValueError, TypeError, KeyError, AttributeError):
                ack_error = True
                acknowledged = set()
        _, subject, body = report_summary(
            args.report, today, forced_warning=args.watchdog_error, local_health=collect_local_health(),
            acknowledged=acknowledged, acknowledgement_error=ack_error, report_data=report,
        )
    send_mail(cfg, subject, body)


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        # Never echo a credential, mail body or provider exception message.
        print(f"BACKUP HEARTBEAT ERROR: {type(exc).__name__}", file=sys.stderr)
        sys.exit(3)

