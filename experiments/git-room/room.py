"""A single-operator Git room rehearsal. Run python3 room.py."""
import html
import json
import os
from pathlib import Path
import secrets
import subprocess
import tempfile
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs


class Room:
    def __init__(self, root, name, files):
        self.root = Path(root)
        self.name = name
        self.records = {}
        self.git("init", "--bare", "--initial-branch=main", "--template=", ".")
        tree = self.tree(files)
        first = self.git("commit-tree", tree, "-m", "Open the laboratory")
        self.git("update-ref", "refs/heads/main", first)

    def git(self, *args, data="", author="Chair"):
        env = dict(PATH=os.environ["PATH"], GIT_CONFIG_NOSYSTEM="1",
                   GIT_CONFIG_GLOBAL=os.devnull, LC_ALL="C")
        for role in ("AUTHOR", "COMMITTER"):
            env[f"GIT_{role}_NAME"] = author
            env[f"GIT_{role}_EMAIL"] = author.lower() + "@example.invalid"
        return subprocess.run(["git", *args], cwd=self.root, env=env,
                              input=data, encoding="utf-8", check=True,
                              stdout=subprocess.PIPE).stdout.removesuffix("\n")

    def tree(self, files):
        lines = []
        for path, text in files.items():
            blob = self.git("hash-object", "-w", "--stdin", data=text)
            lines.append(f"100644 blob {blob}\t{path}\n")
        return self.git("mktree", data="".join(lines))

    def head(self):
        return self.git("rev-parse", "main")

    def files(self, rev):
        return {p: self.git("show", f"{rev}:{p}") + "\n"
                for p in self.git("ls-tree", "--name-only", rev).splitlines()}

    def act(self, form):
        action = form["action"]
        note = form["note"].strip()
        if not note or len(note) > 200 or "\n" in note or "\r" in note:
            raise ValueError("Give a short public reason or summary.")
        if action == "offer":
            base = self.head()
            if form["base"] != base:
                raise ValueError("The accepted work changed. Refresh and compare.")
            files = self.files(base)
            path = form["path"]
            text = form["text"].replace("\r\n", "\n").rstrip("\n") + "\n"
            if path not in files or files[path] == text or "\0" in text:
                raise ValueError("Change an existing file first.")
            files[path] = text
            oid = self.git("commit-tree", self.tree(files), "-p", base,
                           "-m", note, author="Visitor")
            if oid in self.records:
                raise ValueError("Already tabled.")
            self.git("update-ref", "refs/heads/offers/" + oid, oid)
            self.records[oid] = [(action, note)]
            return oid
        oid = form["oid"]
        history = self.records[oid]
        last = history[-1][0]
        if str(len(history)) != form["version"] or last in ("accept", "decline"):
            raise ValueError("Decision changed. Refresh the table.")
        if action == "accept":
            base = self.git("rev-parse", oid + "^")
            if last != "approve" or self.head() != base:
                raise ValueError("Requires review and an unchanged base. Retable stale work.")
            self.git("update-ref", "refs/heads/main", oid, base)
        elif action not in ("approve", "defer", "decline"):
            raise ValueError("Unknown action.")
        history.append((action, note))


def pave(root):
    return Room(root, "Pave", {
        "README.md": "# Pave\n\nCan memories that organise themselves under economic and reputational pressure produce self-improvement and alignment as two sides of one coin?\n",
        "experiment.md": "# Trial 01 — Choosing a link\n\nCompare two sources with the same reputation and different costs. Record which link the room follows and why.\n",
        "results.md": "# Results\n\nNo trials recorded yet. Include failures here.\n"})


labels = dict(offer="Tabled", approve="Reviewer recommends acceptance",
              accept="Accepted", defer="Not yet", decline="Declined")
esc = html.escape


