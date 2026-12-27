# Candidate 10 composer rehearsal

Use the disposable [candidate preview](candidate-preview.md). Select a local meeting.
No guest or supplier connection is needed. Stop the preview after trying it.
A fresh snapshot omits prior attachment files.

## Writing

Use **Aa** to see shortcuts and switch between rich editing and Markdown source.
The stored draft is plain Markdown. Emphasis, headings, quotes, lists, links and
inline code have live styling. Check complex layouts such as tables after posting.
Use the source view for precise punctuation and fenced blocks.

Use Ctrl on Windows or Linux and Command on macOS. Browsers and operating
systems may reserve shortcuts. The menu provides the same formatting actions.

| Shortcut | Action |
| --- | --- |
| B, I | Bold, italic |
| E, Shift+X | Inline code, strikethrough |
| K | Link |
| Shift+7, Shift+8, Shift+9 | Numbered list, bullets, quote |
| Alt+1 through Alt+3 | Heading (Option on Mac) |
| Alt+0 | Paragraph |
| Z, Shift+Z or Y | Undo, redo |
| Enter, Shift+Enter (no modifier required) | Send, new line |

Try selecting a word and toggling a style. Undo and redo. Switch rooms and
return. Undo must never bring back text from another room.

Local meeting posts and live supplier questions allow 2,500 Unicode code points,
including Markdown punctuation. The counter appears after 2,000. Paste replaces
a selection. If the result would exceed the limit the entire pasted block is
staged as a local UTF-8 text file, leaving the draft intact. Nothing sends on
paste. An over-capacity tray refuses the file and reports the problem.

## Files

Try the paperclip, drag-and-drop and clipboard images. Click a filename or
thumbnail to preview. Shrink or Escape closes the dialog. The arrow downloads
the original. Raster images, plain text (first 256 KiB) and PDFs in browsers
with a built-in viewer have previews. Other files can be downloaded.

Up to eight files and 10 MiB combined. Staging uses browser files. Switching
rooms clears the tray. Posting saves the whole bundle on the operator host.
The session includes metadata. Visible thumbnails fetch their local image
on demand. The current storage reader verifies the whole bundle per retrieval.
Guest and supplier paths do not carry these files. The message still follows
normal sharing rules. Guest and peer composers retain their existing limits.

TableFiles in src/cobble/static/table_files.js handles staging, drag-and-drop,
encoding, cards and previews. A table supplies its own authorized load function
and decides how to persist and share files. Folder and repo views have no
implicit access to meeting storage.
