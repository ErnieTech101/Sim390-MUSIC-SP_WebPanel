# Sim390 MUSIC/SP Web Panel
<img width="1000" alt="webpanel" src="https://github.com/user-attachments/assets/9e9f50d6-19f2-429b-9ba5-81f30e89ab15" />
A 1970s-style mainframe system control panel, line printer, card reader and keypunch for the Sim390 emulator, in your web browser.

Sim390 is Dave Edwards' Windows emulator of an IBM ESA/390 mainframe, and MUSIC/SP is McGill University's time-sharing operating system that runs on it. This web project gives that pairing a front panel worthy of the era: lamps, register readouts, a green-phosphor operator console, a line printer turning out green-bar paper, a card reader that reads real job decks, and a keypunch to punch them on. Everything runs in an ordinary web browser, on the Sim390 PC or any PC on your home network.

The heart of this utility is one Python scrip file called sim390panel.py also referred to in this README as 'The Helper'.

It was built by ErnieTech with extensive help from Claude Opus 5.5 medium for **MUSIC/SP 6.2 UM1**, a personal, non-commercial, modified version of MUSIC/SP. It will work with any MUSIC/SP system running under **Sim390 1.7**.

---

## What's in the Sim390 Web Panels

The panel consists of four web pages, an Operator's Guide, Start-Stop-Restart .bat files, some support files and a small Python helper program that also serves as a simple web server:

