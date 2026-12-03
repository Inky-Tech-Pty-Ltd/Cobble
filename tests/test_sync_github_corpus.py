"""Offline smoke tests for the organisation-wide GitHub sync wrapper."""
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path


SOURCE = Path(__file__).resolve().parents[1] / "scripts" / "sync_github_corpus.sh"


class SyncGithubCorpusTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.project = self.root / "Cobble"
        scripts = self.project / "scripts"
        scripts.mkdir(parents=True)
        self.sync = scripts / SOURCE.name
        shutil.copyfile(SOURCE, self.sync)
        self.wrapper = scripts / "run_github_sync.sh"
        shutil.copyfile(SOURCE.with_name(self.wrapper.name), self.wrapper)
        for name in ("import_git.py", "import_github_conversations.py", "search_cobble.py"):
            (scripts / name).touch()
        tools = self.root / "bin"
        tools.mkdir()
        self.log = self.root / "commands.log"
        self.make_tool("gh", r'''#!/bin/sh
printf 'gh %s\n' "$*" >> "$MOCK_LOG"
if [ "$1" = repo ] && [ "$2" = list ]; then
  if [ "${GH_FAIL:-}" = 1 ]; then exit 23; fi
  printf 'Cobble\nInkyBooks\n'
elif [ "$1" = repo ] && [ "$2" = clone ]; then
  mkdir -p "$4/.git"
else
  exit 11
fi
''')
        self.make_tool("git", r'''#!/bin/sh
printf 'git %s\n' "$*" >> "$MOCK_LOG"
''')
        self.make_tool("python3", r'''#!/bin/sh
printf 'python3 %s\n' "$*" >> "$MOCK_LOG"
case "$1" in
  */search_cobble.py)
    if [ "${INDEX_FAIL:-}" = 1 ]; then exit 24; fi
    ;;
  */import_github_conversations.py)
    owner="${2%/*}"
    name="${2#*/}"
    folder="$4/github/conversations/$owner/$name/issues/1/versions"
    mkdir -p "$folder"
    printf 'snapshot' > "$folder/one.json"
    ;;
esac
''')
        self.store = self.root / "archive"
        self.checkouts = self.root / "checkouts"
        self.env = dict(os.environ)
        self.env["PATH"] = f"{tools}:{os.environ['PATH']}"
        self.env["MOCK_LOG"] = str(self.log)
        self.env["HOME"] = str(self.root)

    def make_tool(self, name, content):
        path = self.root / "bin" / name
        path.write_text(content)
        path.chmod(0o755)

    def run_sync(self, *extra, **env_overrides):
        env = dict(self.env, **env_overrides)
        return subprocess.run([
            "bash", str(self.sync),
            "--store", str(self.store),
            "--checkouts", str(self.checkouts), *extra
        ], env=env, cwd=self.root, text=True, capture_output=True)

    def run_scheduled(self, *extra, **env_overrides):
        env = dict(self.env, **env_overrides)
        return subprocess.run([
            "bash", str(self.wrapper), "--store", str(self.store),
            "--checkouts", str(self.checkouts), *extra
        ], env=env, cwd=self.root, text=True, capture_output=True)

    def test_scheduled_refresh_after_all_imports(self):
        run = self.run_scheduled()
        self.assertEqual(run.returncode, 0, run.stderr)
        commands = self.log.read_text().splitlines()
        self.assertEqual(sum("search_cobble.py" in line for line in commands), 1)
        self.assertTrue(commands[-1].endswith(f"search_cobble.py --store {self.store} build"))

    def test_scheduled_refresh_failure_is_not_success(self):
        run = self.run_scheduled(INDEX_FAIL="1")
        self.assertEqual(run.returncode, 24)
        self.assertTrue(self.store.exists())
        logs = list((self.root / "cobble-data/logs/github-sync").glob("sync-*.log"))
        self.assertEqual(len(logs), 1)
        self.assertIn("index-refresh", logs[0].read_text())
        self.assertIn("(exit=24)", logs[0].read_text())

    def test_scheduled_dry_run_does_not_rebuild(self):
        run = self.run_scheduled("--dry-run")
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertNotIn("python3", self.log.read_text())
        self.assertFalse(self.store.exists())

    def test_scheduled_import_failure_does_not_rebuild(self):
        run = self.run_scheduled(GH_FAIL="1")
        self.assertNotEqual(run.returncode, 0)
        self.assertNotIn("search_cobble.py", self.log.read_text())

    def test_dry_run_does_not_create_archive_or_checkouts(self):
        run = self.run_sync("--dry-run")
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertIn("DRY RUN: 2 accessible repositories", run.stdout)
        self.assertIn("Inky-Tech-Pty-Ltd/InkyBooks", run.stdout)
        self.assertFalse(self.store.exists())
        self.assertFalse(self.checkouts.exists())
        self.assertNotIn("python3", self.log.read_text())
        self.assertNotIn("gh repo clone", self.log.read_text())

    def test_archives_all_and_repeats_without_recloning(self):
        first = self.run_sync()
        self.assertEqual(first.returncode, 0, first.stderr)
        self.assertIn("Sync complete: 2 repositories; 2 new conversation versions.", first.stdout)
        self.assertTrue((self.checkouts / "Cobble" / ".git").exists())
        second = self.run_sync()
        self.assertEqual(second.returncode, 0, second.stderr)
        self.assertIn("Sync complete: 2 repositories; 0 new conversation versions.", second.stdout)
        log = self.log.read_text()
        self.assertEqual(log.count("gh repo clone"), 2)
        self.assertIn("git -C", log)
        self.assertIn("fetch origin --tags", log)
        self.assertEqual(log.count("import_git.py"), 4)
        self.assertEqual(log.count("import_github_conversations.py"), 4)

    def test_discovery_failure_stops_before_changes(self):
        run = self.run_sync(GH_FAIL="1")
        self.assertNotEqual(run.returncode, 0)
        self.assertFalse(self.store.exists())
        self.assertFalse(self.checkouts.exists())

    def test_existing_non_checkout_refuses_to_overwrite(self):
        (self.checkouts / "Cobble").mkdir(parents=True)
        (self.checkouts / "Cobble" / "keep.txt").write_text("important")
        run = self.run_sync()
        self.assertNotEqual(run.returncode, 0)
        self.assertIn("not a Git checkout", run.stderr)
        self.assertEqual((self.checkouts / "Cobble" / "keep.txt").read_text(), "important")
        self.assertNotIn("python3", self.log.read_text())


if __name__ == "__main__":
    unittest.main()
