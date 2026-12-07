"""Windows desktop companions for open Hermes terminal conversations."""
import json
import os
import subprocess
from tkinter import messagebox
import time
from pathlib import Path
from tkinter.scrolledtext import ScrolledText
import urllib.request

import tkinter as tk

# Physical pixels everywhere: must run before Tk window creation.
try:
    import ctypes
    ctypes.windll.user32.SetProcessDPIAware()
except Exception:
    pass


HERE = os.path.dirname(os.path.abspath(__file__))
ASSETS = os.path.join(HERE, "assets")
BROKER_URL = os.environ.get("HERMES_PET_BROKER", "http://localhost:8645") + "/sessions"
FW, FH = 120, 130
TRANSPARENT = "#010203"
BADGE_H = 22             # name plate height under the sprite
BADGE_R = 7              # corner radius
BADGE_BG = "#223142"
BADGE_EDGE = "#4d6b8a"
BADGE_BEVEL_HI = "#46617e"
BADGE_BEVEL_LO = "#131c27"
DOT_COLORS = {"idle": "#58c26a", "working": "#f0b429", "asking": "#ef5b5b",
              "offline": "#8a93a0"}
DOT_RING = "#101a24"
BORDER_ASKING = "#8a5555"
TICK_MS = 183          # 1100ms loop / 6 frames
POLL_MS = 1000
WALK_STEP = 4         # px per tick while working
TASKBAR_GAP = 56

KIND_TITLES = {"clarify": "❓", "approval": "🔐", "sudo": "🔑"}


