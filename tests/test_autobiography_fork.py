"""Synthetic autobiography fork rehearsal.

No production stores, credentials, network or live Rooms.
"""

import hashlib
import json
import shutil
import tempfile
import unittest
from pathlib import Path

from cobble.instance_identity import adopt_snug, load, provision
from cobble.local_search import build, search
from cobble.openai_export import import_export
from test_openai_export import conversation, make_export


def digest(value):
    encoded = json.dumps(
        value, ensure_ascii=False, sort_keys=True,
        separators=(",", ":")
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def history(store, cid):
    base = store / "openai" / "conversations" / cid
    return {
        p.name: json.loads(p.read_text())
        for p in sorted((base / "versions").glob("*.json"))
    }


def manifest(store, approved):
    result = {}
    for cid in sorted(approved):
        result[cid] = {
            version: {
                "record_sha256": digest(record),
                "nodes": {
                    nid: digest(node)
                    for nid, node in record["mapping"].items()
                },
            }
            for version, record in history(store, cid).items()
        }
    return result


class AutobiographyFork(unittest.TestCase):

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

        # Host: McKay. Habitat: Snug. Chair: Joe.
        self.snug = self.root / "mckay" / "cobble-data"
        (self.snug / "snug/live").mkdir(parents=True)
        build(self.snug, self.snug / "index/search.sqlite3")
        adopt_snug(self.snug)

        # Host: Spion Kopje. Habitat: provisional Nook.
        # Chair: Puck. Retain legacy identity representation.
        self.nook = self.root / "spion-kopje" / "cobble-puck"
        self.nook.parent.mkdir()
        provision(self.nook, "Puck")

    def ingest(self, store, name, records):
        archive = self.root / (name + ".zip")
        make_export(archive, records)
        return import_export(archive, store)

    def test_shared_past_independent_future(self):
        shared = conversation("shared", "Shared autobiography", 2)
        private = conversation("excluded", "Unshared history", 1)
        private["mapping"]["node-0"]["message"]["content"]["parts"] = [
            "excludedvioletmemory"
        ]

        self.ingest(self.snug, "first", [shared, private])

        revised = conversation(
            "shared", "Shared autobiography", 3, updated=2
        )
        self.ingest(self.snug, "second", [revised, private])

        # Existing Nook memory and operational state.
        resident = conversation("resident", "Nook prior memory")
        self.ingest(self.nook, "resident", [resident])

        (self.snug / "mail").mkdir()
        (self.snug / "mail/marker").write_text("source only")
        (self.nook / "mail").mkdir()
        (self.nook / "mail/marker").write_text("destination only")

        identities = (load(self.snug), load(self.nook))
        self.assertNotEqual(
            identities[0]["instance_id"],
            identities[1]["instance_id"]
        )

        # Explicit synthetic approval, not account ownership.
        approved = ["shared"]
        frozen = manifest(self.snug, approved)

        # Rehearsal only: copy approved conversation directories.
        for cid in approved:
            relative = Path("openai/conversations") / cid
            shutil.copytree(
                self.snug / relative,
                self.nook / relative
            )

        self.assertEqual(manifest(self.nook, approved), frozen)
        self.assertEqual(len(history(self.nook, "shared")), 2)
        self.assertFalse(history(self.nook, "excluded"))
        self.assertTrue(history(self.nook, "resident"))

        for store in (self.snug, self.nook):
            path = store / "autobiography-branch.json"
            with path.open("x") as stream:
                json.dump(frozen, stream, sort_keys=True)

        # Independent post-fork memories.
        for store, cid, marker in (
            (self.snug, "joe-private", "snugambermemory"),
            (self.nook, "puck-private", "nookquartzmemory"),
        ):
            record = conversation(cid, marker)
            record["mapping"]["node-0"]["message"]["content"]["parts"] = [
                marker
            ]
            self.ingest(store, cid, [record])
            build(store, store / "index/search.sqlite3")

        snug_index = self.snug / "index/search.sqlite3"
        nook_index = self.nook / "index/search.sqlite3"

        self.assertTrue(search(snug_index, "snugambermemory"))
        self.assertFalse(search(nook_index, "snugambermemory"))
        self.assertTrue(search(nook_index, "nookquartzmemory"))
        self.assertFalse(search(snug_index, "nookquartzmemory"))
        self.assertFalse(search(nook_index, "excludedvioletmemory"))

        self.assertEqual(
            (load(self.snug), load(self.nook)), identities
        )
        self.assertEqual(
            (self.nook / "mail/marker").read_text(),
            "destination only"
        )
        self.assertEqual(
            (self.snug / "autobiography-branch.json").read_bytes(),
            (self.nook / "autobiography-branch.json").read_bytes()
        )


    def test_continued_conversation(self):
        import copy

        original = conversation("shared", "Our history", 2)
        self.ingest(self.snug, "original", [original])

        relative = Path("openai/conversations/shared")
        shutil.copytree(
            self.snug / relative,
            self.nook / relative
        )

        frozen = manifest(self.snug, ["shared"])
        original_versions = history(self.snug, "shared")

        continued = conversation(
            "shared", "Our history", 3, updated=2
        )
        continued["mapping"]["node-2"]["message"]["content"]["parts"] = [
            "continuedsilvermemory"
        ]

        edited = copy.deepcopy(continued)
        edited["update_time"] = 3
        edited["mapping"]["node-1"]["message"]["content"]["parts"] = [
            "editedcoppermemory"
        ]
        edited["mapping"]["alternative-2"] = {
            "id": "alternative-2",
            "parent": "node-1",
            "message": {
                "content": {"parts": ["alternativegoldmemory"]}
            }
        }
        edited["current_node"] = "alternative-2"

        private = conversation("private", "Private Joe memory")
        private["mapping"]["node-0"]["message"]["content"]["parts"] = [
            "unsharedvioletmemory"
        ]

        # Snug receives the complete synthetic export.
        self.ingest(self.snug, "continued", [continued, private])
        self.ingest(self.snug, "edited", [edited, private])

        # Nook has not yet authorised the new material.
        self.assertEqual(
            manifest(self.nook, ["shared"]), frozen
        )

        # Explicitly selected revisions only.
        self.ingest(self.nook, "approved-continued", [continued])
        self.ingest(self.nook, "approved-edited", [edited])

        for store in (self.snug, self.nook):
            versions = history(store, "shared")
            self.assertEqual(len(versions), 3)

            for name, record in original_versions.items():
                self.assertEqual(versions[name], record)

            self.assertIn(continued, versions.values())
            self.assertIn(edited, versions.values())

            build(store, store / "index/search.sqlite3")

        self.assertEqual(
            history(self.snug, "shared"),
            history(self.nook, "shared")
        )

        index = self.nook / "index/search.sqlite3"

        for term in (
            "continuedsilvermemory",
            "editedcoppermemory",
            "alternativegoldmemory",
        ):
            self.assertTrue(search(index, term))

        self.assertFalse(search(index, "unsharedvioletmemory"))
        self.assertFalse(history(self.nook, "private"))

        # Repeated ingestion does not duplicate history.
        result = self.ingest(self.nook, "repeat", [edited])
        self.assertEqual(len(history(self.nook, "shared")), 3)


    def test_fork_plan(self):
        from cobble.autobiography_fork import plan_fork

        shared = conversation("shared", "Approved", 2)
        excluded = conversation("excluded", "Not approved")

        self.ingest(self.snug, "initial", [shared, excluded])

        revised = conversation("shared", "Approved", 3, updated=2)
        self.ingest(self.snug, "revision", [revised, excluded])

        plan = plan_fork(self.snug, self.nook, ["shared"])

        self.assertEqual(
            plan["source_instance_id"],
            load(self.snug)["instance_id"]
        )
        self.assertEqual(
            plan["destination_instance_id"],
            load(self.nook)["instance_id"]
        )

        self.assertEqual(set(plan["conversations"]), {"shared"})

        entry = plan["conversations"]["shared"]
        self.assertEqual(len(entry["versions"]), 2)
        self.assertIn(entry["latest"], entry["versions"])

        self.assertEqual(
            sorted(len(v["nodes"]) for v in entry["versions"].values()),
            [2, 3]
        )

        self.assertTrue(plan["created_utc"].endswith("+00:00"))

        # Planning has not transferred anything.
        self.assertFalse((self.nook / "openai").exists())

        with self.assertRaises(ValueError):
            plan_fork(self.snug, self.snug, ["shared"])

        with self.assertRaises(ValueError):
            plan_fork(self.snug, self.nook, ["../private"])

        with self.assertRaises(ValueError):
            plan_fork(self.snug, self.nook, [])

        with self.assertRaises(ValueError):
            plan_fork(self.snug, self.nook, ["shared", "shared"])


    def test_frozen_manifest_validation(self):
        import copy
        from cobble.autobiography_fork import (
            digest, plan_fork, validate_fork
        )

        shared = conversation("shared", "Approved", 2)
        self.ingest(self.snug, "initial", [shared])

        plan = plan_fork(self.snug, self.nook, ["shared"])
        fingerprint = digest(plan)

        self.assertTrue(validate_fork(
            self.snug, self.nook, plan, fingerprint
        ))

        # Altering the manifest invalidates approval.
        altered = copy.deepcopy(plan)
        altered["created_utc"] = "altered"

        with self.assertRaisesRegex(ValueError, "hash mismatch"):
            validate_fork(
                self.snug, self.nook, altered, fingerprint
            )

        # Reversing the parties is not authorised.
        with self.assertRaises(ValueError):
            validate_fork(
                self.nook, self.snug, plan, fingerprint
            )

        # A destination collision must not overwrite memory.
        self.ingest(self.nook, "collision", [shared])
        before = history(self.nook, "shared")

        with self.assertRaisesRegex(ValueError, "collision"):
            validate_fork(
                self.snug, self.nook, plan, fingerprint
            )

        self.assertEqual(history(self.nook, "shared"), before)

        # A subsequent source revision requires fresh approval.
        revised = conversation("shared", "Approved", 3, updated=2)
        self.ingest(self.snug, "revision", [revised])

        with self.assertRaisesRegex(ValueError, "no longer matches"):
            validate_fork(
                self.snug, self.nook, plan, fingerprint
            )

    def test_corrupt_source_version(self):
        from cobble.autobiography_fork import plan_fork

        shared = conversation("shared", "Approved")
        self.ingest(self.snug, "initial", [shared])

        versions = (
            self.snug / "openai/conversations/shared/versions"
        )
        version = next(versions.glob("*.json"))
        version.write_bytes(version.read_bytes() + b" ")

        with self.assertRaisesRegex(ValueError, "hash mismatch"):
            plan_fork(self.snug, self.nook, ["shared"])


    def test_execute_fork(self):
        from cobble.autobiography_fork import (
            digest, encode, execute_fork, plan_fork
        )

        shared = conversation("shared", "Approved", 2)
        excluded = conversation("excluded", "Not approved")
        resident = conversation("resident", "Existing memory")

        self.ingest(self.snug, "source", [shared, excluded])
        self.ingest(self.nook, "destination", [resident])

        # Synthetic authority and credential sentinels.
        for store, value in (
            (self.snug, "source"),
            (self.nook, "destination"),
        ):
            for name in (
                "credentials.json",
                "grants.json",
                "mail-policy.json",
            ):
                (store / name).write_text(value)

        # An unenumerated file inside an approved directory
        # must not hitch a ride.
        extra = (
            self.snug / "openai/conversations/shared/extra.txt"
        )
        extra.write_text("not authorised")

        identities = (load(self.snug), load(self.nook))
        resident_before = history(self.nook, "resident")

        plan = plan_fork(self.snug, self.nook, ["shared"])
        fingerprint = digest(plan)

        receipt = execute_fork(
            self.snug, self.nook, plan, fingerprint
        )

        self.assertEqual(receipt.read_bytes(), encode(plan))

        self.assertEqual(
            history(self.snug, "shared"),
            history(self.nook, "shared")
        )
        self.assertEqual(
            history(self.nook, "resident"), resident_before
        )
        self.assertFalse(history(self.nook, "excluded"))

        self.assertFalse(
            (self.nook / extra.relative_to(self.snug)).exists()
        )

        self.assertEqual(
            (load(self.snug), load(self.nook)), identities
        )

        for name in (
            "credentials.json",
            "grants.json",
            "mail-policy.json",
        ):
            self.assertEqual(
                (self.nook / name).read_text(), "destination"
            )

        self.assertFalse(list(self.nook.glob(".fork-stage-*")))

    def test_execute_fork_rollback(self):
        from unittest.mock import patch
        from cobble.autobiography_fork import (
            digest, execute_fork, plan_fork
        )

        records = [
            conversation("first", "First approved"),
            conversation("second", "Second approved"),
        ]

        self.ingest(self.snug, "source", records)
        self.ingest(
            self.nook, "resident",
            [conversation("resident", "Existing memory")]
        )

        def snapshot(store):
            return {
                str(p.relative_to(store)): p.read_bytes()
                for p in store.rglob("*")
                if p.is_file()
            }

        before = snapshot(self.nook)
        source_before = snapshot(self.snug)

        plan = plan_fork(
            self.snug, self.nook, ["first", "second"]
        )

        real_copytree = shutil.copytree

        def interrupted_copy(src, dst, *args, **kwargs):
            if Path(dst).name == "second":
                (Path(dst) / "partial").write_text("partial")
                raise OSError("Injected installation failure")

            return real_copytree(src, dst, *args, **kwargs)

        with patch(
            "shutil.copytree", side_effect=interrupted_copy
        ):
            with self.assertRaisesRegex(OSError, "Injected"):
                execute_fork(
                    self.snug, self.nook, plan, digest(plan)
                )

        self.assertEqual(snapshot(self.nook), before)
        self.assertEqual(snapshot(self.snug), source_before)
        self.assertFalse(list(self.nook.glob(".fork-stage-*")))
        self.assertFalse(
            (self.nook / "autobiography-forks").exists()
        )


if __name__ == "__main__":
    unittest.main()
