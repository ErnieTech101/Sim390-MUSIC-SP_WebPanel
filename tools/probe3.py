"""probe3.py - probe #3 of Sim390 (Dec 2026)

Asks Sim390 for its Display reports (CPU > Display > Counters,
Registers, Debug info, Subchannel table, IUCV socket table), the
same as choosing those menu items by hand, then reads the new lines
they print on the Operator console.

ONLY these six Display commands can ever be sent; this script has
no way to send Stop, Reset, IPL, Exit or anything else.
Results go to probe3-result.txt next to this script.

Run on the Sim390 host:   pythonw probe3.py     (or: python probe3.py)
"""
import ctypes
import os
import sys
from ctypes import wintypes as W

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                   "probe3-result.txt")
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



import time

# The only menu commands this script may send (all are CPU > Display)
SAFE = {40011: "Counters", 40012: "Registers", 40023: "Debug info",
        40026: "Subchannel table", 40027: "IUCV socket table",
        40028: "Extra socket table (remote 3270)"}
WM_COMMAND = 0x0111
u32.PostMessageW.argtypes = [W.HWND, W.UINT, W.WPARAM, W.LPARAM]


def control_hwnd(pid):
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
    return found[0] if found else None


def console_rows(pid, start):
    """Return (rows from 'start' to the cursor, cursor row)."""
    rows = []
    k32.FreeConsole()
    if not k32.AttachConsole(W.DWORD(pid)):
        raise OSError("AttachConsole failed %d" % ctypes.get_last_error())
    try:
        h = k32.CreateFileW("CONOUT$", 0xC0000000, 3, None, 3, 0, None)
        info = CSBI()
        k32.GetConsoleScreenBufferInfo(W.HANDLE(h), ctypes.byref(info))
        width, last = info.dwSize.X, info.dwCursorPosition.Y
        buf = ctypes.create_unicode_buffer(width + 1)
        n = W.DWORD()
        for y in range(max(start, 0), last + 1):
            k32.ReadConsoleOutputCharacterW(W.HANDLE(h), buf, width,
                                            COORD(0, y), ctypes.byref(n))
            rows.append(buf.value[:n.value].rstrip())
        k32.CloseHandle(W.HANDLE(h))
    finally:
        k32.FreeConsole()
    return rows, last


def display(pid, hwnd, cmd):
    if cmd not in SAFE:
        raise ValueError("not a Display command")
    _, before = console_rows(pid, 10**6)
    t0 = time.time()
    u32.PostMessageW(hwnd, WM_COMMAND, cmd, 0)
    time.sleep(1.5)
    rows, after = console_rows(pid, before)
    log("===== %s (command %d): %d new rows, %.1fs =====" %
        (SAFE[cmd], cmd, max(after - before, 0), time.time() - t0))
    for r in rows:
        log("  | " + r)
    log("")


def main():
    name, pid = find_sim390_pid()
    log("Sim390 process: %s pid %s" % (name, pid))
    if not pid:
        return
    hwnd = control_hwnd(pid)
    if not hwnd:
        log("Control window not found")
        return
    for cmd in (40011, 40012, 40023, 40026, 40027):
        try:
            display(pid, hwnd, cmd)
        except Exception as e:
            log("%s: error %r" % (SAFE.get(cmd), e))


if __name__ == "__main__":
    try:
        main()
    finally:
        with open(OUT, "w", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")
