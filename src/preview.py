#!/usr/bin/env python3
"""Read-only activity previews for the broker's GET /sessions.

What the agent last said or did, per conversation, for the pet's preview
bubble. Sources, in priority order:

1. the newest non-empty assistant message of the session in the profile's
   ``state.db`` (``messages`` table, read-only URI);
2. the newest ``turn_text`` event pushed by the win-notify plugin at turn
   end (cache with TTL, used when the DB has no text yet);
3. ``sessions.last_activity_description`` as a short activity label.

Tool outputs are never previewed: the bubble must not leak raw command
results or secrets. Everything is stdlib-only and non-blocking (short
sqlite timeout); failures degrade to an empty preview.
"""
from __future__ import annotations

import re
import sqlite3
import threading
import time

from presence import profile_home

PREVIEW_MAX = 500     # chars kept for the pet bubble (expanded view reads more)
ACTIVITY_MAX = 60     # chars for a fallback activity label
TEXT_CACHE_TTL = 3600.0  # a turn_text event survives this long

_lock = threading.Lock()
_texts: dict[tuple[str, str], dict] = {}  # (profile, sid) -> {"text", "ts"}

_HEADING = re.compile(r"^\s{0,3}#{1,6}\s*", re.M)
_QUOTE = re.compile(r"^\s{0,3}>\s?", re.M)
_CODE_SPAN = re.compile(r"`{1,3}([^`]*)`{1,3}")
_FENCE = re.compile(r"^\s{0,3}```.*$", re.M)
_WS = re.compile(r"\s+")


def clean_preview(text, limit=PREVIEW_MAX):
    """Single-line, markdown-lean, truncated preview text ('' when nothing)."""
    t = str(text or "")
    t = _FENCE.sub(" ", t)
    t = _HEADING.sub("", t)
    t = _QUOTE.sub("", t)
    t = _CODE_SPAN.sub(r"\1", t)
    t = t.replace("**", "")
    t = _WS.sub(" ", t).strip()
    if len(t) > limit:
        t = t[: limit - 1].rstrip() + "\u2026"
    return t


def _db_rows(home, sid):
    """(newest assistant text, last activity description) or (None, None)."""
    db_path = home / "state.db"
    if not db_path.is_file():
        return None, None
    db = sqlite3.connect(db_path.as_uri() + "?mode=ro", uri=True, timeout=0.25)
    try:
        msg = db.execute(
            "SELECT content FROM messages WHERE session_id=? AND role='assistant' "
            "AND content IS NOT NULL AND trim(content)<>'' "
            "ORDER BY rowid DESC LIMIT 1", (sid,)).fetchone()
        act = db.execute(
            "SELECT last_activity_description FROM sessions WHERE id=?", (sid,)).fetchone()
        return (msg[0] if msg else None), (act[0] if act else None)
    finally:
        db.close()


def note_turn_text(profile, sid, text, now=None):
    """Cache the assistant text from a plugin turn_text event."""
    cleaned = clean_preview(text, PREVIEW_MAX)
    if not cleaned or not sid:
        return
    with _lock:
        _texts[(profile or "", sid)] = {"text": cleaned, "ts": now or time.time()}


def prune(now=None):
    now = now or time.time()
    with _lock:
        for key in [k for k, v in _texts.items() if now - v["ts"] > TEXT_CACHE_TTL]:
            _texts.pop(key, None)


def session_preview(profile, sid, now=None):
    """Preview string for one live session ('' when nothing displayable)."""
    now = now or time.time()
    text = activity = None
    try:
        text, activity = _db_rows(profile_home(profile), sid)
    except (OSError, sqlite3.Error):
        pass
    preview = clean_preview(text) if text else ""
    if not preview:
        with _lock:
            cached = _texts.get((profile or "", sid)) or _texts.get(("", sid))
            if cached and now - cached["ts"] <= TEXT_CACHE_TTL:
                preview = cached["text"]
    if not preview and activity:
        preview = clean_preview(activity, ACTIVITY_MAX)
    return preview