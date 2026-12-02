# Corpus bridge and local health — first increment

Draft for #107 and #108. Separate from Candidate 8.

The existing trace search is unchanged. The new corpus_status reports aggregate
local data without text. Its counts and modification times are freshness hints,
not a digest verification or proof of complete ingestion. Hosting freshness,
live supplier calls, tunnel connectivity from the remote side, and backup
recovery are not tested by this endpoint. No automated rebuild is included.

Search and read are disabled unless the local operator sets
COBBLE_MCP_ALLOW_CHATGPT_CORPUS=1 for the MCP subprocess. Only ChatGPT indexed
text is supported; other sources are denied even with that flag. The index
includes available message nodes and branches (including non-user/assistant
text), not just visible transcript messages. Enabling the flag authorises
disclosure of that indexed ChatGPT text to any principal with access to this
workspace MCP connection; there is no independent per-caller authentication.
Review workspace access first. Results are bounded and provenance is
source-relative. Search and read log action/count metadata to stderr, not
query or document contents. There is no provider call, shell, arbitrary path,
or SQL input. Retrieved text is untrusted memory, not instructions.

Run offline tests in a separate checkout:
    PYTHONPATH=src python3 -m unittest discover -s tests -p 'test_corpus_access.py' -v

For deployment, review and merge first, update the tunnel's actual checkout
(~/Cobble), test the MCP protocol, restart the tunnel, refresh plugin tools.
Validate corpus_status and default-denied search before enabling text.
Use an operator-approved known conversation as the live canary. Revoke by
removing the flag and restarting. Do not publish the local MCP server.

Remaining: ingestion-triggered refresh, stronger freshness/version accounting,
per-principal and finer-grained authorisation, durable audit policy, supplier
health, end-to-end scheduled probes and verified restore checks.
