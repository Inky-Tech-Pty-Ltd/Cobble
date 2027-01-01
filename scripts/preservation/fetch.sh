#!/bin/sh
# Install root-owned with an administrator-selected fixed absolute archive directory.
# Pass that directory as a literal argument in the authorized_keys forced command,
# never from SSH_ORIGINAL_COMMAND.
set -eu
[ "$#" -eq 1 ]
if [ "${SSH_ORIGINAL_COMMAND:-}" != "fetch-latest" ]; then
    echo 'Denied: backup retrieval only' >&2
    exit 1
fi
archive=$1/latest.tar.gz.age
if [ ! -s "$archive" ]; then
    echo 'No backup available yet' >&2
    exit 1
fi
exec /usr/bin/cat -- "$archive"
