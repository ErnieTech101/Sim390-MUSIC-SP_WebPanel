"""probe7.py - opens Sim390's File > Reader file... dialog, lists its controls
(type, id, text), then presses CANCEL. It never presses OK, so nothing changes;
Run on the Sim390 host:  python probe7.py
Writes probe7-results.txt next to this file."""
import ctypes, os, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sim390panel import Win
import ctypes.wintypes as W

IPL_CMD = 40001   # File > Reader file...
u = ctypes.windll.user32
u.SendMessageW.argtypes = [W.HWND, W.UINT, W.WPARAM, W.LPVOID]
u.SendMessageW.restype = W.LPARAM
u.GetDlgItem.restype = W.HWND
out = []
def log(s):
    print(s); out.append(s)

w = Win()
pid, exe, hwnd = w.find()
if not hwnd:
    sys.exit("Sim390 Control window not found. Run this on the Sim390 host.")
before = set(w._visible(pid))
u.PostMessageW(hwnd, 0x0111, IPL_CMD, 0)
dlg = None
for _ in range(30):
    time.sleep(0.1)
    for h in w._visible(pid):
        if h not in before:
            c = ctypes.create_unicode_buffer(64); u.GetClassNameW(h, c, 64)
            if c.value == "#32770":
                dlg = h
    if dlg:
        break
if not dlg:
    sys.exit("The Reader file dialog did not open (is another Sim390 dialog open?)")
t = ctypes.create_unicode_buffer(256); u.GetWindowTextW(dlg, t, 256)
log("Reader dialog title: %r" % t.value)
PROC = ctypes.WINFUNCTYPE(W.BOOL, W.HWND, W.LPARAM)
def cb(h, _):
    c = ctypes.create_unicode_buffer(64); u.GetClassNameW(h, c, 64)
    buf = ctypes.create_unicode_buffer(256)
    u.SendMessageW(h, 0x000D, 256, ctypes.cast(buf, ctypes.c_void_p))   # WM_GETTEXT
    cid = u.GetDlgCtrlID(h)
    style = u.GetWindowLongW(h, -16) & 0xFFFFFFFF
    extra = ""
    if c.value == "Button" and (style & 0xF) in (2, 3, 4, 5, 6, 9):     # check/radio
        extra = " checked=%d" % u.SendMessageW(h, 0x00F0, 0, None)      # BM_GETCHECK
    if c.value == "ComboBox":
        n = u.SendMessageW(h, 0x0146, 0, None)                          # CB_GETCOUNT
        items = []
        for i in range(max(0, min(n, 20))):
            b2 = ctypes.create_unicode_buffer(256)
            u.SendMessageW(h, 0x0148, i, ctypes.cast(b2, ctypes.c_void_p))  # CB_GETLBTEXT
            items.append(b2.value)
        extra = " items=%r" % items
    log("  %-10s id=%-5d style=%08X text=%r%s" % (c.value, cid, style, buf.value, extra))
    return True
u.EnumChildWindows(dlg, PROC(cb), 0)
# CANCEL - never OK
u.PostMessageW(W.HWND(dlg), 0x0111, 2, u.GetDlgItem(W.HWND(dlg), 2) or 0)
time.sleep(0.5)
if u.IsWindow(dlg) and u.IsWindowVisible(dlg):
    u.PostMessageW(W.HWND(dlg), 0x0010, 0, 0)                            # WM_CLOSE
    time.sleep(0.5)
log("Dialog closed with Cancel: %s" % (not (u.IsWindow(dlg) and u.IsWindowVisible(dlg))))
open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "probe7-results.txt"),
     "w").write("\n".join(out) + "\n")
log("Saved probe7-results.txt")
