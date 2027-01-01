#!/bin/bash
# Reference prototype: run as root ONLY during a confirmed offline maintenance window.
# All arguments and the destination directory must be controlled by the administrator.
set -euo pipefail
umask 077
if (( $# < 4 )); then
    echo 'Usage: produce.sh ARCHIVE_DIR AGE_RECIPIENT_FILE READER_GROUP RELATIVE_PATH ...' >&2
    exit 2
fi
dir=$1; recipient=$2; group=$3; shift 3
[[ $EUID == 0 && $dir == /* && $recipient == /* && -d $dir ]]
for path in "$@"; do
    case "$path" in
        /*|-*|..|../*|*/../*|*/..|.|'') echo 'Invalid archive path' >&2; exit 2 ;;
    esac
done
exec 9>"$dir/.backup.lock"
flock -n 9
temp=$(mktemp "$dir/.partial-XXXXXX")
meta=''
trap 'rm -f -- "$temp"; if [[ -n "$meta" ]]; then rm -rf -- "$meta"; fi' EXIT
meta=$(mktemp -d)
mkdir "$meta/backup-metadata"
date -u --iso-8601=seconds > "$meta/backup-metadata/created-utc.txt"
hostname > "$meta/backup-metadata/hostname.txt"
apt-mark showmanual > "$meta/backup-metadata/packages.txt"
sshd -T > "$meta/backup-metadata/ssh-config.txt"
ufw status verbose > "$meta/backup-metadata/firewall.txt"
tar -czf - -C / "$@" -C "$meta" backup-metadata |
    age -R "$recipient" > "$temp"
test -s "$temp"
chown "root:$group" "$temp"
chmod 640 "$temp"
mv -f -- "$temp" "$dir/latest.tar.gz.age"
echo 'SUCCESS: encrypted backup produced'
