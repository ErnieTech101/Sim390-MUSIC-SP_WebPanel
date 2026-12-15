# Explainer: The Sim390 Line Printer Page

The **Sim390 Line Printer** page shows everything MUSIC/SP prints, as if it were coming out of a 1970s line printer onto green-bar fanfold paper. Each print job appears in a **print queue**. You can **PRINT** a job on a real Windows printer, or **TEAR OFF** a copy as a text file.

This guide explains where the printout comes from, how the helper turns one long text file into separate jobs, how the page draws the paper, and what the buttons do. It is the companion to [Explainer: How the Control Panel "Hooks" into Sim390](Explainer-Sim390-Control-Panel.md), which covers the helper program in general.

<p align="center">
  <img src="images/sim390-printer-page.png" alt="Line drawing of the printer data path. Top row, left to right: MUSIC/SP, where a batch job prints on unit 6 with route SYSTEM; Sim390 printer 00E, which emulates an IBM 1403 and appends each line as plain text with no page marks; and printout.txt in C:\MUSIC_SP, showing a header line, an /ID line, a /COM line, the job's lines and an END OF JOB line. An arrow labelled read new lines leads down to the helper, sim390panel.py, which checks every second whether the file has grown, reads only the new bytes, starts a new job at each /ID line and ends it at END OF JOB, starts over if the file gets smaller, and only ever reads the file. An arrow labelled /api/printer leads left to the page, sim390printer.html, which shows a print queue with Print and Tear off, a sheet of green-bar paper with tractor holes, a perforation every 66 lines, and notes on the lamps, counters, green bars and follow option." width="900">
</p>

---

## Contents

