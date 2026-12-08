"""win-notify — Windows toast + desktop-pet state feed.

``on_human_input_request`` (clarify / approval / sudo) shows a native Windows toast
(via ~/.hermes/bin/win-toast.sh) and opens an "asking" entry in the local pet broker;
``on_human_input_resolved`` closes it. ``pre_llm_call`` / ``post_llm_call`` stream
turn activity so the pet can animate "working" vs "idle".

Every callback is fire-and-forget: a daemon thread does the HTTP POST / toast with a
short timeout, the hook itself returns in microseconds and never breaks the agent.
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
import subprocess
import threading
import urllib.request

logger = logging.getLogger(__name__)

BROKER_URL = os.environ.get("HERMES_PET_BROKER", "http://127.0.0.1:8645").rstrip("/")
TOAST_SCRIPT = os.path.expanduser(os.environ.get("HERMES_WIN_TOAST", "~/.hermes/bin/win-toast.sh"))

# Chat-platform turns are already visible in the chat app; don't double-notify.
_CHAT_PLATFORMS = {"telegram", "discord", "slack", "whatsapp", "signal", "homeassistant", "email", "yuanbao"}
_TITLES = {
    "clarify": "Гермес задаёт вопрос",
    "approval": "Гермес: нужно подтверждение команды",
    "sudo": "Гермес: нужен sudo-пароль",
}


def _post(event: dict) -> None:
    try:
        req = urllib.request.Request(
            BROKER_URL + "/event",
            data=json.dumps(event, ensure_ascii=False).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=2) as resp:
            resp.read(64)
    except Exception:
        logger.debug("win-notify broker post failed", exc_info=True)


def _send(event: dict) -> None:
    from hermes_constants import get_hermes_home, profile_name_for_home
    event["profile"] = profile_name_for_home(get_hermes_home()) or "default"
    threading.Thread(target=_post, args=(event,), daemon=True).start()


def _toast(title: str, message: str) -> None:
    def run() -> None:
        try:
            subprocess.run(["bash", TOAST_SCRIPT, title, message], timeout=30, capture_output=True)
        except Exception:
            logger.debug("win-notify toast failed", exc_info=True)

    threading.Thread(target=run, daemon=True).start()


def _on_human_input_request(**kw) -> None:
    kind = str(kw.get("kind") or "")
    platform = str(kw.get("platform") or "")
    prompt = str(kw.get("prompt") or "")
    _send({"type": "ask_open", "session_id": str(kw.get("session_id") or ""),
           "request_id": str(kw.get("request_id") or ""), "kind": kind,
           "prompt": prompt, "platform": platform})
    if platform not in _CHAT_PLATFORMS and kind in _TITLES:
        from hermes_constants import get_hermes_home, profile_name_for_home
        profile = profile_name_for_home(get_hermes_home()) or "default"
        sid = str(kw.get("session_id") or "")
        tag = hashlib.sha256((profile + "/" + sid).encode()).hexdigest()[:8].upper()
        title = f"{profile} · {tag} — {_TITLES[kind]}" if sid else _TITLES[kind]
        _toast(title, prompt[:220] or "Жду ответа в окне Hermes.")


def _on_human_input_resolved(**kw) -> None:
    _send({"type": "ask_close", "session_id": str(kw.get("session_id") or ""),
           "request_id": str(kw.get("request_id") or ""), "kind": str(kw.get("kind") or ""),
           "platform": str(kw.get("platform") or "")})


def _on_pre_llm_call(**kw) -> None:
    _send({"type": "turn_start", "session_id": str(kw.get("session_id") or ""),
           "platform": str(kw.get("platform") or "")})


def _on_post_llm_call(**kw) -> None:
    _send({"type": "turn_end", "session_id": str(kw.get("session_id") or ""),
           "platform": str(kw.get("platform") or "")})
    # The hook payload carries the final answer text; forward a truncated copy
    # so the pet bubble can preview what the agent just did (turn_text event).
    response = kw.get("assistant_response")
    if isinstance(response, str) and response.strip():
        _send({"type": "turn_text", "session_id": str(kw.get("session_id") or ""),
               "platform": str(kw.get("platform") or ""), "text": response[:700]})


def register(ctx) -> None:
    ctx.register_hook("on_human_input_request", _on_human_input_request)
    ctx.register_hook("on_human_input_resolved", _on_human_input_resolved)
    ctx.register_hook("pre_llm_call", _on_pre_llm_call)
    ctx.register_hook("post_llm_call", _on_post_llm_call)
