# Assess a workbench candidate with familiar meetings

Use this on Linux or WSL for a private look-and-feel pass after reviewing the candidate code. Run from the candidate checkout. Set the source to the operator server's actual store. A parent data directory can contain a different set of meetings.

```bash
PYTHONPATH=src python3 scripts/preview_candidate.py --source "${SNUG_STORE:?Set SNUG_STORE first}"
```

1. Set SNUG_STORE to the absolute physical path used by the live operator's --store. Use a quiet moment for the snapshot. Keep the operator running.
2. Open http://127.0.0.1:8898 in a private window. Check the PREVIEW tab title and orange line before editing. Use --port to choose another unused loopback port if needed.
3. Compare a familiar long thread, the meeting list and room voice on desktop and at phone width. Try both drawers, Escape, a test post and a rename. Check the operator separately if needed.
4. Press Ctrl+C to discard the preview. Close the private window to clear browser preferences. Launch again for a fresh snapshot. After a hard kill check the printed temporary path for leftover private data.

The launcher copies selected room metadata and conversation fields, including private operator text and answers. Treat it as production-sensitive. Use only trusted code on a private machine. Never publish the copy or expose its port. Use synthetic fixtures for shared screenshots and CI.

The preview has an empty search index, no guest listener and no live suppliers. It omits instance identity, invitations, credentials, source archives, attachments, supplier payloads and request context. It cannot assess live integrations. It checks for changes to the meeting file list and aborts if detected. Concurrent changes to existing files may span different moments. Use a separate backup for recovery.
