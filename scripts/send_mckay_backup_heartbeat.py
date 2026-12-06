#!/usr/bin/env python3
"""Daily Cobble backup heartbeat over an existing authenticated SMTP account.

No external calls unless --send or --test-mail is explicitly selected.
Credentials are provisioned interactively to a mode-0600 local file
outside Git and outside the five-directory encrypted backup set.
"""
import argparse
from datetime import datetime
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
EMAIL_RE = re.compile(r"^[^\s@<>]+@[^\s@<>]+\.[^\s@<>]+$")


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
    recipient = _require_email(args.recipient)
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


def load_config(path):
    cfg = json.loads(_read_private(path))
    if not isinstance(cfg, dict) or set(cfg) != {
        "smtp_host", "smtp_port", "username", "sender", "recipient", "password_file"
    }:
        raise ValueError("Unexpected heartbeat configuration")
    for k in ("username", "sender", "recipient"):
        _require_email(cfg[k])
    if not isinstance(cfg["smtp_host"], str) or not re.fullmatch(r"[a-zA-Z0-9.-]+", cfg["smtp_host"]):
        raise ValueError("Invalid SMTP hostname")
    if not isinstance(cfg["smtp_port"], int) or not 1 <= cfg["smtp_port"] <= 65535:
        raise ValueError("Invalid SMTP port")
    secret = Path(cfg["password_file"])
    if not secret.is_absolute() or secret.parent != path.parent:
        raise ValueError("Password file must be next to the private configuration")
    cfg["password"] = _read_private(secret)
    return cfg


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


def shared_report_summary(report, today, forced_warning=None, local_health=None):
    """Render the generic observer schema without inventing recovery assurance."""
    warnings = []
    labels = []
    lines = ["Cobble nightly backup heartbeat", f"Date: {today}"]
    states = []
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
        return [x.replace("\r", " ").replace("\n", " ")[:150] for x in values[:40]]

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
        labels.append(f"{name} {state}")
        lines += ["", f"{name}: {state}", f"Archive records inspected: {len(archives)}"]
        for alert in alerts:
            lines.append(f"WARNING: {alert}")
        for item in pending:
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
    health = "WARNING" if warnings else aggregate
    if warnings:
        lines += ["", "Additional warnings:", *(f"- {a}" for a in warnings)]
    lines += health_lines
    lines += ["", "Windows sync-provider state is NOT independent verification of off-machine retrieval,",
              "decryption or restoration.", "Missing a daily heartbeat is itself a reason to investigate.",
              "This message contains no corpus contents or credentials."]
    # Preserve the existing inbox-filter prefix; list the target states explicitly.
    title = " | ".join(labels[:8]) or "WARNING"
    if warnings and labels:
        title = "WARNING | " + title
    subject = f"Cobble backup: {title} | {today}"
    return health, subject, "\n".join(lines) + "\n"


def report_summary(report_path, today, forced_warning=None, local_health=None):
    """Never include private corpus contents or SMTP credentials in email."""
    alerts = []
    state = "UNKNOWN"
    checked = "not available"
    total = 0
    try:
        report = json.loads(Path(report_path).read_text(encoding="utf-8-sig"))
        if not isinstance(report, dict):
            raise ValueError("Unexpected report format")
        if report.get("schema") == "cobble.backup-watchdog.v1":
            return shared_report_summary(report, today, forced_warning, local_health)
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
    message = EmailMessage()
    message["From"] = config["sender"]
    message["To"] = config["recipient"]
    message["Subject"] = subject
    message.set_content(body)
    with smtplib.SMTP_SSL(
        config["smtp_host"], config["smtp_port"],
        context=ssl.create_default_context(), timeout=25,
    ) as server:
        server.login(config["username"], config["password"])
        refused = server.send_message(message)
        if refused:
            raise RuntimeError("SMTP recipient refused")
    # Accepted for delivery by SMTP is not proof of arrival in the inbox.
    print("Heartbeat accepted by SMTP server; inbox delivery unverified")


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
    print("BACKUP EMAIL SELF-TEST PASS: healthy, warning, stale, forced error, missing")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--setup", action="store_true")
    mode.add_argument("--self-test", action="store_true")
    mode.add_argument("--test-mail", action="store_true")
    mode.add_argument("--send", action="store_true")
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    parser.add_argument("--smtp-host")
    parser.add_argument("--smtp-port", type=int, default=465)
    parser.add_argument("--username")
    parser.add_argument("--sender")
    parser.add_argument("--recipient")
    parser.add_argument("--report", type=Path)
    parser.add_argument("--watchdog-error", action="store_true")
    args = parser.parse_args()
    if args.self_test:
        self_test()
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
        _, subject, body = report_summary(
            args.report, datetime.now().astimezone().date().isoformat(),
            forced_warning=args.watchdog_error, local_health=collect_local_health(),
        )
    send_mail(cfg, subject, body)


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        # Never echo a credential, mail body or provider exception message.
        print(f"BACKUP HEARTBEAT ERROR: {type(exc).__name__}", file=sys.stderr)
        sys.exit(3)
