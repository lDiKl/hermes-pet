# 003. Agent activity bubble (what the agent is doing)

Status: phase 1 implemented and verified 2026-12-08 (see below); phase 2
not started (optional, needs explicit go-ahead).

## Goal

Show a short preview of what the agent is currently doing in the pet's
bubble area, so the user can follow a conversation without switching to the
terminal window. Two phases; phase 1 is the deliverable, phase 2 is optional
and only started if phase 1 is not enough.

## Phase 1 — bubble preview from the session transcript (do first)

Data source: the already-available local records, no terminal scraping.

- Broker (`src/broker.py`): extend `GET /sessions` rows with a `preview`
  field — the tail of the most recent displayable assistant message of that
  session, truncated to a few lines/chars. While a turn is running (assistant
  row still empty) fall back to `sessions.last_activity_description`
  ("starting new turn", ...) or the last tool activity.
- Source of text: `~/.hermes/state.db` (`messages` table: `role`, `content`,
  `active`; `sessions.last_activity_description`). The broker already lives
  next to these files; read them read-only (`mode=ro`), never write.
- Plugin (`src/plugin/__init__.py`): `post_llm_call` already receives
  `assistant_response` — push it as a `turn_text` event to the broker so the
  preview appears at turn end without waiting for the next DB poll.
- Pet UI (`src/webpet/web/`): reuse the existing bubble plumbing
  (`pet.js` bubble plate) to show the preview under the character for
  idle/working states; asking state keeps its question priority (question
  wins over preview). Window is 220x300 physical px — keep the preview to
  ~2-3 lines with ellipsis, no scrolling.
- Privacy: preview must never contain secrets; strip/limit to assistant
  text and short activity labels, not tool outputs verbatim.

Verified facts from the feasibility pass (2026-12-08): `state.db` `messages`
holds finalized assistant markdown and user text; during a running turn the
assistant row is still empty; `post_llm_call` hook payload includes
`assistant_response`, `user_message`, `conversation_history`
(`agent/turn_finalizer.py`).

## Phase 2 — live terminal preview via Windows UIA (only if needed)

Literal "text from the terminal", live, not just turn boundaries.

- Feasibility verified 2026-12-08 on OMEN-MAX: Windows Terminal windows
  (class `CASCADIA_HOSTING_WINDOW_CLASS`) expose their `TermControl` element
  through UIA `TextPattern`; `DocumentRange.GetText(-1)` returned a 243K-char
  buffer in ~5 ms, including the Hermes TUI status line. Sanitizing the tail
  (strip control chars, drop empty lines) yields readable last lines.
- Known gaps to solve before building:
  - window-to-session mapping: terminal window titles carry the shell prompt
    title, not the pet/session tag. Cleanest fix: have the win-notify plugin
    emit an OSC window-title escape with the session tag on turn_start /
    ask_open, then match Windows Terminal windows by title. Matching by cwd
    from terminal-sessions breadcrumbs is unreliable (two terminals in one
    directory).
  - Windows-side UIA access from the pet host: `comtypes`/`pywinauto` in the
    pet `.venv` (resident reader; spawning PowerShell per poll costs ~1s).
  - TUI garbage: box-drawing characters, spinners, alternate-screen artifacts
    need sanitization; one `TermControl` per tab — pick the right tab by
    title.
- UI: expand on click/hover of the bubble (small popup window with the last
  ~10 sanitized lines), per the user's decision on 2026-12-08 phase 1 alone
  may be enough — do not start phase 2 without explicit go-ahead.

## Acceptance criteria (phase 1)

- Pet bubble shows a readable tail of the agent's latest message/activity for
  each live session; asking state is unaffected.
- Preview updates at turn end (plugin event) and at most once per second
  (host poll), with no visible flicker.
- Broker stays stdlib-only; state.db opened read-only; no new Windows deps.
- Docs (README, docs/overview.md) updated; task file moved from "planned" to
  a verified record.

## Phase 1 verification record (2026-12-08)

Implementation: `src/preview.py` (new, read-only previews), `src/broker.py`
(`preview` field in GET /sessions rows, `turn_text` event handling, cache
pruning), `src/presence.py` (`profile_home` helper), `src/plugin/__init__.py`
(`post_llm_call` also sends a truncated `turn_text` event), `src/webpet/host.py`
(preview in the pushed state + change marker), `web/pet.js` + `web/pet.css`
(preview bubble variant, question priority, 150-char client truncation).

- Unit tests on a synthetic HERMES_PET_HOME (fake state.db, no live agent):
  14/14 pass — markdown-lean cleaning, truncation, newest-assistant source,
  tool outputs never previewed, activity-description fallback, turn_text
  cache fallback (with and without profile), cache TTL expiry, /sessions
  wiring, asking-state coexistence.
- Browser harness (pet.js with inlined character.svg): 16/16 pass —
  visibility per state, icons (💬 idle / ⚙ working), question priority,
  asking-without-question fallback, offline hidden, truncation, tint
  preserved, preview background actually applied.
- Live on OMEN-MAX after deploy + pet restart: broker GET /sessions carried
  the preview; screenshot pixel scan found the neutral bubble (#eef2f7) with
  the agent's last message text; a synthetic ask_open put the yellow question
  bubble in its place (question wins), ask_close with the same request_id
  returned the pet to idle with the preview.