| File | Page | What it does |
|---|---|---|
| `sim390panel.py` | *(the helper)* | Runs on the Sim390 PC. Watches Sim390, carries out requests from the pages, and serves them on port 8390. |
| `sim390panel.html` | **System Control Panel** `http://<host>:8390/` | The main console: lamps, PSW, registers, processor rates, storage display, operator console and input, I/O devices, IUCV sockets, and the STOP / START / LOAD keys. |
| `Sim390_printer.html` | **Line Printer** `http://<host>:8390/printer` | Everything MUSIC/SP prints, as green-bar fanfold paper, with a print queue, **PRINT** (to a real Windows printer) and **TEAR OFF** (save as a text file). |
| `Sim390_reader.html` | **Card Reader** `http://<host>:8390/reader` | A deck library and editor. Each card is drawn as an IBM punched card, and **LOAD READER** feeds the deck to MUSIC/SP as a batch job. |
| `Sim390_punch.html` | **Card Punch** `http://<host>:8390/punch` | An 029-style keypunch: type a deck one card at a time, with a program drum, DUP and SKIP, then **SEND TO READER**. |
| `Sim390_guide.html` | **Operator's Guide** `http://<host>:8390/guide` | The full manual, styled like a 1970s systems reference. Every page has a **GUIDE** button that opens it in a new tab. |
| `images\` | | The guide's figures. |
| `panel-start.bat`, `panel-stop.bat`, `panel-restart.bat` | | Start, stop or restart the helper in the background. |
| `card-decks\` | | Your saved card decks: plain text files, one 80-column card per line. A sample deck, `HELLO.CARDTEST.txt`, is included. |
| `panel-passphrase.example.txt` | | Rename to `panel-passphrase.txt` and put your own passphrase in it, to make other PCs sign in. |
| `tools\` | | The probe scripts used to discover how Sim390's windows, menus and dialogs work, with their findings. You don't need them to run the panel. |

Buttons at the top of each page move between them, so you can keep the printer and reader open in their own tabs or on a second monitor.

---

## System Control Panel (`sim390panel.html`)
<img width="1000" alt="webpanel" src="https://github.com/user-attachments/assets/9e9f50d6-19f2-429b-9ba5-81f30e89ab15" />
The main page is laid out like the operator's panel of a 1970s IBM mainframe and fits a 1920×1080 screen:

- **Lamps:** POWER, SYSTEM, WAIT, SUPV, PROBLEM, DAT, TN3270 and CHECK, plus a row of 64 lamps showing the **Program Status Word** bit by bit, and Sim390's uptime.
- **General, control and floating-point registers**, refreshed on request.
- **Processor rates:** MIPS, host CPU %, SVCs, I/O interrupts, page faults, disk reads and writes, and socket calls per second.
- **Storage display:** a hex dump of real storage from any address. PSA and AT PSW are one click away, and clicking a general register shows storage at the address it holds.
- **Operator console:** MUSIC/SP's console messages, live, in green phosphor. It's also logged to a daily file, which **SAVE LOG** downloads.
- **Operator input:** type MUSIC/SP operator commands such as `status`, `who` and `batch`. Commands that could stop work, such as `stop`, need a second press on **Confirm**.
- **I/O devices** and **IUCV sockets** tables.
- **CPU keys:** **STOP**, **START** and **LOAD** (IPL), each under a red flip-up safety cover, with a **MANUAL** lamp that lights while the CPU is stopped. LOAD also asks you to **CONFIRM**.

## Line Printer (`Sim390_printer.html`)
<img width="1000" alt="webprinter" src="https://github.com/user-attachments/assets/b4086e27-8c17-4142-9025-54a9a9ac399f" />
Sim390's virtual IBM 1403 printer writes everything MUSIC/SP prints to `printout.txt`. The printer page follows that file as it grows, splits it into jobs at each `/ID` and `END OF JOB`, and shows them as 132-column green-bar paper with tractor holes and perforations. READY, PRINTING and FILE CHECK lamps show the printer's state. Each job can be **printed** on a real printer through the browser's Print dialog (landscape, plain paper) or **torn off** as a text file.

To print a file from MUSIC/SP, use `PRINTBAT <file>`.

## Card Reader (`Sim390_reader.html`)
<img width="1000" alt="webreader" src="https://github.com/user-attachments/assets/dd8c7ad4-4d65-4b56-b2c8-d69bb117b811" />

Type a deck into the editor (it has an 80-column ruler), or drag a text file onto it. Each card is drawn as a punched card using the IBM 029 keypunch code, so you can flip through the deck and see the holes. **LOAD READER** saves the deck and points Sim390's reader 00C at it. MUSIC/SP reads it straight away and runs it as a batch job, and its printout appears on the Line Printer page.

A MUSIC/SP job deck looks like this:

```
/ID MYJOB           $000000  010 500 000
/PASSWORD=BATCHPW
/INC REXX
say 'Hello from the Sim390 card reader!'
/END
```

The `/ID` card uses fixed columns: job name in column 5, userid in column 21, limits from column 30. `/PASSWORD=` must be the userid's **batch** password, in capitals. `/END` must be the last card.

Before it loads a deck, the page runs a **deck check** for exactly these mistakes and lists any it finds, with **FIX IT** and **LOAD ANYWAY**.

## Card Punch (`Sim390_punch.html`)
<img width="1000" alt="webpunch" src="https://github.com/user-attachments/assets/481b5769-309c-4d8b-9b54-ce9df7f892e8" />
Before terminals, decks were punched on a keypunch, one card at a time. The punch page brings that back. Type, and each key punches a column while the character prints along the card's top edge. **REL** (Enter) drops the card in the stacker and feeds the next. A **program drum** sets tab stops (columns 5, 21 and 30 for MUSIC/SP `/ID` cards, or Assembler, FORTRAN, COBOL, or your own), **DUP** copies the previous card up to the next stop, and spoiled cards go in the waste bin. There's an optional punch clatter. **SEND TO READER** saves the stacker as a deck in the card reader's library.

Sim390 1.7 has no working card punch device, so this page punches cards *for* the reader rather than taking output from MUSIC/SP.

---

## How it works, in brief

Note: The helper never changes or patches Sim390. Its source was never released, so the helper works it **from the outside**, the way a person at the PC would. Using the resource identifiers located in a compiled .exe file, it internally clicks, selects, chooses menu and screen items, and files in dialog boxes on Sim390 the same way a human would. Except you don't see mouse movements, clicks, keypresses or dialog. They work in the background.

- It reads the text of Sim390's **Operator console** window.
- It picks items from Sim390's **Control window menu**, such as CPU > Display > Counters, by sending the same menu command numbers a mouse click would.
- It fills in Sim390's **dialog boxes** (console input, display memory, IPL, reader file), checks every value, and only then presses OK.
- It reads **`printout.txt`** and writes **card deck** files.
- It serves the console log, the guide and its figures.
- It asks Windows for Sim390's **CPU time and memory** use.

The pages talk to the helper over plain HTTP and update every second or two. Everything uses Python's standard library and plain HTML and JavaScript, so there's nothing to install and no internet connection is needed.

---

## Requirements

- **Windows** PC running **Sim390 1.7** (tested with `sim390_17.exe` and MUSIC/SP 6.2).
- **Python 3.8 or later** on the same PC. No extra packages.
- Any modern web browser.

## Getting started

1. Copy the files into a folder on the Sim390 PC, keeping them together.
2. If other PCs will use the panel, rename `panel-passphrase.example.txt` to `panel-passphrase.txt` and replace its text with a passphrase of your own (8 characters or more).
3. Double-click **`panel-start.bat`**. It runs the helper in the background with `--lan --allow-control`.
4. Open **`http://localhost:8390/`** on that PC, or **`http://<sim390-pc-address>:8390/`** from another PC on your network. Other PCs are asked for the passphrase once; the Sim390 PC itself never is. You may need to allow TCP port 8390 through Windows Firewall, for your local network only.
5. Use **`panel-stop.bat`** to stop the helper, and **`panel-restart.bat`** after updating any file.

