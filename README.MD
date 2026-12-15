# Sim390 MUSIC/SP Web Panel

**A 1970s-style mainframe system control panel, line printer and card reader for the Sim390 emulator, in your web browser.**

Sim390 is Dave Edwards' Windows emulator of an IBM ESA/390 mainframe, and MUSIC/SP is McGill University's time-sharing operating system that runs on it. This project gives that pairing a front panel worthy of the era: lamps, register readouts, a green-phosphor operator console, a line printer turning out green-bar paper, and a card reader that reads real job decks. Everything runs in an ordinary web browser, on the Sim390 PC or any PC on your home network. This web-based utility works with both the original MUSIC/SP or the modified MUSIC/SP UM1.

It was built for **MUSIC/SP 6.2 UM1**, a personal, non-commercial, modified version of MUSIC/SP. It should work with any MUSIC/SP system running under **Sim390 1.7**.

<img width="1000" alt="webpanel" src="https://github.com/user-attachments/assets/9e9f50d6-19f2-429b-9ba5-81f30e89ab15" />

---

## What's in the box

The panel is three web pages, served by one small Python helper program. Everything goes into C:\Sim390\panel. Nothing to configure. No setup required.

| File | Page | What it does |
|---|---|---|
| `sim390panel.py` | *(the helper)* | Runs on the Sim390 PC. Watches Sim390, carries out requests from the pages, and serves them on port 8390. |
| `sim390panel.html` | **System Control Panel** `http://<host>:8390/` | The main console: lamps, PSW, registers, processor rates, storage display, operator console and input, I/O devices, IUCV sockets, and the STOP / START / LOAD keys. |
| `Sim390_printer.html` | **Line Printer** `http://<host>:8390/printer` | Everything MUSIC/SP prints, as green-bar fanfold paper, with a print queue, **PRINT** (to a real Windows printer) and **TEAR OFF** (save as a text file). |
| `Sim390_reader.html` | **Card Reader** `http://<host>:8390/reader` | A deck library and editor. Each card is drawn as an IBM punched card, and **LOAD READER** feeds the deck to MUSIC/SP as a batch job. |
| `panel-start.bat`, `panel-stop.bat`, `panel-restart.bat` | | Start, stop or restart the helper in the background. |
| `card-decks\` | | This is a directory where your saved card decks reside: Just plain text files with one 80-column card per line. |

Buttons at the top of each page move between them, so you can keep the printer and reader open in their own tabs or on a second monitor.

---

## System Control Panel ('sim390panel.html')
<img width="1000" alt="webpanel" src="https://github.com/user-attachments/assets/9e9f50d6-19f2-429b-9ba5-81f30e89ab15" />
The main page is laid out like the operator's panel of a 1970s IBM mainframe and fits a 1920×1080 screen:

- **Lamps:** POWER, SYSTEM, WAIT, SUPV, PROBLEM, DAT, TN3270 and CHECK, plus a row of 64 lamps showing the **Program Status Word** bit by bit, and Sim390's uptime.
- **General and control registers**, refreshed on request.
- **Processor rates:** MIPS, host CPU %, SVCs, I/O interrupts, page faults, disk reads and writes, and socket calls per second.
- **Storage display:** a hex dump of real storage from any address. PSA and AT PSW are one click away.
- **Operator console:** MUSIC/SP's console messages, live, in green phosphor. It's also logged to a daily file.
- **Operator input:** type MUSIC/SP operator commands such as `status`, `who` and `batch`. Commands that could stop work, such as `stop`, need a second press on **Confirm**.
- **I/O devices** and **IUCV sockets** tables.
- **CPU keys:** **STOP**, **START** and **LOAD** (IPL), each under a red flip-up safety cover, with a **MANUAL** lamp that lights while the CPU is stopped. LOAD also asks you to **CONFIRM**.

## Line Printer (`Sim390_printer.html`)
<img width="1000" alt="webprinter" src="https://github.com/user-attachments/assets/b4086e27-8c17-4142-9025-54a9a9ac399f" />
Sim390's virtual IBM 1403 printer writes everything MUSIC/SP prints to `printout.txt`. The printer page follows that file as it grows, splits it into jobs at each `/ID` and `END OF JOB`, and shows them as 132-column green-bar paper with tractor holes and perforations. READY, PRINTING and FILE CHECK lamps show the printer's state. Each job can be **printed** on a real printer through the browser's Print dialog (landscape, plain paper) or **torn off** as a text file.

To print a file from MUSIC/SP, use `PRINTBAT <file>`.

## Card Reader (`Sim390_reader.html`)
<img width="1000" alt="webreader" src="https://github.com/user-attachments/assets/dd8c7ad4-4d65-4b56-b2c8-d69bb117b811" />
Type a deck into the editor (it has an 80-column ruler), or drag a text file onto it. Each card is drawn as a punched card using the virtual IBM 029 keypunch code, so you can flip through the deck and see the holes. **LOAD READER** saves the deck and points Sim390's reader 00C at it. MUSIC/SP reads it straight away and runs it as a batch job, and its printout appears on the Line Printer page.

A MUSIC/SP job deck looks like this:

```
/ID MYJOB           $000000  010 500 000
/PASSWORD=BATCHPW
/INC REXX
say 'Hello from the Sim390 card reader!'
/END
```

The `/ID` card uses fixed columns: job name in column 5, userid in column 21, limits from column 30. `/PASSWORD=` must be the userid's **batch** password, in capitals. `/END` must be the last card.

---

## How it works, in brief

The helper never changes or patches Sim390. Its source was never released, so the helper works it **from the outside**, the way a person at the PC would:

- It reads the text of Sim390's **Operator console** window.
- It picks items from Sim390's **Control window menu**, such as CPU > Display > Counters, by sending the same menu command numbers a mouse click would.
- It fills in Sim390's **dialog boxes** (console input, display memory, IPL, reader file), checks every value, and only then presses OK.
- It reads **`printout.txt`** and writes **card deck** files.
- It asks Windows for Sim390's **CPU time and memory** use.

The pages talk to the helper over plain HTTP and update every second or two. Everything uses Python's standard library and plain HTML and JavaScript, so there's nothing to install and no internet connection is needed.

---

## Requirements

- **Windows** PC running **Sim390 1.7** (tested with `sim390_17.exe` and MUSIC/SP 6.2).
- **Python 3.8 or later** on the same PC. No extra packages.
- Any modern web browser.

## Getting started

1. Copy the files into a folder on the Sim390 PC, keeping them together.
2. Double-click **`panel-start.bat`**. It runs the helper in the background with `--lan --allow-control`.
3. Open **`http://localhost:8390/`** on that PC, or **`http://<sim390-pc-address>:8390/`** from another PC on your network. You may need to allow TCP port 8390 through Windows Firewall.
4. Use **`panel-stop.bat`** to stop the helper, and **`panel-restart.bat`** after updating any file.

