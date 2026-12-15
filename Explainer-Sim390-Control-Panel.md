# Explainer: How the Control Panel "Hooks" into Sim390

The **Sim390 System Control Panel** shows Sim390's console, registers, PSW, counters, devices and sockets on a 1970s-style web page. It also has working STOP, START and LOAD keys, a line printer and a card reader. People reasonably ask how it gets inside `sim390_17.exe`.

The short answer is that **it doesn't**. Nothing is injected into Sim390, nothing is patched and nothing is recompiled. Sim390's source code was never released, so that wasn't an option anyway. The panel's helper program works Sim390 **from the outside**, using the same doors Windows gives any person sitting at the PC. It reads text from Sim390's console window, picks items from its menus, fills in its dialog boxes, and reads and writes the files Sim390 uses for its printer and card reader.

This guide explains each of those doors, how we found them, and the safety rules built around them.

<p align="center">
  <img src="images/sim390-panel-hooks.png" alt="Line drawing. Left: a web browser box connected by HTTP on port 8390 to the helper, sim390panel.py, which runs on the Sim390 PC. Six numbered lines lead from the helper to six boxes inside a large box labelled sim390_17.exe (unchanged): 1 AttachConsole and read text, to the Operator console, a real Windows console window of 120 columns by 9001 lines; 2 WM_COMMAND plus item number, to the Control window menu, with Start 40005, Stop 40006, IPL 40009 and Display items 40011 and 40012; 3 WM_SETTEXT, tick box, press OK, to the dialog boxes; 4 read new lines, from printer 00E's file printout.txt; 5 write deck, point reader at it, to reader 00C; 6 ask Windows for figures, about the process's CPU time and memory. A note says no code is injected, nothing is patched, the 3270 screens and Control window picture can't be seen, and Reset and Exit are never sent." width="900">
</p>

**Companion guides in this folder:**

- [All About Sim390](All%20About%20Sim390.md): what Sim390 is and how it works inside.
- [Sim390.cfg Explained](Sim390.cfg_Explained.md): the configuration file, including the printer, reader and `autoipl` lines.
- [MUSIC/SP Explained](MUSIC_SP_Explained.md): the operating system running inside Sim390.

The panel's own files and setup notes are in `sim390-dashboard/README.md`.

---

## Contents

