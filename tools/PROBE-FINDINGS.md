# Sim390 probe findings (10 Dec 2026)

Host: `C:\MUSIC_SP\sim390_17.exe` (Sim390 1.7).

- **Operator console** is a standard Windows console (`ConsoleWindowClass`), buffer 120 x 9001.
  Another process can read it with `AttachConsole(pid)` + `ReadConsoleOutputCharacterW`. Works.
- **Control window** (`MainWC`) has a standard Win32 menu. Sending `WM_COMMAND` with an item's
  number runs it. Safe Display items: Counters 40011, Registers 40012, Memory... 40013 (opens a dialog),
  Debug info 40023, Subchannel table 40026, IUCV socket table 40027, Extra socket table 40028.
  **Never send:** Exit 40004, Start/Stop CPU 40005/40006, Reset 40007/40008, IPL 40009, Ext Int 40010.
- 3270 windows (`WCL3270`) and the Control window's body are custom-drawn: no readable text.
- Each Display report appends lines to the real console (Counters 10, Registers 15).

## Report formats (samples)
```
Counters (scnt.): instrs=34084461 instrs_hi32=0 virt2real=865489
  memacc=20672815 memacc0=2437 memaccst=4063586
  ifetch=3767864 multiply=26725 divide=46014 dividex=987 rmemacc=41403
  svc=9281 pgmint=754 tranpi=524 extint=724 ioint=1406
  iucvinstr=230 iucvextint=224 isoc.numsocent=3 iucvsend=220
  TN3270 server: isoc.numxent=1
  sschok=1367 updclock=2831787 stck=28600 chkforint=2803177
  waitsleep=2787127 ioinmove=3985 iooutmove=2729
  FBA: defextrd=46 defextwr=1013 locrd=1008 locwr=105
    locrdblks=14064 locwrblks=151 filrd=1019 filwr=105

PSW=070E0000 00FFFFFF mc.intcode=00000000 mc.ilc=2 mc.ia=00FFFFFF
mc.cc=0 mc.addrmode=0 mc.vaddr=00701000 Ext: Cmp=0 Tmr=0 Key=0
mc.pswkey=0 mc.progmask=0 mc.datmode=1 mc.mckmask=1
mc.iomask=1 mc.exmask=1 mc.wait=1 mc.prob=0 reqhead=0
R0= 00000000 R1= 0029E000 R2= 008009BC R3= FFFFFFFF   (R0-R15, CR0-CR15, FR0-FR6 follow)

Subchannel table: 13 entries (max: 48)
 si typ rdo ena val devn
  0  1   0   1   1  000F

IUCV socket table: 3 entries (max: 100)
  i maini appsoc# soctyp appnonblk oper
  1   0       0    1=TCP     0      0=none
         Local=0.0.0.0:621 Remote=?:0
```
Typo found: `remote3270filter alloq all` in sim390.cfg (ignored by Sim390).
