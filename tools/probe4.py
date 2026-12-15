"""probe4.py - probe #4 of Sim390 (Dec 2026)

Opens three of Sim390's dialog boxes, lists the controls inside each
(text boxes, buttons, their ID numbers and labels), then closes each
one with Cancel. Nothing is typed and nothing is confirmed, so this is
the same as opening each dialog by hand and pressing Cancel.

  40015  Console > Enter console input...
  40017  Input
  40013  CPU > Display > Memory...

Results go to probe4-result.txt next to this script.
Run on the Sim390 host:   pythonw probe4.py     (or: python probe4.py)
"""
import ctypes
import os
import subprocess
import time
from ctypes import wintypes as W

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "probe4-result.txt")
u32 = ctypes.WinDLL("user32", use_last_error=True)
u32.PostMessageW.argtypes = [W.HWND, W.UINT, W.WPARAM, W.LPARAM]
u32.SendMessageW.argtypes = [W.HWND, W.UINT, W.WPARAM, W.LPARAM]
u32.SendMessageW.restype = W.LPARAM
u32.GetWindowLongW.restype = W.LONG
PROC = ctypes.WINFUNCTYPE(W.BOOL, W.HWND, W.LPARAM)
WM_COMMAND, WM_CLOSE, WM_GETTEXT, WM_GETTEXTLENGTH = 0x0111, 0x0010, 0x000D, 0x000E
DIALOGS = {40015: "Enter console input", 40017: "Input", 40013: "Display memory"}
lines = []


def log(s=""):
    lines.append(str(s))


def sim390_pid():
    r = subprocess.run(["tasklist", "/fo", "csv", "/nh"], capture_output=True,
                       text=True, creationflags=0x08000000)
    for row in r.stdout.splitlines():
        p = [x.strip('"') for x in row.split('","')]
        if p and p[0].lower().startswith("sim390"):
            return int(p[1])
    return None


def text_of(h):
    n = u32.SendMessageW(h, WM_GETTEXTLENGTH, 0, 0)
    buf = ctypes.create_unicode_buffer(min(n, 2000) + 1)
    u32.SendMessageW(h, WM_GETTEXT, len(buf), ctypes.cast(buf, ctypes.c_void_p).value)
    return buf.value.replace("\r\n", " | ").replace("\n", " | ")


def cls_of(h):
    b = ctypes.create_unicode_buffer(256)
    u32.GetClassNameW(h, b, 256)
    return b.value


def windows_of(pid):
    out = []

    def cb(h, _):
        p = W.DWORD()
        u32.GetWindowThreadProcessId(h, ctypes.byref(p))
        if p.value == pid and u32.IsWindowVisible(h):
            out.append(h)
        return True
    u32.EnumWindows(PROC(cb), 0)
    return out


def control_window(pid):
    for h in windows_of(pid):
        if text_of(h).endswith("Control window"):
            return h
    return None


def dump(dlg):
    log("  Dialog: title='%s' class=%s" % (text_of(dlg), cls_of(dlg)))
    kids = []
    u32.EnumChildWindows(dlg, PROC(lambda h, _: kids.append(h) or True), 0)
    for h in kids:
        style = u32.GetWindowLongW(h, -16) & 0xFFFFFFFF
        log("    id=%-6d class=%-12s style=%08X text='%s'" %
            (u32.GetDlgCtrlID(h), cls_of(h), style, text_of(h)[:200]))


def main():
    pid = sim390_pid()
    log("Computer: %s   Sim390 pid %s" % (os.environ.get("COMPUTERNAME"), pid))
    if not pid:
        return
    ctl = control_window(pid)
    if not ctl:
        log("Control window not found")
        return
    for cmd, name in DIALOGS.items():
        log("")
        log("===== %s (command %d) =====" % (name, cmd))
        before = set(windows_of(pid))
        u32.PostMessageW(ctl, WM_COMMAND, cmd, 0)
        new = []
        for _ in range(20):                 # wait up to 2 seconds
            time.sleep(0.1)
            new = [h for h in windows_of(pid) if h not in before]
            if new:
                break
        if not new:
            log("  No new window appeared")
            continue
        for dlg in new:
            dump(dlg)
            u32.PostMessageW(dlg, WM_COMMAND, 2, 0)      # IDCANCEL
        time.sleep(0.5)
        for dlg in new:
            if u32.IsWindow(dlg) and u32.IsWindowVisible(dlg):
                u32.PostMessageW(dlg, WM_CLOSE, 0, 0)
                time.sleep(0.3)
                log("  (closed with WM_CLOSE; still open after: %s)" %
                    bool(u32.IsWindow(dlg) and u32.IsWindowVisible(dlg)))
            else:
                log("  (closed with Cancel)")


if __name__ == "__main__":
    try:
        main()
    finally:
        with open(OUT, "w", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")