Sim390 and the helper can be started in either order. The helper finds Sim390 on its own and reconnects if Sim390 restarts.

To try the pages without Sim390 at all, run `python sim390panel.py --demo`.

### Options

| Option | Meaning |
|---|---|
| `--lan` | Let other PCs on your home network open the panel (otherwise this PC only) |
| `--port N` | Use port *N* instead of 8390 |
| `--allow-control` | Enable the STOP, START and LOAD keys (off by default) |
| `--ipl-device HEX` | Device the LOAD key IPLs from (default `201`) |
| `--printout PATH` | Where Sim390's printer file is (default `C:\MUSIC_SP\printout.txt`) |
| `--no-input` | Turn off operator commands and the card reader: a look-only panel |
| `--keep-quickedit` | Leave Windows "QuickEdit" on in Sim390's console (see below) |
| `--demo` | Pretend Sim390, for trying the pages anywhere |

---

## Safety

- The helper can only send a **fixed list** of Sim390 menu commands. **System Reset, External Interrupt and Exit are not in the program at all.**
- **STOP, START and LOAD** only work when the helper is started with `--allow-control`, and each sits under a safety cover. LOAD needs a second **CONFIRM**.
- Display-only operator commands go straight through. Anything else needs **Confirm**.
- `printout.txt` and the console are only ever **read**.
- The panel has **no login**. Use `--lan` only on a home network you trust, and never expose port 8390 to the internet.
- **QuickEdit gotcha:** clicking inside Sim390's console window starts a Windows text selection that freezes the console and stalls MUSIC/SP until you press Esc. The helper turns QuickEdit off in that window to prevent this.

## Limitations

- The helper must run on the **same PC** as Sim390.
- It can't see the **3270 terminal screens**. Those are drawn as pictures, not text.
- Rates are refreshed every 30 seconds and the socket table every 2 minutes.
- Sim390 writes no page breaks to `printout.txt`, so the printer page draws a perforation every 66 lines.

---

## Credits

- **MUSIC/SP** is the work of McGill University, Montreal.
- **Sim390** and the MUSIC/SP demonstration release were made available by the late **Dave Edwards**, who asked only that they not be used commercially. This panel is offered in the same spirit.
- Web panel by **Dave (ErnieTech)**: [github.com/ErnieTech101](https://github.com/ErnieTech101).

*MUSIC/SP 6.2 UM1 and this panel are an independent, personal, non-commercial project, not affiliated with or endorsed by McGill University.*