class Pet:
    def __init__(self, desktop, frames, session, slot):
        self.root = tk.Toplevel(desktop)
        self.hidden = False
        self.slot = slot
        self.profile = session["profile"]
        self.sid = session["session_id"]
        self.label = self.profile + " · " + session["tag"]
        self.frames = frames
        self.root.overrideredirect(True)
        self.root.attributes("-topmost", True)
        self.root.configure(bg=TRANSPARENT)
        try:
            self.root.attributes("-transparentcolor", TRANSPARENT)
        except tk.TclError:
            pass
        self.sw = self.root.winfo_screenwidth()
        self.sh = self.root.winfo_screenheight()
        self.width = max(FW, len(self.label) * 9 + 34)
        self.x = min(slot % max(1, self.sw // (self.width + 30)) * (self.width + 30), self.sw - self.width)
        self.y = self.sh - FH - TASKBAR_GAP - (slot // max(1, self.sw // (self.width + 30))) * (FH + 34)
        self.y = max(0, self.y)
        self.walk_origin = self.x
        self._place()

        self.canvas = tk.Canvas(self.root, width=FW, height=FH, bg=TRANSPARENT, highlightthickness=0)
        self.canvas.pack()
        self.img_id = self.canvas.create_image(0, 0, anchor="nw")

        self.badge = tk.Canvas(self.root, width=self.width, height=BADGE_H,
                               bg=TRANSPARENT, highlightthickness=0)
        self.badge.pack(fill="x")
        self._draw_badge()
        self.last_state = None
        self.transition_until = 0
        self.preview = ""
        self.preview_until = 0
        self.current_animation = ""
        self.displayed_text = None

        self.state = "idle"
        self.kind = ""
        self.question = ""
        self.direction = 1
        self.frame_i = 0
        self._drag = None
        self.chat_menu = tk.Menu(self.root, tearoff=0)

        self.bubble = tk.Toplevel(self.root)
        self.bubble.overrideredirect(True)
        self.bubble.attributes("-topmost", True)
        self.bubble_lbl = ScrolledText(
            self.bubble, bg="#fffbe8", fg="#222", font=("Segoe UI", 10),
            width=44, height=2, wrap="word", padx=10, pady=7, state="disabled",
        )
        self.bubble_lbl.pack()
        self.bubble.withdraw()

        self.canvas.bind("<ButtonPress-1>", self._drag_start)
        self.canvas.bind("<ButtonRelease-1>", self._release)
        self.canvas.bind("<B1-Motion>", self._drag_move)
        menu = tk.Menu(self.root, tearoff=0)
        animations = tk.Menu(menu, tearoff=0)
        for name in self.frames:
            animations.add_command(label=name, command=lambda n=name: self._preview(n))
        menu.add_cascade(label="Анимации", menu=animations)
        menu.add_command(label="Завершить приложение питомцев", command=desktop.destroy)
        self.canvas.bind("<Button-3>", lambda e: menu.tk_popup(e.x_root, e.y_root))

        self.update(session)
        self._tick()

    # --- placement / dragging -------------------------------------------------
    def _place(self) -> None:
        self.root.geometry(f"{self.width}x{FH + BADGE_H}+{int(self.x)}+{int(self.y)}")

    def _draw_badge(self):
        c = self.badge
        c.delete("all")
        w, h = self.width, BADGE_H
        r = min(BADGE_R, (h - 2) // 2)
        x0, y0, x1, y1 = 1, 1, w - 1, h - 1
        points = [x0 + r, y0, x1 - r, y0, x1, y0, x1, y0 + r,
                  x1, y1 - r, x1, y1, x1 - r, y1, x0 + r, y1,
                  x0, y1, x0, y1 - r, x0, y0 + r]
        self._plate = c.create_polygon(points, smooth=True, fill=BADGE_BG, outline=BADGE_EDGE)
        cy = h / 2
        self._bevel_hi = c.create_line(r + 3, y0 + 1.5, w - r - 3, y0 + 1.5, fill=BADGE_BEVEL_HI)
        self._bevel_lo = c.create_line(r + 3, y1 - 1.5, w - r - 3, y1 - 1.5, fill=BADGE_BEVEL_LO)
        self._dot = c.create_oval(7, cy - 3.5, 14, cy + 3.5,
                                  fill=DOT_COLORS["idle"], outline=DOT_RING)
        c.create_text(19, cy, anchor="w", text=self.label, fill="white",
                      font=("Segoe UI", 9, "bold"))
        self._repaint_badge()

    def _repaint_badge(self):
        state = self.state if hasattr(self, "state") else "idle"
        self.badge.itemconfig(self._dot, fill=DOT_COLORS.get(state, DOT_COLORS["idle"]))
        self.badge.itemconfig(self._plate,
                              outline=BORDER_ASKING if state == "asking" else BADGE_EDGE)

    def _preview(self, name):
        self.preview = name
        self.preview_until = time.monotonic() + 3

    def _drag_start(self, e) -> None:
        self._press = (e.x_root, e.y_root)
        self._moved = False
        self._drag = (e.x_root - self.x, e.y_root - self.y)

    def _drag_move(self, e) -> None:
        if self._drag:
            if max(abs(e.x_root - self._press[0]), abs(e.y_root - self._press[1])) >= 5:
                self._moved = True
            if not self._moved:
                return
            self.x = max(0, min(self.sw - self.width, e.x_root - self._drag[0]))
            self.y = max(0, min(self.sh - FH - BADGE_H, e.y_root - self._drag[1]))
            self._place()

    def _release(self, e):
        if self._drag is None:
            return
        self._drag = None
        if self._moved:
            self.walk_origin = self.x
            return
        menu = self.chat_menu
        menu.delete(0, "end")
        menu.add_command(label="Продолжить этот чат", command=lambda: self._chat("chat", "--resume", self.sid))
        menu.add_command(label="Другие разговоры…", command=lambda: self._chat("sessions", "browse"))
        menu.add_command(label="Начать новый чат", command=lambda: self._chat("chat"))
        try:
            menu.tk_popup(e.x_root, e.y_root)
        finally:
            menu.grab_release()

    def _chat(self, *args):
        distro = os.environ.get("HERMES_PET_DISTRO", "Ubuntu-MAX")
        cli = os.environ.get("HERMES_PET_CLI", "/home/dmytro/.local/bin/hermes")
        try:
            subprocess.Popen(
                ["wsl.exe", "-d", distro, "--cd", "~", "--exec", cli, "-p", self.profile, *args],
                creationflags=subprocess.CREATE_NEW_CONSOLE,
            )
        except OSError as exc:
            messagebox.showerror("Hermes", str(exc), parent=self.root)

    def update(self, session):
        self.state = session["state"]
        self.kind = session.get("kind", "")
        self.question = session.get("question", "")
        self._repaint_badge()

    # --- speech bubble --------------------------------------------------------
    def _bubble_show(self) -> None:
        icon = KIND_TITLES.get(self.kind, "❓")
        text = (self.question or "Hermes ждёт тебя в терминале.").strip()
        message = self.label + "\n" + icon + " " + text
        if message != self.displayed_text:
            self.displayed_text = message
            box = self.bubble_lbl
            box.configure(state="normal")
            box.delete("1.0", "end")
            box.insert("1.0", message)
            lines = sum(max(1, (len(line) + 35) // 36) for line in message.splitlines())
            box.configure(state="disabled", height=min(lines, 8))
            box.yview_moveto(0)
        self.bubble.deiconify()
        self.bubble.update_idletasks()
        bw = self.bubble.winfo_reqwidth()
        bh = self.bubble.winfo_reqheight()
        bx = max(0, min(self.sw - bw, self.x + FW // 2 - bw // 2))
        by = self.y - bh - 6
        if by < 0:
            by = self.y + FH + 6
        self.bubble.geometry(f"+{int(bx)}+{int(by)}")

    def _bubble_hide(self) -> None:
        if self.bubble.winfo_viewable():
            self.bubble.withdraw()

    # --- animation ------------------------------------------------------------
    def _tick(self) -> None:
        now = time.monotonic()
        if self.state != self.last_state:
            self.transition_until = now + 1.6
            previous = self.last_state
            self.last_state = self.state
            self.idle_animation = "jumping" if previous == "working" else "waving" if previous is None else "idle"
        if self.state == "asking":
            name = "review" if self.kind == "approval" else "waiting"
            if not self.hidden:
                self._bubble_show()
        else:
            self._bubble_hide()
            if now < self.preview_until:
                name = self.preview
            elif self.state == "offline":
                name = "failed"
            elif self.state == "working" and now < self.transition_until:
                name = "running"
            elif self.state == "working":
                self.x += self.direction * WALK_STEP
                left = max(0, self.walk_origin - 12)
                right = min(self.sw - self.width, self.walk_origin + 12)
                if self.x <= left:
                    self.x, self.direction = left, 1
                elif self.x >= right:
                    self.x, self.direction = right, -1
                name = "rright" if self.direction > 0 else "rleft"
                self._place()
            else:
                name = self.idle_animation if now < self.transition_until else "idle"
        frames = self.frames.get(name) or self.frames["idle"]
        self.frame_i = (self.frame_i + 1) % len(frames) if name == self.current_animation else 0
        self.current_animation = name
        try:
            self.canvas.itemconfig(self.img_id, image=frames[self.frame_i % len(frames)])
        except Exception:
            pass
        self.root.after(TICK_MS, self._tick)


class Desktop:
    def __init__(self):
        self.root = tk.Tk()
        self.root.withdraw()
        self.hidden = False
        self.tray = None
        self.pets = {}
        self.images = {}
        self.skin_worker = None
        self.retry_after = 0
        self.assignment_path = Path(HERE, "session-skins.json")
        try:
            self.saved = json.loads(self.assignment_path.read_text(encoding="utf-8"))
            if not isinstance(self.saved, dict):
                self.saved = {}
        except (OSError, ValueError):
            self.saved = {}
        self.offline_since = None
        self.last_report = None
        self.poll()

    def _images(self, slug):
        if slug not in self.images:
            frames = {}
            folder = Path(HERE, "pets", slug, "frames") if slug else Path(ASSETS)
            for path in sorted(folder.glob("*_*.png")):
                name, _, index = path.stem.rpartition("_")
                if index.isdigit():
                    frames.setdefault(name, []).append(tk.PhotoImage(master=self.root, file=str(path)))
            if not frames.get("idle"):
                raise ValueError(f"No idle animation: {folder}")
            self.images[slug] = frames
        return self.images[slug]

    def _replenish(self, count):
        if self.skin_worker and self.skin_worker.poll() is None:
            return
        if time.monotonic() < self.retry_after:
            return
        self.retry_after = time.monotonic() + 60
        distro = os.environ.get("HERMES_PET_DISTRO", "Ubuntu-MAX")
        script = os.environ.get("HERMES_PET_FILL", "/home/dmytro/projects/hermes-pet/scripts/fill-skins.py")
        try:
            self.skin_worker = subprocess.Popen(
                ["wsl.exe", "-d", distro, "--exec", "/usr/bin/python3", script, str(count)],
                creationflags=subprocess.CREATE_NO_WINDOW,
            )
        except OSError:
            pass

    def sync(self, rows):
        sessions = {(row["profile"], row["session_id"]): row for row in rows}
        for key in self.pets.keys() - sessions.keys():
            self.pets.pop(key).root.destroy()
        slots = {pet.slot for pet in self.pets.values()}
        available = sorted(p.parent.parent.name for p in Path(HERE, "pets").glob("*/frames/idle_0.png"))
        try:
            primary = Path(HERE, "primary-skin.txt").read_text(encoding="utf-8").strip()
        except OSError:
            primary = "orbitron"
        available.sort(key=lambda name: name != primary)
        used = {p.skin for p in self.pets.values() if p.skin}
        free = [name for name in available if name not in used]
        # Restore surviving conversations before allocating their skins to newcomers.
        ordered = sorted(sessions, key=lambda key: self.saved.get("/".join(key)) not in free)
        for key in ordered:
            row = sessions[key]
            pet = self.pets.get(key)
            if pet and pet.skin:
                pet.update(row)
                continue
            preferred = self.saved.get("/".join(key))
            skin = preferred if preferred in free else next(iter(free), "")
            if skin:
                free.remove(skin)
            if pet:
                if skin:
                    pet.frames = self._images(skin)
                pet.update(row)
            else:
                slot = next(i for i in range(len(slots) + 1) if i not in slots)
                slots.add(slot)
                pet = self.pets[key] = Pet(self.root, self._images(skin), row, slot)
            pet.skin = skin
            if self.hidden:
                self.set_visibility(pet)
        if len(available) < len(sessions):
            self._replenish(len(sessions))
        assignments = {"/".join(key): p.skin for key, p in self.pets.items() if p.skin}
        if assignments != self.saved:
            try:
                tmp = self.assignment_path.with_suffix(".tmp")
                tmp.write_text(json.dumps(assignments), encoding="utf-8")
                tmp.replace(self.assignment_path)
                self.saved = assignments
            except OSError:
                pass

    def set_visibility(self, pet):
        pet.hidden = self.hidden
        if self.hidden:
            pet.bubble.withdraw()
            pet.root.withdraw()
        else:
            pet.root.deiconify()

    def toggle_visibility(self):
        self.hidden = not self.hidden
        for pet in self.pets.values():
            self.set_visibility(pet)

    def tray_items(self):
        status = "Брокер WSL недоступен" if self.offline_since is not None else f"Открытых разговоров: {len(self.pets)}"
        items = [("Hermes Pet — " + status, None)]
        for pet in self.pets.values():
            marker = " — ждёт ответа" if pet.state == "asking" else ""
            items.append((pet.label + marker, lambda p=pet: p._chat("chat", "--resume", p.sid)))
        items.extend([(None, None),
                      ("Показать питомцев" if self.hidden else "Скрыть питомцев", self.toggle_visibility),
                      ("Завершить Hermes Pet", self.root.destroy)])
        return items

    def poll(self):
        try:
            with urllib.request.urlopen(BROKER_URL, timeout=0.8) as response:
                rows = json.load(response)["sessions"]
        except (OSError, ValueError, KeyError):
            if self.offline_since is None:
                self.offline_since = time.monotonic()
            elif time.monotonic() - self.offline_since >= 10:
                self.sync([])
            for pet in self.pets.values():
                pet.update({"state": "offline"})
        else:
            self.offline_since = None
            self.sync(rows)
        if self.tray:
            self.tray.update(self.tray_items()[0][0])
        report = [{"label": p.label, "skin": p.skin, "state": p.state, "animation": p.current_animation,
                   "bubble": bool(p.bubble.winfo_viewable())} for p in self.pets.values()]
        if report != self.last_report:
            try:
                Path(HERE, "pet-pos.json").write_text(json.dumps({"pets": report}, ensure_ascii=False), encoding="utf-8")
                self.last_report = report
            except OSError:
                pass
        self.root.after(POLL_MS, self.poll)


if __name__ == "__main__":
    from windows_tray import run
    run(Desktop)
