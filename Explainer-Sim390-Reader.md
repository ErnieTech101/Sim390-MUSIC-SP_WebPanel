# Explainer: The Sim390 Card Reader Page

The **Sim390 Card Reader** page brings back the punched-card deck. You type a deck, or drop a text file in, flip through it card by card as real IBM punched cards, and press **LOAD READER**. The page checks the deck first, then MUSIC/SP reads the deck as a **batch job** and runs it, and its output appears on the printer page.

This guide explains how a deck travels from the page into MUSIC/SP, how a punched card encodes characters, what a MUSIC/SP job deck needs, and what we learned getting it to work. It is the third of the panel explainers, after [How the Control Panel "Hooks" into Sim390](Explainer-Sim390-Control-Panel.md) and [The Sim390 Line Printer Page](Explainer-Sim390-Printer-Page.md). It describes web panel **v1.7**, which added the deck check, the Card Punch page and the Operator's Guide.

<p align="center">
  <img src="images/sim390-card-reader.png" alt="Line drawing. Top: five boxes joined by arrows showing a deck's journey: 1 the reader page, where you type or drop a deck, one line per card, and press Load Reader; 2 the card-decks folder, where the helper saves the deck as a text file of up to 80 columns; 3 Sim390's Reader file dialog, filled in with device 00C, Text, close previous, then OK; 4 the Sim390 reader, which prints Reader file opened for device num 00C as the cards feed in; 5 MUSIC/SP batch, which shows M306 /ID CARDTST, runs the job at /END and sends output to the printer. Below: a large punched card with rows 12, 11 and 0 to 9, showing the punches for /ID CARDTST, with notes that rows 12, 11 and 0 are zone rows, 1 to 9 are digit rows, A is 12 plus 1, J is 11 plus 1, S is 0 plus 2, slash is 0 plus 1, a digit is one punch, a blank is no punch, and a card has 80 columns and 12 rows. A note at the bottom gives the job deck layout and warns that without /END MUSIC/SP keeps waiting for more cards." width="900">
</p>

---

## Contents

