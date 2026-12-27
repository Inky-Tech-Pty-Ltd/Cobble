# Phone prototype: the scrolling chat on a phone

**Status:** first prototype, 28 December 2026. Rosalind built it at Joe's request, from his phone. It's presentation only.

![Three phone screens: a meeting with the chat filling the screen; the navigation drawer open from the left; the intelligences drawer open from the right.](images/phone-prototype.png)

Below 600 px wide, the workbench becomes a phone layout:

- **The chat fills the screen.** The header has ☰ on the left, the meeting title, then "⋯" (meeting options, as before), ⓘ and 👥.
- **☰ slides navigation in from the left**, with the whole alimentary-canal menu. Opening a meeting from it closes the drawer.
- **👥 slides the intelligences in from the right.**
- **Tapping the shaded area closes either drawer.**
- **Phone drawer state is never saved** as the desktop preference, and widening the window restores the saved desktop layout.

Other table types still render, but they're designed for bigger screens.

## What it doesn't do

It adds no route, Door, login or new request. Today the workbench listens only on McKay itself (`127.0.0.1:8891`). Reaching it from a phone away from McKay is a separate decision about a Door, and that decision is Joe's.

## Try it without a phone

On McKay, open the workbench in Chrome, press F12, then Ctrl+Shift+M, and pick a phone size.

## Next

- An installable home-screen icon (web app manifest).
- A doorbell that can notify the phone.
- Puck's look-and-feel walk on a real phone, once a route exists.
