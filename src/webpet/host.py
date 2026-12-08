#!/usr/bin/env python3
"""hermes-pet vector host — one transparent Qt WebEngine window per live conversation.

Replaces the legacy tkinter raster pet. Characters are SVG files under
characters/<slug>/ (character.svg + meta.json); conversation states come from
the broker's GET /sessions. The tray icon is serviced by pystray in a helper
thread; window lifecycle and state pushes happen in the poll thread.

Run (Windows, from the hermes-pet venv):  pythonw host.py
"""
from __future__ import annotations

import ctypes
import json
import logging
import os
import queue
import subprocess
import sys
import threading
import time
import urllib.request
from pathlib import Path

import pystray
import webview
from PIL import Image
from PySide6.QtCore import QTimer, Qt

try:
    ctypes.windll.user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))  # PER_MONITOR_AWARE_V2
except OSError:
    pass

HERE = Path(__file__).resolve().parent
WEB = HERE / "web"
CHARS = HERE / "characters"
BROKER = os.environ.get("HERMES_PET_BROKER", "http://localhost:8645")
ASSIGN_FILE = HERE / "session-characters.json"
LOG_FILE = HERE / "host.log"
POLL_SECONDS = 1.0
TRAY_REBUILD_SECONDS = 2.0
WIN_W, WIN_H = 220, 300
TASKBAR_GAP = 56
DISTRO = os.environ.get("HERMES_PET_DISTRO", "Ubuntu-MAX")
CLI = os.environ.get("HERMES_PET_CLI", "/home/dmytro/.local/bin/hermes")
OFFLINE_AFTER = 10.0
# Tint order for simultaneous pets: first conversation keeps the default
# gray-blue shell, each next one gets the next color; cycles when exhausted.
TINT_ORDER = [None, "red", "yellow", "green", "purple", "orange", "cyan"]

log = logging.getLogger("webpet")


def screen_size():
    u = ctypes.windll.user32
    # Qt positions and moves windows in logical pixels.
    scale = u.GetDpiForSystem() / 96
    return int(u.GetSystemMetrics(0) / scale), int(u.GetSystemMetrics(1) / scale)


