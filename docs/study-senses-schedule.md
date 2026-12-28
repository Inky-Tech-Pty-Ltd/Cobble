# Daily senses for Study (Rosalind's habitat on Loch)

**Status:** draft, for review. Item 5 on the agenda accepted in *Joe Puck
Rosalind* on 27 December 2026: "the Claude export importer, then daily
schedules".

## What runs

`scripts/run_study_senses.sh`, once a day, as the habitat user:

1. **GitHub**: `sync_github_corpus.sh` refreshes the organisation archive,
   with the read-only token from `~/.config/cobble/github-token`. The token
   reaches only this step. Mail and search run with `GH_TOKEN` and
   `GITHUB_TOKEN` removed from their environment.
2. **Mail**: `import_mail.py` archives the habitat's own mailbox, read-only
   (see `mail-ingestion.md`).
3. **Search**: `search_cobble.py build` rebuilds the private index once, at
   the end.

The whole run holds `run_github_sync.sh`'s lock
(`STORE/logs/github-sync/.sync.lock`) from start to finish, because both
rebuild the same search index. If a sync already holds it, the run exits 75
without doing anything. Both wrappers put the lock under the store being
synced, so they agree on it even with a custom `--store` or `COBBLE_STORE`.

Each step runs even if an earlier one fails, and the run exits non-zero if
any step failed. The log, `~/cobble-data/logs/senses/senses-TIMESTAMP.log`,
holds counts and errors only. The token is never echoed, and the importers
print no message content.

The Claude export is not part of the daily run. Exports arrive by hand and are
imported by hand (`claude-export-ingestion.md`).

## The code doesn't update itself

The job runs from the pinned senses worktree, `~/cobble-senses`. It never
fetches or checks out new code. Moving the worktree to a newer `main` is a
deliberate step, taken by whoever runs Loch, after review. Otherwise merging
to `main` would quietly deploy to Loch every night.

## Installing it (Joe, on Loch)

As **cobbler on Loch** (`ssh loch`). `sudo` asks for cobbler's password on
Loch. Loch's clock is UTC, so 01:40 below is 12:40 in Sydney (11:40 in winter),
well clear of the nightly backups and the 07:00 heartbeat.

1. Bring the senses worktree up to a reviewed `main`:

        sudo -u rosalind -H bash -c 'cd ~/cobble-senses && git fetch -q origin && git checkout -q --detach origin/main'

2. Try one run by hand and read its log:

        sudo -u rosalind -H bash -c 'bash ~/cobble-senses/scripts/run_study_senses.sh; echo "exit=$?"; tail -n 30 "$(ls -t ~/cobble-data/logs/senses/*.log | head -1)"'

3. Add the daily job to rosalind's crontab:

        sudo -u rosalind -H bash -c '(crontab -l 2>/dev/null; echo "40 1 * * * bash \$HOME/cobble-senses/scripts/run_study_senses.sh") | crontab - && crontab -l'

To stop it: `sudo -u rosalind -H crontab -e` and delete the line.

## Not yet

- A heartbeat line in the 07:00 email reporting the last senses run.
- Pruning old logs.
- Other habitats (Snug, Nook) can use the same runner with their own
  `COBBLE_HABITAT`, store and token.
