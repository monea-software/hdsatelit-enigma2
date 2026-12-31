# WIN1112A: captura ferestrei unui proces (si cand e in afara ecranului/minimizata) cu PrintWindow. Folosire: captura_fereastra.ps1 -Proces enigma2 -Iesire C:\cale\captura.png
param([string]$Proces = "enigma2", [string]$Iesire = "captura.png")
Add-Type -AssemblyName System.Drawing
Add-Type @"
using System; using System.Runtime.InteropServices; using System.Collections.Generic; using System.Text;
public class Pw {
 public delegate bool EnumProc(IntPtr h, IntPtr l);
 [DllImport("user32.dll")] public static extern bool EnumWindows(EnumProc p, IntPtr l);
 [DllImport("user32.dll")] public static extern uint GetWindowThreadProcessId(IntPtr h, out uint pid);
 [DllImport("user32.dll")] public static extern bool IsWindowVisible(IntPtr h);
 [DllImport("user32.dll")] public static extern int GetWindowText(IntPtr h, StringBuilder s, int n);
 [DllImport("user32.dll")] public static extern bool PrintWindow(IntPtr h, IntPtr dc, uint f);
 [DllImport("user32.dll")] public static extern bool GetWindowRect(IntPtr h, out RECT r);
 public struct RECT { public int L, T, R, B; }
 public static List<IntPtr> Of(uint pid) { var l = new List<IntPtr>(); EnumWindows((h, x) => { uint p; GetWindowThreadProcessId(h, out p); if (p == pid && IsWindowVisible(h)) l.Add(h); return true; }, IntPtr.Zero); return l; }
}
"@
$proc = Get-Process $Proces -ErrorAction SilentlyContinue | Select-Object -First 1
if (-not $proc) { Write-Output "fara proces"; exit 1 }
$best = $null; $bw = 0
foreach ($h in [Pw]::Of([uint32]$proc.Id)) {
  $r = New-Object Pw+RECT; [Pw]::GetWindowRect($h, [ref]$r) | Out-Null
  $a = ($r.R - $r.L) * ($r.B - $r.T); $sb = New-Object System.Text.StringBuilder 256; [Pw]::GetWindowText($h, $sb, 256) | Out-Null
  Write-Output ("fereastra {0} '{1}' {2}x{3} la {4},{5}" -f $h, $sb, ($r.R-$r.L), ($r.B-$r.T), $r.L, $r.T)
  if ($a -gt $bw) { $bw = $a; $best = $h }
}
if (-not $best) { Write-Output "fara fereastra"; exit 1 }
$r = New-Object Pw+RECT; [Pw]::GetWindowRect($best, [ref]$r) | Out-Null
$w = $r.R - $r.L; $hh = $r.B - $r.T
$bmp = New-Object System.Drawing.Bitmap $w, $hh
$g = [System.Drawing.Graphics]::FromImage($bmp); $dc = $g.GetHdc()
[Pw]::PrintWindow($best, $dc, 2) | Out-Null
$g.ReleaseHdc($dc); $bmp.Save($Iesire, [System.Drawing.Imaging.ImageFormat]::Png)
Write-Output "ok ${w}x${hh}"
