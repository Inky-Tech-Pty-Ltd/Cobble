"""Exercise scheduled index refresh without GitHub access or private data."""
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"


class ScheduledIndexRefreshTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.home = self.root / "home"
        self.home.mkdir()
        self.store = self.root / "custom store"
        self.checkouts = self.root / "checkouts"
        (self.checkouts / "Example" / ".git").mkdir(parents=True)
        self.scripts = self.root / "scripts"
        self.scripts.mkdir()
        for name in ("run_github_sync.sh", "sync_github_corpus.sh"):
            shutil.copyfile(SCRIPTS / name, self.scripts / name)
        for name in ("import_git.py", "import_github_conversations.py", "search_cobble.py"):
            (self.scripts / name).touch()
        bin_dir = self.root / "bin"
        bin_dir.mkdir()
        self.log = self.root / "calls"
        self.env = dict(os.environ, HOME=str(self.home),
                        PATH=str(bin_dir) + ":" + os.environ["PATH"],
                        CALLS=str(self.log), FAIL="")
        for name, script in {
            "gh": '#!/bin/sh\nprintf "Example\\n"\n',
            "git": "#!/bin/sh\nexit 0\n",
            "python3": """#!/bin/bash
name=$(basename "$1")
printf '%s\\n' "$name" >> "$CALLS"
if [[ "$name" == "$FAIL" ]]; then exit 42; fi
if [[ "$name" == search_cobble.py ]]; then
    [[ "$2" == --store && "$3" == "$EXPECTED_STORE" && "$4" == build ]]
fi
""",
        }.items():
            path = bin_dir / name
            path.write_text(script)
            path.chmod(0o755)
        self.env["EXPECTED_STORE"] = str(self.store)

    def run_sync(self, *args, fail="", scheduled=True):
        env = dict(self.env, FAIL=fail)
        script = "run_github_sync.sh" if scheduled else "sync_github_corpus.sh"
        result = subprocess.run(
            ["bash", str(self.scripts / script), "--org", "ExampleOrg",
             "--store", str(self.store), "--checkouts", str(self.checkouts), *args],
            env=env, capture_output=True, text=True, timeout=15,
        )
        calls = self.log.read_text().splitlines() if self.log.exists() else []
        return result.returncode, calls

    def test_scheduled_refresh_follows_ingestion(self):
        self.assertEqual(self.run_sync(), (0, [
            "import_git.py", "import_github_conversations.py", "search_cobble.py"]))

    def test_dry_run_never_builds(self):
        self.assertEqual(self.run_sync("--dry-run"), (0, []))

    def test_failed_import_never_builds(self):
        self.assertEqual(self.run_sync(fail="import_github_conversations.py"),
                         (42, ["import_git.py", "import_github_conversations.py"]))

    def test_failed_build_fails_scheduled_job(self):
        self.assertEqual(self.run_sync(fail="search_cobble.py"), (42, [
            "import_git.py", "import_github_conversations.py", "search_cobble.py"]))

    def test_manual_import_retains_old_default(self):
        self.assertEqual(self.run_sync(scheduled=False), (0, [
            "import_git.py", "import_github_conversations.py"]))


if __name__ == "__main__":
    unittest.main()
