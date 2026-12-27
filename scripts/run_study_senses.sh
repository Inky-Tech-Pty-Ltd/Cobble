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
# Environment (all optional):
#   COBBLE_HABITAT     habitat store with mail/credentials.json (default ~/cobble-rosalind)
#   COBBLE_STORE       private source store (default ~/cobble-data)
#   GH_TOKEN_FILE      file holding a read-only GitHub token (default ~/.config/cobble/github-token)
#   SKIP_GITHUB=1, SKIP_MAIL=1   leave a step out
set -Euo pipefail
umask 077

script_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"
repo_dir="$(cd -- "$script_dir/.." && pwd -P)"
habitat="${COBBLE_HABITAT:-$HOME/cobble-rosalind}"
store="${COBBLE_STORE:-$HOME/cobble-data}"
token_file="${GH_TOKEN_FILE:-$HOME/.config/cobble/github-token}"

log_dir="$store/logs/senses"
mkdir -p -- "$log_dir"
log_file="$log_dir/senses-$(date -u +%Y%m%dT%H%M%SZ)-$$.log"
exec >"$log_file" 2>&1
printf 'Started: %s (pid=%s)\n' "$(date -Is)" "$$"

exec 9>"$log_dir/.senses.lock"
if ! flock -n 9; then
  printf 'Another senses run is already in progress; refusing to overlap.\n'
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
  # Share run_github_sync.sh's lock so a manual sync and this run never overlap.
  local gh_lock_dir="$store/logs/github-sync"
  mkdir -p -- "$gh_lock_dir"
  exec 8>"$gh_lock_dir/.sync.lock"
  if ! flock -n 8; then
    printf 'A GitHub sync is already running; skipping this step.\n'
    return 0
  fi
  if [ -z "${GH_TOKEN:-}" ] && [ -r "$token_file" ]; then
    GH_TOKEN="$(tr -d '[:space:]' <"$token_file")"
    export GH_TOKEN
  fi
  bash "$script_dir/sync_github_corpus.sh" --store "$store"
}

mail() {
  PYTHONPATH="$repo_dir/src" python3 "$script_dir/import_mail.py" \
    --habitat "$habitat" --store "$store"
}

search() {
  PYTHONPATH="$repo_dir/src" python3 "$script_dir/search_cobble.py" --store "$store" build
}

[ "${SKIP_GITHUB:-0}" = 1 ] || step github github
[ "${SKIP_MAIL:-0}" = 1 ]   || step mail mail
step search search

printf '\nFinished: %s (failed=%s)\n' "$(date -Is)" "$failed"
exit "$failed"
