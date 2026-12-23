# WIN1112F: parcurge expertul Inno Setup al instalatorului (TWizardForm) apasand butonul de continuare (BM_CLICK) si face capturi ale ferestrei la fiecare pas.
# Folosire: instalator_pasi.ps1 -Dosar D:\...\capturi [-Max 12] [-PauzaInstalare 20]   (instalatorul pornit deja, vizibil; se opreste cand pagina de instalare ruleaza ca sa o fotografieze de mai multe ori)
param([string]$Dosar, [int]$Max = 14, [int]$Prag = 3, [int]$Pid0 = 0)   # WIN1112G: -Pid0 = procesul instalatorului PROBEI (nu atinge niciodata expertul altui instalator pornit pe ecran)
Add-Type -AssemblyName System.Drawing
Add-Type -MemberDefinition '[DllImport("user32.dll")] public static extern bool SetProcessDPIAware();' -Name Dp -Namespace W
[void][W.Dp]::SetProcessDPIAware()
Add-Type @"
using System; using System.Runtime.InteropServices; using System.Text; using System.Collections.Generic;
public class Iw {
 public delegate bool EP(IntPtr h, IntPtr l);
 [DllImport("user32.dll")] public static extern bool EnumWindows(EP p, IntPtr l);
 [DllImport("user32.dll")] public static extern bool EnumChildWindows(IntPtr h, EP p, IntPtr l);
 [DllImport("user32.dll", CharSet=CharSet.Unicode)] public static extern int GetClassName(IntPtr h, StringBuilder s, int n);
 [DllImport("user32.dll", CharSet=CharSet.Unicode)] public static extern int GetWindowText(IntPtr h, StringBuilder s, int n);
 [DllImport("user32.dll")] public static extern bool IsWindowVisible(IntPtr h);
 [DllImport("user32.dll")] public static extern bool IsWindowEnabled(IntPtr h);
 [DllImport("user32.dll")] public static extern IntPtr SendMessage(IntPtr h, uint m, IntPtr w, IntPtr l);
 [DllImport("user32.dll")] public static extern bool PostMessage(IntPtr h, uint m, IntPtr w, IntPtr l);
 [DllImport("user32.dll")] public static extern bool GetWindowRect(IntPtr h, out RECT r);
 [DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr h);
 [DllImport("user32.dll")] public static extern bool PrintWindow(IntPtr h, IntPtr dc, uint f);
 public struct RECT { public int L, T, R, B; }
 public static string Cls(IntPtr h) { var s = new StringBuilder(256); GetClassName(h, s, 256); return s.ToString(); }
 public static string Txt(IntPtr h) { var s = new StringBuilder(512); GetWindowText(h, s, 512); return s.ToString(); }
 [DllImport("user32.dll")] public static extern uint GetWindowThreadProcessId(IntPtr h, out uint pid);
 public static uint PidFiltru = 0;
 public static IntPtr Wizard() { IntPtr r = IntPtr.Zero; EnumWindows((h, l) => { if (IsWindowVisible(h) && Cls(h) == "TWizardForm") { uint q; GetWindowThreadProcessId(h, out q); if (PidFiltru != 0 && q != PidFiltru) return true; r = h; return false; } return true; }, IntPtr.Zero); return r; }
 public static List<IntPtr> Butoane(IntPtr w) { var l = new List<IntPtr>(); EnumChildWindows(w, (h, x) => { if (Cls(h) == "TNewButton" || Cls(h) == "TButton" || Cls(h) == "TNewRadioButton" || Cls(h) == "TNewCheckListBox") l.Add(h); return true; }, IntPtr.Zero); return l; }
}
"@
[Iw]::PidFiltru = [uint32]$Pid0
New-Item -ItemType Directory -Force $Dosar | Out-Null
function Captura($h, $nume) {
  $r = New-Object Iw+RECT; [void][Iw]::GetWindowRect($h, [ref]$r)
  $w = $r.R - $r.L; $hh = $r.B - $r.T
  $bmp = New-Object System.Drawing.Bitmap $w, $hh; $g = [System.Drawing.Graphics]::FromImage($bmp)
  $dc = $g.GetHdc(); [void][Iw]::PrintWindow($h, $dc, 2); $g.ReleaseHdc($dc); $g.Dispose()   # PrintWindow: nu depinde de ferestrele care o acopera (ex. cererea Windows Firewall)
  $bmp.Save((Join-Path $Dosar "$nume.png")); $bmp.Dispose()
}
$t0 = Get-Date
while (-not ($w = [Iw]::Wizard()) -and ((Get-Date) - $t0).TotalSeconds -lt 30) { Start-Sleep -Milliseconds 300 }
if (-not $w) { "fara expert (TWizardForm) in 30 s"; exit 1 }
"expert la " + ((Get-Date) - $t0).TotalSeconds + " s"
for ($i = 1; $i -le $Max; $i++) {
  Start-Sleep -Milliseconds 1500
  $w = [Iw]::Wizard(); if (-not $w) { "expertul s-a inchis la pasul $i"; break }
  Captura $w ("pas{0:D2}" -f $i)
  $b = [Iw]::Butoane($w) | ? { [Iw]::IsWindowVisible($_) -and [Iw]::IsWindowEnabled($_) } | % { [pscustomobject]@{H=$_; T=[Iw]::Txt($_)} }
  "pas $i butoane: " + (($b | % { $_.T }) -join " | ")
  $acc = $b | ? { $_.T -match '(?i)accept|acord|agree' -and $_.T -notmatch '(?i)nu |not|do not' } | Select-Object -First 1
  if ($acc) { [void][Iw]::PostMessage($acc.H, 0xF5, [IntPtr]::Zero, [IntPtr]::Zero); Start-Sleep -Milliseconds 500; $b = [Iw]::Butoane($w) | ? { [Iw]::IsWindowVisible($_) -and [Iw]::IsWindowEnabled($_) } | % { [pscustomobject]@{H=$_; T=[Iw]::Txt($_)} } }
  $next = $b | ? { $_.T -match '(?i)^&?(next|install|finish|continu|instal|termin|urm)' -and [Iw]::Cls($_.H) -notmatch 'Radio' } | Select-Object -First 1
  if (-not $next) { Start-Sleep -Seconds 3; continue }
  [void][Iw]::PostMessage($next.H, 0xF5, [IntPtr]::Zero, [IntPtr]::Zero)  # BM_CLICK
  if ($next.T -match '(?i)Install|Instal') {
    for ($k = 1; $k -le 40; $k++) { Start-Sleep -Seconds 3; $w = [Iw]::Wizard(); if (-not $w) { break }; if ($k % 2 -eq 1) { Captura $w ("instalare{0:D2}" -f $k) } }
  }
}
