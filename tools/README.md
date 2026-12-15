# Probe scripts

These small scripts were used, one step at a time, to learn how Sim390 1.7's windows work from the outside: the Operator console, the Control window's menu command numbers, and the controls inside the IPL and Reader file dialogs. Their results are in [PROBE-FINDINGS.md](PROBE-FINDINGS.md) and are built into `sim390panel.py`.

You don't need them to run the panel. They are kept for anyone curious, or for checking a different Sim390 version. Each one only reads, asks for CPU > Display reports, or opens a dialog and presses **Cancel**; none of them sends Reset, IPL or Exit. Run them on the Sim390 PC with `python probeN.py`.