Sim390 and the helper can be started in either order. The helper finds Sim390 on its own and reconnects if Sim390 restarts.

To try the pages without Sim390 at all, run `python sim390panel.py --demo`.

### Options

| Option | Meaning |
|---|---|
| `--lan` | Let other PCs on your home network open the panel (otherwise this PC only) |
| `--port N` | Use port *N* instead of 8390 |
| `--allow-control` | Enable the STOP, START and LOAD keys (off by default) |
| `--ipl-device HEX` | Device the LOAD key IPLs from (default `201`) |
| `--passphrase-file PATH` | Where the sign-in passphrase is kept (default `panel-passphrase.txt` beside the helper) |
| `--printout PATH` | Where Sim390's printer file is (default `C:\MUSIC_SP\printout.txt`) |
| `--no-input` | Turn off operator commands and the card reader: a look-only panel |
| `--keep-quickedit` | Leave Windows "QuickEdit" on in Sim390's console (see below) |
| `--demo` | Pretend Sim390, for trying the pages anywhere |

---

## Security

- The helper can only send a **fixed list** of Sim390 menu commands. **System Reset, External Interrupt and Exit are not in the program at all.**
- **STOP, START and LOAD** only work when the helper is started with `--allow-control`, and each sits under a safety cover. LOAD needs a second **CONFIRM**.
- Display-only operator commands go straight through. Anything else needs **Confirm**.
- `printout.txt` and the console are only ever **read**.
- **Sign-in:** edit the `panel-passphrase.txt` file, so other PC must enter the passphrase before it can see or press anything. Five wrong tries lock that PC out for five minutes, and restarting the helper signs everyone out. Without the file, `--lan` prints a warning and anyone on your network can use the panel. The passphrase can have up to 8 letters.
- The helper refuses requests that another web site tries to send through your browser.
- The panel uses plain HTTP, so it is meant for a **home network you trust**. Never expose port 8390 to the internet.
- **QuickEdit gotcha:** clicking inside Sim390's console window starts a Windows text selection that freezes the console and stalls MUSIC/SP until you press Esc. The helper turns QuickEdit off in that window to prevent this.

## Limitations

- The helper must run on the **same PC** as Sim390 and in the /panels subdirectory of where you run Sim390 from.
- It can't see the **3270 terminal screens**. Those are drawn as pictures, not text.
- Rates are refreshed every 30 seconds and the socket table every 2 minutes.
- Sim390 writes no page breaks to `printout.txt`, so the printer page draws a perforation every 66 lines.

---

## Credits

- **MUSIC/SP** is the work of McGill University, Montreal.
- **Sim390** and the MUSIC/SP demonstration release were made available by the late **Dave Edwards**, who asked only that they not be used commercially. This panel is offered in the same spirit.
- Web panel by **Dave (ErnieTech)**: [github.com/ErnieTech101](https://github.com/ErnieTech101).

## Licence

The panel is released under [CC BY-NC 4.0](https://creativecommons.org/licenses/by-nc/4.0/): share and adapt it freely, with credit, but not commercially. See [LICENSE](LICENSE) and [CHANGELOG.md](CHANGELOG.md).

*MUSIC/SP 6.2 UM1 and this panel are an independent, personal, non-commercial project, not affiliated with or endorsed by McGill University.*

