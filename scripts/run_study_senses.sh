#!/usr/bin/env bash
# Daily senses for one habitat (first written for Study, Rosalind's habitat on
# Loch): refresh the GitHub archive, archive the habitat's own mailbox, then
# rebuild local search once. A single-instance lock and a dated log, like
# run_github_sync.sh. Meant to be run by cron as the habitat user from a
# pinned senses worktree; it never updates its own code.
#
# Each step runs even if an earlier one fails; the exit status is non-zero if
# any step failed. Logs hold counts and errors only: the importers print no
# message content, and no token is ever echoed.
#
# Locking: the run holds run_github_sync.sh's lock (STORE/logs/github-sync/
# .sync.lock) from start to finish, because both rebuild the same search
# index. If it's taken, the whole run exits 75 without doing anything.
#
# Tokens: a GitHub token reaches only the GitHub step. Mail and search run
# with GH_TOKEN and GITHUB_TOKEN removed from their environment.
#
# Environment (all optional):
#   COBBLE_HABITAT     habitat store with mail/credentials.json (default ~/cobble-rosalind)
#   COBBLE_STORE       private source store (default ~/cobble-data)
#   GH_TOKEN_FILE      file holding a read-only GitHub token (default ~/.config/cobble/github-token)
#   SKIP_GITHUB=1, SKIP_MAIL=1   leave a step out
set -Euo pipefail
umask 077
# A scheduled run has no one to answer a prompt: fail clearly instead.
export GIT_TERMINAL_PROMPT=0

script_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"
repo_dir="$(cd -- "$script_dir/.." && pwd -P)"
habitat="${COBBLE_HABITAT:-$HOME/cobble-rosalind}"
store="${COBBLE_STORE:-$HOME/cobble-data}"
token_file="${GH_TOKEN_FILE:-$HOME/.config/cobble/github-token}"

# Keep any inherited token for the GitHub step only, then drop it from this
# script's environment so nothing else inherits it.
inherited_token="${GH_TOKEN:-${GITHUB_TOKEN:-}}"
unset GH_TOKEN GITHUB_TOKEN

log_dir="$store/logs/senses"
mkdir -p -- "$log_dir"
log_file="$log_dir/senses-$(date -u +%Y%m%dT%H%M%SZ)-$$.log"
exec >"$log_file" 2>&1
printf 'Started: %s (pid=%s)\n' "$(date -Is)" "$$"

# One lock, shared with run_github_sync.sh, held through the search rebuild.
lock_dir="$store/logs/github-sync"
mkdir -p -- "$lock_dir"
exec 9>"$lock_dir/.sync.lock"
if ! flock -n 9; then
  printf 'A GitHub sync or senses run already holds the lock; refusing to overlap.\n'
  printf 'Finished: %s (exit=75)\n' "$(date -Is)"
  exit 75
fi

failed=0
step() {  # step NAME COMMAND...
  local name=$1; shift
  printf '\n== %s: %s\n' "$name" "$(date -Is)"
  if "$@"; then
    printf '== %s: ok\n' "$name"
  else
    printf '== %s: FAILED (exit %s)\n' "$name" "$?"
    failed=1
  fi
}

github() {
  local token="$inherited_token"
  if [ -r "$token_file" ]; then
    token="$(tr -d '[:space:]' <"$token_file")"
  fi
  if [ -n "$token" ]; then
    GH_TOKEN="$token" bash "$script_dir/sync_github_corpus.sh" --store "$store"
  else
    bash "$script_dir/sync_github_corpus.sh" --store "$store"
  fi
}

mail() {
  env -u GH_TOKEN -u GITHUB_TOKEN PYTHONPATH="$repo_dir/src" \
    python3 "$script_dir/import_mail.py" --habitat "$habitat" --store "$store"
}

search() {
  env -u GH_TOKEN -u GITHUB_TOKEN PYTHONPATH="$repo_dir/src" \
    python3 "$script_dir/search_cobble.py" --store "$store" build
}

[ "${SKIP_GITHUB:-0}" = 1 ] || step github github
[ "${SKIP_MAIL:-0}" = 1 ]   || step mail mail
step search search

printf '\nFinished: %s (failed=%s)\n' "$(date -Is)" "$failed"
exit "$failed"
