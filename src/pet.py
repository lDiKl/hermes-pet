"""Hermes desktop pet — Homelander walks your Windows desktop and shows agent state.

Reads http://localhost:8645/state (hermes-pet-broker in WSL) once per second:
  idle    -> stands idle
  working -> walks back and forth along the bottom of the screen
  asking  -> waits + shows a speech bubble with the agent's question

Stdlib-only (tkinter). Drag with the left mouse button, right-click -> Exit.
"""

import json
import os
import textwrap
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
BROKER_URL = os.environ.get("HERMES_PET_BROKER", "http://localhost:8645") + "/state"
FW, FH = 120, 130
TRANSPARENT = "#010203"
TICK_MS = 183          # 1100ms loop / 6 frames
POLL_MS = 1000
WALK_STEP = 22         # px per tick while working
TASKBAR_GAP = 56

KIND_TITLES = {"clarify": "❓", "approval": "🔐", "sudo": "🔑"}


class Pet:
    def __init__(self) -> None:
        self.root = tk.Tk()
        self.root.overrideredirect(True)
        self.root.attributes("-topmost", True)
        self.root.configure(bg=TRANSPARENT)
        try:
            self.root.attributes("-transparentcolor", TRANSPARENT)
        except tk.TclError:
            pass
        self.sw = self.root.winfo_screenwidth()
        self.sh = self.root.winfo_screenheight()
        self.x = (self.sw - FW) // 2
        self.y = self.sh - FH - TASKBAR_GAP
        self._place()

        self.canvas = tk.Canvas(self.root, width=FW, height=FH, bg=TRANSPARENT, highlightthickness=0)
        self.canvas.pack()
        self.img_id = self.canvas.create_image(0, 0, anchor="nw")

        self.frames = {}
        for name in ("idle", "rright", "rleft", "waiting", "running"):
            self.frames[name] = [
                tk.PhotoImage(file=os.path.join(ASSETS, f"{name}_{i}.png")) for i in range(6)
            ]

        self.state = "idle"
        self.kind = ""
        self.question = ""
        self.direction = 1
        self.frame_i = 0
        self._drag = None

        self.bubble = tk.Toplevel(self.root)
        self.bubble.overrideredirect(True)
        self.bubble.attributes("-topmost", True)
        self.bubble_lbl = tk.Label(
            self.bubble, bg="#fffbe8", fg="#222", font=("Segoe UI", 10),
            justify="left", padx=10, pady=7, wraplength=320,
        )
        self.bubble_lbl.pack()
        self.bubble.withdraw()

        self.canvas.bind("<ButtonPress-1>", self._drag_start)
        self.canvas.bind("<B1-Motion>", self._drag_move)
        menu = tk.Menu(self.root, tearoff=0)
        menu.add_command(label="Выход", command=self.root.destroy)
        self.canvas.bind("<Button-3>", lambda e: menu.tk_popup(e.x_root, e.y_root))

        self._poll()
        self._tick()

    # --- placement / dragging -------------------------------------------------
    def _place(self) -> None:
        self.root.geometry(f"{FW}x{FH}+{int(self.x)}+{int(self.y)}")

    def _drag_start(self, e) -> None:
        self._drag = (e.x_root - self.x, e.y_root - self.y)

    def _drag_move(self, e) -> None:
        if self._drag:
            self.x = max(0, min(self.sw - FW, e.x_root - self._drag[0]))
            self.y = max(0, min(self.sh - FH, e.y_root - self._drag[1]))
            self._place()

    # --- broker polling -------------------------------------------------------
    def _poll(self) -> None:
        try:
            with urllib.request.urlopen(BROKER_URL, timeout=0.8) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            self.state = str(data.get("state") or "idle")
            self.kind = str(data.get("kind") or "")
            self.question = str(data.get("question") or "")
        except Exception:
            self.state, self.kind, self.question = "idle", "", ""
        self._debug_report()
        self.root.after(POLL_MS, self._poll)

    def _debug_report(self) -> None:
        try:
            import time
            with open(os.path.join(HERE, "pet-pos.json"), "w", encoding="utf-8") as fh:
                json.dump({"x": self.x, "y": self.y, "state": self.state,
                           "kind": self.kind, "screen": [self.sw, self.sh],
                           "bubble": bool(self.bubble.winfo_viewable()), "ts": time.time()}, fh)
        except Exception:
            pass

    # --- speech bubble --------------------------------------------------------
    def _bubble_show(self) -> None:
        icon = KIND_TITLES.get(self.kind, "❓")
        text = (self.question or "Hermes ждёт тебя в терминале.").strip()
        if len(text) > 140:
            text = text[:137] + "..."
        lines = []
        for para in text.splitlines() or [""]:
            lines.extend(textwrap.wrap(para, 42) or [""])
        self.bubble_lbl.config(text=icon + " " + "\n".join(lines[:5]))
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
        self.frame_i = (self.frame_i + 1) % 6
        if self.state == "asking":
            frames = self.frames["waiting"]
            self._bubble_show()
        else:
            self._bubble_hide()
            if self.state == "working":
                self.x += self.direction * WALK_STEP
                if self.x <= 0:
                    self.x, self.direction = 0, 1
                elif self.x >= self.sw - FW:
                    self.x, self.direction = self.sw - FW, -1
                frames = self.frames["rright" if self.direction > 0 else "rleft"]
                self._place()
            else:
                frames = self.frames["idle"]
        try:
            self.canvas.itemconfig(self.img_id, image=frames[self.frame_i % len(frames)])
        except Exception:
            pass
        self.root.after(TICK_MS, self._tick)

    def run(self) -> None:
        self.root.mainloop()


if __name__ == "__main__":
    Pet().run()
