"""sim390panel.py - a 1970s-style operator panel for Sim390 (v1.7, Dec 2026)

Sim390's source was never released, so this helper watches it from the
outside, using only things Windows already allows:

  * It reads the Operator console (a standard Windows console window)
    with AttachConsole + ReadConsoleOutputCharacter, and keeps a log file.
  * It asks for CPU > Display reports (Counters, Registers, Subchannel
    table, IUCV socket table) by sending the Control window's own menu
    command numbers, then reads the reports from the console.
  * It reads Sim390's CPU time and memory use from Windows.
  * It follows Sim390's printer file (printout.txt) for the printer page
    at /printer. It only reads that file.

It serves a web page at http://127.0.0.1:8390/ (add --lan to let other
PCs on the home network open it at http://<host>:8390/).

SAFETY: the only menu commands this program can send are the Display
items in SAFE_COMMANDS, plus two dialogs: Console input (for operator
commands typed on the page; off with --no-input) and Display memory.
With --allow-control it can also send Start CPU and Stop CPU, and fill in
the IPL dialog (v1.4). The card reader page fills in the Reader file
dialog with a deck from the card-decks folder (v1.5). It has no way to send Reset, External Interrupt or
Exit.

PASSPHRASE (v1.6): put one line of text in panel-passphrase.txt beside
this file (or use --passphrase-file). Other PCs must then sign in with it
before they can see or press anything. The host PC itself (127.0.0.1)
never needs it. Without the file, --lan prints a warning.

Run on the Sim390 host:   pythonw sim390panel.py   [--lan] [--port N]
Try it without Sim390:    python sim390panel.py --demo
Python 3.8 or later, standard library only.
"""
import argparse
import hashlib
import hmac
import collections
import ctypes
import json
import os
import random
import re
import secrets
import sys
import threading
import time
from html import escape
from urllib.parse import parse_qs, urlsplit
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
LOGDIR = os.path.join(HERE, "console-logs")

COUNTERS_EVERY = 30      # seconds between Counters reports
SOCKETS_EVERY = 120      # seconds between IUCV socket table reports
POLL_CONSOLE = 1.0       # seconds between console reads
KEEP_LINES = 2000        # console lines kept in memory for the page

# The ONLY Control-window menu commands this program may send.
SAFE_COMMANDS = {
    "counters": 40011,
    "registers": 40012,
    "debug": 40023,
    "devices": 40026,
    "sockets": 40027,
    "xsockets": 40028,
}

# CPU control keys (v1.4). Sent only when the helper is started with
# --allow-control, and only after the page's safety cover is lifted.
# Exit, System Reset, IPL and External Interrupt are never sent.
CONTROL_COMMANDS = {
    "stop": 40006,      # CPU > Stop CPU: pauses the emulated CPU
    "start": 40005,     # CPU > Start CPU: resumes it
}
ALLOW_CONTROL = False       # turned on with --allow-control
# CPU > IPL... dialog (probe6, 14 Dec 2026): "Sim390 - IPL"
IPL_CMD = 40009
IPL_DEV_ID, IPL_MEM_ID = 1004, 1005          # device (hex), memory K (0 = max)
IPL_CLEAR_ID, IPL_BLANK_ID = 1006, 1007      # clear memory+regs, blank first console read
IPL_DEVICE = "201"                           # --ipl-device
# File > Reader file... dialog (probe7, 14 Dec 2026): "Sim390 - Reader file"
READER_CMD = 40001
RDR_DEV_ID, RDR_FILE_ID = 1025, 1026         # device combo ("00C"), file name combo
RDR_TEXT_ID, RDR_CLOSEPREV_ID = 1028, 1030   # Text radio, close previous file first
DECKDIR = os.path.join(HERE, "card-decks")   # the panel's deck library
reader = {"loaded": "", "loaded_at": "", "cards": 0, "error": ""}

# Dialog-based actions (v1.1). Each opens one Sim390 dialog, fills it in
# and presses OK, exactly as a person would.
CONSOLE_INPUT_CMD = 40015   # Console > Enter console input...
MEMORY_CMD = 40013          # CPU > Display > Memory...
CONSOLE_COMBO_ID = 1009     # input box (a combo box with history)
MEM_ADDR_ID, MEM_LEN_ID = 1000, 1001
MEM_MAX = 1024              # largest storage display we ask for (bytes)
ALLOW_INPUT = True          # turned off with --no-input
QUICKEDIT_OFF = True        # turned off with --keep-quickedit
# MUSIC/SP operator commands that only display things (Admin Reference,
# Ch. 4 "Some Common MUSIC Operator Commands"). Anything else, such as
# STOP (shuts MUSIC down), STORE (changes storage), HALT, CANCEL or ABEND,
# needs a second press on Confirm.
SAFE_OPCMDS = ("STATUS", "S", "QUEUE", "Q", "BATCH", "BAT", "FIND", "WHO",
               "DUMP", "DUM", "MESSAGE", "MES", "MSG")


def clean_console_text(text):
    text = (text or "").strip()
    if not text or len(text) > 80:
        raise ValueError("A console input record is 1 to 80 characters")
    if any(ord(c) < 32 or ord(c) > 126 for c in text):
        raise ValueError("Use plain keyboard characters only")
    return text


def is_dangerous(text):
    first = text.upper().lstrip("/").split()[0] if text.split() else ""
    return first not in SAFE_OPCMDS


def clean_memory(addr, length):
    addr = (addr or "").strip().upper()
    if addr.startswith("0X"):
        addr = addr[2:]
    if not re.fullmatch(r"[0-9A-F]{1,8}", addr):
        raise ValueError("Address must be 1 to 8 hex digits")
    length = int(length)
    if not 1 <= length <= MEM_MAX:
        raise ValueError("Length must be 1 to %d bytes" % MEM_MAX)
    return addr, length


DEVTYPES = {1: "Console", 2: "Reader", 3: "Printer", 4: "Punch",
            5: "FBA disk", 6: "Local 3270", 7: "Remote 3270"}   # inferred
DEVNOTES = {"000F": "Operator console", "000C": "Card reader",
            "000D": "Card punch", "000E": "Printer (printout.txt)",
            "0201": "System disk MUSICX"}

# --------------------------------------------------------------------------
# Shared state
# --------------------------------------------------------------------------
lock = threading.Lock()
state = {
    "running": False, "pid": None, "exe": "", "started": "",
    "proc": {}, "counters": {}, "counters_at": "", "rates": {},
    "history": [], "regs": {}, "regs_at": "", "devices": [],
    "devices_at": "", "sockets": [], "sockets_at": "", "debug": "",
    "msg": "", "memdump": {}, "cmdlog": [], "allow_input": True,
    "allow_control": False, "cpu": "unknown", "cpu_at": "",
}
console = collections.deque(maxlen=KEEP_LINES)   # (seq, text, is_report)
console_seq = 0


def now():
    return datetime.now().strftime("%H:%M:%S")


# --------------------------------------------------------------------------
# Report parsing (works on lines from the console stream)
# --------------------------------------------------------------------------
KV = re.compile(r"([A-Za-z_][\w.]*)=\s*([0-9A-Fa-f?.:]+)")


def parse_counters(block):
    vals = {}
    for ln in block:
        for k, v in KV.findall(ln):
            if v.isdigit():
                vals[k] = int(v)
    if "instrs" in vals:
        vals["instrs_total"] = vals["instrs"] + (vals.get("instrs_hi32", 0) << 32)
    return vals