1. [Where the printout comes from](#1-where-the-printout-comes-from)
2. [What printout.txt looks like](#2-what-printouttxt-looks-like)
3. [How the helper follows the file](#3-how-the-helper-follows-the-file)
4. [Splitting the file into jobs](#4-splitting-the-file-into-jobs)
5. [What the page shows](#5-what-the-page-shows)
6. [Drawing green-bar paper](#6-drawing-green-bar-paper)
7. [PRINT and TEAR OFF](#7-print-and-tear-off)
8. [Getting something to print](#8-getting-something-to-print)
9. [Limits and known quirks](#9-limits-and-known-quirks)

---

## 1. Where the printout comes from

On a real mainframe, MUSIC/SP's batch output went to an **IBM 1403** chain printer. Under Sim390, printer **00E** is a virtual 1403. Instead of paper, Sim390 **appends every printed line to a text file on the PC**, named in `sim390.cfg` (see [Sim390.cfg Explained](Sim390.cfg_Explained.md)). On this system the file is `C:\MUSIC_SP\printout.txt`.

Only **batch jobs with route SYSTEM** reach this printer. Ordinary `print` commands typed at a terminal go to MUSIC/SP's **Output Queue** instead, which you can see with the `OUTPUT` command (Dave Edwards' note `ccde:printing.sim390`). That's why `PRINTBAT` exists: it wraps your file in a small batch job with route SYSTEM and SUBMITs it. A deck from the card reader page is also a batch job, so its printout arrives here too.

---

## 2. What printout.txt looks like

It is plain text with Windows line endings (CR LF), one printed line per text line. A job looks like this:

```
/ID MUSJOB          $000000  010 500 000 R=SYSTEM C=1 F=      MON DEC 14, 2026 10:17
/COM ** Command: PRINTBAT K3MAIL.MENU
/FILE 1 N(K3MAIL.MENU)
   ... the job's printed lines ...
END OF JOB MUSJOB   USERID=$000000   AT 10H17M MON DEC 14, 2026 EXECUTE TIME 0.2 SERVICE UNITS
           3 CARDS READ       17 LINES PRINTED   0 CARDS PUNCHED 0 TAPE MOUNTS 0 DISK MOUNTS
```

There is **no formatting information** in the file: no form-feed characters, no page breaks and no carriage-control column. Sim390 has already acted on the printer control characters before writing the line. According to `ccde:printing.sim390`, blank and `0` controls are honoured, but `1` ("skip to a new page") is treated like `0`, a single blank line. So where a real 1403 would have started a new page, the file just has one empty line.

When Sim390 starts, it begins a fresh file with the header line `Sim390 printer output file.`

---

## 3. How the helper follows the file

The helper, `sim390panel.py`, watches `printout.txt` much like `tail -f` on Unix. Once a second it:

1. **Checks the file's size.** If it hasn't grown, there's nothing to do.
2. **Reads only the new bytes**, starting where it stopped last time.
3. **Splits them into lines.** If the last line is incomplete because Sim390 is still writing it, the helper holds that piece back until the rest arrives.
4. **Notices restarts.** If the file is now *smaller* than before, Sim390 has restarted and begun a new file. The helper clears its job list, and the page starts over too.

The helper **only ever reads** `printout.txt`. It never changes, truncates or locks it, so Sim390 can keep writing while the panel is running. If your file is somewhere else, start the helper with `--printout <path>`.

---

## 4. Splitting the file into jobs

The file is one long stream, but MUSIC/SP marks the start and end of every job, so the helper can cut it into pieces:

- A line starting with **`/ID `** starts a **new job**. The job name (MUSJOB) and userid ($000000) come from that line, and so does the date and time at its right-hand end.
- A line starting with **`END OF JOB`** marks the job as **done**. The summary line after it (cards read, lines printed) still belongs to the same job.
- Any other printed line after a finished job, without a new `/ID`, starts a job named **OUTPUT**.
- The `Sim390 printer output file.` header and the blank lines before the first job are skipped.

The helper keeps the **last 60 jobs** (up to 20,000 lines) in memory. A job whose `END OF JOB` hasn't arrived yet shows as **PRINTING** in the queue, and finished jobs show as **DONE**.

---

## 5. What the page shows

Open `http://<host>:8390/printer`, or press **PRINTER** at the top of the control panel. Once a second, the page asks the helper "any new lines since line *N*?" (`/api/printer?since=N`) and adds whatever comes back.

| Part | What it shows |
|---|---|
| **READY** lamp | The helper can find `printout.txt` |
| **PRINTING** lamp | New lines arrived in the last 3 seconds |
| **FILE CHECK** lamp (red) | The file can't be found. Check `--printout` |
| **JOBS / LINES / PAGES (EST.)** | Jobs kept, lines read since the helper started, and an estimate of pages at 66 lines each |
| File line, top right | The file's path and size |
| **Print queue** | Newest job first: number, name, user, time, lines, PRINTING or DONE, with PRINT and TEAR OFF buttons. Click a job to jump to it on the paper |
| **Paper** | All jobs as continuous fanfold paper |
| **Follow new output** | Keeps the paper scrolled to the newest line. Scrolling by hand, or clicking a job, turns it off |

---

## 6. Drawing green-bar paper

The paper is drawn entirely with web-page styling. There are no pictures:

- **132 columns.** The 1403's line width. The paper is exactly 132 Courier characters wide, plus margins for the tractor holes. Longer lines are cut at column 132, as on the real printer.
- **Green bars.** Real green-bar paper has bands half an inch deep. At 6 lines per inch that's 3 lines, so the page shades 3 lines pale green, leaves 3 white, and repeats.
- **Tractor holes.** A row of dark circles down each side, one every 3 lines (half an inch), like the pin-feed holes the printer's tractors pulled the paper by.
- **Pages and perforations.** Since the file has no page breaks (section 2), each job starts on a **fresh sheet**, and a dashed perforation is drawn every **66 lines**, matching 11-inch paper at 6 lines per inch. ***Inferred:*** a real 1403 would have broken pages where MUSIC/SP asked for them, so the perforations on screen won't always match where the original printout's pages fell.
- **Job tags.** A small "JOB *n* · NAME" label at the top right of each job's first sheet.

---

## 7. PRINT and TEAR OFF

Each job in the queue has two buttons:

- **TEAR OFF** downloads the job as a plain text file, named after the job and its date and time, for example `MUSJOB-MON-DEC-14-2026-10-17.txt`. The helper builds it from the lines it holds (`/api/printer/job/N.txt`).
- **PRINT** sends the job to a **real printer**. The page puts the job into a hidden frame laid out for **landscape** paper, in plain black on white with no green bars and a one-line header (job number, name, user, time). It then opens the browser's normal **Print** dialog. A full 132-column line fits across Letter paper. You can pick any printer, including "Microsoft Print to PDF". Printing uses the printers of **whichever PC is viewing the page**, not necessarily the Sim390 host.

Neither button changes `printout.txt` or MUSIC/SP.

---

## 8. Getting something to print

From a MUSIC/SP terminal:

```
printbat myfile
```

On UM1, `PRINTBAT` prints the file **exactly as written** (the `nocc` behaviour is the default). Add `cc` only for a file whose column 1 holds printer control characters:

```
printbat listing cc
```

The job appears on the printer page within a few seconds of the batch job finishing. You can also load a deck on the card reader page. Its printout lands here as its own job.

---

## 9. Limits and known quirks

- **No real page breaks** (section 2). Perforations are drawn every 66 lines, and each job starts a new sheet.
- **The helper's memory is short-term.** Only the last 60 jobs are kept. When the helper restarts, it reads `printout.txt` again from the top, so earlier jobs reappear as long as Sim390 hasn't started a new file.
- **Jobs are recognised by their text.** A printed line that happens to begin with `/ID ` or `END OF JOB` would split a job in the wrong place. In practice that's rare.
- **Lines longer than 132 characters** are cut on screen and in PRINT, but TEAR OFF keeps the full line.
- **The PAGES counter is an estimate** (lines ÷ 66, per job).

---

*MUSIC/SP is the work of McGill University. Sim390 and the MUSIC/SP demonstration release were made available by the late Dave Edwards. MUSIC/SP 6.2 UM1 is an independent, personal, non-commercial project, not affiliated with or endorsed by McGill University.*
