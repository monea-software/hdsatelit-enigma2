# WIN1112G: mouse REAL (SendInput: miscare + clic + rotita) in fereastra enigma2 a probei, adusa in fata. Nu trimite nimic daca fereastra din fata nu e a procesului
# cerut sau daca punctul cade in afara ei (ca sa nu atinga alte ferestre).
# Folosire: mouse_real.ps1 -Proces enigma2 -Actiuni "stanga 300 200;dreapta;mijloc;rotita 2;rotita -2;muta 500 300;tras 300 200 300 400" -Pauza 600
# Coordonatele sunt ale zonei client a ferestrei, in pixeli fizici. -Info scrie doar pozitia/marimea ferestrei si iese.
param([string]$Proces = "enigma2", [string]$Actiuni = "", [int]$Pauza = 600, [switch]$Info, [switch]$FaraFata, [switch]$Hibrid, [int]$Pid0 = 0)
Add-Type @"
using System; using System.Runtime.InteropServices;
public class MR {
 public delegate bool EnumProc(IntPtr h, IntPtr l);
 [DllImport("user32.dll")] public static extern bool SetProcessDPIAware();
 [DllImport("user32.dll")] public static extern bool EnumWindows(EnumProc p, IntPtr l);
 [DllImport("user32.dll")] public static extern uint GetWindowThreadProcessId(IntPtr h, out uint pid);
 [DllImport("user32.dll")] public static extern bool IsWindowVisible(IntPtr h);
 [DllImport("user32.dll")] public static extern bool ClientToScreen(IntPtr h, ref POINT p);
 [DllImport("user32.dll")] public static extern bool GetClientRect(IntPtr h, out RECT r);
 [DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr h);
 [DllImport("user32.dll")] public static extern bool ShowWindow(IntPtr h, int c);
 [DllImport("user32.dll")] public static extern bool SetWindowPos(IntPtr h, IntPtr a, int x, int y, int cx, int cy, uint f);
 [DllImport("user32.dll")] public static extern IntPtr GetForegroundWindow();
 [DllImport("user32.dll")] public static extern IntPtr WindowFromPoint(POINT p);
 [DllImport("user32.dll")] public static extern bool GetCursorPos(out POINT p);
 [DllImport("user32.dll")] public static extern bool SetCursorPos(int x, int y);
 [DllImport("user32.dll")] public static extern bool PostMessage(IntPtr h, uint m, IntPtr w, IntPtr l);
 [DllImport("user32.dll")] public static extern int GetSystemMetrics(int i);
 [DllImport("user32.dll")] public static extern uint SendInput(uint n, INPUT[] i, int size);
 [DllImport("user32.dll")] public static extern void keybd_event(byte v, byte s, uint f, UIntPtr e);
 [StructLayout(LayoutKind.Sequential)] public struct POINT { public int X, Y; }
 [StructLayout(LayoutKind.Sequential)] public struct RECT { public int L, T, R, B; }
 [StructLayout(LayoutKind.Sequential)] public struct MOUSEINPUT { public int dx, dy; public uint data, flags, time; public IntPtr extra; }
 [StructLayout(LayoutKind.Explicit)] public struct INPUT { [FieldOffset(0)] public uint type; [FieldOffset(8)] public MOUSEINPUT mi; }
 public static void Mouse(int dx, int dy, uint data, uint flags) {
  INPUT[] a = new INPUT[1]; a[0].type = 0; a[0].mi.dx = dx; a[0].mi.dy = dy; a[0].mi.data = data; a[0].mi.flags = flags;
  SendInput(1, a, Marshal.SizeOf(typeof(INPUT)));
 }
}
"@
[void][MR]::SetProcessDPIAware()
$p = if ($Pid0) { Get-Process -Id $Pid0 -ErrorAction SilentlyContinue } else { @(Get-Process $Proces -ErrorAction SilentlyContinue | Where-Object { $_.MainWindowHandle -ne 0 }) }
if (@($p).Count -gt 1) { throw 'Mai multe procese: da PID-ul probei prin -Pid0.' }
if (-not $p) { "fara proces/fereastra $Proces"; exit 1 }
$hwin = $p.MainWindowHandle; $pid0 = $p.Id
if (-not $FaraFata) { [void][MR]::ShowWindow($hwin, 9); [MR]::keybd_event(0x12,0,0,[UIntPtr]::Zero); [MR]::keybd_event(0x12,0,2,[UIntPtr]::Zero); [void][MR]::SetForegroundWindow($hwin); Start-Sleep -Milliseconds 400 }
$rc = New-Object MR+RECT; [void][MR]::GetClientRect($hwin, [ref]$rc)
$o = New-Object MR+POINT; [void][MR]::ClientToScreen($hwin, [ref]$o)
$W = $rc.R; $H = $rc.B
"fereastra: client $W x $H la ecran $($o.X),$($o.Y); in fata: $([MR]::GetForegroundWindow() -eq $hwin)"
if ($Info) { exit 0 }
$vx = [MR]::GetSystemMetrics(76); $vy = [MR]::GetSystemMetrics(77); $vw = [MR]::GetSystemMetrics(78); $vh = [MR]::GetSystemMetrics(79)
function LParam($x, $y) { [IntPtr](([int64]($y -band 0xFFFF) -shl 16) -bor ([int64]($x -band 0xFFFF))) }
function PuneH($x, $y) {
  if ($x -lt 0 -or $y -lt 0 -or $x -ge $W -or $y -ge $H) { throw "punct in afara ferestrei: $x,$y" }
  [void][MR]::SetCursorPos($o.X + $x, $o.Y + $y); [void][MR]::PostMessage($hwin, 0x200, [IntPtr]0, (LParam $x $y))
}
function ButonH($jos, $sus, $mask) { [void][MR]::PostMessage($hwin, $jos, [IntPtr]$mask, (LParam $px $py)); Start-Sleep -Milliseconds 60; [void][MR]::PostMessage($hwin, $sus, [IntPtr]0, (LParam $px $py)) }
function Pune($x, $y) {
  if ($Hibrid) { PuneH $x $y; return }
  if ($x -lt 0 -or $y -lt 0 -or $x -ge $W -or $y -ge $H) { throw "punct in afara ferestrei: $x,$y" }
  $sx = $o.X + $x; $sy = $o.Y + $y
  # numai daca fereastra aflata sub punct apartine procesului probei (nu o alta fereastra care o acopera)
  $pt = New-Object MR+POINT; $pt.X = $sx; $pt.Y = $sy; $q = 0
  [void][MR]::GetWindowThreadProcessId([MR]::WindowFromPoint($pt), [ref]$q)
  if ($q -ne $pid0) { throw "sub punctul $x,$y nu e fereastra enigma2 (pid $q): nu trimit nimic" }
  $nx = [int](($sx - $vx) * 65535 / ($vw - 1)); $ny = [int](($sy - $vy) * 65535 / ($vh - 1))
  [MR]::Mouse($nx, $ny, 0, 0x8001 -bor 0x4000)   # MOVE | ABSOLUTE | VIRTUALDESK
}
$px = [int]($W / 2); $py = [int]($H / 2)
foreach ($a in ($Actiuni -split ";")) {
  $t = $a.Trim() -split ' '
  switch ($t[0]) {
    'muta'    { $px = [int]$t[1]; $py = [int]$t[2]; Pune $px $py }
    'stanga'  { if ($t.Count -ge 3) { $px = [int]$t[1]; $py = [int]$t[2] }; Pune $px $py; Start-Sleep -Milliseconds 80; if ($Hibrid) { ButonH 0x201 0x202 1 } else { [MR]::Mouse(0,0,0,0x2); Start-Sleep -Milliseconds 60; [MR]::Mouse(0,0,0,0x4) } }
    'dreapta' { Pune $px $py; Start-Sleep -Milliseconds 80; if ($Hibrid) { ButonH 0x204 0x205 2 } else { [MR]::Mouse(0,0,0,0x8); Start-Sleep -Milliseconds 60; [MR]::Mouse(0,0,0,0x10) } }
    'mijloc'  { Pune $px $py; Start-Sleep -Milliseconds 80; if ($Hibrid) { ButonH 0x207 0x208 0x10 } else { [MR]::Mouse(0,0,0,0x20); Start-Sleep -Milliseconds 60; [MR]::Mouse(0,0,0,0x40) } }
    'rotita'  { Pune $px $py; Start-Sleep -Milliseconds 80; if ($Hibrid) { $d = [int]$t[1] * 120; [void][MR]::PostMessage($hwin, 0x20A, [IntPtr](([int64]($d -band 0xFFFF)) -shl 16), (LParam ($o.X + $px) ($o.Y + $py))) } else { [MR]::Mouse(0,0,[uint32]([int]$t[1] * 120), 0x800) } }
    'tras'    { Pune ([int]$t[1]) ([int]$t[2]); [MR]::Mouse(0,0,0,0x2)
                for ($i = 1; $i -le 8; $i++) { Start-Sleep -Milliseconds 40; Pune ([int]($t[1] + ($t[3]-$t[1])*$i/8)) ([int]($t[2] + ($t[4]-$t[2])*$i/8)) }
                [MR]::Mouse(0,0,0,0x4); $px = [int]$t[3]; $py = [int]$t[4] }
  }
  $c = New-Object MR+POINT; [void][MR]::GetCursorPos([ref]$c)
  "$($a.Trim()) -> cursor ecran $($c.X),$($c.Y) (client $($c.X-$o.X),$($c.Y-$o.Y))"
  Start-Sleep -Milliseconds $Pauza
}
