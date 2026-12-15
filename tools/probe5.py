"""probe5.py - read-only: lists Sim390's Control-window menu items with
their labels and state (enabled, greyed, checked). It does NOT choose any
menu item. Run on the Sim390 host:  python probe5.py
Writes probe5-results.txt next to this file."""
import ctypes, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sim390panel import Win
import ctypes.wintypes as W

u32 = ctypes.windll.user32
u32.GetMenu.restype = W.HMENU
u32.GetSubMenu.restype = W.HMENU
u32.GetMenuItemID.restype = W.UINT
out = []
def log(s):
    print(s); out.append(s)

def walk(hm, depth=0):
    for i in range(u32.GetMenuItemCount(W.HMENU(hm))):
        buf = ctypes.create_unicode_buffer(256)
        u32.GetMenuStringW(W.HMENU(hm), i, buf, 256, 0x400)
        st = u32.GetMenuState(W.HMENU(hm), i, 0x400) & 0xFFFF
        flags = [n for b, n in ((0x3, "GREYED"), (0x8, "CHECKED"), (0x800, "SEP")) if st & b]
        sub = u32.GetSubMenu(W.HMENU(hm), i)
        cmd = u32.GetMenuItemID(W.HMENU(hm), i)
        log("%s%-34s %s %s" % ("  " * depth, buf.value.replace("&", ""),
            "" if sub else cmd, " ".join(flags)))
        if sub:
            walk(sub, depth + 1)

w = Win()
pid, exe, hwnd = w.find()
if not hwnd:
    sys.exit("Sim390 Control window not found. Run this on the Sim390 host.")
t = ctypes.create_unicode_buffer(256); u32.GetWindowTextW(hwnd, t, 256)
log("pid=%s exe=%s title=%r" % (pid, exe, t.value))
walk(u32.GetMenu(W.HWND(hwnd)))
open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "probe5-results.txt"),
     "w").write("\n".join(out) + "\n")
log("Saved probe5-results.txt")