def parse_registers(block):
    regs = {"gr": [""] * 16, "cr": [""] * 16, "fr": [""] * 4, "mc": {}}
    text = "\n".join(block)
    m = re.search(r"PSW=([0-9A-F]{8}) ([0-9A-F]{8})", text)
    if m:
        regs["psw"] = m.group(1) + m.group(2)
    for k, v in re.findall(r"mc\.(\w+)=([0-9A-Fa-f]+)", text):
        regs["mc"][k] = v
    for n, v in re.findall(r"\bR(\d+)=\s*([0-9A-F]{8})", text):
        regs["gr"][int(n)] = v
    for n, v in re.findall(r"\bCR(\d+)=\s*([0-9A-F]{8})", text):
        regs["cr"][int(n)] = v
    for n, a, b in re.findall(r"\bFR(\d)=([0-9A-F]{8}) ([0-9A-F]{8})", text):
        regs["fr"][int(n) // 2] = a + b
    return regs


def parse_devices(block):
    devs = []
    for ln in block[2:]:
        p = ln.split()
        if len(p) == 6 and p[0].isdigit():
            typ = int(p[1])
            devs.append({"si": int(p[0]), "type": DEVTYPES.get(typ, "Type %d" % typ),
                         "enabled": p[3] == "1", "valid": p[4] == "1",
                         "devn": p[5], "note": DEVNOTES.get(p[5], "")})
    return devs


def parse_sockets(block):
    socks, cur = [], None
    for ln in block[2:]:
        m = re.match(r"\s*(\d+)\s+(\d+)\s+(\d+)\s+(\d=\w+)\s+(\d)\s+(\S+)", ln)
        if m:
            cur = {"i": int(m.group(1)), "soc": int(m.group(3)),
                   "type": m.group(4).split("=")[1], "oper": m.group(6),
                   "local": "", "remote": ""}
            socks.append(cur)
            continue
        m = re.search(r"Local=(\S+)\s+Remote=(\S+)", ln)
        if m and cur:
            cur["local"], cur["remote"] = m.group(1), m.group(2)
    return socks


REPORT_STARTS = {
    "Counters (scnt.)": "counters", "PSW=": "registers",
    "Subchannel table:": "devices", "IUCV socket table:": "sockets",
    "Debug info (ui.debug": "debug", "Extra socket table": "xsockets",
}


class ReportCollector:
    """Spots Display reports in the console stream (whether we asked for
    them or someone chose the menu item by hand) and parses them."""

    def __init__(self):
        self.kind, self.block = None, []

    def feed(self, line):
        """Returns True if the line belongs to a report."""
        if self.kind:
            if line.strip() == "":
                self.finish()
                return True
            if self.kind == "registers":
                more = re.match(r"\s*(mc\.|R\d|CR\d|FR\d)", line)
            else:
                more = line.startswith(" ")
            if more:
                self.block.append(line)
                return True
            self.finish()         # then see if this line starts a report
        for start, kind in REPORT_STARTS.items():
            if line.startswith(start):
                self.kind, self.block = kind, [line]
                return True
        return False

    def finish(self):
        kind, block = self.kind, self.block
        self.kind, self.block = None, []
        t = now()
        with lock:
            if kind == "counters":
                c = parse_counters(block)
                update_rates(c)
                state["counters"], state["counters_at"] = c, t
            elif kind == "registers":
                state["regs"], state["regs_at"] = parse_registers(block), t
            elif kind == "devices":
                state["devices"], state["devices_at"] = parse_devices(block), t
            elif kind == "sockets":
                state["sockets"], state["sockets_at"] = parse_sockets(block), t
            elif kind == "debug":
                state["debug"] = " ".join(x.strip() for x in block)


_last = {"t": None, "c": None}
RATE_KEYS = {"svc": "SVCs", "ioint": "I/O interrupts", "extint": "Ext interrupts",
             "pgmint": "Program checks", "tranpi": "Page faults",
             "locrdblks": "Disk blocks read", "locwrblks": "Disk blocks written",
             "iucvinstr": "Socket calls"}


def update_rates(c):
    """Rates from two counters reports. The counters are running totals:
    Sim390's Control window showed the same instruction count (14 Dec 2026).
    If a counter ever goes down (Sim390 restarted or reset), the new value
    itself is used as the count since the last report."""
    t = time.time()
    if _last["c"] and "instrs_total" in c:
        dt = t - _last["t"]
        if dt > 1:
            p = _last["c"]

            def get(k):
                return c[k] - p[k] if c[k] >= p.get(k, 0) else c[k]
            r = {"mips": get("instrs_total") / dt / 1e6}
            for k in RATE_KEYS:
                if k in c and k in p:
                    r[k] = get(k) / dt
            state["rates"] = r
            state["history"].append({"t": now(), "mips": round(r["mips"], 3),
                                     "io": round(r.get("ioint", 0), 2)})
            del state["history"][:-120]
    if _last.pop("skip", False):
        pass        # first report after a stop still counts pre-stop work
    elif _last["c"] and c.get("instrs_total", 0) > _last["c"].get("instrs_total", 0) \
            and state.get("cpu") != "running":
        set_cpu("running")                 # instructions are being executed
    _last["t"], _last["c"] = t, c


def set_cpu(how):
    """CPU state for the MANUAL lamp: running, stopped or unknown.
    Callers hold `lock` or don't need it (simple assignment)."""
    state["cpu"], state["cpu_at"] = how, now()
    if how == "stopped":
        _last["skip"] = True


# --------------------------------------------------------------------------
# Windows access (console, menu commands, process figures)
# --------------------------------------------------------------------------
class Win:
    def __init__(self):
        from ctypes import wintypes as W
        self.W = W
        self.k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        self.u32 = ctypes.WinDLL("user32", use_last_error=True)
        self.psapi = ctypes.WinDLL("psapi", use_last_error=True)
        k, u = self.k32, self.u32
        k.CreateFileW.restype = W.HANDLE
        k.CreateFileW.argtypes = [W.LPCWSTR, W.DWORD, W.DWORD, W.LPVOID,
                                  W.DWORD, W.DWORD, W.HANDLE]
        k.OpenProcess.restype = W.HANDLE
        u.PostMessageW.argtypes = [W.HWND, W.UINT, W.WPARAM, W.LPARAM]

        class COORD(ctypes.Structure):
            _fields_ = [("X", W.SHORT), ("Y", W.SHORT)]

        class SMALL_RECT(ctypes.Structure):
            _fields_ = [("L", W.SHORT), ("T", W.SHORT), ("R", W.SHORT), ("B", W.SHORT)]

        class CSBI(ctypes.Structure):
            _fields_ = [("dwSize", COORD), ("dwCursorPosition", COORD),
                        ("wAttributes", W.WORD), ("srWindow", SMALL_RECT),
                        ("dwMaximumWindowSize", COORD)]
        self.COORD, self.CSBI = COORD, CSBI
        # Never let a Ctrl+C typed in Sim390's console stop this program
        k.SetConsoleCtrlHandler(None, True)
        self.prev_cpu = None

    def find(self):
        """(pid, exe path, Control window handle) of Sim390, or Nones."""
        W, u = self.W, self.u32
        hits = {}
        PROC = ctypes.WINFUNCTYPE(W.BOOL, W.HWND, W.LPARAM)

        def cb(hwnd, _):
            t = ctypes.create_unicode_buffer(256)
            u.GetWindowTextW(hwnd, t, 256)
            if t.value.startswith("Sim390") and t.value.endswith("Control window"):
                p = W.DWORD()
                u.GetWindowThreadProcessId(hwnd, ctypes.byref(p))
                hits[p.value] = hwnd
            return True
        u.EnumWindows(PROC(cb), 0)
        if not hits:
            return None, "", None
        pid, hwnd = next(iter(hits.items()))
        return pid, self.exe_path(pid), hwnd

    def exe_path(self, pid):
        h = self.k32.OpenProcess(0x1000, False, pid)   # QUERY_LIMITED_INFORMATION
        if not h:
            return ""
        buf = ctypes.create_unicode_buffer(520)
        n = self.W.DWORD(520)
        self.k32.QueryFullProcessImageNameW(self.W.HANDLE(h), 0, buf, ctypes.byref(n))
        self.k32.CloseHandle(self.W.HANDLE(h))
        return buf.value

    def proc_figures(self, pid):
        W, k = self.W, self.k32
        h = k.OpenProcess(0x1000 | 0x0010, False, pid)
        if not h:
            return {}
        try:
            ft = [W.FILETIME() for _ in range(4)]
            k.GetProcessTimes(W.HANDLE(h), *[ctypes.byref(f) for f in ft])

            def v(f):
                return (f.dwHighDateTime << 32) | f.dwLowDateTime
            created = datetime.fromtimestamp((v(ft[0]) - 116444736000000000) / 1e7)
            cpu = (v(ft[2]) + v(ft[3])) / 1e7
            t = time.time()
            pct = None
            if self.prev_cpu and t > self.prev_cpu[0]:
                pct = 100 * (cpu - self.prev_cpu[1]) / (t - self.prev_cpu[0])
            self.prev_cpu = (t, cpu)

            class PMC(ctypes.Structure):
                _fields_ = [("cb", W.DWORD), ("PageFaultCount", W.DWORD)] + [
                    (n, ctypes.c_size_t) for n in (
                        "PeakWorkingSetSize", "WorkingSetSize",
                        "QuotaPeakPagedPoolUsage", "QuotaPagedPoolUsage",
                        "QuotaPeakNonPagedPoolUsage", "QuotaNonPagedPoolUsage",
                        "PagefileUsage", "PeakPagefileUsage")]
            pmc = PMC()
            pmc.cb = ctypes.sizeof(PMC)
            self.psapi.GetProcessMemoryInfo(W.HANDLE(h), ctypes.byref(pmc), pmc.cb)
            up = datetime.now() - created
            return {"cpu_pct": None if pct is None else round(pct, 1),
                    "cpu_secs": round(cpu, 1),
                    "mem_mb": round(pmc.WorkingSetSize / 1048576, 1),
                    "started": created.strftime("%Y-%m-%d %H:%M"),
                    "uptime": "%dd %02dh %02dm" % (up.days, up.seconds // 3600,
                                                   up.seconds % 3600 // 60)}
        finally:
            k.CloseHandle(W.HANDLE(h))

    def console_title(self, pid):
        """Title of Sim390's console window ('' if unknown). Windows puts
        'Select' in front while text is being selected, and then nothing
        can be written to the console, so MUSIC/SP stalls."""
        W, k, u = self.W, self.k32, self.u32
        k.GetConsoleWindow.restype = W.HWND
        k.FreeConsole()
        if not k.AttachConsole(W.DWORD(pid)):
            return ""
        try:
            hwnd = k.GetConsoleWindow()
            if not hwnd:
                return ""
            t = ctypes.create_unicode_buffer(256)
            u.GetWindowTextW(W.HWND(hwnd), t, 256)
            return t.value
        finally:
            k.FreeConsole()

    def quickedit_off(self, pid):
        """Turn off QuickEdit (click-to-select) for Sim390's console, so a
        stray click can't freeze MUSIC/SP. Lasts until Sim390 restarts."""
        W, k = self.W, self.k32
        k.FreeConsole()
        if not k.AttachConsole(W.DWORD(pid)):
            return False
        try:
            h = k.CreateFileW("CONIN$", 0xC0000000, 3, None, 3, 0, None)
            if not h or h == W.HANDLE(-1).value:
                return False
            try:
                mode = W.DWORD()
                if not k.GetConsoleMode(W.HANDLE(h), ctypes.byref(mode)):
                    return False
                new = (mode.value | 0x0080) & ~0x0040   # EXTENDED_FLAGS on, QUICK_EDIT off
                return bool(k.SetConsoleMode(W.HANDLE(h), new))
            finally:
                k.CloseHandle(W.HANDLE(h))
        finally:
            k.FreeConsole()

    def read_console(self, pid, first, last_only=False):
        """Rows [first .. cursor] of the console, plus cursor row and height."""
        W, k = self.W, self.k32
        k.FreeConsole()
        if not k.AttachConsole(W.DWORD(pid)):
            raise OSError("AttachConsole failed (%d)" % ctypes.get_last_error())
        try:
            h = k.CreateFileW("CONOUT$", 0xC0000000, 3, None, 3, 0, None)
            if not h or h == W.HANDLE(-1).value:
                raise OSError("CONOUT$ failed (%d)" % ctypes.get_last_error())
            try:
                info = self.CSBI()
                k.GetConsoleScreenBufferInfo(W.HANDLE(h), ctypes.byref(info))
                width, height = info.dwSize.X, info.dwSize.Y
                cur = info.dwCursorPosition.Y
                rows = []
                if not last_only:
                    buf = ctypes.create_unicode_buffer(width + 1)
                    n = W.DWORD()
                    for y in range(max(first, 0), cur + 1):
                        k.ReadConsoleOutputCharacterW(W.HANDLE(h), buf, width,
                                                      self.COORD(0, y), ctypes.byref(n))
                        rows.append(buf.value[:n.value].rstrip())
                return rows, cur, height
            finally:
                k.CloseHandle(W.HANDLE(h))
        finally:
            k.FreeConsole()

    def command(self, hwnd, name):
        cmd = SAFE_COMMANDS[name]          # KeyError for anything unsafe
        self.u32.PostMessageW(hwnd, 0x0111, cmd, 0)   # WM_COMMAND

    def control(self, hwnd, name):
        if not ALLOW_CONTROL:
            raise PermissionError("CPU control is off (start the helper with --allow-control)")
        cmd = CONTROL_COMMANDS[name]       # KeyError for anything else
        self.u32.PostMessageW(hwnd, 0x0111, cmd, 0)   # WM_COMMAND

    def _visible(self, pid):
        W, u = self.W, self.u32
        out = []
        PROC = ctypes.WINFUNCTYPE(W.BOOL, W.HWND, W.LPARAM)

        def cb(h, _):
            p = W.DWORD()
            u.GetWindowThreadProcessId(h, ctypes.byref(p))
            if p.value == pid and u.IsWindowVisible(h):
                out.append(h)
            return True
        u.EnumWindows(PROC(cb), 0)
        return out

    def dialog(self, pid, hwnd, cmd, fills):
        """Open a Sim390 dialog with menu command 'cmd', put text in the
        controls named in 'fills' ({control id: text}), check it went in,
        then press OK. Presses Cancel instead if anything is wrong."""
        if cmd not in (CONSOLE_INPUT_CMD, MEMORY_CMD, READER_CMD) and not (cmd == IPL_CMD and ALLOW_CONTROL):
            raise ValueError("not an allowed dialog")
        W, u = self.W, self.u32
        u.SendMessageW.argtypes = [W.HWND, W.UINT, W.WPARAM, W.LPVOID]
        u.SendMessageW.restype = W.LPARAM
        u.GetDlgItem.restype = W.HWND
        before = set(self._visible(pid))
        u.PostMessageW(hwnd, 0x0111, cmd, 0)
        dlg = None
        for _ in range(30):
            time.sleep(0.1)
            for h in self._visible(pid):
                if h not in before:
                    c = ctypes.create_unicode_buffer(64)
                    u.GetClassNameW(h, c, 64)
                    if c.value == "#32770":
                        dlg = h
            if dlg:
                break
        if not dlg:
            raise OSError("Sim390's dialog did not open (is another one open?)")
        ok = True
        for cid, text in fills.items():
            ctl = u.GetDlgItem(W.HWND(dlg), cid)
            if not ctl:
                ok = False
                break
            if isinstance(text, bool):                                  # check box
                u.SendMessageW(ctl, 0x00F1, int(text), None)            # BM_SETCHECK
                if u.SendMessageW(ctl, 0x00F0, 0, None) != int(text):   # BM_GETCHECK
                    ok = False
                    break
                continue
            u.SendMessageW(ctl, 0x000C, 0, ctypes.c_wchar_p(text))     # WM_SETTEXT
            buf = ctypes.create_unicode_buffer(256)
            u.SendMessageW(ctl, 0x000D, 256, ctypes.cast(buf, ctypes.c_void_p))  # WM_GETTEXT
            if buf.value != text:
                ok = False
                break
        button = 1 if ok else 2                                          # IDOK / IDCANCEL
        u.PostMessageW(W.HWND(dlg), 0x0111, button, u.GetDlgItem(W.HWND(dlg), button) or 0)
        time.sleep(0.3)
        if not ok:
            raise OSError("could not fill in Sim390's dialog; cancelled")


# --------------------------------------------------------------------------
# Console follower: turns buffer snapshots into a stream of new lines
# --------------------------------------------------------------------------
class Follower:
    """Each poll re-reads the last WINDOW complete rows above the cursor
    and works out how far they have moved since last time, so it copes
    with new lines and with the buffer scrolling once it is full."""
    WINDOW = 300

    def __init__(self, win, pid):
        self.win, self.pid = win, pid
        self.prev = None

    def poll(self):
        _, cur, _ = self.win.read_console(self.pid, 0, last_only=True)
        first = 0 if self.prev is None else max(cur - self.WINDOW, 0)
        rows, cur, _ = self.win.read_console(self.pid, first)
        done = rows[:-1]          # leave out the cursor row (may be partial)
        if self.prev is None:
            new = done
        else:
            new = self.diff(self.prev, done[-self.WINDOW:])
        self.prev = done[-self.WINDOW:]
        return new

    @staticmethod
    def diff(prev, snap):
        """Lines in snap that come after what prev already showed."""
        n = len(prev)
        for s in range(0, n + 1):
            k = n - s
            if k <= len(snap) and prev[s:] == snap[:k]:
                return snap[k:]
        return snap[-50:]         # lost our place: resync

# --------------------------------------------------------------------------
# Worker thread
# --------------------------------------------------------------------------
pending = collections.deque()     # report names to request


def add_console_line(text, is_report, logf):
    global console_seq
    console_seq += 1
    console.append((console_seq, text, is_report))
    if logf and not is_report:
        logf.write(text + "\n")
        logf.flush()


def open_log():
    os.makedirs(LOGDIR, exist_ok=True)
    name = "sim390-console-%s.log" % datetime.now().strftime("%Y-%m-%d")
    return open(os.path.join(LOGDIR, name), "a", encoding="utf-8")


capture = {}       # memory display being collected from the console


def feed_line(ln, collector, logf):
    """One new console line: storage display capture, report, or normal."""
    in_report = collector.kind or any(ln.startswith(k) for k in REPORT_STARTS)
    if capture and time.time() < capture["until"] and not in_report:
        capture["lines"].append(ln)
        add_console_line(ln, True, logf)
        return
    finish_capture()
    if "Execution stopped" in ln:
        set_cpu("stopped")
    elif ln.startswith("IPLing from"):
        set_cpu("running")
    add_console_line(ln, collector.feed(ln), logf)


def finish_capture():
    if capture and (time.time() >= capture["until"]):
        lines = [x for x in capture["lines"] if x.strip()]
        with lock:
            state["memdump"] = {"addr": capture["addr"], "len": capture["len"],
                                "at": now(), "lines": lines}
        capture.clear()


def note(text, result):
    with lock:
        state["cmdlog"].append({"t": now(), "text": text, "result": result})
        del state["cmdlog"][:-20]


def run_job(win, pid, hwnd, job, logf):
    kind = job[0]
    try:
        if kind == "console":
            win.dialog(pid, hwnd, CONSOLE_INPUT_CMD, {CONSOLE_COMBO_ID: job[1]})
            if logf:
                logf.write("[panel] console input: %s\n" % job[1])
            note(job[1], "sent")
        elif kind == "reader":
            # File > Reader file...: device 00C, the deck's full path, Text,
            # close any previous reader file, then OK.
            path = os.path.join(DECKDIR, job[1])
            win.dialog(pid, hwnd, READER_CMD, {RDR_FILE_ID: path, RDR_TEXT_ID: True,
                                               RDR_CLOSEPREV_ID: True})
            reader.update(loaded=job[1], loaded_at=now(), error="")
            if logf:
                logf.write("[panel] card reader 00C loaded with %s\n" % path)
            add_console_line("[panel] Card reader 00C loaded: %s" % job[1], False, None)
        elif kind == "control" and job[1] == "ipl":
            # Same as CPU > IPL... with device 201, memory 0 (max), memory
            # NOT cleared, and a blank first console read (like autoipl's
            # blankcmd), then OK.
            win.dialog(pid, hwnd, IPL_CMD, {IPL_DEV_ID: IPL_DEVICE, IPL_MEM_ID: "0",
                                            IPL_CLEAR_ID: False, IPL_BLANK_ID: True})
            if logf:
                logf.write("[panel] IPL key pressed (device %s)\n" % IPL_DEVICE)
            add_console_line("[panel] IPL from device %s sent to Sim390" % IPL_DEVICE, False, None)
            set_cpu("running")
        elif kind == "control":
            win.control(hwnd, job[1])
            if logf:
                logf.write("[panel] %s CPU key pressed\n" % job[1].upper())
            add_console_line("[panel] %s CPU sent to Sim390" % job[1].upper(), False, None)
            set_cpu("stopped" if job[1] == "stop" else "running")
            pending.append("counters")
        elif kind == "memory":
            capture.clear()
            capture.update(addr=job[1], len=job[2], lines=[], until=time.time() + 2.5)
            win.dialog(pid, hwnd, MEMORY_CMD, {MEM_ADDR_ID: job[1], MEM_LEN_ID: str(job[2])})
    except Exception as e:
        capture.clear()
        if kind == "console":
            note(job[1], "NOT sent: %s" % e)
        elif kind == "control":
            add_console_line("[panel] %s CPU NOT sent: %s" % (job[1].upper(), e), False, None)
        elif kind == "reader":
            reader["error"] = str(e)
            add_console_line("[panel] Card reader NOT loaded: %s" % e, False, None)
        else:
            with lock:
                state["memdump"] = {"addr": job[1], "len": job[2], "at": now(),
                                    "lines": [], "error": str(e)}


def worker():
    win = Win()
    collector = ReportCollector()
    follower, pid, hwnd = None, None, None
    logf, logday = None, None
    next_counters = next_sockets = 0
    while True:
        try:
            if pid is None:
                pid, exe, hwnd = win.find()
                if pid is None:
                    with lock:
                        state.update(running=False, pid=None, msg="Sim390 is not running")
                    time.sleep(5)
                    continue
                follower = Follower(win, pid)
                if QUICKEDIT_OFF:
                    qe = win.quickedit_off(pid)
                    with lock:
                        state["quickedit"] = "off" if qe else "unchanged"
                with lock:
                    state.update(running=True, pid=pid, exe=exe, msg="")
                pending.extend(["devices", "registers", "sockets"])
                next_counters = time.time() + 2
                next_sockets = time.time() + SOCKETS_EVERY
            day = datetime.now().date()
            if day != logday:
                if logf:
                    logf.close()
                logf, logday = open_log(), day
            t = time.time()
            if t >= next_counters:
                pending.append("counters")
                next_counters = t + COUNTERS_EVERY
            if t >= next_sockets:
                pending.append("sockets")
                next_sockets = t + SOCKETS_EVERY
            if pending:
                job = pending.popleft()
                if isinstance(job, tuple):
                    run_job(win, pid, hwnd, job, logf)
                else:
                    win.command(hwnd, job)
                time.sleep(0.4)
            for ln in follower.poll():
                feed_line(ln, collector, logf)
            finish_capture()
            figs = win.proc_figures(pid)
            if not figs:                       # process has gone
                pid = None
                continue
            title = win.console_title(pid)
            with lock:
                state["proc"] = figs
                if title.startswith("Select"):
                    state["msg"] = ("Operator console is frozen by a text selection: "
                                    "click in Sim390's console window and press Esc")
                elif state["msg"].startswith("Operator console is frozen"):
                    state["msg"] = ""
        except Exception as e:                 # keep going; show the problem
            with lock:
                state["msg"] = "Error: %s" % e
            pid = None
            time.sleep(3)
        time.sleep(POLL_CONSOLE)


# --------------------------------------------------------------------------
# Demo mode: a pretend Sim390, so the page can be tried anywhere
# --------------------------------------------------------------------------
DEMO_BOOT = """Sim390 - MUSIC/SP 6.2 UM1: ESA/390 emulator started 2026/12/09 22:52:19
(c) Copyright Dave Edwards, 2001-2008. All rights reserved.
Sim390 1.7 initialized, ESA/390 memory size=92160 K

IPLing from device number 0201, memory = 92160 K
Remote 3270 listener (TN3270 server) started, port 623

M066 MUSIC/SP, Level=ESA-FBA 08DEC26
M076 (c) Copyright 1989-2000, McGill University, Montreal, Canada
22:52 M092 System initialization completing.
22:52 M405   3 INETD: Socket created on port   621 for $tcp:ftpd
22:52 M405   3 INETD: Socket created on port   801 for $tcp:httpd
20:56 M402 SIGN ON: $000000         , UAD=0F4, TCB= 13, RDEV=""".splitlines()

DEMO_REPORTS = {
    "devices": """Subchannel table: 13 entries (max: 48)
 si typ rdo ena val devn
  0  1   0   1   1  000F
  1  2   0   1   1  000C
  2  4   0   0   0  000D
  3  3   0   1   1  000E
  4  5   0   1   1  0201
  5  6   0   1   1  00F0
  6  6   0   1   1  00F1
  7  6   0   1   1  00F2
  8  6   0   1   1  00F3
  9  7   0   1   1  00F4
 10  7   0   1   1  00F5
 11  7   0   1   1  00F6
 12  7   0   1   1  00F7
""",
    "sockets": """IUCV socket table: 3 entries (max: 100)
  i maini appsoc# soctyp appnonblk oper
  0      IUCV path: id=1 subtaskid=MUS00003 selinprog=1
  1   0       0    1=TCP     0      0=none
         Local=0.0.0.0:621 Remote=?:0
  2   0       1    1=TCP     0      0=none
         Local=0.0.0.0:801 Remote=?:0
""",
}


def demo_counters(n):
    i = 34084461 + n * random.randint(8, 30) * 1000000
    return """Counters (scnt.): instrs=%d instrs_hi32=0 virt2real=865489
  memacc=20672815 memacc0=2437 memaccst=4063586
  ifetch=3767864 multiply=26725 divide=46014 dividex=987 rmemacc=41403
  svc=%d pgmint=%d tranpi=%d extint=%d ioint=%d
  iucvinstr=%d iucvextint=224 isoc.numsocent=3 iucvsend=220
  TN3270 server: isoc.numxent=1
  sschok=1367 updclock=2831787 stck=28600 chkforint=2803177
  waitsleep=2787127 ioinmove=3985 iooutmove=2729
  FBA: defextrd=46 defextwr=1013 locrd=1008 locwr=105
    locrdblks=%d locwrblks=%d filrd=1019 filwr=105
""" % (i, 9281 + n * random.randint(50, 400), 754 + n * 3, 524 + n * 9,
       724 + n * 30, 1406 + n * random.randint(20, 90), 230 + n * 4,
       14064 + n * random.randint(10, 200), 151 + n * random.randint(0, 40))


def demo_registers():
    w = random.random() < 0.7
    gr = " ".join("R%d=%s%08X" % (j, " " if j < 10 else "", random.getrandbits(32))
                  for j in range(4))
    return ("PSW=%s 00FFFFFF mc.intcode=00000000 mc.ilc=2 mc.ia=00FFFFFF\n"
            "mc.cc=0 mc.addrmode=0 mc.vaddr=00701000 Ext: Cmp=0 Tmr=0 Key=0\n"
            "mc.pswkey=0 mc.progmask=0 mc.datmode=1 mc.mckmask=1\n"
            "mc.iomask=1 mc.exmask=1 mc.wait=%d mc.prob=%d reqhead=0\n"
            "mc.memtnum=0 mc.memtmastseq=20481572 mc.icnttimer=10000399\n" %
            ("070E0000" if w else "070D0000", 1 if w else 0, 0 if w else 1) +
            "\n".join(" ".join("R%d=%s%08X" % (j, " " if j < 10 else "",
                                                random.getrandbits(32))
                               for j in range(r, r + 4)) for r in (0, 4, 8, 12)) + "\n" +
            "\n".join(" ".join("CR%d=%s%08X" % (j, " " if j < 10 else "",
                                                 random.getrandbits(32) if j < 2 else 0)
                               for j in range(r, r + 4)) for r in (0, 4, 8, 12)) + "\n" +
            "FR0=00000000 00000000 FR2=00000000 00000000\n"
            "FR4=00000000 00000000 FR6=00000000 00000000\n")


def demo_worker():
    collector = ReportCollector()
    with lock:
        state.update(running=True, pid=17120, exe=r"C:\MUSIC_SP\sim390_17.exe (DEMO)")
    for ln in DEMO_BOOT:
        add_console_line(ln, collector.feed(ln), None)
    pending.extend(["devices", "registers", "sockets", "counters"])
    n, start, next_counters = 0, time.time(), time.time() + 5
    users = ["$000000", "CFMN004", "DAVE001"]
    while True:
        if time.time() >= next_counters:
            pending.append("counters")
            next_counters = time.time() + 5     # faster in demo mode
        if random.random() < 0.15:
            t = datetime.now().strftime("%H:%M")
            add_console_line(random.choice([
                "%s M402 SIGN ON: %-16s, UAD=0F5, TCB= 14, RDEV=" % (t, random.choice(users)),
                "%s M405   3 INETD: Connection: 192.0.2.15   , port   621, TaskId=INE00002" % t,
                "%s M405  25 FTPD: Login: $000 @ 192.0.2.15   (INE00002)" % t,
                "Remote 3270 connection from 192.0.2.15, dev=00F5 si=10 xi=2"]),
                False, None)
        finish_capture()
        while pending:
            name = pending.popleft()
            if isinstance(name, tuple):
                if name[0] == "reader":
                    reader.update(loaded=name[1], loaded_at=now(), error="")
                    add_console_line("[panel] Card reader 00C loaded: %s (demo)" % name[1], False, None)
                    continue
                if name[0] == "control" and name[1] == "ipl":
                    add_console_line("[panel] IPL from device 201 sent to Sim390 (demo)", False, None)
                    for ln in DEMO_BOOT[3:4] + DEMO_BOOT[6:9]:
                        add_console_line(ln, False, None)
                    with lock:
                        set_cpu("running")
                    continue
                if name[0] == "control":
                    add_console_line("[panel] %s CPU sent to Sim390 (demo)" % name[1].upper(), False, None)
                    if name[1] == "stop":
                        add_console_line("** Execution stopped: Stop CPU", False, None)
                    with lock:
                        set_cpu("stopped" if name[1] == "stop" else "running")
                    continue
                if name[0] == "console":
                    t = datetime.now().strftime("%H:%M")
                    add_console_line(name[1], False, None)
                    add_console_line("%s M999 (demo) MUSIC/SP would answer the command here" % t, False, None)
                    note(name[1], "sent")
                else:
                    capture.clear()
                    capture.update(addr=name[1], len=name[2], lines=[], until=time.time() + 1.5)
                    a = int(name[1], 16)
                    for off in range(0, name[2], 16):
                        words = " ".join("%08X" % random.getrandbits(32) for _ in range(4))
                        feed_line("%04X: %s *................*" % (a + off, words), collector, None)
                continue
            text = {"counters": demo_counters(n), "registers": demo_registers()}.get(
                name, DEMO_REPORTS.get(name, "Debug info (ui.debug*): val[]=0 0 0 0 0 0 0 0\n"))
            if name == "counters":
                n += 1
            for ln in text.splitlines() + [""]:
                feed_line(ln, collector, None)
        up = int(time.time() - start) + 172800 + 3600
        with lock:
            state["proc"] = {"cpu_pct": round(random.uniform(0.5, 9), 1),
                             "cpu_secs": 341.9 + n, "mem_mb": 104.4,
                             "started": "2026-12-09 22:52",
                             "uptime": "%dd %02dh %02dm" % (up // 86400, up % 86400 // 3600,
                                                            up % 3600 // 60)}
        time.sleep(1)


# --------------------------------------------------------------------------
# Printer (v1.3): follow Sim390's printer file, printout.txt
# --------------------------------------------------------------------------
# Sim390 writes the 1403 printer's output as plain text lines (CRLF), with
# no page-break characters. A batch job starts with its "/ID" line and ends
# with the two "END OF JOB" summary lines, so the helper splits the file
# into jobs on those. It only ever reads the file.
PRINTOUT = r"C:\MUSIC_SP\printout.txt"
KEEP_JOBS = 60
printer = {"seq": 0, "jobs": [], "found": False, "size": 0, "last": 0.0,
           "path": PRINTOUT, "total_lines": 0}
plines = collections.deque(maxlen=20000)     # (seq, job number, text)
pr_lock = threading.Lock()


def _pr_new_job(first_line):
    n = printer["jobs"][-1]["n"] + 1 if printer["jobs"] else 1
    m = re.match(r"^/ID\s+(\S+)\s+(\S+)", first_line)
    when = re.search(r"([A-Z]{3} [A-Z]{3} \d+, \d{4} \d\d:\d\d)\s*$", first_line)
    job = {"n": n, "name": m.group(1) if m else "OUTPUT", "user": m.group(2) if m else "",
           "when": when.group(1) if when else datetime.now().strftime("%a %b %d, %Y %H:%M").upper(),
           "lines": 0, "ended": False, "tail": 0}
    printer["jobs"].append(job)
    del printer["jobs"][:-KEEP_JOBS]
    return job


def printer_feed(text):
    with pr_lock:
        jobs = printer["jobs"]
        job = jobs[-1] if jobs else None
        starts = text.startswith("/ID ")
        if job and job["ended"] and job["tail"] > 0 and not starts:
            job["tail"] -= 1                    # the second summary line
        elif starts or ((job is None or job["ended"]) and text.strip()
                        and not text.startswith("Sim390 printer output file")):
            job = _pr_new_job(text)
        if job is None:
            return                              # file header before any job
        if text.startswith("END OF JOB"):
            job["ended"], job["tail"] = True, 1
        printer["seq"] += 1
        printer["total_lines"] += 1
        printer["last"] = time.time()
        job["lines"] += 1
        plines.append((printer["seq"], job["n"], text))


def printer_reset():
    with pr_lock:
        printer["jobs"].clear()
        plines.clear()
        printer["seq"] += 1        # page sees seq move without lines: reload
        printer["reset"] = printer["seq"]


def printer_worker():
    offset, partial = 0, b""
    while True:
        path = printer["path"]
        try:
            size = os.path.getsize(path)
            printer["found"] = True
        except OSError:
            printer["found"], size = False, 0
        if printer["found"]:
            if size < offset:               # Sim390 restarted: new file
                offset, partial = 0, b""
                printer_reset()
            if size > offset:
                try:
                    with open(path, "rb") as f:
                        f.seek(offset)
                        data = f.read(size - offset)
                    offset += len(data)
                    data = partial + data
                    parts = data.split(b"\n")
                    partial = parts.pop()
                    for raw in parts:
                        printer_feed(raw.rstrip(b"\r").replace(b"\f", b"").decode("cp1252", "replace"))
                except OSError:
                    pass
        printer["size"] = size
        time.sleep(1)


DEMO_JOBS = [
    ["/ID MUSJOB          $000000  010 500 000 R=SYSTEM C=1 F=                           %s",
     "/COM ** Command: PRINTBAT MAIL.MENU", "/FILE 1 N(MAIL.MENU)", ")+ MUSIC/SP UM1",
     ")% - MUSIC/SP Mail -", "", ". READ     - Read your mail (new Internet mail is fetched first)",
     "2. WRITE    - Write an Internet message", "3. REPLY    - Reply to an Internet message",
     "4. FILE     - Send a MUSIC file by Internet mail", "5. FETCH    - Check for new Internet mail now",
     "6. STATUS   - Show the mail gateway status", ")1 MAIL/", ")2 NETCOMP WRITE/",
     ")3 NETCOMP REPLY/", ")4 NETCOMP FILE/", ")5 NETFETCH MENU/", ")6 NETCOMP STATUS/", ""],
    ["/ID PAYROLL         DAVE001  010 500 000 R=SYSTEM C=1 F=                           %s",
     "/COM ** Command: PRINTBAT DEMO.REPORT", "/FILE 1 N(DEMO.REPORT)",
     "                         DEMONSTRATION REPORT - NOT REAL DATA", ""] +
    ["  %04d  ITEM-%03d  %s  %9.2f" % (i, i, "ABCDEFGHIJ"[i % 10] * 8, i * 13.37) for i in range(1, 75)] + [""],
]


def demo_printer_worker():
    import tempfile
    path = os.path.join(tempfile.gettempdir(), "sim390-demo-printout.txt")
    printer["path"] = path
    with open(path, "wb") as f:
        f.write(b"Sim390 printer output file.\r\n\r\n\r\n\r\n")
    threading.Thread(target=printer_worker, daemon=True).start()
    k = 0
    while True:
        job = DEMO_JOBS[k % len(DEMO_JOBS)]
        stamp = datetime.now().strftime("%a %b %d, %Y %H:%M").upper()
        body = [job[0] % stamp] + job[1:]
        t = datetime.now()
        body += ["END OF JOB %-8s USERID=%-8s         AT %02dH%02dM %s EXECUTE TIME       0.2 SERVICE UNITS"
                 % (job[0].split()[1], job[0].split()[2], t.hour, t.minute, stamp[:-6]),
                 "           3 CARDS READ      %3d LINES PRINTED        0 CARDS PUNCHED 0 TAPE MOUNTS 0 DISK MOUNTS"
                 % (len(body) - 1)]
        for i in range(0, len(body), 6):          # print a few lines at a time
            with open(path, "ab") as f:
                f.write(("\r\n".join(body[i:i + 6]) + "\r\n").encode("cp1252"))
            time.sleep(0.4)
        k += 1
        time.sleep(25)


# --------------------------------------------------------------------------
# Card reader deck library (v1.5)
# --------------------------------------------------------------------------
SAMPLE_DECK = (
    # MUSIC/SP batch job layout (User's Reference Ch. 3): /ID with jobname
    # in col 5, userid in col 21, time/pages/cards from col 30; then the
    # userid's batch password; the job; and /END as the last card.
    "/ID CARDTST         $000000  010 500 000\n"
    "/PASSWORD=xxxxxxxx\n"
    "/INC REXX\n"
    "say 'Hello from the Sim390 card reader!'\n"
    "say 'Today is' date() 'and the time is' time()\n"
    "/END\n")


def deck_name(name):
    name = (name or "").strip()
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,40}", name):
        raise ValueError("Deck names use letters, digits, _ . - (up to 40)")
    return name if name.lower().endswith(".txt") else name + ".txt"


def list_decks():
    os.makedirs(DECKDIR, exist_ok=True)
    if not any(f.lower().endswith(".txt") for f in os.listdir(DECKDIR)):
        with open(os.path.join(DECKDIR, "HELLO.CARDTEST.txt"), "w", newline="\r\n") as f:
            f.write(SAMPLE_DECK)
    out = []
    for f in sorted(os.listdir(DECKDIR), key=str.lower):
        if f.lower().endswith(".txt"):
            p = os.path.join(DECKDIR, f)
            with open(p, "rb") as fh:
                n = fh.read().count(b"\n")
            out.append({"name": f, "cards": n,
                        "changed": datetime.fromtimestamp(os.path.getmtime(p)).strftime("%m-%d %H:%M")})
    return out


def save_deck(name, text):
    name = deck_name(name)
    cards = (text or "").replace("\r\n", "\n").replace("\r", "\n").rstrip("\n").split("\n")
    if len(cards) > 5000:
        raise ValueError("A deck can have up to 5000 cards")
    bad = [i + 1 for i, c in enumerate(cards) if len(c) > 80]
    if bad:
        raise ValueError("Card %d is longer than 80 columns" % bad[0])
    os.makedirs(DECKDIR, exist_ok=True)
    with open(os.path.join(DECKDIR, name), "w", encoding="cp1252", errors="replace",
              newline="\r\n") as f:
        f.write("\n".join(cards) + "\n")
    return name


# --------------------------------------------------------------------------
# Web server
# --------------------------------------------------------------------------
PAGE = os.path.join(HERE, "sim390panel.html")
def _page(*names):
    """First of these page files that exists beside the helper (the GitHub
    repository names them Sim390_printer.html / Sim390_reader.html)."""
    for n in names:
        if os.path.isfile(os.path.join(HERE, n)):
            return os.path.join(HERE, n)
    return os.path.join(HERE, names[0])


PRINTER_PAGE = _page("sim390printer.html", "Sim390_printer.html")
READER_PAGE = _page("sim390reader.html", "Sim390_reader.html")
PUNCH_PAGE = _page("sim390punch.html", "Sim390_punch.html")
GUIDE_PAGE = _page("sim390guide.html", "Sim390_guide.html")
IMAGEDIR = os.path.join(HERE, "images")


# --------------------------------------------------------------------------
# Sign-in for other PCs (v1.6)
# --------------------------------------------------------------------------
PASSPHRASE = None                       # set from panel-passphrase.txt
SESSION_KEY = secrets.token_bytes(32)   # new each start, so restarting signs everyone out
COOKIE = "sim390panel"
LOGIN_TRIES = collections.defaultdict(list)   # ip -> times of failed tries

LOGIN_PAGE = """<!DOCTYPE html><html><head><meta charset="utf-8">
<title>Sim390 System Control Panel - Sign in</title>
<style>body{background:#1d2a3a;color:#fff;font:16px 'Courier New',monospace;display:flex;
align-items:center;justify-content:center;height:100vh;margin:0}
form{border:2px solid #fff;padding:28px 36px;background:#24364c}
h1{font-size:20px;letter-spacing:2px;margin:0 0 18px}
input{font:inherit;padding:6px;width:260px;margin:10px 0;display:block}
button{font:inherit;background:#2f6fc0;color:#fff;border:2px solid #fff;padding:6px 18px;cursor:pointer}
.err{color:#ffb4b4;margin:6px 0}</style></head><body>
<form method="post" action="/login"><h1>SIM390 SYSTEM CONTROL PANEL</h1>
<div>Passphrase</div><input type="password" name="passphrase" autofocus autocomplete="current-password">
<div class="err">%s</div><button type="submit">SIGN IN</button></form></body></html>"""


def load_passphrase(path):
    try:
        with open(path, encoding="utf-8") as f:
            text = f.read().strip()
    except OSError:
        return None
    if not text:
        return None
    if len(text) < 8:
        sys.exit("The passphrase in %s must be at least 8 characters" % path)
    return text


def session_token():
    return hmac.new(SESSION_KEY, PASSPHRASE.encode("utf-8"), hashlib.sha256).hexdigest()


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def is_local(self):
        return self.client_address[0] in ("127.0.0.1", "::1")

    def signed_in(self):
        if PASSPHRASE is None or self.is_local():
            return True
        for part in self.headers.get("Cookie", "").split(";"):
            k, _, v = part.strip().partition("=")
            if k == COOKIE and hmac.compare_digest(v, session_token()):
                return True
        return False

    def same_origin(self):
        """Refuse POSTs that another web site's page makes the browser send."""
        origin = self.headers.get("Origin")
        if not origin:
            return True
        return urlsplit(origin).netloc.lower() == (self.headers.get("Host") or "").lower()

    def guard(self):
        """True when the request may go on; otherwise it has been answered."""
        if self.signed_in():
            return True
        if self.path.startswith("/api/"):
            self.send(401, '{"ok":false,"error":"Sign in first (reload the page)"}')
        else:
            self.send_response(303)
            self.send_header("Location", "/login")
            self.send_header("Content-Length", "0")
            self.end_headers()
        return False

    def login(self):
        ip = self.client_address[0]
        recent = [t for t in LOGIN_TRIES[ip] if time.time() - t < 300]
        LOGIN_TRIES[ip] = recent
        n = int(self.headers.get("Content-Length", "0"))
        given = parse_qs(self.rfile.read(min(n, 2048)).decode("utf-8", "replace")).get("passphrase", [""])[0]
        if len(recent) >= 5:
            return self.send(429, LOGIN_PAGE % "Too many tries. Wait five minutes.", "text/html")
        if PASSPHRASE is None or hmac.compare_digest(given.encode("utf-8"), PASSPHRASE.encode("utf-8")):
            self.send_response(303)
            if PASSPHRASE is not None:
                self.send_header("Set-Cookie", "%s=%s; Path=/; HttpOnly; SameSite=Strict"
                                 % (COOKIE, session_token()))
            self.send_header("Location", "/")
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        LOGIN_TRIES[ip].append(time.time())
        time.sleep(1)
        return self.send(401, LOGIN_PAGE % "That passphrase is not right.", "text/html")

    def send(self, code, body, ctype="application/json"):
        data = body if isinstance(body, bytes) else body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype + "; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.path == "/login":
            return self.send(200, LOGIN_PAGE % "", "text/html")
        if not self.guard():
            return
        if self.path in ("/", "/index.html"):
            with open(PAGE, "rb") as f:
                return self.send(200, f.read(), "text/html")
        if self.path in ("/punch", "/punch.html"):
            with open(PUNCH_PAGE, "rb") as f:
                return self.send(200, f.read(), "text/html")
        if self.path.split("#")[0] in ("/guide", "/guide.html"):
            with open(GUIDE_PAGE, "rb") as f:
                return self.send(200, f.read(), "text/html")
        m = re.match(r"^/images/([A-Za-z0-9_-]{1,60}\.png)$", self.path)
        if m:
            try:
                with open(os.path.join(IMAGEDIR, m.group(1)), "rb") as f:
                    data = f.read()
            except OSError:
                return self.send(404, '{"error":"no such image"}')
            self.send_response(200)
            self.send_header("Content-Type", "image/png")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
            return
        if self.path in ("/reader", "/reader.html"):
            with open(READER_PAGE, "rb") as f:
                return self.send(200, f.read(), "text/html")
        if self.path == "/api/reader":
            try:
                decks = list_decks()
            except OSError as e:
                decks, reader["error"] = [], str(e)
            return self.send(200, json.dumps(dict(reader, decks=decks, folder=DECKDIR,
                                                  allowed=ALLOW_INPUT)))
        m = re.match(r"^/api/reader/deck/([^/?]+)$", self.path)
        if m:
            try:
                name = deck_name(m.group(1))
                with open(os.path.join(DECKDIR, name), encoding="cp1252", errors="replace") as f:
                    return self.send(200, json.dumps({"name": name, "text": f.read()}))
            except (ValueError, OSError) as e:
                return self.send(404, json.dumps({"error": str(e)}))
        if self.path in ("/printer", "/printer.html"):
            with open(PRINTER_PAGE, "rb") as f:
                return self.send(200, f.read(), "text/html")
        if self.path.startswith("/api/printer"):
            m = re.match(r"^/api/printer/job/(\d+)\.txt$", self.path)
            with pr_lock:
                if m:
                    n = int(m.group(1))
                    text = "\r\n".join(t for _, j, t in plines if j == n) + "\r\n"
                    job = next((j for j in printer["jobs"] if j["n"] == n), None)
                    if not job:
                        return self.send(404, '{"error":"no such job"}')
                    data = text.encode("utf-8")
                    self.send_response(200)
                    self.send_header("Content-Type", "text/plain; charset=utf-8")
                    self.send_header("Content-Disposition", 'attachment; filename="%s-%s.txt"'
                                     % (job["name"], re.sub(r"\W+", "-", job["when"]).strip("-")))
                    self.send_header("Content-Length", str(len(data)))
                    self.end_headers()
                    self.wfile.write(data)
                    return
                q = re.search(r"since=(\d+)", self.path)
                since = int(q.group(1)) if q else 0
                if since and printer.get("reset", 0) > since:
                    since = 0
                out = {"seq": printer["seq"], "found": printer["found"], "path": printer["path"],
                       "size": printer["size"], "last": printer["last"], "now": time.time(),
                       "total_lines": printer["total_lines"], "reset": not since,
                       "jobs": [dict(j) for j in printer["jobs"]],
                       "lines": [l for l in plines if l[0] > since]}
            return self.send(200, json.dumps(out))
        if self.path == "/api/console/log.txt":          # v1.7: Save log
            day = datetime.now().strftime("%Y-%m-%d")
            path = os.path.join(LOGDIR, "sim390-console-%s.log" % day)
            try:
                with open(path, encoding="utf-8", errors="replace") as f:
                    text = f.read()
            except OSError:
                with lock:
                    text = "\n".join(t for _, t, rep in console if not rep) + "\n"
            data = text.replace("\r\n", "\n").replace("\n", "\r\n").encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.send_header("Content-Disposition",
                             'attachment; filename="sim390-console-%s.txt"' % day)
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
            return
        if self.path.startswith("/api/state"):
            m = re.search(r"since=(\d+)", self.path)
            since = int(m.group(1)) if m else 0
            with lock:
                s = dict(state)
                lines = [c for c in console if c[0] > since]
                if not since:
                    lines = lines[-600:]
                s["console"] = lines
                s["seq"] = console_seq
                s["safe_every"] = {"counters": COUNTERS_EVERY, "sockets": SOCKETS_EVERY}
            return self.send(200, json.dumps(s))
        self.send(404, '{"error":"not found"}')

    def do_POST(self):
        if not self.same_origin():
            return self.send(403, '{"ok":false,"error":"request from another site refused"}')
        if self.path == "/login":
            return self.login()
        if not self.guard():
            return
        if self.path in ("/api/reader/save", "/api/reader/load"):
            try:
                n = int(self.headers.get("Content-Length", "0"))
                if n > 600000:
                    raise ValueError("Deck too large")
                body = json.loads(self.rfile.read(n) or b"{}")
                if self.path.endswith("save"):
                    return self.send(200, json.dumps({"ok": True,
                        "name": save_deck(body.get("name"), body.get("text"))}))
                if not ALLOW_INPUT:
                    raise ValueError("Loading the reader is turned off (--no-input)")
                name = deck_name(body.get("name"))
                if not os.path.isfile(os.path.join(DECKDIR, name)):
                    raise ValueError("No such deck: " + name)
                pending.append(("reader", name))
                return self.send(200, '{"ok":true}')
            except (ValueError, TypeError, OSError) as e:
                return self.send(400, json.dumps({"ok": False, "error": str(e)}))
        m = re.match(r"^/api/display/(\w+)$", self.path)
        if m and m.group(1) in SAFE_COMMANDS:
            pending.append(m.group(1))
            return self.send(200, '{"ok":true}')
        m = re.match(r"^/api/control/(\w+)$", self.path)
        if m:
            if not ALLOW_CONTROL:
                return self.send(403, json.dumps({"ok": False,
                    "error": "CPU control is off. Start the helper with --allow-control."}))
            if m.group(1) not in CONTROL_COMMANDS and m.group(1) != "ipl":
                return self.send(403, '{"ok":false,"error":"not allowed"}')
            n = int(self.headers.get("Content-Length", "0"))
            body = json.loads(self.rfile.read(min(n, 1024)) or b"{}")
            if body.get("cover") != "lifted":
                return self.send(400, '{"ok":false,"error":"lift the safety cover first"}')
            if m.group(1) == "ipl" and body.get("confirmed") is not True:
                return self.send(400, '{"ok":false,"error":"IPL needs Confirm"}')
            pending.append(("control", m.group(1)))
            return self.send(200, '{"ok":true}')
        if self.path in ("/api/console", "/api/memory"):
            try:
                n = int(self.headers.get("Content-Length", "0"))
                body = json.loads(self.rfile.read(min(n, 4096)) or b"{}")
                if self.path == "/api/console":
                    if not ALLOW_INPUT:
                        raise ValueError("Console input is turned off (--no-input)")
                    text = clean_console_text(body.get("text"))
                    if is_dangerous(text) and not body.get("confirmed"):
                        return self.send(200, json.dumps({"ok": False, "confirm": True,
                            "error": "This looks like a command that could stop work. Confirm to send it."}))
                    pending.append(("console", text))
                else:
                    addr, length = clean_memory(body.get("addr"), body.get("len", 64))
                    pending.append(("memory", addr, length))
                return self.send(200, '{"ok":true}')
            except (ValueError, TypeError) as e:
                return self.send(400, json.dumps({"ok": False, "error": str(e)}))
        self.send(403, '{"error":"not allowed"}')


def main():
    global ALLOW_INPUT, QUICKEDIT_OFF, ALLOW_CONTROL, IPL_DEVICE, PASSPHRASE
    ap = argparse.ArgumentParser(description="1970s-style operator panel for Sim390")
    ap.add_argument("--port", type=int, default=8390)
    ap.add_argument("--lan", action="store_true",
                    help="let other PCs on the home network open the panel")
    ap.add_argument("--demo", action="store_true", help="pretend Sim390, for trying the page")
    ap.add_argument("--keep-quickedit", action="store_true",
                    help="leave click-to-select on in Sim390's console window")
    ap.add_argument("--no-input", action="store_true",
                    help="turn off operator command entry from the page")
    ap.add_argument("--printout", default=PRINTOUT,
                    help="Sim390's printer file (default %(default)s)")
    ap.add_argument("--allow-control", action="store_true",
                    help="let the page press Sim390's Start CPU and Stop CPU keys")
    ap.add_argument("--ipl-device", default=IPL_DEVICE,
                    help="device the IPL key loads from, in hex (default %(default)s)")
    ap.add_argument("--passphrase-file", default=os.path.join(HERE, "panel-passphrase.txt"),
                    help="file holding the sign-in passphrase for other PCs (default %(default)s)")
    a = ap.parse_args()
    PASSPHRASE = load_passphrase(a.passphrase_file)
    if a.lan and PASSPHRASE is None:
        print("WARNING: --lan without a passphrase file. Anyone on your network can use the panel.")
    ALLOW_CONTROL = a.allow_control
    IPL_DEVICE = a.ipl_device.strip().upper().lstrip("0") or "0"
    if not re.fullmatch(r"[0-9A-F]{1,4}", IPL_DEVICE):
        sys.exit("--ipl-device must be a hex device number, like 201")
    state["ipl_device"] = IPL_DEVICE.zfill(4)
    state["allow_control"] = ALLOW_CONTROL
    ALLOW_INPUT = not a.no_input
    QUICKEDIT_OFF = not a.keep_quickedit
    state["allow_input"] = ALLOW_INPUT
    if not a.demo and sys.platform != "win32":
        sys.exit("sim390panel needs Windows (or use --demo)")
    threading.Thread(target=demo_worker if a.demo else worker, daemon=True).start()
    printer["path"] = a.printout
    threading.Thread(target=demo_printer_worker if a.demo else printer_worker, daemon=True).start()
    host = "0.0.0.0" if a.lan else "127.0.0.1"
    srv = ThreadingHTTPServer((host, a.port), Handler)
    print("Sim390 panel on http://%s:%d/" % ("127.0.0.1" if not a.lan else "<this-pc>", a.port))
    srv.serve_forever()


if __name__ == "__main__":
    main()
