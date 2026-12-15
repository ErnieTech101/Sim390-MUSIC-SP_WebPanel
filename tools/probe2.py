"""probe2.py - look-only probe #2 of Sim390 (Dec 2026)

Probe #1 showed the Operator console is a real Windows console
window (ConsoleWindowClass). Windows lets another program "attach"
to a console and read its screen buffer, so this probe:
  1. attaches to Sim390's console and copies its text (read only),
  2. lists the Control window's menus and their command numbers
     (it does NOT choose any menu item).
Results go to probe2-result.txt next to this script.

Run on the Sim390 host:   pythonw probe2.py     (or: python probe2.py)
"""
import ctypes
import os
import sys
from ctypes import wintypes as W

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                   "probe2-result.txt")
k32 = ctypes.WinDLL("kernel32", use_last_error=True)
u32 = ctypes.WinDLL("user32", use_last_error=True)
lines = []

# 64-bit Windows: handles must not be cut to 32-bit ints
k32.CreateFileW.restype = W.HANDLE
k32.CreateFileW.argtypes = [W.LPCWSTR, W.DWORD, W.DWORD, W.LPVOID,
                            W.DWORD, W.DWORD, W.HANDLE]
u32.GetMenu.restype = W.HMENU
u32.GetSubMenu.restype = W.HMENU
u32.GetMenuItemID.restype = W.UINT


def log(s=""):
    lines.append(str(s))


def find_sim390_pid():
    import subprocess
    r = subprocess.run(["tasklist", "/fo", "csv", "/nh"],
                       capture_output=True, text=True,
                       creationflags=0x08000000)  # no window
    for row in r.stdout.splitlines():
        parts = [p.strip('"') for p in row.split('","')]
        if parts and parts[0].lower().startswith("sim390"):
            return parts[0], int(parts[1])
    return None, None


class COORD(ctypes.Structure):
    _fields_ = [("X", W.SHORT), ("Y", W.SHORT)]


class SMALL_RECT(ctypes.Structure):
    _fields_ = [("Left", W.SHORT), ("Top", W.SHORT),
                ("Right", W.SHORT), ("Bottom", W.SHORT)]


class CSBI(ctypes.Structure):
    _fields_ = [("dwSize", COORD), ("dwCursorPosition", COORD),
                ("wAttributes", W.WORD), ("srWindow", SMALL_RECT),
                ("dwMaximumWindowSize", COORD)]


def read_console(pid):
    log("===== Operator console text =====")
    k32.FreeConsole()                       # drop our own console, if any
    if not k32.AttachConsole(W.DWORD(pid)):
        log("AttachConsole failed, error %d" % ctypes.get_last_error())
        return
    try:
        GENERIC_READ, GENERIC_WRITE = 0x80000000, 0x40000000
        h = k32.CreateFileW("CONOUT$", GENERIC_READ | GENERIC_WRITE,
                            3, None, 3, 0, None)
        if not h or h == W.HANDLE(-1).value:
            log("Could not open CONOUT$, error %d" % ctypes.get_last_error())
            return
        info = CSBI()
        k32.GetConsoleScreenBufferInfo(W.HANDLE(h), ctypes.byref(info))
        width, height = info.dwSize.X, info.dwSize.Y
        last = info.dwCursorPosition.Y
        log("Buffer %d x %d, cursor at row %d, visible rows %d-%d"
            % (width, height, last, info.srWindow.Top, info.srWindow.Bottom))
        buf = ctypes.create_unicode_buffer(width + 1)
        n = W.DWORD()
        for y in range(0, last + 1):
            k32.ReadConsoleOutputCharacterW(W.HANDLE(h), buf, width,
                                            COORD(0, y), ctypes.byref(n))
            log("%4d| %s" % (y, buf.value[:n.value].rstrip()))
        k32.CloseHandle(W.HANDLE(h))
    finally:
        k32.FreeConsole()


def menu_tree(hmenu, depth=0):
    count = u32.GetMenuItemCount(W.HMENU(hmenu))
    for i in range(max(count, 0)):
        buf = ctypes.create_unicode_buffer(256)
        u32.GetMenuStringW(W.HMENU(hmenu), i, buf, 256, 0x400)  # MF_BYPOSITION
        sub = u32.GetSubMenu(W.HMENU(hmenu), i)
        cmd = u32.GetMenuItemID(W.HMENU(hmenu), i)
        text = buf.value.replace("\t", "  ") or "----"
        if sub:
            log("%s%s" % ("  " * depth, text))
            menu_tree(sub, depth + 1)
        else:
            log("%s%s   [command %d]" % ("  " * depth, text,
                                         ctypes.c_int(cmd).value))


def list_menus(pid):
    log("")
    log("===== Control window menus (not invoked) =====")
    found = []
    PROC = ctypes.WINFUNCTYPE(W.BOOL, W.HWND, W.LPARAM)

    def cb(hwnd, _):
        p = W.DWORD()
        u32.GetWindowThreadProcessId(hwnd, ctypes.byref(p))
        if p.value == pid:
            t = ctypes.create_unicode_buffer(256)
            u32.GetWindowTextW(hwnd, t, 256)
            if "Control window" in t.value:
                found.append(hwnd)
        return True
    u32.EnumWindows(PROC(cb), 0)
    if not found:
        log("Control window not found")
        return
    for hwnd in found:
        hm = u32.GetMenu(W.HWND(hwnd))
        log("hwnd=%s menu=%s" % (hwnd, hm))
        if hm:
            menu_tree(hm)
        else:
            log("(no standard Win32 menu on this window)")


def main():
    name, pid = find_sim390_pid()
    log("Sim390 process: %s pid %s" % (name, pid))
    if pid:
        try:
            read_console(pid)
        except Exception as e:
            log("Console read error: %r" % e)
        try:
            list_menus(pid)
        except Exception as e:
            log("Menu list error: %r" % e)
    with open(OUT, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")


if __name__ == "__main__":
    main()
