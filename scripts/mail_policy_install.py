"""Install Inky Tech's common mail policy into one habitat, checked first.

    PYTHONPATH=src python3 scripts/mail_policy_install.py \
        --store /home/rosalind/cobble-rosalind \
        --policy /tmp/correspondence-policy.json \
        --expect-sha256 <hash from the InkyTech repo>

The common policy's source of truth is the private InkyTech repository. This
script refuses to install unless the file's SHA-256 matches the hash recorded
there, the file parses as a version 2 common policy, and it validates together
with this habitat's own local.json (signature and health counterpart). It
then installs the exact bytes as <store>/mail/policy.json, private and atomic.
Run it as the habitat user, then restart the mail adapter: a running adapter
refuses on purpose once its policy changes.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import sys

from cobble.mail_adapter import _check_private_dir, _read_private, _write_private
from cobble.mail_policy import MailPolicy, PolicyError


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--store", required=True, type=Path)
    parser.add_argument("--policy", required=True, type=Path)
    parser.add_argument("--expect-sha256", required=True)
    args = parser.parse_args()

    mail = args.store.expanduser().resolve() / "mail"
    _check_private_dir(mail)
    raw = args.policy.read_bytes()
    digest = hashlib.sha256(raw).hexdigest()
    if digest != args.expect_sha256.strip().lower():
        sys.exit(f"REFUSED: sha256 is {digest}, not the expected hash. Nothing installed.")
    try:
        if json.loads(raw).get("version") != 2:
            sys.exit("REFUSED: not a version 2 common policy. Nothing installed.")
        local_path = mail / "local.json"
        local_raw = _read_private(local_path) if os.path.lexists(local_path) else None
        if local_raw is None:
            sys.exit("REFUSED: this habitat has no mail/local.json yet. Nothing installed.")
        policy = MailPolicy.from_bytes(raw, local_raw)
    except (PolicyError, PermissionError, ValueError) as exc:
        sys.exit(f"REFUSED: {exc}. Nothing installed.")
    _write_private(mail / "policy.json", raw)
    print(f"Installed common policy {digest[:12]}… (version {policy.version}).")
    print("Restart the mail adapter (restart Claude Desktop) to use it.")


if __name__ == "__main__":
    main()
