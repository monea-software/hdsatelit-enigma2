# WIN1112F: trimite mouse unei ferestre (si cand e in afara ecranului) prin PostMessage, ca SDL sa il vada ca pe unul real.
# Folosire: mouse_fereastra.ps1 -Proces enigma2 -Actiuni "muta 300 200;stanga 300 200;dublu;dreapta;mijloc;rotita 1;rotita -1;tras 300 200 300 400" (separate cu ;)
# (coordonatele sunt ale zonei client a ferestrei, in pixeli ai ferestrei; rotita +1 = in sus). Pauza intre actiuni: -Pauza ms.
param([string]$Proces = "enigma2", [string]$Actiuni = "", [int]$Pauza = 500)
Add-Type @"
using System; using System.Runtime.InteropServices;
public class Ms {
 public delegate bool EnumProc(IntPtr h, IntPtr l);
 [DllImport("user32.dll")] public static extern bool EnumWindows(EnumProc p, IntPtr l);
 [DllImport("user32.dll")] public static extern uint GetWindowThreadProcessId(IntPtr h, out uint pid);
 [DllImport("user32.dll")] public static extern bool IsWindowVisible(IntPtr h);
 [DllImport("user32.dll")] public static extern bool PostMessage(IntPtr h, uint m, IntPtr w, IntPtr l);
 [DllImport("user32.dll")] public static extern bool ClientToScreen(IntPtr h, ref POINT p);
 public struct POINT { public int X, Y; }
}
"@
$p = Get-Process $Proces -ErrorAction SilentlyContinue | Select-Object -First 1
if (-not $p) { "fara proces"; exit 1 }
$script:h = [IntPtr]::Zero
$cb = [Ms+EnumProc]{ param($hw, $l) $q = 0; [void][Ms]::GetWindowThreadProcessId($hw, [ref]$q); if ($q -eq $p.Id -and [Ms]::IsWindowVisible($hw)) { $script:h = $hw; return $false }; return $true }
[void][Ms]::EnumWindows($cb, [IntPtr]::Zero)
if ($script:h -eq [IntPtr]::Zero) { "fara fereastra"; exit 1 }
function Poz($x, $y) { [IntPtr](([int64]($y -band 0xFFFF) -shl 16) -bor ([int64]($x -band 0xFFFF))) }
function Muta($x, $y) { [void][Ms]::PostMessage($script:h, 0x200, [IntPtr]0, (Poz $x $y)) }
function Buton($jos, $sus, $mask, $x, $y, $dbl) {
  Muta $x $y; Start-Sleep -Milliseconds 40
  [void][Ms]::PostMessage($script:h, $jos, [IntPtr]$mask, (Poz $x $y)); Start-Sleep -Milliseconds 50
  [void][Ms]::PostMessage($script:h, $sus, [IntPtr]0, (Poz $x $y))
  if ($dbl) { Start-Sleep -Milliseconds 60; [void][Ms]::PostMessage($script:h, $jos + 1, [IntPtr]$mask, (Poz $x $y)); Start-Sleep -Milliseconds 40; [void][Ms]::PostMessage($script:h, $sus, [IntPtr]0, (Poz $x $y)) }
}
$px = 100; $py = 100
foreach ($a in ($Actiuni -split ";")) {
  $t = $a -split ' '
  switch ($t[0]) {
    'muta'    { $px = [int]$t[1]; $py = [int]$t[2]; Muta $px $py }
    'stanga'  { if ($t.Count -ge 3) { $px = [int]$t[1]; $py = [int]$t[2] }; Buton 0x201 0x202 1 $px $py $false }
    'dublu'   { if ($t.Count -ge 3) { $px = [int]$t[1]; $py = [int]$t[2] }; Buton 0x201 0x202 1 $px $py $true }
    'dreapta' { Buton 0x204 0x205 2 $px $py $false }
    'mijloc'  { Buton 0x207 0x208 0x10 $px $py $false }
    'rotita'  { $pt = New-Object Ms+POINT; $pt.X = $px; $pt.Y = $py; [void][Ms]::ClientToScreen($script:h, [ref]$pt)
                $d = [int]$t[1] * 120; $w = [IntPtr](([int64]($d -band 0xFFFF)) -shl 16); [void][Ms]::PostMessage($script:h, 0x20A, $w, (Poz $pt.X $pt.Y)) }
    'tras'    { $x0 = [int]$t[1]; $y0 = [int]$t[2]; $x1 = [int]$t[3]; $y1 = [int]$t[4]
                Muta $x0 $y0; Start-Sleep -Milliseconds 40; [void][Ms]::PostMessage($script:h, 0x201, [IntPtr]1, (Poz $x0 $y0))
                for ($i = 1; $i -le 8; $i++) { Start-Sleep -Milliseconds 40; [void][Ms]::PostMessage($script:h, 0x200, [IntPtr]1, (Poz ($x0 + ($x1-$x0)*$i/8) ($y0 + ($y1-$y0)*$i/8))) }
                [void][Ms]::PostMessage($script:h, 0x202, [IntPtr]0, (Poz $x1 $y1)); $px = $x1; $py = $y1 }
  }
  Start-Sleep -Milliseconds $Pauza
}
"trimise $($Actiuni)"
