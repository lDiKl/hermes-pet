# hermes-pet — installation overview

The Hermes pet on top of Windows windows shows when the WSL agent is working
and when human involvement is needed. This document describes the current
installation on OMEN-MAX as of December 8, 2026 (vector era). Sources live in
this repository (`src/`, `scripts/`; deploy via `scripts/deploy.sh`), the
Windows directory `C:\Users\dmytr\hermes-pet` is the runtime copy, and the
user-facing guide is the [installation README](/mnt/c/Users/dmytr/hermes-pet/README.md).

## How a question reaches the desktop

1. The [win-notify plugin](/home/dmytro/.hermes/plugins/win-notify/__init__.py)
   receives the Hermes `on_human_input_request` event. For a clarification, a
   command approval, or a sudo request it forwards the event to the broker and
   separately calls the [Windows toast with sound](/home/dmytro/.hermes/bin/win-toast.sh).
   For supported chat platforms the duplicate toast is suppressed. Toast
   delivery works even when the pet is closed.
2. The [broker in WSL](/home/dmytro/projects/hermes-pet/src/broker.py) (systemd
   user service) tracks asks by request id and activity per session. Priority:
   an open ask, then work, then idle. The ask is closed via
   `on_human_input_resolved`. Work activity is determined by the events before
   and after the model call. `GET /sessions` additionally lists live
   conversations discovered from processes, profile databases, and
   terminal-sessions records ([presence.py](/home/dmytro/projects/hermes-pet/src/presence.py)).
   A discovered id is listed only once its session row exists in the profile's
   state.db: a freshly started CLI first mints a placeholder id (pre-gateway)
   that is never persisted, and listing it would show a phantom pet that
   vanishes when its lease row fails the liveness checks.
3. The Windows vector pet
   ([webpet/host.py](/home/dmytro/projects/hermes-pet/src/webpet/host.py),
   pywebview + Qt WebEngine) polls `GET /sessions` about once per second and
   keeps one transparent always-on-top window per live conversation. State is
   pushed to the page as a `<body>` class; the SVG character is inlined into
   the page. Each conversation pet also gets its own shell color (tint) so
   simultaneous pets are distinguishable.

## History

- 2026-12-06: raster era (Tkinter pet, petdex sprite sheets) verified
  end-to-end; per-conversation pets introduced (docs/tasks/001).
- 2026-12-07: in-house vector SVG characters replaced the raster pet; the
  raster runtime is archived in `C:\Users\dmytr\hermes-pet\legacy-raster\`.
- 2026-12-08: per-pet shell tints added (docs/tasks/002); documentation
  translated to English.
- 2026-12-08: activity preview bubble added (docs/tasks/003, phase 1):
  broker previews the agent's latest message per session (state.db read-only
  + plugin turn_text events).

## Desired behavior vs implemented (current)

| User scenario | What is implemented |
|---|---|
| See and hear a request with a minimized terminal | Pet on top of windows, question bubble, and a separate Windows toast with sound. The signal is initiated by the Hermes hook. |
| See work, idle, and waiting for an answer | One pet per conversation with idle/working/asking states and distinct animations; offline state when the broker is unreachable >=10s. |
| Learn about a question asked in plain text | Not implemented — notifications are bound to the structured request event only; there is no detector for arbitrary text at the end of an answer. |
| Follow several sessions at once | One pet per live conversation, each with its own badge tag, question bubble, tray entry, and shell tint color. The answer is still typed in Hermes. |
| See what the agent is doing without opening the terminal | Implemented (docs/tasks/003, phase 1): the preview bubble shows the agent's latest message/activity in idle/working states; a live terminal preview via Windows UIA remains a possible phase 2. |
| Make it before the timeout | The signal is sent when the ask opens. No countdown in the window. The broker record expiry (30 minutes for an ask, 15 minutes for activity) is independent of the Hermes dialog deadline. |
| Turn the avatar on/off at will | Start/stop via BAT, Windows autostart shortcut, mouse dragging, tray hide/show, and quit via the context menu. |
| Get notifications on Android and Amazfit T-Rex 3 Pro | Wish from project Orest; not started. |
| Extend to other engines and computers | Integration is bound to Hermes in WSL. Native Hermes on Windows, Codex, and Claude are not connected. Moving the whole installation requires the WSL plugin, service, and scripts; the BAT files contain machine-specific absolute paths. |

## Verification and limits

Verified on December 8, 2026: broker healthy (`GET /health`), two live
conversations produced two pets with distinct tints (pixel scan of a desktop
screenshot: default gray-blue shell vs red shell; state colors unaffected),
assignments persisted in `session-characters.json` across a client restart.

Limits: the offline state reflects only broker connectivity loss (>=10s), not
the state of WSL itself; the transparent Qt WebEngine window captures clicks
over its whole area; visibility on top of other applications and the delay to
a real timeout were not manually verified during this pass.