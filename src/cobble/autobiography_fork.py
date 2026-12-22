"""Explicitly authorised autobiography inheritance.

Planning only. No production transfer or authority migration.
"""

import json
from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path

from cobble.instance_identity import load
from cobble.openai_export import SAFE_ID


def encode(value):
    return (
        json.dumps(
            value, ensure_ascii=False, sort_keys=True,
            separators=(",", ":")
        ) + "\n"
    ).encode("utf-8")


def digest(value):
    return sha256(encode(value)).hexdigest()


def ordinary_file(path):
    if (
        path.is_symlink()
        or path.resolve() != path.absolute()
        or not path.is_file()
    ):
        raise ValueError(f"Unsafe or missing file: {path}")
    return path.read_bytes()


def conversation_inventory(store, cid):
    if not isinstance(cid, str) or not SAFE_ID.fullmatch(cid):
        raise ValueError("Invalid conversation ID")

    base = Path(store) / "openai" / "conversations" / cid
    pointer = json.loads(ordinary_file(base / "latest.json"))

    versions = {}
    for path in sorted((base / "versions").glob("*.json")):
        raw = ordinary_file(path)
        fingerprint = sha256(raw).hexdigest()

        if path.name != fingerprint + ".json":
            raise ValueError("Conversation version hash mismatch")

        record = json.loads(raw)
        if (record.get("conversation_id") or record.get("id")) != cid:
            raise ValueError("Conversation identity mismatch")

        mapping = record.get("mapping")
        if not isinstance(mapping, dict):
            raise ValueError("Missing conversation mapping")

        versions[fingerprint] = {
            "nodes": {
                nid: digest(node)
                for nid, node in sorted(mapping.items())
            }
        }

    latest = pointer["sha256"]

    if latest not in versions:
        raise ValueError("Latest version is missing")

    if pointer["version"] != "versions/" + latest + ".json":
        raise ValueError("Invalid latest pointer")

    return {
        "latest": latest,
        "pointer_sha256": digest(pointer),
        "versions": versions,
    }


def plan_fork(source, destination, approved):
    source = Path(source).expanduser().absolute()
    destination = Path(destination).expanduser().absolute()

    origin = load(source)
    recipient = load(destination)

    if not origin or not recipient:
        raise ValueError("Both habitats require existing identities")

    if origin["instance_id"] == recipient["instance_id"]:
        raise ValueError("Fork requires distinct habitat identities")

    if (
        source == destination
        or source in destination.parents
        or destination in source.parents
    ):
        raise ValueError("Habitat stores must be independent")

    if isinstance(approved, str):
        raise ValueError("Expected an explicit list of IDs")

    approved = list(approved)

    if not approved or len(set(approved)) != len(approved):
        raise ValueError("Expected unique approved conversations")

    records = {
        cid: conversation_inventory(source, cid)
        for cid in sorted(approved)
    }

    return {
        "format": "cobble.autobiography-fork.v1",
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "source_instance_id": origin["instance_id"],
        "destination_instance_id": recipient["instance_id"],
        "conversations": records,
    }


def validate_fork(source, destination, plan, approved_digest):
    """Validate a previously approved plan without writing anything."""

    if digest(plan) != approved_digest:
        raise ValueError("Approved manifest hash mismatch")

    if plan.get("format") != "cobble.autobiography-fork.v1":
        raise ValueError("Unsupported manifest format")

    current = plan_fork(
        source, destination, list(plan["conversations"])
    )

    for field in (
        "source_instance_id",
        "destination_instance_id",
        "conversations",
    ):
        if current[field] != plan[field]:
            raise ValueError(f"Manifest no longer matches: {field}")

    base = (
        Path(destination).expanduser().absolute()
        / "openai" / "conversations"
    )

    if base.resolve() != base:
        raise ValueError("Unsafe destination path")

    for cid in plan["conversations"]:
        target = base / cid
        if target.exists() or target.is_symlink():
            raise ValueError(f"Destination collision: {cid}")

    return True


def execute_fork(source, destination, plan, approved_digest):
    """Offline fork rehearsal. Both stores must be quiescent."""

    import shutil
    import tempfile

    from cobble.openai_export import _atomic_write

    source = Path(source).expanduser().absolute()
    destination = Path(destination).expanduser().absolute()

    validate_fork(source, destination, plan, approved_digest)

    relative = Path("openai/conversations")
    receipt_dir = destination / "autobiography-forks"
    receipt = receipt_dir / (approved_digest + ".json")

    if receipt_dir.resolve() != receipt_dir:
        raise ValueError("Unsafe receipt directory")

    if receipt.exists() or receipt.is_symlink():
        raise ValueError("Fork receipt already exists")

    installed = []
    created_dirs = []
    receipt_written = False

    def ensure_directory(path):
        if path.exists():
            if not path.is_dir() or path.resolve() != path:
                raise ValueError(f"Unsafe directory: {path}")
            return

        ensure_directory(path.parent)
        path.mkdir(mode=0o700)
        created_dirs.append(path)

    with tempfile.TemporaryDirectory(
        prefix=".fork-stage-", dir=destination
    ) as temporary:
        stage = Path(temporary)

        # Copy only the explicitly enumerated files.
        for cid, entry in plan["conversations"].items():
            original = source / relative / cid
            target = stage / relative / cid

            (target / "versions").mkdir(
                parents=True, mode=0o700
            )

            for fingerprint in entry["versions"]:
                filename = fingerprint + ".json"
                raw = ordinary_file(
                    original / "versions" / filename
                )

                if sha256(raw).hexdigest() != fingerprint:
                    raise ValueError("Source changed during staging")

                _atomic_write(
                    target / "versions" / filename, raw
                )

            pointer = ordinary_file(original / "latest.json")
            _atomic_write(target / "latest.json", pointer)

            if conversation_inventory(stage, cid) != entry:
                raise ValueError("Staged inventory mismatch")

        # Recheck before installing anything.
        validate_fork(
            source, destination, plan, approved_digest
        )

        try:
            ensure_directory(destination / relative)
            ensure_directory(receipt_dir)

            for cid in plan["conversations"]:
                target = destination / relative / cid

                if target.exists() or target.is_symlink():
                    raise ValueError(f"Destination collision: {cid}")

                target.mkdir(mode=0o700)
                installed.append(target)

                shutil.copytree(
                    stage / relative / cid,
                    target,
                    dirs_exist_ok=True
                )

                if conversation_inventory(destination, cid) != (
                    plan["conversations"][cid]
                ):
                    raise ValueError("Installed inventory mismatch")

            # Record the identical approved manifest.
            with receipt.open("xb") as stream:
                receipt_written = True
                receipt.chmod(0o600)
                stream.write(encode(plan))

        except BaseException:
            if receipt_written:
                receipt.unlink(missing_ok=True)

            for target in reversed(installed):
                shutil.rmtree(target)

            for directory in reversed(created_dirs):
                directory.rmdir()

            raise

    return receipt
