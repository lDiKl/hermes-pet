#!/usr/bin/env python3
"""hermes-pet-broker — aggregate Hermes agent activity into one state for the desktop pet.

Stdlib-only HTTP server running inside WSL. The win-notify plugin POSTs lifecycle
events; the Windows pet polls GET /state. Aggregation across sessions:
asking > working > idle. Crashed sessions self-heal via TTL.

Endpoints:
  GET  /health        -> {"ok": true}
  GET  /state         -> {"state","question","kind","asks":[...],"working":[...],"updated"}
  POST /event         -> json {type, session_id, ...}
  POST /test/state    -> dev override: force state for N seconds {"state":"asking","question":"...","ttl":30}
"""

from __future__ import annotations

from presence import live_sessions, session_tag
import preview

import json
import os
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HOST = os.environ.get("HERMES_PET_BROKER_HOST", "127.0.0.1")
PORT = int(os.environ.get("HERMES_PET_BROKER_PORT", "8645"))
TURN_TTL = float(os.environ.get("HERMES_PET_TURN_TTL", "900"))    # a turn older than this is stale
ASK_TTL = float(os.environ.get("HERMES_PET_ASK_TTL", "1800"))     # an unanswered prompt expires after
MIN_PET_WORK_SECONDS = 2.0  # Desktop polls once per second.

_lock = threading.Lock()
_turns: dict[tuple[str, str], dict] = {}
_work_visible_until: dict[tuple[str, str], float] = {}
_asks: dict[str, dict] = {}    # request_id -> {session_id, kind, prompt, ts}
_forced: dict = {}             # dev override: {state, question, kind, until}


def _prune(now: float) -> None:
    preview.prune(now)
    for key in [key for key, until in _work_visible_until.items() if until <= now]:
        _work_visible_until.pop(key, None)
    for sid in [s for s, v in _turns.items() if now - v["ts"] > TURN_TTL]:
        _turns.pop(sid, None)
    for rid in [r for r, v in _asks.items() if now - v["ts"] > ASK_TTL]:
        _asks.pop(rid, None)
    if _forced.get("until") and now > _forced["until"]:
        _forced.clear()


def _state(now: float) -> dict:
    with _lock:
        _prune(now)
        if _forced:
            out = {"state": _forced.get("state", "idle"), "question": _forced.get("question", ""),
                   "kind": _forced.get("kind", ""), "asks": [], "working": [], "forced": True}
        else:
            ask_list = sorted(_asks.values(), key=lambda v: v["ts"])
            if ask_list:
                first = ask_list[0]
                out = {"state": "asking", "question": first["prompt"], "kind": first["kind"],
                       "asks": [dict(a) for a in ask_list], "working": sorted({sid for _, sid in _turns})}
            elif _turns:
                out = {"state": "working", "question": "", "kind": "", "asks": [],
                       "working": sorted({sid for _, sid in _turns})}
            else:
                out = {"state": "idle", "question": "", "kind": "", "asks": [], "working": []}
        out["updated"] = now
        return out


class Handler(BaseHTTPRequestHandler):
    server_version = "HermesPetBroker/1.0"

    def _json(self, code: int, obj) -> None:
        body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        self.wfile.write(body)

    def _body(self) -> dict:
        try:
            n = int(self.headers.get("Content-Length") or 0)
            return json.loads(self.rfile.read(n).decode("utf-8")) if n else {}
        except (ValueError, json.JSONDecodeError):
            return {}

    def do_GET(self) -> None:  # noqa: N802
        now = time.time()
        if self.path == "/sessions":
            live = live_sessions()
            with _lock:
                _prune(now)
                rows = []
                for profile, sid in live:
                    # Older loaded hooks omit the profile. Use those events only for an unambiguous ID.
                    keys = {(profile, sid)}
                    if sum(other == sid for _, other in live) == 1:
                        keys.add(("", sid))
                    asks = [a for a in _asks.values() if (a["profile"], a["session_id"]) in keys]
                    first = min(asks, key=lambda a: a["ts"]) if asks else {}
                    working = any(key in _turns or key in _work_visible_until for key in keys)
                    rows.append({"profile": profile, "session_id": sid, "tag": session_tag(profile, sid),
                                 "state": "asking" if asks else "working" if working else "idle",
                                 "question": first.get("prompt", ""), "kind": first.get("kind", ""),
                                 "preview": preview.session_preview(profile, sid, now)})
            self._json(200, {"sessions": rows})
        elif self.path == "/health":
            self._json(200, {"ok": True})
        elif self.path == "/state":
            self._json(200, _state(now))
        else:
            self._json(404, {"error": "not found"})

    def do_POST(self) -> None:  # noqa: N802
        now = time.time()
        body = self._body()
        if self.path == "/test/state":
            with _lock:
                if body.get("clear"):
                    _forced.clear()
                else:
                    _forced.update({"state": str(body.get("state") or "idle"),
                                    "question": str(body.get("question") or ""),
                                    "kind": str(body.get("kind") or ""),
                                    "until": now + float(body.get("ttl") or 30)})
            self._json(200, {"ok": True})
            return
        if self.path != "/event":
            self._json(404, {"error": "not found"})
            return
        etype = str(body.get("type") or "")
        sid = str(body.get("session_id") or "") or "unknown"
        profile = str(body.get("profile") or "")
        key = (profile, sid)
        with _lock:
            if etype in ("turn_start", "heartbeat"):
                if key not in _turns:
                    _work_visible_until[key] = now + MIN_PET_WORK_SECONDS
                _turns[key] = {"ts": now, "platform": str(body.get("platform") or "")}
            elif etype == "turn_text":
                preview.note_turn_text(profile, sid, str(body.get("text") or ""), now)
            elif etype == "turn_end":
                _turns.pop(key, None)
            elif etype == "ask_open":
                rid = str(body.get("request_id") or "") or f"{sid}-{int(now)}"
                _asks[(profile, rid)] = {"profile": profile, "session_id": sid, "kind": str(body.get("kind") or "clarify"),
                              "prompt": str(body.get("prompt") or ""), "ts": now}
            elif etype == "ask_close":
                rid = str(body.get("request_id") or "")
                if rid:
                    _asks.pop((profile, rid), None)
                else:
                    # dismiss without request_id: close ALL asks of this session
                    for k in [k for k, v in _asks.items() if v["session_id"] == sid]:
                        _asks.pop(k, None)
        self._json(200, {"ok": True})

    def log_message(self, fmt: str, *args) -> None:  # quiet: the pet polls every second
        return


def main() -> None:
    srv = ThreadingHTTPServer((HOST, PORT), Handler)
    srv.daemon_threads = True
    print(f"hermes-pet-broker listening on http://{HOST}:{PORT}", flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    main()
