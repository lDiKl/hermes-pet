"""One Explorer notification icon, serviced by Tk's existing Windows message loop."""
import ctypes as c
from ctypes import wintypes as w
from pathlib import Path

user = c.WinDLL("user32", use_last_error=True)
shell = c.WinDLL("shell32", use_last_error=True)
common = c.WinDLL("comctl32", use_last_error=True)
kernel = c.WinDLL("kernel32", use_last_error=True)
HANDLE = w.HANDLE
UINT_PTR = c.c_size_t
LONG_PTR = c.c_ssize_t
SUBCLASS = c.WINFUNCTYPE(LONG_PTR, HANDLE, w.UINT, UINT_PTR, LONG_PTR, UINT_PTR, UINT_PTR)
CALLBACK_MESSAGE = 0x8001


class IconData(c.Structure):
    _fields_ = [
        ("cbSize", w.DWORD), ("hWnd", HANDLE), ("uID", w.UINT), ("uFlags", w.UINT),
        ("uCallbackMessage", w.UINT), ("hIcon", HANDLE), ("szTip", w.WCHAR * 128),
        ("dwState", w.DWORD), ("dwStateMask", w.DWORD), ("szInfo", w.WCHAR * 256),
        ("uVersion", w.UINT), ("szInfoTitle", w.WCHAR * 64), ("dwInfoFlags", w.DWORD),
        ("guidItem", c.c_byte * 16), ("hBalloonIcon", HANDLE),
    ]


def api(library, name, result, *args):
    func = getattr(library, name)
    func.restype, func.argtypes = result, args
    return func


create_window = api(user, "CreateWindowExW", HANDLE, w.DWORD, w.LPCWSTR, w.LPCWSTR, w.DWORD,
                    c.c_int, c.c_int, c.c_int, c.c_int, HANDLE, HANDLE, HANDLE, HANDLE)
load_image = api(user, "LoadImageW", HANDLE, HANDLE, w.LPCWSTR, w.UINT, c.c_int, c.c_int, w.UINT)
notify = api(shell, "Shell_NotifyIconW", w.BOOL, w.DWORD, c.POINTER(IconData))
subclass = api(common, "SetWindowSubclass", w.BOOL, HANDLE, SUBCLASS, UINT_PTR, UINT_PTR)
remove_subclass = api(common, "RemoveWindowSubclass", w.BOOL, HANDLE, SUBCLASS, UINT_PTR)
default_proc = api(common, "DefSubclassProc", LONG_PTR, HANDLE, w.UINT, UINT_PTR, LONG_PTR)
create_menu = api(user, "CreatePopupMenu", HANDLE)
append_menu = api(user, "AppendMenuW", w.BOOL, HANDLE, w.UINT, UINT_PTR, w.LPCWSTR)
track_menu = api(user, "TrackPopupMenu", w.UINT, HANDLE, w.UINT, c.c_int, c.c_int, c.c_int, HANDLE, HANDLE)
foreground = api(user, "SetForegroundWindow", w.BOOL, HANDLE)
destroy_menu = api(user, "DestroyMenu", w.BOOL, HANDLE)
destroy_window = api(user, "DestroyWindow", w.BOOL, HANDLE)
destroy_icon = api(user, "DestroyIcon", w.BOOL, HANDLE)
post = api(user, "PostMessageW", w.BOOL, HANDLE, w.UINT, UINT_PTR, LONG_PTR)
mutex = api(kernel, "CreateMutexW", HANDLE, HANDLE, w.BOOL, w.LPCWSTR)
close_handle = api(kernel, "CloseHandle", w.BOOL, HANDLE)


class Tray:
    def __init__(self, desktop):
        self.desktop = desktop
        self.menu_requested = False
        self.window = create_window(0, "STATIC", "Hermes Pet Tray", 0x80000000,
                                    0, 0, 0, 0, None, None, None, None)
        self.callback = SUBCLASS(self._message)
        if not self.window or not subclass(self.window, self.callback, 1, 0):
            raise c.WinError(c.get_last_error())
        self.restarted = user.RegisterWindowMessageW("TaskbarCreated")
        self.data = IconData()
        self.data.cbSize = c.sizeof(self.data)
        self.data.hWnd, self.data.uID = self.window, 1
        self.data.uFlags, self.data.uCallbackMessage = 7, CALLBACK_MESSAGE
        self.data.hIcon = load_image(None, str(Path(__file__).with_name("orbitron.ico")), 1, 0, 0, 0x50)
        if not self.data.hIcon:
            raise c.WinError(c.get_last_error())
        self.registered = False
        self.update("Hermes Pet")
        self.timer = desktop.root.after(100, self._dispatch_menu)

    def update(self, tip):
        if self.registered and tip == self.data.szTip:
            return
        self.data.szTip = tip[:127]
        self.registered = bool(notify(1 if self.registered else 0, c.byref(self.data)))

    def _message(self, hwnd, message, wp, lp, ident, ref):
        if message == self.restarted:
            self.registered = False
            self.update(self.data.szTip)
        elif message == CALLBACK_MESSAGE and lp in (0x202, 0x205):
            self.menu_requested = True
        else:
            return default_proc(hwnd, message, wp, lp)
        return 0

    def _dispatch_menu(self):
        # Tk calls may only run from its own event dispatch, outside the Win32 subclass callback.
        self.timer = self.desktop.root.after(100, self._dispatch_menu)
        if self.menu_requested:
            self.menu_requested = False
            self.menu()

    def menu(self):
        menu = create_menu()
        actions = {}
        try:
            for index, (label, action) in enumerate(self.desktop.tray_items(), 1):
                flags = 0x800 if label is None else (0 if action else 1)
                append_menu(menu, flags, index, label)
                if action:
                    actions[index] = action
            pos = w.POINT()
            user.GetCursorPos(c.byref(pos))
            foreground(self.window)
            choice = track_menu(menu, 0x102, pos.x, pos.y, 0, self.window, None)
            post(self.window, 0, 0, 0)
        finally:
            destroy_menu(menu)
        if choice in actions:
            actions[choice]()

    def close(self):
        if self.desktop.root.tk.call("info", "commands", "."):
            self.desktop.root.after_cancel(self.timer)
        notify(2, c.byref(self.data))
        remove_subclass(self.window, self.callback, 1)
        destroy_window(self.window)
        destroy_icon(self.data.hIcon)


def run(desktop_class):
    handle = mutex(None, False, r"Local\HermesPetDesktop")
    if not handle:
        raise c.WinError(c.get_last_error())
    try:
        if c.get_last_error() == 183:
            return
        desktop = desktop_class()
        desktop.tray = Tray(desktop)
        try:
            desktop.root.mainloop()
        finally:
            desktop.tray.close()
    finally:
        close_handle(handle)
