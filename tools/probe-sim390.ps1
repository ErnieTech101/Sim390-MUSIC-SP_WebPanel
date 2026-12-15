# probe-sim390.ps1 - look-only probe of Sim390's windows (Dec 2026)
# Run on the PC where Sim390 is running, in a normal PowerShell window:
#   powershell -ExecutionPolicy Bypass -File .\probe-sim390.ps1
# It clicks nothing and changes nothing. It writes probe-result.txt
# next to this script. Send that file back to Claude.

$out = Join-Path $PSScriptRoot 'probe-result.txt'
Start-Transcript -Path $out -Force | Out-Null

"Computer: $env:COMPUTERNAME   Date: $(Get-Date)"
$procs = Get-Process | Where-Object { $_.ProcessName -match 'sim390' }
if (-not $procs) { "No Sim390 process is running here."; Stop-Transcript | Out-Null; exit }
$procs | Select-Object ProcessName,Id,Path,CPU,WorkingSet64,StartTime | Format-List

Add-Type -AssemblyName UIAutomationClient,UIAutomationTypes
$AE = [System.Windows.Automation.AutomationElement]
$TW = [System.Windows.Automation.TreeWalker]::RawViewWalker

function Show-Element($el, $depth) {
    if ($depth -gt 6) { return }
    $c = $el.Current
    $pad = '  ' * $depth
    $pats = ($el.GetSupportedPatterns() | ForEach-Object { $_.ProgrammaticName -replace 'Identifiers.Pattern','' }) -join ','
    "$pad[$($c.ControlType.ProgrammaticName)] Name='$($c.Name)' Class='$($c.ClassName)' Id='$($c.AutomationId)' hwnd=$($c.NativeWindowHandle) Patterns=$pats"
    $txt = $null
    try { $txt = $el.GetCurrentPattern([System.Windows.Automation.ValuePattern]::Pattern).Current.Value } catch {}
    if (-not $txt) { try { $txt = $el.GetCurrentPattern([System.Windows.Automation.TextPattern]::Pattern).DocumentRange.GetText(2000) } catch {} }
    if ($txt) { "$pad   TEXT: " + ($txt.Substring(0, [Math]::Min(600, $txt.Length)) -replace "`r?`n", ' | ') }
    $ch = $TW.GetFirstChild($el)
    while ($ch) { Show-Element $ch ($depth + 1); $ch = $TW.GetNextSibling($ch) }
}

"`n===== UI Automation view ====="
foreach ($p in $procs) {
    $cond = New-Object System.Windows.Automation.PropertyCondition($AE::ProcessIdProperty, $p.Id)
    $wins = $AE::RootElement.FindAll([System.Windows.Automation.TreeScope]::Children, $cond)
    foreach ($w in $wins) { "`n--- Window ---"; Show-Element $w 0 }
}

"`n===== Win32 view (WM_GETTEXT) ====="
Add-Type @"
using System; using System.Text; using System.Collections.Generic;
using System.Runtime.InteropServices;
public static class W32 {
  public delegate bool EnumProc(IntPtr h, IntPtr l);
  [DllImport("user32.dll")] public static extern bool EnumWindows(EnumProc f, IntPtr l);
  [DllImport("user32.dll")] public static extern bool EnumChildWindows(IntPtr p, EnumProc f, IntPtr l);
  [DllImport("user32.dll")] public static extern uint GetWindowThreadProcessId(IntPtr h, out uint pid);
  [DllImport("user32.dll", CharSet=CharSet.Auto)] public static extern int GetClassName(IntPtr h, StringBuilder s, int n);
  [DllImport("user32.dll", CharSet=CharSet.Auto)] public static extern IntPtr SendMessage(IntPtr h, uint m, IntPtr w, StringBuilder l);
  [DllImport("user32.dll")] public static extern IntPtr SendMessage(IntPtr h, uint m, IntPtr w, IntPtr l);
  public static List<string> Dump(uint pid) {
    var r = new List<string>();
    EnumWindows((h, l) => {
      uint p; GetWindowThreadProcessId(h, out p);
      if (p == pid) { r.Add(Info(h, "TOP ")); EnumChildWindows(h, (c, l2) => { r.Add(Info(c, "   child ")); return true; }, IntPtr.Zero); }
      return true; }, IntPtr.Zero);
    return r;
  }
  static string Info(IntPtr h, string tag) {
    var cls = new StringBuilder(256); GetClassName(h, cls, 256);
    int len = (int)SendMessage(h, 0x000E, IntPtr.Zero, IntPtr.Zero);   // WM_GETTEXTLENGTH
    var sb = new StringBuilder(Math.Min(len, 100000) + 1);
    SendMessage(h, 0x000D, (IntPtr)sb.Capacity, sb);                    // WM_GETTEXT
    string t = sb.ToString().Replace("\r\n", " | ").Replace("\n", " | ");
    if (t.Length > 600) t = t.Substring(0, 600) + "...";
    return tag + "hwnd=" + h + " class=" + cls + " textlen=" + len + " text='" + t + "'";
  }
}
"@
foreach ($p in $procs) { [W32]::Dump([uint32]$p.Id) }

Stop-Transcript | Out-Null
"Done. Results are in $out"
