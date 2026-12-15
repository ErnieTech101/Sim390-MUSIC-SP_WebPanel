# Changelog

## v1.7 (December 2026)
- **Card Punch** page: an 029-style keypunch with program drum, FEED, REL, DUP, SKIP, BKSP and CLEAR, a stacker kept in the browser, a waste bin, optional punch sounds, and **SEND TO READER**.
- **Deck check** on the Card Reader: LOAD READER warns about a missing `/ID`, a userid out of column, a missing or lower-case `/PASSWORD=`, a missing `/END`, and cards over 80 columns.
- **SAVE LOG** button: downloads today's operator console log.
- Click a general register to show storage at its address. The registers button now also shows the floating-point registers.
- **Operator's Guide** (`/guide`), with a GUIDE button on every page.

## v1.6 (December 2026)
- **Passphrase sign-in** for other PCs on the network. Put a passphrase in `panel-passphrase.txt`; the Sim390 PC itself never needs it. Five wrong tries lock that PC out for five minutes.
- Pages refuse requests that another web site tries to send through your browser.
- The helper finds the printer and reader pages under either name (`Sim390_printer.html` or `sim390printer.html`, and the same for the reader).
- First public release on GitHub, with LICENSE, `.gitignore` and the probe scripts moved to `tools/`.

## v1.5
- **Card Reader** page: deck library, editor with an 80-column ruler, IBM 029 punched-card view, drag-and-drop of text files, and **LOAD READER**, which fills in Sim390's Reader file dialog.

## v1.4
- **STOP**, **START** and **LOAD** (IPL) keys under red safety covers, with a **MANUAL** lamp. Only with `--allow-control`; LOAD also needs **CONFIRM**.
- Console warning lines in bright green.

## v1.3
- **Line Printer** page: follows `printout.txt`, splits it into jobs, draws green-bar paper, with a print queue, **PRINT** and **TEAR OFF**.

## v1.2
- Detects and turns off Windows QuickEdit in Sim390's console window, which could freeze MUSIC/SP.
- Final 1970s layout: white text, blue buttons, white lamps and number tiles.

## v1.1
- Operator command input (dangerous commands need **Confirm**) and the storage display.

## v1.0
- System Control Panel: live operator console, PSW lamps, registers, processor rates, I/O devices and IUCV sockets, read from Sim390 from the outside.
