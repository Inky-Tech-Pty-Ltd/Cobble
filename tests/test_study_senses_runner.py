"""Synthetic tests for scripts/run_study_senses.sh and its shared lock with
scripts/run_github_sync.sh. Stub importers only: no network, no real data."""
import fcntl
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
STUB = '''#!/usr/bin/env bash
{ printf '%s token=%s github_token=%s prompt=%s args=%s\\n' "$NAME" "${GH_TOKEN:+set}" "${GITHUB_TOKEN:+set}" "${GIT_TERMINAL_PROMPT:-unset}" "$*"; } >> "$CALLS"
exit "${EXIT:-0}"
'''
PY_STUB = '''import os, sys
with open(os.environ["CALLS"], "a") as f:
    f.write("%s token=%s github_token=%s args=%s\\n" % (NAME, "set" if os.environ.get("GH_TOKEN") else "",
            "set" if os.environ.get("GITHUB_TOKEN") else "", " ".join(sys.argv[1:])))
sys.exit(int(os.environ.get(NAME.upper() + "_EXIT", "0")))
'''


@unittest.skipUnless(shutil.which("flock") and shutil.which("bash"), "needs bash and flock")
class StudySensesRunnerTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        scripts = self.root / "repo" / "scripts"
        scripts.mkdir(parents=True)
        (self.root / "repo" / "src").mkdir()
        for name in ("run_study_senses.sh", "run_github_sync.sh"):
            shutil.copy(REPO / "scripts" / name, scripts / name)
        (scripts / "sync_github_corpus.sh").write_text(STUB.replace("$NAME", "github"))
        for name in ("import_mail", "search_cobble"):
            short = "mail" if name == "import_mail" else "search"
            (scripts / f"{name}.py").write_text(f"NAME = {short!r}\n" + PY_STUB)
        self.home = self.root / "home"
        self.home.mkdir()
        self.calls = self.root / "calls.log"
        self.calls.touch()

    def run_script(self, name="run_study_senses.sh", args=(), **env):
        full = {"PATH": os.environ["PATH"], "HOME": str(self.home), "CALLS": str(self.calls), **env}
        result = subprocess.run(["bash", str(self.root / "repo" / "scripts" / name), *args],
                                env=full, capture_output=True, text=True, timeout=60)
        return result.returncode, self.calls.read_text().splitlines()

    def hold_lock(self, store):
        lock = store / "logs" / "github-sync" / ".sync.lock"
        lock.parent.mkdir(parents=True, exist_ok=True)
        handle = open(lock, "w")
        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        self.addCleanup(handle.close)

    def test_runs_all_three_steps_in_order(self):
        code, calls = self.run_script()
        self.assertEqual(code, 0)
        self.assertEqual([c.split()[0] for c in calls], ["github", "mail", "search"])

    def test_held_lock_means_no_work_at_all(self):
        self.hold_lock(self.home / "cobble-data")
        code, calls = self.run_script()
        self.assertEqual((code, calls), (75, []))
        code, calls = self.run_script(SKIP_GITHUB="1")          # search still shares the index
        self.assertEqual((code, calls), (75, []))

    def test_custom_store_lock_is_shared_by_both_wrappers(self):
        store = self.root / "elsewhere"
        self.hold_lock(store)
        self.assertEqual(self.run_script(COBBLE_STORE=str(store)), (75, []))
        code, calls = self.run_script("run_github_sync.sh", ["--store", str(store)])
        self.assertEqual((code, calls), (75, []))
        code, calls = self.run_script("run_github_sync.sh", COBBLE_STORE=str(store))
        self.assertEqual((code, calls), (75, []))
        # With the lock free, run_github_sync passes the same store through.
        code, calls = self.run_script("run_github_sync.sh")
        self.assertEqual(code, 0)
        self.assertIn(f"--store {self.home / 'cobble-data'}", calls[0])

    def test_token_reaches_only_the_github_step(self):
        token_file = self.root / "dummy-token"
        token_file.write_text("dummy-value\n")
        code, calls = self.run_script(GH_TOKEN_FILE=str(token_file), GH_TOKEN="inherited-dummy",
                                      GITHUB_TOKEN="inherited-dummy")
        self.assertEqual(code, 0)
        by_step = {c.split()[0]: c for c in calls}
        self.assertIn("token=set", by_step["github"])
        for step in ("mail", "search"):
            self.assertIn("token= github_token=", by_step[step])
        log = next((self.home / "cobble-data" / "logs" / "senses").glob("*.log")).read_text()
        self.assertNotIn("dummy-value", log)
        self.assertNotIn("inherited-dummy", log)

    def test_inherited_token_without_file_still_reaches_github_only(self):
        code, calls = self.run_script(GH_TOKEN_FILE=str(self.root / "absent"), GH_TOKEN="dummy")
        by_step = {c.split()[0]: c for c in calls}
        self.assertIn("token=set", by_step["github"])
        self.assertIn("token= ", by_step["mail"])

    def test_git_may_never_prompt_during_a_run(self):
        code, calls = self.run_script()
        self.assertIn("prompt=0", calls[0])

    def test_sync_refreshes_use_the_token_and_never_prompt(self):
        sync = (REPO / "scripts" / "sync_github_corpus.sh").read_text()
        guarded = ("GIT_TERMINAL_PROMPT=0 git -c credential.helper= "
                   "-c credential.helper='!gh auth git-credential'")
        self.assertEqual(sync.count(guarded), 2)          # the fetch and the pull
        self.assertNotIn('\n    git -C "$source" fetch', sync)

    def test_a_failed_step_does_not_stop_the_rest(self):
        code, calls = self.run_script(MAIL_EXIT="3")
        self.assertEqual(code, 1)
        self.assertEqual([c.split()[0] for c in calls], ["github", "mail", "search"])


if __name__ == "__main__":
    unittest.main()
