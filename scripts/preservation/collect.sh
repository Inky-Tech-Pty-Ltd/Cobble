#!/bin/bash
# Reference collector; no passwords, keys, or machine-specific paths in source.
set -euo pipefail
umask 077
if (( $# != 8 )); then
    echo 'Usage: collect.sh SSH_DEST SSH_KEY AGE_IDENTITY EXPECTED_HOST TIMEZONE EARLIEST_TIME LOCAL_DIR DELIVERY_DIR' >&2
    exit 2
fi
remote=$1; ssh_key=$2; identity=$3; host=$4
export TZ=$5
earliest=$6; dir=$7; cloud=$8
[[ $host =~ ^[A-Za-z0-9][A-Za-z0-9.-]*$ && $remote != -* ]]
[[ -d $cloud && -f $ssh_key && -f $identity ]]
day=$(date +%F)
name="$host-$day-full.tar.gz.age"
mkdir -p -- "$dir"
exec 9>"$dir/.retrieval.lock"
flock -n 9
temp=$(mktemp "$dir/.partial-XXXXXX")
cloud_temp=''
trap 'rm -f -- "$temp"; if [[ -n "$cloud_temp" ]]; then rm -f -- "$cloud_temp"; fi' EXIT
timeout 15m ssh -T -i "$ssh_key" \
    -o IdentitiesOnly=yes -o BatchMode=yes -o StrictHostKeyChecking=yes \
    -o ConnectTimeout=30 -o ServerAliveInterval=30 -o ServerAliveCountMax=3 \
    -- "$remote" fetch-latest > "$temp"
test -s "$temp"
age -d -i "$identity" "$temp" | tar -tzf - >/dev/null
created=$(age -d -i "$identity" "$temp" | tar -xOzf - backup-metadata/created-utc.txt)
actual_host=$(age -d -i "$identity" "$temp" | tar -xOzf - backup-metadata/hostname.txt)
[[ $actual_host == "$host" ]]
stamp=$(date -d "$created" +%s)
start=$(date -d "$day $earliest" +%s)
if (( stamp < start || stamp > $(date +%s) )); then
    echo 'ERROR: backup stale or incorrectly dated' >&2
    exit 1
fi
if [[ -e $dir/$name ]]; then
    cmp "$temp" "$dir/$name"
else
    mv -- "$temp" "$dir/$name"
fi
if [[ ! -e $cloud/$name ]]; then
    cloud_temp=$(mktemp "$cloud/.partial-XXXXXX")
    cp -- "$dir/$name" "$cloud_temp"
    cmp "$dir/$name" "$cloud_temp"
    mv -n -- "$cloud_temp" "$cloud/$name"
fi
cmp "$dir/$name" "$cloud/$name"
printf 'Archive created: %s\n' "$created"
sha256sum "$dir/$name"
echo 'SUCCESS: verified archive copied to delivery directory (not cloud proof)'
