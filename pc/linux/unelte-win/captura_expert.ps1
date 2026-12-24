# WIN1112H: capteaza expertul (TWizardForm) sau o alta fereastra a UNUI instalator (dupa PID) cu PrintWindow si, optional, apasa un buton dupa text.
# Folosire: captura_expert.ps1 -Pid0 N -Iesire C:\cale\x.png [-Clasa TWizardForm|TSetupForm] [-Apasa "text buton"] [-Asteapta 20]
param([int]$Pid0, [string]$Iesire, [string]$Clasa = "TWizardForm", [string]$Apasa = "", [int]$Asteapta = 30, [switch]$Penultimul, [switch]$Licenta)
Add-Type -AssemblyName System.Drawing
Add-Type -MemberDefinition '[DllImport("user32.dll")] public static extern bool SetProcessDPIAware();' -Name Dp -Namespace W
[void][W.Dp]::SetProcessDPIAware()
Add-Type @"
using System; using System.Runtime.InteropServices; using System.Text; using System.Collections.Generic;
public class Ce {
 public delegate bool EP(IntPtr h, IntPtr l);
 [DllImport("user32.dll")] public static extern bool EnumWindows(EP p, IntPtr l);
 [DllImport("user32.dll")] public static extern bool EnumChildWindows(IntPtr h, EP p, IntPtr l);
 [DllImport("user32.dll", CharSet=CharSet.Unicode)] public static extern int GetClassName(IntPtr h, StringBuilder s, int n);
 [DllImport("user32.dll", CharSet=CharSet.Unicode)] public static extern int GetWindowText(IntPtr h, StringBuilder s, int n);
 [DllImport("user32.dll")] public static extern bool IsWindowVisible(IntPtr h);
 [DllImport("user32.dll")] public static extern bool PostMessage(IntPtr h, uint m, IntPtr w, IntPtr l);
 [DllImport("user32.dll")] public static extern bool GetWindowRect(IntPtr h, out RECT r);
 [DllImport("user32.dll")] public static extern bool PrintWindow(IntPtr h, IntPtr dc, uint f);
 [DllImport("user32.dll")] public static extern uint GetWindowThreadProcessId(IntPtr h, out uint pid);
 public struct RECT { public int L, T, R, B; }
 public static string Cls(IntPtr h) { var s = new StringBuilder(256); GetClassName(h, s, 256); return s.ToString(); }
 public static string Txt(IntPtr h) { var s = new StringBuilder(512); GetWindowText(h, s, 512); return s.ToString(); }
 public static IntPtr Gaseste(uint pid, string cls) { IntPtr r = IntPtr.Zero; EnumWindows((h, l) => { uint q; GetWindowThreadProcessId(h, out q); if (IsWindowVisible(h) && Cls(h) == cls && (pid == 0 || q == pid)) { r = h; return false; } return true; }, IntPtr.Zero); return r; }
 public static IntPtr Buton(IntPtr w, string t) { IntPtr r = IntPtr.Zero; EnumChildWindows(w, (h, x) => { if (r == IntPtr.Zero && IsWindowVisible(h) && Txt(h).Replace("&","").StartsWith(t)) { r = h; return false; } return true; }, IntPtr.Zero); return r; }
 public static IntPtr Penultimul(IntPtr w) { var l = new List<IntPtr>(); EnumChildWindows(w, (h, x) => { if (IsWindowVisible(h) && Cls(h) == "TNewButton") l.Add(h); return true; }, IntPtr.Zero); return l.Count >= 2 ? l[l.Count - 2] : IntPtr.Zero; }
 public static IntPtr Primul(IntPtr w) { var l = new List<IntPtr>(); EnumChildWindows(w, (h, x) => { if (IsWindowVisible(h) && Cls(h) == "TNewButton") l.Add(h); return true; }, IntPtr.Zero); return l.Count > 0 ? l[0] : IntPtr.Zero; }
 public static string Toate(IntPtr w) { var sb = new StringBuilder(); EnumChildWindows(w, (h, x) => { if (IsWindowVisible(h)) sb.Append(Cls(h) + "=" + Txt(h) + " | "); return true; }, IntPtr.Zero); return sb.ToString(); }
}
"@
$t0 = Get-Date
while (-not ($w = [Ce]::Gaseste([uint32]$Pid0, $Clasa)) -and ((Get-Date) - $t0).TotalSeconds -lt $Asteapta) { Start-Sleep -Milliseconds 300 }
if (-not $w) { "fara fereastra $Clasa"; exit 1 }
if ($Licenta) { $b = [Ce]::Primul($w); if ($b -ne [IntPtr]::Zero) { [void][Ce]::PostMessage($b, 0xF5, [IntPtr]::Zero, [IntPtr]::Zero); Start-Sleep -Seconds 2; $w2 = [Ce]::Gaseste([uint32]$Pid0, "TSetupForm"); if ($w2 -ne [IntPtr]::Zero) { $w = $w2 } } }
if ($Penultimul) { $b = [Ce]::Penultimul($w); if ($b -ne [IntPtr]::Zero) { [void][Ce]::PostMessage($b, 0xF5, [IntPtr]::Zero, [IntPtr]::Zero); Start-Sleep -Seconds 4 } }
if ($Apasa) { $b = [Ce]::Buton($w, $Apasa); if ($b -eq [IntPtr]::Zero) { "fara buton '$Apasa'; sunt: " + [Ce]::Toate($w); exit 2 }; [void][Ce]::PostMessage($b, 0xF5, [IntPtr]::Zero, [IntPtr]::Zero); Start-Sleep -Seconds 2; $w2 = [Ce]::Gaseste([uint32]$Pid0, "TSetupForm"); if ($w2 -ne [IntPtr]::Zero -and $Clasa -eq "TWizardForm") { $w = $w2 } }
Start-Sleep -Milliseconds 800
$r = New-Object Ce+RECT; [void][Ce]::GetWindowRect($w, [ref]$r)
$bmp = New-Object System.Drawing.Bitmap ($r.R - $r.L), ($r.B - $r.T); $g = [System.Drawing.Graphics]::FromImage($bmp)
$dc = $g.GetHdc(); [void][Ce]::PrintWindow($w, $dc, 2); $g.ReleaseHdc($dc); $g.Dispose()
$bmp.Save($Iesire); $bmp.Dispose()
"ok " + ($r.R - $r.L) + "x" + ($r.B - $r.T) + " | " + [Ce]::Toate([Ce]::Gaseste([uint32]$Pid0, $Clasa))
