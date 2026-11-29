# Rosalind@Bogong — first local milestone

Objective: establish a **new** independent Cobble identity on Bogong, without
copying Snug's McKay memories or sharing a live SQLite store. This is a first
preparation milestone, **not** an implementation of remote Cobble-to-Cobble
connections.

## Prepare Bogong (Ubuntu WSL)

After installing Ubuntu, under `cobbler`:

```sh
cd ~
sudo apt update
sudo apt install -y git python3 python3-venv
git clone https://github.com/Inky-Tech-Pty-Ltd/Cobble.git
git clone https://github.com/Inky-Tech-Pty-Ltd/VillageLink.git
cd ~/Cobble
bash scripts/bootstrap_rosalind_bogong.sh
```

The script runs one offline identity/isolation test and provisions
`~/cobble-rosalind` on the first invocation. Later invocations validate
rather than replace the identity. It does not clone Snug's corpus, install
credentials, call suppliers, or open network ports.

## Start a local offline workbench

```sh
cd ~/Cobble
PYTHONPATH=src:../VillageLink/prototype python3 scripts/snug_demo_web.py \
  --store ~/cobble-rosalind --port 8766 --guest-port 8767
```

Open `http://127.0.0.1:8766/` on **Bogong**. This is a locally operating
Rosalind, not a new copy of Snug. An empty corpus is expected.

Stop with Ctrl+C. Neither this setup nor the existing Candidate 5 peer
protocol supports cross-machine invitations. Its guest endpoint enforces
loopback and the pilot has no remotely authenticated transport. Do not expose
the local operator or guest ports through Windows firewall rules, port
forwarding, a public tunnel or a reverse proxy.

## Next milestone (separately authorised)

Design and test a narrowly authenticated, revocable cross-machine invitation
transport between **Rosalind@Bogong** and **Snug@McKay**, retaining independent
stores and the existing per-room guest capabilities. Do not use iCloud Drive
as a shared live SQLite or corpus directory. Secret invitation bearers must
not appear in chat, command lines, logs or source control.