def render(room, token):
    head = room.head()
    hidden = f'<input type=hidden name=token value="{token}">'
    page = [f"""<!doctype html><meta charset=utf-8>
<meta name=viewport content="width=device-width,initial-scale=1">
<title>{esc(room.name)} · Git room</title>
<style>
body{{background:#f8f6ef;color:#193749;font:16px/1.55 system-ui;margin:auto;max-width:860px;padding:20px;overflow-wrap:anywhere}}
h1,h2{{font-family:Georgia,serif;font-weight:400}}h1{{font-size:44px;margin:12px 0}}
article{{background:white;border:1px solid #cedadc;border-radius:15px;padding:18px;margin:12px 0}}
summary{{cursor:pointer;padding:10px 0}}pre{{white-space:pre-wrap;background:#edf3f6;padding:12px;border-radius:8px}}
button,input,textarea{{font:inherit;padding:10px;border:1px solid #9eafb5;border-radius:9px}}
button{{background:#28546a;color:white;cursor:pointer;margin:5px 3px 0 0}}
input,textarea{{width:100%;box-sizing:border-box;margin:6px 0}}
small{{color:#426455}}a{{color:#235774}}b{{color:#265e50}}
</style>
<small>COBBLE　 /　 GIT ROOM　 /　 LOCAL REHEARSAL</small>
<h1>{esc(room.name)}</h1>
One operator plays all seats. Everything here disappears on shutdown.
<p><a href="#work">Accepted work</a> · <a href="#table">Contributions ({len(room.records)})</a></p>
<h2 id=work>Accepted work · main</h2>"""]
    for path, text in room.files(head).items():
        page.append(f"""<article><strong>{esc(path)}</strong><pre>{esc(text)}</pre>
<details><summary>Visitor · Propose an edit</summary><form method=post>{hidden}
<input type=hidden name=path value="{esc(path)}"><input type=hidden name=base value="{head}">
<textarea aria-label="Proposed contents" rows=6 name=text>{esc(text)}</textarea>
<label>Public summary<input required maxlength=200 name=note></label>
<button name=action value=offer>Table contribution</button></form></details></article>""")
    log = room.git("log", "--oneline", "main")
    page.append(f'<details><summary>Commit history</summary><pre>{esc(log)}</pre></details><h2 id=table>Contributions</h2>')
    if not room.records:
        page.append("Open a file’s proposed edit above to start.")
    for oid, history in reversed(room.records.items()):
        last = history[-1][0]
        diff = room.git("diff", oid + "^", oid)
        page.append(f'<article><small>Visitor · {oid[:10]}</small><pre>{esc(diff)}</pre>')
        for action, note in history:
            page.append(f'<p><b>{labels[action]}</b> — {esc(note)}</p>')
        if last not in ("accept", "decline"):
            stale = room.git("rev-parse", oid + "^") != head
            page.append(f"""<form method=post>{hidden}<input type=hidden name=oid value="{oid}">
<input type=hidden name=version value="{len(history)}">
<label>Public reason<input required maxlength=200 name=note></label>""")
            if stale:
                page.append("<p>Base changed. Propose a fresh edit against main.</p>")
            elif last == "approve":
                page.append('<button name=action value=accept>Chair · Accept</button>')
            else:
                page.append('<button name=action value=approve>Reviewer · Recommend</button>')
            page.append('<button name=action value=defer>Chair · Not yet</button><button name=action value=decline>Chair · Decline</button></form>')
        page.append("</article>")
    return "".join(page).encode()


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        host = f"127.0.0.1:{self.server.server_port}"
        if self.headers.get("Host") != host or self.path != "/":
            return self.send_error(403)
        if self.command == "POST":
            if self.headers.get("Origin") != "http://" + host:
                return self.send_error(403)
            try:
                n = int(self.headers.get("Content-Length", "0"))
                if not 0 < n <= 65536:
                    return self.send_error(413)
                fields = parse_qs(self.rfile.read(n).decode(), keep_blank_values=True)
                form = {k: v[0] for k, v in fields.items() if len(v) == 1}
                if form["token"] != self.server.token:
                    return self.send_error(403)
                self.server.room.act(form)
            except (KeyError, ValueError):
                return self.send_error(409, "Check your edit or refresh the table")
            self.send_response(303)
            self.send_header("Location", "/#table")
            self.end_headers()
            return
        data = render(self.server.room, self.server.token)
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Security-Policy", "default-src 'none'; style-src 'unsafe-inline'; form-action 'self'; frame-ancestors 'none'")
        self.end_headers()
        self.wfile.write(data)

    do_POST = do_GET


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as root, HTTPServer(("127.0.0.1", 0), Handler) as server:
        server.room = pave(root)
        server.token = secrets.token_urlsafe()
        print(f"Open http://127.0.0.1:{server.server_port}/", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
