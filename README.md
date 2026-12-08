# hermes-pet

Hermes pet on top of Windows windows + Windows toast notifications: they show
when the WSL agent is working, idle, or waiting for a human (clarify / approval /
sudo). Solves the "question asked in a minimized terminal — nobody answered —
session timed out" problem.

Pipeline: Hermes observer hooks → `win-notify` plugin → broker (WSL,
127.0.0.1:8645) → (a) Windows toast with sound, (b) vector pet on Windows
(transparent Qt WebEngine windows, SVG characters).

## This is the source of truth

The repository contains all sources. Working locations are copies installed by
`scripts/deploy.sh`:

| Source (repo)                            | Deployed to                                          |
|--------------------------------------------|----------------------------------------------------------|
| `src/plugin/` (plugin.yaml, __init__.py)   | `~/.hermes/plugins/win-notify/`                          |
| `src/broker.py`                            | systemd user unit `hermes-pet-broker.service`            |
| `src/win-toast.sh`                         | `~/.hermes/bin/win-toast.sh`                             |
| `src/webpet/` (host, web, characters)      | `C:\Users\dmytr\hermes-pet\webpet\`                      |
| `src/orbitron.ico`                         | `...\webpet\orbitron.ico` (tray icon; generated from `src/webpet/characters/orbitron/icon.svg` by `scripts/make-tray-icon.py`) |
| `scripts/win/*` (bat/ps1)                  | `C:\Users\dmytr\hermes-pet\` (start/stop/kill/startup)   |

Edit only here, then `bash scripts/deploy.sh` and restart the pet
(stop-pet.bat / start-pet.bat in the Windows folder).

## Structure

    src/
      plugin/        Hermes win-notify plugin (hooks -> broker + toast)
      broker.py      state aggregator (stdlib http, asking>working>idle, TTL)
      presence.py    live-conversation discovery (processes, profile DB, terminal-sessions)
      preview.py     read-only activity previews for the bubble (state.db + turn_text cache)
      webpet/        vector pet for Windows
        host.py      host: Qt WebEngine window per session, pystray tray, broker polling
        web/         pet.html/css/js (badge, question/preview bubble, menu, drag)
        characters/  SVG characters: <slug>/character.svg + meta.json
      win-toast.sh   WinRT toast from WSL (PowerShell 5.1, base64 against mojibake)
    scripts/
      deploy.sh      install to working locations (idempotent)
      enable-profile.sh  wire the plugin into a named profile
      make-tray-icon.py  regenerate orbitron.ico from the character icon art
      win/           Windows start/stop/autostart scripts
    systemd/
      hermes-pet-broker.service
    docs/
      overview.md    installation overview (current state)
      tasks/         records of completed tasks

## Characters (vector, in-house)

Ready-made sprite sheets from petdex are no longer downloaded — characters are
created in-house and live in the repository: `src/webpet/characters/<slug>/`.

Each character is a folder:
- `character.svg` — vector character (viewBox ~200×230, transparent background);
- `meta.json` — `{"name": "...", "order": N}` (distribution order to conversations).

Animation contract (see `src/webpet/characters/README.md`):
- state arrives as a class on `<body>`: `state-idle`, `state-working`,
  `state-asking`, `state-offline`;
- state colors are page CSS variables `--dot` / `--eye`
  (idle — blue, working — green, asking — yellow, offline — gray);
- ambient animations (hover, blink, core pulse, satellite, antenna sway) —
  always on; state motions (walk, hop, "!" bubble, eye glow in the state
  color) — only in their state;
- ids/classes inside the SVG are prefixed (several windows do not share one
  document, but the prefix protects against future multi-character rendering).

A character can be viewed directly in a browser: add the state class manually
(`<body class="state-asking">` — no wrapper needed; open the SVG through the
test harness `web/pet.html` or just edit the class in devtools).

## Pet states

Broker: asking > working > idle (+ offline when the connection is lost >10s).
One pet window per live conversation (GET /sessions):

| State   | Dot color | Character animation                          |
|---------|-----------|----------------------------------------------|
| idle    | blue      | hover, blink, core pulse, antenna sway       |
| working | green     | rocking walk left-right, green eye glow      |
| asking  | yellow    | hop, antenna wag, yellow eye glow, "!", question bubble |
| offline | gray      | fade/gray filter, animations paused          |

### Activity preview bubble

In idle/working states the bubble shows a short preview of what the agent last
said or did (neutral plate, 💬/⚙ icon): the broker reads the newest
non-empty assistant message of the session from the profile's `state.db`
(read-only), falls back to the `turn_text` event the win-notify plugin pushes
at turn end (`post_llm_call` carries the final answer), and finally to
`sessions.last_activity_description`. Tool outputs are never previewed. An
open ask always wins: the yellow question bubble replaces the preview.

The bubble sits in a reserved top zone of the window and never overlaps the
character. It auto-hides 10 seconds after appearing (questions never
auto-hide). Clicking a preview expands it into a larger scrollable reading
view (up to 500 chars); while expanded the auto-hide countdown is paused,
collapsing resumes it. Dragging the window never triggers the expand.

## Known limits

- Native Hermes on Windows (%LOCALAPPDATA%\hermes) is not connected (the
  toast script is bash-specific). Codex/Claude are not connected.
- There is no "question in plain text" detector — the signal comes only from
  the structured on_human_input_request hooks.
- The offline state reflects only the loss of connection to the broker (>=10s),
  not the state of WSL itself.
- The Windows folder path is set by env `HERMES_PET_WIN_DIR` (default
  C:\Users\dmytr\hermes-pet).
- The transparent Qt WebEngine window captures clicks across its whole area
  (even on transparent pixels) — windows are pet-sized, this is acceptable.

## Operations

- Broker state: `GET http://localhost:8645/state`;
  force state: `POST /test/state {"state":"asking","question":"test","ttl":20}`,
  reset `{"clear":true}`.
- Pet debugging: `C:\Users\dmytr\hermes-pet\webpet\host.log` (host) and
  `session-characters.json` (character/tint assignments per session).
- Broker: `systemctl --user restart hermes-pet-broker`.
- The Windows pet environment is managed by deploy.sh. Manually: `python -m venv .venv`,
  then `.venv\Scripts\pip install "pywebview[pyside6]>=6.2.1" pystray pillow`.
- Installation details: `docs/overview.md` and `C:\Users\dmytr\hermes-pet\README.md`.

### Interacting through the pet

Right-click on the pet opens a menu (the UI is Russian): continue this chat
(`hermes chat --resume <id>` in a separate Windows terminal), other
conversations, start a new chat, hide the agent question (resets all asks of
the session in the broker — for a stuck question), hide pets, quit Hermes Pet.
Left-button drag moves the pet window. By default Ubuntu-MAX and the main
profile CLI at /home/dmytro/.local/bin/hermes are used. Path and distribution
can be overridden with the Windows env vars HERMES_PET_CLI and HERMES_PET_DISTRO.

### Pets of open conversations

The Windows client starts via HermesPet.lnk and stays in the background with
zero windows (with a hidden keepalive window) until the broker discovers live
conversations. Pets display on top of windows, and control is available through
the Hermes Pet icon in the notification area. Under each character is a badge
with the profile and a stable eight-character conversation tag; the same tag
appears on the toast question.

The broker serves the list via GET /sessions. The gateway CLI is discovered by
a live Hermes process, an open profile database file, and a fresh
terminal-sessions record for its TTY (the standard session.terminal_continue
setting). Live CLI/TUI records in runtime/active_sessions.json are also
supported. When the broker is lost for >=10s, pets switch to the offline state
and keep looking for connectivity.

To enable notifications in an existing named profile, run
`scripts/enable-profile.sh NAME` from WSL. On OMEN-MAX the observer is
installed for default, dev, and reviewer. When the observer code changes,
install the new version into the profiles in use.

### Characters of simultaneous conversations

The first conversation gets the first free character (order — meta.json
`order`). When a conversation closes, the character is freed; assignments of
live sessions persist across client restarts (`webpet/session-characters.json`,
values are `{"slug", "tint"}` objects; legacy plain strings are read as
tint=null). If there are fewer characters than conversations, extra windows get
a duplicate of the first.

To make simultaneously open conversations easy to distinguish, each pet is
assigned a shell color (tint): the first stays the standard gray-blue, the next
is red, then yellow, green, purple, orange, and cyan; when the palette is
exhausted, colors repeat cyclically. A freed color goes to a new conversation.
The color is set by the `body.tint-<name>` class and the CSS variables
`--shell-*`, `--ring-*`, `--ant-*` (contract — in
`src/webpet/characters/README.md`); the state colors (`--dot`/`--eye`) are not
changed.

### Control from the Windows notification area

The Orbitron icon ("Hermes Pet", pystray) stays next to the clock or in hidden
icons while the client runs. A click with any button opens a menu with the
broker status, the conversation count, and jumping to the selected chat.
"Hide pets" removes the windows until "Show pets". Separate Hermes system
notifications keep arriving. "Quit Hermes Pet" closes the client. To restart —
start-pet.bat.