1. [The big idea: an automated operator](#1-the-big-idea-an-automated-operator)
2. [Door 1: reading the Operator console](#2-door-1-reading-the-operator-console)
3. [Door 2: pressing menu items](#3-door-2-pressing-menu-items)
4. [Door 3: filling in dialog boxes](#4-door-3-filling-in-dialog-boxes)
5. [Doors 4 and 5: the printer and reader files](#5-doors-4-and-5-the-printer-and-reader-files)
6. [Door 6: asking Windows about the process](#6-door-6-asking-windows-about-the-process)
7. [How we found the doors: the probes](#7-how-we-found-the-doors-the-probes)
8. [From console text to lamps and dials](#8-from-console-text-to-lamps-and-dials)
9. [The web page side](#9-the-web-page-side)
10. [Safety rules](#10-safety-rules)
11. [What the panel can't see](#11-what-the-panel-cant-see)

---

## 1. The big idea: an automated operator

Imagine an operator sitting at the Sim390 PC who never gets tired. They watch the console, pick **CPU > Display > Counters** from the menu every 30 seconds and write down the numbers. When you ask, they type a command into the console input box or load a deck into the reader. That's exactly what the helper, `sim390panel.py`, does. It just does it through Windows' programming interface (the *Win32 API*) instead of with a mouse and keyboard.

***Inferred:*** if you know MVS, this is the same idea as console automation products such as NetView or System Automation. They read the console message stream and issue operator commands on your behalf, without changing the operating system itself.

The helper is a single Python file that uses only Python's standard library. It talks to Windows through `ctypes`, Python's built-in way of calling the functions inside Windows' own DLLs (`kernel32.dll` and `user32.dll`). It must run **on the same PC as Sim390**, because these Windows functions only reach programs on the local machine.

---

## 2. Door 1: reading the Operator console

Sim390's **Operator console** is not a custom-drawn window. It's an ordinary Windows **console window**, the same kind of window Command Prompt uses. Windows keeps every console's text in a *screen buffer*, a grid of characters. Sim390's buffer is 120 columns wide and 9001 lines tall.

Windows lets a program borrow another program's console:

- **`AttachConsole(pid)`** connects the helper to the console of the process with that process id (Sim390's PID).
- **`GetConsoleScreenBufferInfo`** tells the helper where the cursor is, which is the bottom of the text written so far.
- **`ReadConsoleOutputCharacterW`** copies characters out of the buffer, row by row.
- **`FreeConsole`** lets go again.

The helper does this once a second. Because the console only ever shows a snapshot, it compares each new snapshot with the last one to work out which lines are new, even after the text has scrolled. It calls this the *follower*. The new lines go to the web page and to a daily log file in `console-logs/`.

This is read-only. The helper never writes into the console buffer.

**A gotcha we found:** Windows consoles have *QuickEdit* mode. One click inside the console starts a text selection, the title changes to "Select …", and Windows **stops the owning program's console writes** until you press Esc. Sim390 then can't write its messages, and MUSIC/SP stalls. The helper turns QuickEdit off for Sim390's console when it starts (`--keep-quickedit` leaves it alone). It also warns on the panel if it ever sees "Select" in the title.

---

## 3. Door 2: pressing menu items

Sim390's **Control window** has an ordinary Windows menu bar: File, CPU, Console, Options, Help. In Windows, picking a menu item just sends the window a message called **`WM_COMMAND`** carrying that item's *command number*. The window can't tell whether the message came from a mouse click or from another program.

So the helper finds Sim390's Control window by its title, using `EnumWindows` to look for "Sim390 … Control window". It then posts `WM_COMMAND` with the right number (`PostMessageW`). For example:

| Menu item | Command number | Used for |
|---|---|---|
| CPU > Display > Counters | 40011 | Processor rates |
| CPU > Display > Registers | 40012 | Registers and PSW lamps |
| CPU > Display > Subchannel table | 40026 | I/O Devices |
| CPU > Display > IUCV socket table | 40027 | IUCV Sockets |
| CPU > Start CPU / Stop CPU | 40005 / 40006 | START and STOP keys |

Each Display item makes Sim390 print a report on its own Operator console, and the helper reads it back through Door 1. The menu is the "question" and the console is the "answer".

---

## 4. Door 3: filling in dialog boxes

Some menu items open a dialog box instead of acting at once: **Console > Enter console input…**, **CPU > Display > Memory…**, **CPU > IPL…** and **File > Reader file…**. Every box and button in a Windows dialog has an **ID number**, so the helper can:

1. Post the menu's `WM_COMMAND` and wait for a new dialog window to appear for Sim390's process.
2. Find each box by its ID (`GetDlgItem`) and put text in it with **`WM_SETTEXT`**. For check boxes and option buttons it uses **`BM_SETCHECK`**.
3. **Read the box back** (`WM_GETTEXT` or `BM_GETCHECK`) to make sure the value really went in.
4. Press **OK** (ID 1) if everything checked out, or **Cancel** (ID 2) if anything didn't.

For example, the LOAD key fills the "Sim390 - IPL" dialog: device `201` in box 1004, memory `0` (maximum) in box 1005, "Clear memory" (1006) **off**, and "Supply blank record for first console read" (1007) **on**, which matches `autoipl 201 blankcmd`. Then it presses OK. The operator-command box on the panel uses the console input dialog's box 1009. The card reader uses the reader dialog's file-name box 1026.

---

## 5. Doors 4 and 5: the printer and reader files

Sim390's virtual devices connect to ordinary files on the PC, as set in `sim390.cfg`:

- **Printer 00E** appends every printed line to **`printout.txt`**. The helper checks the file's size once a second and reads only the new part, as `tail -f` would on Unix. It splits the text into jobs at each `/ID` line and the `END OF JOB` lines, and shows them on the printer page. If the file gets shorter (Sim390 restarted and began a new one), the page starts over. The helper **only reads** this file.
- **Reader 00C** reads cards from whatever text file it's pointed at, one line per 80-column card. The card reader page saves your deck as a text file in `card-decks/`, then uses Door 3 to point Sim390's reader at it. MUSIC/SP reads it straight away (console message `M306 /ID …`) and runs the job once it reaches the `/END` card.

---

## 6. Door 6: asking Windows about the process

Windows keeps figures about every running program. The helper opens Sim390's process with read-only *query* access and asks for:

- **CPU time** (`GetProcessTimes`), which gives Host CPU % when compared over time.
- **Memory in use** (`GetProcessMemoryInfo`).
- **Start time**, which gives the UP TIME readout.

When the PID disappears, the helper knows Sim390 has stopped. It then looks for a new Control window every few seconds, so Sim390 and the panel can be started in either order.

---

## 7. How we found the doors: the probes

Sim390 has no documentation for any of this, so each door was found with a small **probe** script that Dave ran on the server. The probes looked but never touched anything that mattered:

| Probe | What it did | What it found |
|---|---|---|
| probe 1 to 3 | Listed Sim390's windows and their class names, read the console, listed the menu (without choosing anything), then tried the Display items | The console is a real console window; the menu numbers; the report formats |
| probe 4 | Found Sim390's PID and Control window on the server | Must run on the Sim390 PC itself |
| probe 5 | Listed every menu item with its label and state | Which number is Start, Stop, IPL; Sim390 never greys items out |
| probe 6 | Opened the IPL dialog, listed its boxes, pressed **Cancel** | The IPL dialog's box IDs |
| probe 7 | Opened the Reader file dialog, listed its boxes, pressed **Cancel** | The reader dialog's box IDs |

This is a little like learning a machine from its front panel and manuals when you can't open the cabinet.

---

## 8. From console text to lamps and dials

Everything on the panel starts as console text. The helper recognises each report by its first line and turns it into numbers:

- **Counters:** `instrs=…`, `svc=…` and so on are *running totals*. The helper subtracts the previous report's totals and divides by the seconds between them. That gives **MIPS** and the other per-second rates.
- **Registers:** the 16 general and control registers and the **PSW**. The PSW's 64 bits drive the row of bit lamps, and individual bits light WAIT (bit 14), PROBLEM (bit 15) and DAT (bit 5).
- **Subchannel table:** one line per device. The helper translates Sim390's type codes into names such as Reader, Printer, FBA disk and Local 3270. ***Inferred:*** the type-code names were worked out by matching them against `sim390.cfg`.
- **Storage display:** the hex dump lines printed after a Display Memory request.
- **CPU running or stopped:** Sim390 doesn't report this directly, so the MANUAL lamp is inferred. It lights when you press STOP or when Sim390 prints "Execution stopped". It goes out on START or LOAD, or when the instruction counter rises again.

---

## 9. The web page side

The helper is also a tiny web server, built from Python's standard `http.server`, on port **8390**. Started with `--lan`, it can be reached from other PCs on the home network.

- The pages (`sim390panel.html`, `sim390printer.html`, `sim390reader.html`) are plain HTML and JavaScript. There are no frameworks and no internet connection.
- Every second or two, each page asks the helper "anything new since line *N*?" (`/api/state?since=N`, `/api/printer?since=N`) and draws the answer.
- Buttons send short requests back (`POST /api/display/counters`, `/api/console`, `/api/control/stop` and so on). The helper puts them in a queue and carries them out one at a time, so two dialogs are never open at once.

---

## 10. Safety rules

Because the helper can press Sim390's controls, it has firm rules built in:

- **A fixed list of menu numbers.** Display items are always allowed. Start CPU, Stop CPU and the IPL dialog are allowed **only** when the helper is started with `--allow-control`. System Reset (40007/40008), External Interrupt (40010) and Exit (40004) are **not in the program at all**, so the page has no way to send them.
- **Safety covers.** STOP, START and LOAD sit under flip-up covers that drop back after 10 seconds. LOAD also needs a second press on **CONFIRM**.
- **Operator commands.** Display-only MUSIC/SP commands such as `status`, `batch` and `who` go straight through. Anything else, such as `stop`, needs **Confirm**. `--no-input` turns operator input and the card reader off entirely.
- **Check before OK.** Every dialog value is read back before OK is pressed. If anything doesn't match, the helper presses Cancel instead.
- **Read-only where possible.** The console and `printout.txt` are only ever read.

---

## 11. What the panel can't see

- **The 3270 screens and the Control window's own picture** are custom-drawn graphics, not text, so the helper can't read them. It sees MUSIC/SP only through the Operator console and the reports.
- **Real-time figures.** Counters are asked for every 30 seconds and sockets every 120 seconds, so the panel is close to live but not instant.
- **Page breaks.** Sim390 turns the printer's "new page" control into a single blank line, so the printer page draws perforations every 66 lines instead.
- **Anything off the Sim390 PC.** The helper has to run on the Sim390 host. Other PCs only see the web page.

---

*MUSIC/SP is the work of McGill University. Sim390 and the MUSIC/SP demonstration release were made available by the late Dave Edwards. MUSIC/SP 6.2 UM1 is an independent, personal, non-commercial project, not affiliated with or endorsed by McGill University.*