1. [Cards, readers and batch jobs](#1-cards-readers-and-batch-jobs)
2. [A deck's journey](#2-a-decks-journey)
3. [How a punched card holds a character](#3-how-a-punched-card-holds-a-character)
4. [What the page shows](#4-what-the-page-shows)
5. [The deck library and editor](#5-the-deck-library-and-editor)
6. [Writing a MUSIC/SP job deck](#6-writing-a-musicsp-job-deck)
7. [Setting the batch password](#7-setting-the-batch-password)
8. [The deck check](#8-the-deck-check)
9. [Punching decks on the Card Punch page](#9-punching-decks-on-the-card-punch-page)
10. [What we learned getting it working](#10-what-we-learned-getting-it-working)
11. [Limits and safety](#11-limits-and-safety)

---

## 1. Cards, readers and batch jobs

Before terminals were common, programs and data were **punched onto cards**, one 80-column card per line, and fed through a **card reader** in a stack called a *deck*. A mistake meant re-punching that card and throwing the old one away. Programmers punched **sequence numbers in columns 73–80**, so a dropped deck could be put back in order on a card sorter.

MUSIC/SP still supports this. According to the *Administrator's Reference* (Chapter 3, *Batch Processing*), the operator "can read card jobs by placing the cards in the card reader and then readying the unit". MUSIC/SP reads each job into its batch spool and runs it, one job at a time.

Under Sim390, reader **00C** is a virtual card reader. Instead of cards, it reads a **text file on the PC**, one line per card.

---

## 2. A deck's journey

When you press **LOAD READER** (see Figure 1):

1. **The page checks the deck.** If it finds a mistake that would stop the job, it shows the **DECK CHECK** box and waits for you (section 8). A clean deck goes straight on.
2. **The page saves the deck.** The helper writes it to the `card-decks` folder beside `sim390panel.py` as a text file with Windows line endings. It refuses any card longer than 80 columns.
3. **The helper loads the reader.** It opens Sim390's **File > Reader file…** dialog and fills it in: device **00C**, the deck's full path, file type **Text**, and "Close previous reader file … before opening new one" ticked. Then it presses OK. This uses the same check-then-OK method as the other dialogs (see the control panel explainer, section 4).
4. **Sim390 opens the file.** The console shows `Reader file opened for device num 00C`, and the panel adds `[panel] Card reader 00C loaded: …`.
5. **MUSIC/SP reads the cards.** For each job it prints `M306 /ID …`, which the manual describes as a "compressed listing of the /ID read from batch reader". No IPL or operator command is needed. MUSIC/SP notices the reader is ready by itself.
6. **The job runs** once its `/END` card has been read. Its printout goes to printer 00E and appears on the printer page.

---

## 3. How a punched card holds a character

An IBM card has **80 columns** and **12 rows**. From top to bottom the rows are **12, 11, 0, 1, 2 … 9**. Each column holds one character, made by punching one or more holes in that column. The page uses the **IBM 029 keypunch** code for EBCDIC:

| Character | Holes punched | Rule |
|---|---|---|
| `0`–`9` | that row only | Digits: one punch |
| `A`–`I` | 12 + 1 to 9 | Zone 12 plus a digit |
| `J`–`R` | 11 + 1 to 9 | Zone 11 plus a digit |
| `S`–`Z` | 0 + 2 to 9 | Zone 0 plus a digit |
| blank | none | |
| `&` `-` `/` | 12 / 11 / 0+1 | |
| `.` `(` `+` `$` `*` `)` `,` `%` `=` `'` … | a zone, 8, and a digit (for example `.` = 12-8-3, `$` = 11-8-3) | Special characters |
| `a`–`z` | 12-0, 12-11 or 11-0 plus a digit | EBCDIC lower case (a keypunch couldn't type these, but the code exists) |

Rows 12, 11 and 0 are the **zone** rows and 1–9 the **digit** rows. That's why the letters fall into three groups of nine. Like a real keypunch, the page also prints the characters along the top edge of the card, the *interpretation*.

***Inferred:*** a character with no 029 code is shown with a placeholder group of punches. Those characters are rare in MUSIC/SP decks.

---

## 4. What the page shows

Open `http://<host>:8390/reader`, or press **READER** on the control panel, the printer page or the punch page. Buttons along the top of the reader page open the **PUNCH**, **PRINTER** and **CONTROL PANEL** pages in their own tabs. **GUIDE** opens the Operator's Guide at its Card Reader chapter, in a new tab.

| Part | What it shows |
|---|---|
| **READY** lamp | The helper is answering |
| **DECK LOADED** lamp | A deck has been put in reader 00C since the helper started |
| **READER CHECK** lamp (red) | The last load failed. The reason is shown under the editor |
| **In the hopper** | The deck last loaded and when |
| **Deck library** | Every deck in `card-decks`, with its number of cards and last change. The loaded one is tagged **IN READER** |
| **The card** | The selected card drawn as a punched card, with **\|< < > >\|** to flip through the deck |
| **Deck editor** | The deck as text, with an 80-column ruler, card numbers, and a red line at column 80 |
| **DECK CHECK** box | Appears only when LOAD READER finds a problem in the deck (section 8) |

Clicking or moving the cursor in the editor shows that line as a card, so you can see the holes for whatever you're typing.

---

## 5. The deck library and editor

- **New deck** clears the editor. Type a name (letters, digits, `_` `.` `-`, up to 40 characters) and the cards.
- **Save deck** stores it in `card-decks` as `NAME.txt`.
- **LOAD READER** checks, saves and then loads the deck (section 2).
- **Drop a file:** drag a `.txt` file from Windows onto the editor to turn it into a deck, then Save.
- Decks are ordinary text files, so you can also copy them into `card-decks` by hand. The library refreshes every few seconds.
- A deck can hold up to 5,000 cards. A card longer than 80 columns is flagged in red and can't be saved.

If `card-decks` is empty, the helper creates a sample deck, **HELLO.CARDTEST**, a tiny REXX job. Its password card says `/PASSWORD=xxxxxxxx`, so put your own batch password in before loading it. The deck check reminds you if you forget.

Decks punched on the Card Punch page arrive in the same library (section 9).

---

## 6. Writing a MUSIC/SP job deck

The *User's Reference Guide* (Chapter 3, *Using Batch*) says every batch job starts with **`/ID`** and ends with **`/END`**:

```
/ID CARDTST         $000000  010 500 000
/PASSWORD=MYBATCHPW
/INC REXX
say 'Hello from the Sim390 card reader!'
say 'Today is' date() 'and the time is' time()
/END
```

**The `/ID` card is in fixed columns:**

| Columns | Contents |
|---|---|
| 1–3 | `/ID` |
| 5–12 | Job name (optional, up to 8 characters) |
| 21 | The userid, followed by a blank or comma |
| 30 on | Time, pages and cards limits, 3 digits each with leading zeros, separated by blanks or commas. `010` is 10 × 60 service units, `999` pages or cards means unlimited, and `MAX` is allowed for time |

The editor's ruler makes the columns easy to line up.

**The other cards:**

- **`/PASSWORD=xxxxxxxx`**: the userid's **batch** password (section 7). It can go anywhere between `/ID` and `/END`.
- **The job itself**, for example `/INC REXX` followed by a REXX program, or `/INC *COM:UTIL` with utility control cards.
- **`/END`**: the last card. MUSIC/SP doesn't run the job until it reads this card (section 10).

Optional cards from the same chapter include `/PAUSE text`, a message the operator must answer before the job runs, and `/ETC text`, a note printed after the `/ID` line on the output.

---

## 7. Setting the batch password

Card jobs need the userid's **batch password**. Jobs you SUBMIT from a signed-on terminal, such as `PRINTBAT`'s, don't. The batch password is set with **CODUPD** (*Administrator's Reference*, Chapter 17). $000 has the VIP privilege, so turn VIP on first:

```
/vip on
codupd change $000 batchpw(newpw)
```

CODUPD converts what you type to **upper case**, so the password is stored as `NEWPW`. Type it the same way on the card: `/PASSWORD=NEWPW`. A lower-case password on the card gives "incorrect password". The batch password is separate from the sign-on password, and `codupd get $000` shows when it was last changed, though not the password itself.

---

## 8. The deck check

Every mistake in section 10 cost us a run before we found it. The deck check catches them before the deck reaches Sim390. When you press **LOAD READER**, the page reads the deck and looks for:

| Check | Why it matters |
|---|---|
| The first card (after any leading `/END` cards) isn't `/ID` | MUSIC/SP needs `/ID` to start a job |
| `/ID` isn't in capitals, followed by a space | The control card isn't recognised |
| Nothing in columns 5–12 | No job name. This one is only a **NOTE**, because the job name is optional |
| No userid starting in column 21, or column 20 isn't blank | The userid is read from fixed columns |
| No `/PASSWORD=` card between this `/ID` and the next | Card jobs need the batch password (section 7) |
| `/PASSWORD=` not in capitals, or with nothing after it | The card isn't read as a password card |
| The password is still `xxxxxxxx` | The sample deck's placeholder |
| The password has small letters | Batch passwords are stored in capitals, so it would be refused |
| The last card isn't `/END` | MUSIC/SP waits forever for more cards |
| A card is longer than 80 columns | A card holds 80 |

A deck with several jobs is checked job by job. If anything turns up, the **DECK CHECK** box lists each problem with its card number, under a red lamp:

- **Click a line** to close the box and jump to that card in the editor, with the card selected.
- **FIX IT** jumps to the first problem.
- **LOAD ANYWAY** sends the deck as it is, for the times you know better than the check.
- **Esc** closes the box without loading.

The check runs in the browser, before anything is saved or sent, so a deck that fails it never reaches Sim390 unless you choose LOAD ANYWAY.

---

## 9. Punching decks on the Card Punch page

The **Card Punch** page (`http://<host>:8390/punch`, or **PUNCH** on the reader page) is an 029-style keypunch for making decks one card at a time, the way they were made before terminals. You type and each key punches a column. **REL** (Enter) sends the card to the stacker, and a program drum sets tab stops at columns 5, 21 and 30 to line up `/ID` cards.

When the stack is done, name it and press **SEND TO READER**. The punch page saves it through the same route as the reader's Save deck, so it appears in the deck library on the reader page. From there it gets the same deck check and LOAD READER as any other deck. **OPEN DECK…** on the punch page works the other way, taking a library deck into the stacker to add cards.

Sim390 1.7 has no working punch device (00D is marked `invalid` in `sim390.cfg`), so the punch page makes decks *for* the reader. It doesn't receive punched output from MUSIC/SP.

---

## 10. What we learned getting it working

The first tests showed `M306 /ID CARDTST` on the console, but nothing printed and `batch` answered `M315 NO BATCH JOB ACTIVE`. In order, we found:

1. **The `/ID` card was read.** M306 proved the reader, the dialog and MUSIC/SP's batch reader all worked.
2. **No `/END` card, so the job never ran.** MUSIC/SP was still waiting for more cards. Closing the reader file in Sim390 didn't count as end of deck. Adding a second `/ID` card behind it didn't help either, though that test was also missing the password, so it proves less.
3. **No `/PASSWORD` card.** Card jobs need the batch password.
4. **The password's case.** CODUPD stores it in capitals, so the card must use capitals too.

With `/END`, `/PASSWORD` in capitals and the right `/ID` columns, the job ran and printed. Those lessons became the deck check (section 8).

---

## 11. Limits and safety

- **Loading is a real action.** A deck runs as the userid on its `/ID` card, with that userid's privileges, once its batch password checks out. Keep your decks and your batch password to yourself.
- **`--no-input`** on the helper turns off LOAD READER, along with operator command entry.
- **The DECK LOADED lamp** means the helper gave Sim390 the deck. It doesn't mean MUSIC/SP has run it. Watch the console for `M306` and the printer page for the output.
- **No card counter.** Sim390 doesn't report how many cards it has read, so the page can't show progress through a deck.
- **The deck check isn't MUSIC/SP.** It knows the common mistakes, not every rule. A deck that passes can still fail, for example with the wrong password, so the console and the printer page have the final word.
- **The card punch (00D)** isn't supported by Sim390 1.7. The Card Punch page makes input decks; it doesn't receive output.

---

*MUSIC/SP is the work of McGill University. Sim390 and the MUSIC/SP demonstration release were made available by the late Dave Edwards. MUSIC/SP 6.2 UM1 is an independent, personal, non-commercial project, not affiliated with or endorsed by McGill University.*