def slot_position(index, sw, sh):
    cols = max(1, sw // (WIN_W + 24))
    x = (index % cols) * (WIN_W + 24)
    y = sh - WIN_H - TASKBAR_GAP - (index // cols) * (WIN_H + 16)
    return max(0, x), max(0, y)


def load_characters():
    out = []
    if CHARS.is_dir():
        for d in sorted(CHARS.iterdir()):
            svg_path = d / "character.svg"
            if not svg_path.is_file() or d.name.startswith("_"):
                continue
            meta = {}
            try:
                meta = json.loads((d / "meta.json").read_text(encoding="utf-8"))
            except (OSError, ValueError):
                pass
            out.append((d.name, svg_path.read_text(encoding="utf-8"), meta))
    out.sort(key=lambda item: (item[2].get("order", 99), item[0]))
    return out


def fetch_sessions():
    try:
        with urllib.request.urlopen(BROKER + "/sessions", timeout=1.5) as response:
            data = json.load(response)
            rows = data.get("sessions")
            return rows if isinstance(rows, list) else None
    except Exception:
        return None


class Api:
    """JS bridge exposed to each pet window (window.pywebview.api.*)."""

    def __init__(self, host, key):
        self._host = host
        self._key = key

    def resume_chat(self):
        self._host.launch_chat(self._key, ["chat", "--resume", self._key[1]])

    def browse_sessions(self):
        self._host.launch_chat(self._key, ["chat", "browse"])

    def new_chat(self):
        self._host.launch_chat(self._key, ["chat"])

    def dismiss_question(self):
        self._host.dismiss_question(self._key)

    def drag_move(self, dx, dy):
        self._host.drag_move(self._key, dx, dy)

    def hide_pets(self):
        self._host.actions.put(("toggle", None))

    def quit_app(self):
        self._host.actions.put(("quit", None))


class Desktop:
    def __init__(self):
        self.stop = threading.Event()
        self.actions = queue.Queue()
        self.windows = {}  # (profile, sid) -> record
        self.characters = load_characters()
        self.hidden = False
        self.offline_since = None
        self.offline_pushed = False
        # RLock: poll_loop holds it around sync(), which re-enters via helpers
        self.lock = threading.RLock()
        # Set on the GUI thread once the keepalive window has been created.
        self.gui_ready = threading.Event()
        self.sw, self.sh = screen_size()
        self.icon = None
        self.keepalive = None

    # --- assignments -------------------------------------------------------
    @staticmethod
    def load_assignments():
        try:
            data = json.loads(ASSIGN_FILE.read_text(encoding="utf-8"))
            return data if isinstance(data, dict) else {}
        except (OSError, ValueError):
            return {}

    @staticmethod
    def save_assignments(mapping):
        try:
            tmp = ASSIGN_FILE.with_suffix(".tmp")
            tmp.write_text(json.dumps(mapping, ensure_ascii=False), encoding="utf-8")
            tmp.replace(ASSIGN_FILE)
        except OSError:
            pass

    @staticmethod
    def _norm_assignment(value):
        """Saved value is {"slug", "tint"}; legacy plain strings mean tint=None."""
        if isinstance(value, dict):
            return value.get("slug"), value.get("tint")
        return value, None

    # --- windows -----------------------------------------------------------
    def create_record(self, key, slug, svg, label, row, tint=None):
        api = Api(self, key)
        x, y = slot_position(len(self.windows), self.sw, self.sh)
        win = webview.create_window(
            label, str(WEB / "pet.html"), width=WIN_W, height=WIN_H, x=x, y=y,
            frameless=True, on_top=True, transparent=True, focus=False,
            shadow=False, resizable=False, easy_drag=False, hidden=True, js_api=api)
        rec = {"win": win, "slug": slug, "svg": svg, "label": label, "key": key,
               "tint": tint, "last": None, "row": row, "init_sent": False,
               "x": x, "y": y}
        self.windows[key] = rec

        def on_loaded():
            self.push_state(rec, force=True)

        win.events.loaded += on_loaded
        if not win.events.before_show.wait(5):
            log.error("native window creation timed out for %s", label)
            self.windows.pop(key)
            self.destroy_record(rec)
            return

        def finish_window():
            win.native.setWindowFlag(Qt.WindowType.Tool, True)
            if not self.hidden:
                win.native.show()

        QTimer.singleShot(0, win.native, finish_window)
        log.info("created window %s (%s) at %s,%s", label, slug, x, y)

    def destroy_record(self, rec):
        try:
            rec["win"].destroy()
        except Exception:
            pass

    def sync(self, rows):
        with self.lock:
            row_map = {(r.get("profile", ""), r.get("session_id", "")): r for r in rows}
            for key in list(self.windows):
                if key not in row_map:
                    log.info("closing window %s", self.windows[key]["label"])
                    self.destroy_record(self.windows.pop(key))
            available = [slug for slug, _, _ in self.characters]
            if not row_map:
                return
            if not available:
                log.error("characters directory is empty: %s", CHARS)
                return
            svg_by_slug = {slug: svg for slug, svg, _ in self.characters}
            saved = self.load_assignments()
            used = {rec["slug"] for rec in self.windows.values()}
            used_tints = {rec.get("tint") for rec in self.windows.values()}
            free = [s for s in available if s not in used]
            ordered = sorted(row_map,
                             key=lambda k: self._norm_assignment(saved.get("/".join(k)))[0] not in free)
            new_saved = {}
            for key in ordered:
                row = row_map[key]
                jkey = "/".join(key)
                rec = self.windows.get(key)
                if rec is not None:
                    rec["row"] = row
                    new_saved[jkey] = {"slug": rec["slug"], "tint": rec.get("tint")}
                    continue
                pref_slug, pref_tint = self._norm_assignment(saved.get(jkey))
                if pref_slug in available and pref_slug not in used:
                    slug = pref_slug
                elif free:
                    slug = free.pop(0)
                else:
                    slug = available[0]  # pool exhausted: allow duplicates
                used.add(slug)
                if pref_tint in TINT_ORDER and pref_tint not in used_tints:
                    tint = pref_tint
                else:
                    avail_tints = [t for t in TINT_ORDER if t not in used_tints]
                    tint = avail_tints[0] if avail_tints else \
                        TINT_ORDER[len(self.windows) % len(TINT_ORDER)]  # cycle
                used_tints.add(tint)
                new_saved[jkey] = {"slug": slug, "tint": tint}
                label = f"{key[0] or 'default'} · {row.get('tag', '')}"
                self.create_record(key, slug, svg_by_slug[slug], label, row, tint)
            self.save_assignments(new_saved)
            self.offline_pushed = False
            self.push_states()

    # --- state pushes ------------------------------------------------------
    def push_state(self, rec, force=False):
        row = rec.get("row") or {}
        state = {"state": row.get("state", "idle"), "kind": row.get("kind", ""),
                 "question": row.get("question", ""), "preview": row.get("preview", "")}
        marker = (state["state"], state["kind"], state["question"], state["preview"])
        if not force and rec.get("init_sent") and marker == rec["last"]:
            return
        js = "petState(" + json.dumps(state) + ")"
        if not rec.get("init_sent"):
            js = "petUpdate(" + json.dumps({"svg": rec["svg"], "label": rec["label"],
                                            "tint": rec.get("tint")}) \
                 + "," + json.dumps(state) + ")"
        try:
            rec["win"].evaluate_js(js)
            rec["last"] = marker
            rec["init_sent"] = True
        except Exception as exc:
            # page not ready yet: keep init_sent False so the next tick retries
            log.debug("push failed for %s: %s", rec["label"], exc)

    def push_states(self):
        for rec in list(self.windows.values()):
            self.push_state(rec)

    def push_offline(self):
        if self.offline_pushed:
            return
        self.offline_pushed = True
        for rec in list(self.windows.values()):
            rec["last"] = ("offline", "", "", "")
            try:
                rec["win"].evaluate_js('petState({"state": "offline"})')
            except Exception:
                pass

    # --- tray actions ------------------------------------------------------
    def launch_chat(self, key, args):
        try:
            subprocess.Popen(
                ["wsl.exe", "-d", DISTRO, "--cd", "~", "--exec", CLI,
                 "-p", key[0] or "default", *args],
                creationflags=subprocess.CREATE_NEW_CONSOLE)
        except OSError as exc:
            log.error("chat launch failed: %s", exc)

    def dismiss_question(self, key):
        """Close all broker asks of this session (pet menu 'Скрыть вопрос агента')."""
        profile, sid = key
        body = json.dumps({"type": "ask_close", "session_id": sid, "profile": profile}).encode()
        req = urllib.request.Request(BROKER + "/event", data=body,
                                     headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=2) as response:
                log.info("dismissed asks for %s: %s", sid[:16], response.read().decode())
        except Exception as exc:
            log.error("dismiss_question failed: %s", exc)

    def drag_move(self, key, dx, dy):
        rec = self.windows.get(key)
        if not rec:
            return
        win = rec["win"]
        try:
            nx = int(round(win.x + dx))
            ny = int(round(win.y + dy))
            nx = max(-WIN_W // 2, min(self.sw - 60, nx))
            ny = max(0, min(self.sh - 80, ny))
            win.move(nx, ny)
            rec["x"], rec["y"] = nx, ny
        except Exception as exc:
            log.debug("drag failed: %s", exc)

    def toggle_visibility(self):
        self.hidden = not self.hidden
        for rec in self.windows.values():
            try:
                if self.hidden:
                    rec["win"].hide()
                else:
                    rec["win"].show()
            except Exception:
                pass
        log.info("pets %s", "hidden" if self.hidden else "shown")

    def quit(self):
        log.info("quit requested")
        self.stop.set()
        try:
            if self.icon:
                self.icon.stop()
        except Exception:
            pass
        with self.lock:
            for rec in self.windows.values():
                self.destroy_record(rec)
            self.windows.clear()
            try:
                if self.keepalive:
                    self.keepalive.destroy()
            except Exception:
                pass

    def drain_actions(self):
        while True:
            try:
                action, payload = self.actions.get_nowait()
            except queue.Empty:
                return
            if action == "quit":
                self.quit()
            elif action == "toggle":
                self.toggle_visibility()
            elif action == "resume":
                self.launch_chat(payload, ["chat", "--resume", payload[1]])

    # --- tray ---------------------------------------------------------------
    def status_text(self):
        if self.offline_since is not None and time.monotonic() - self.offline_since >= OFFLINE_AFTER:
            return "Брокер WSL недоступен"
        return f"Открытых разговоров: {len(self.windows)}"

    def build_menu(self):
        items = [pystray.MenuItem(self.status_text(), lambda icon, item: None)]
        for rec in sorted(self.windows.values(), key=lambda r: r["label"]):
            marker = " — ждёт ответа" if (rec.get("row") or {}).get("state") == "asking" else ""
            items.append(pystray.MenuItem(
                rec["label"] + marker,
                lambda icon, item, rec=rec: self.actions.put(("resume", rec["key"]))))
        items.append(pystray.Menu.SEPARATOR)
        items.append(pystray.MenuItem(
            "Показать питомцев" if self.hidden else "Скрыть питомцев",
            lambda icon, item: self.actions.put(("toggle", None))))
        items.append(pystray.MenuItem(
            "Завершить Hermes Pet",
            lambda icon, item: self.actions.put(("quit", None))))
        return pystray.Menu(*items)

    def tray_signature(self):
        labels = tuple(sorted(
            (rec["label"], (rec.get("row") or {}).get("state")) for rec in self.windows.values()))
        return (self.status_text(), labels, self.hidden)

    def tray_loop(self):
        try:
            image = Image.open(HERE / "orbitron.ico").convert("RGBA").resize(
                (32, 32), Image.Resampling.LANCZOS)
        except Exception as exc:
            log.error("tray icon failed: %s", exc)
            image = Image.new("RGBA", (32, 32), (89, 200, 245, 255))
        try:
            self.icon = pystray.Icon("hermes-pet", image, "Hermes Pet")
            self.icon.menu = self.build_menu()
            self.icon.run()
        except Exception:
            log.exception("tray thread died")

    # --- main poll loop -----------------------------------------------------
    def poll_loop(self):
        last_tray = 0.0
        signature = None
        first = True
        while not self.stop.is_set():
            self.stop.wait(POLL_SECONDS)
            if self.stop.is_set():
                break
            if not self.gui_ready.is_set():
                # GUI loop not up yet: windows would block inside create_window
                self.gui_ready.wait(POLL_SECONDS)
                if not self.gui_ready.is_set():
                    continue
            try:
                rows = fetch_sessions()
                if first:
                    log.info("first poll: %s", "rows=%d" % len(rows) if rows else "broker unreachable")
                    first = False
                if rows is None:
                    if self.offline_since is None:
                        self.offline_since = time.monotonic()
                    elif time.monotonic() - self.offline_since >= OFFLINE_AFTER:
                        with self.lock:
                            self.push_offline()
                else:
                    self.offline_since = None
                    with self.lock:
                        self.sync(rows)
                self.drain_actions()
                now = time.monotonic()
                if self.icon and now - last_tray >= TRAY_REBUILD_SECONDS:
                    last_tray = now
                    new_signature = self.tray_signature()
                    if new_signature != signature:
                        signature = new_signature
                        try:
                            self.icon.menu = self.build_menu()
                        except Exception as exc:
                            log.debug("tray menu rebuild failed: %s", exc)
            except Exception:
                log.exception("poll loop error")


def main():
    logging.basicConfig(filename=str(LOG_FILE), filemode="w", level=logging.INFO,
                        format="%(asctime)s %(levelname)s %(message)s", encoding="utf-8")

    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    handle = kernel.CreateMutexW(None, False, r"Local\HermesPetDesktop")
    if not handle:
        sys.exit("mutex failed")
    if ctypes.get_last_error() == 183:
        sys.exit("hermes-pet host already running")

    desktop = Desktop()
    if not desktop.characters:
        log.error("no characters found under %s — pets will not appear", CHARS)
    desktop.keepalive = webview.create_window(
        "hermes-pet-keepalive", str(WEB / "keepalive.html"), hidden=True,
        width=2, height=2, x=-200, y=-200, frameless=True, shadow=False)
    desktop.keepalive.events.before_show += lambda: QTimer.singleShot(0, desktop.gui_ready.set)
    threading.Thread(target=desktop.tray_loop, daemon=True).start()
    threading.Thread(target=desktop.poll_loop, daemon=True).start()
    webview.start(gui="qt")
    desktop.stop.set()
    kernel.CloseHandle(handle)


if __name__ == "__main__":
    main()
